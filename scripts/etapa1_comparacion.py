"""Etapa 1 (sano / no sano): comparacion justa entre entrenar con UNNE, con VetXRay o con ambas.

Todo se mide sobre las MISMAS placas de la UNNE con diagnostico (334 estudios), por estudio, con los MISMOS
5 pliegues por paciente y la misma semilla de pliegues. Tres formas de entrenar (--datos):
  unne            entrena con los pliegues de entrenamiento de la UNNE, mide en el pliegue de validacion;
  vetxray         entrena con todo VetXRay (sin ninguna placa UNNE), predice toda la UNNE;
  vetxray+unne    entrena con VetXRay + los pliegues de entrenamiento de la UNNE, mide en el de validacion.
Dos metodos (--metodos): sonda (backbone congelado + regresion logistica) y parcial (denseblock4 + norm5).
Protocolo fijo, sin ajustar nada mirando el resultado: 12 epocas, ultima epoca, umbral 0,5, y = NO SANO.
Reanudable: cada pliegue terminado queda en --out y se salta.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path.cwd()))
import vetxray_a_unne as vu  # noqa: E402
import vetxray_etapa1 as v  # noqa: E402


def pliegues_unne(u, n_folds=5, seed=0):
    """Pliegue de cada imagen: por estudio, agrupando por paciente (ningun paciente en dos pliegues)."""
    e = u.groupby("estudio").agg(y=("y_nosano", "first"), g=("grupo", "first"))
    fold_est = pd.Series(-1, index=e.index)
    for k, (_, te) in enumerate(StratifiedGroupKFold(n_folds, shuffle=True, random_state=seed).split(e, e.y, e.g)):
        fold_est.iloc[te] = k
    return u.estudio.map(fold_est).values


def auc_por_pliegue(u, p, fold):
    e = vu.por_estudio(u, p)
    fe = pd.Series(fold, index=u.index).groupby(u.estudio).first().loc[e.index]
    return [round(v._auc(e.y[fe == k], e.p[fe == k]), 4) for k in sorted(fe.unique())]


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", required=True, help="coma: unne, vetxray, vetxray+unne")
    ap.add_argument("--metodos", default="sonda,parcial")
    ap.add_argument("--vetxray-jpg", default=None); ap.add_argument("--particion", default=None)
    ap.add_argument("--unne-dir", required=True); ap.add_argument("--unne-csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeticiones", type=int, default=1, help="semillas de entrenamiento (los pliegues no cambian)")
    ap.add_argument("--epocas", type=int, default=12); ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr-cabeza", type=float, default=1e-3); ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    from src.preprocessing import normalizar_jpg_veterinario
    try:                       # el registro con MLflow es opcional (specs/009): si falta, la medicion sigue igual
        from src import seguimiento as _seg
    except Exception:  # noqa: BLE001
        _seg = None
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if (device == "cuda" and torch.cuda.get_device_capability()[0] >= 8) else torch.float16
    print("dispositivo:", device, "| precision:", dtype, flush=True)

    datos = [x.strip() for x in args.datos.split(",") if x.strip()]
    metodos = [x.strip() for x in args.metodos.split(",") if x.strip()]
    hay_v = any(x.startswith("vetxray") for x in datos)
    u = pd.read_csv(args.unne_csv); fold = pliegues_unne(u); m = len(u)
    rutas = [Path(args.unne_dir) / f"{s}.jpg" for s in u.stem]
    nosano_v = np.array([], dtype=int)
    if hay_v:
        d = pd.read_csv(args.particion); nosano_v = (1 - d.sano).values
        rutas = [Path(args.vetxray_jpg) / (Path(f).stem + ".jpg") for f in d.FileName] + rutas
    faltan = [r.name for r in rutas if not r.exists()]
    assert not faltan, f"faltan {len(faltan)} imagenes, ej. {faltan[:3]}"
    nV = len(nosano_v)
    print(f"UNNE: {m} imagenes, {u.estudio.nunique()} estudios, {u.grupo.nunique()} pacientes, no sano {u.y_nosano.mean():.1%}"
          f" | VetXRay: {nV} imagenes | pliegues UNNE (imagenes): {np.bincount(fold).tolist()}", flush=True)
    t = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        X = torch.from_numpy(np.stack(list(ex.map(lambda r: normalizar_jpg_veterinario(str(r)), rutas))))
    X = X.to(device) if device == "cuda" else X
    print(f"cache listo: {tuple(X.shape)} en {time.time() - t:.0f} s", flush=True)

    d_all = pd.DataFrame({"nosano": np.concatenate([nosano_v, u.y_nosano.values]).astype(int)})
    idxU = nV + np.arange(m); idxV = np.arange(nV)
    E = v.embeddings(X, device) if "sonda" in metodos else None

    def predecir(metodo, tr, te, seed):
        if metodo == "sonda":
            return v.sonda_fold(E, d_all, tr, te)
        return v.finetune_fold("parcial", X, d_all, tr, te, args, seed, device, dtype)

    for dato in datos:
        slug = dato.replace("+", "_mas_")
        res_path = out / f"resultados_{slug}.json"
        sesion = (_seg.abrir_para_script("etapa1_comparacion.py", 1, args, dato, list(zip(u.grupo, fold)),
                                         int(u.grupo.nunique()), sufijo=dato) if _seg else None)
        res = json.load(open(res_path)) if res_path.exists() else {}
        for metodo in metodos:
            for s in range(args.repeticiones):
                p = np.zeros(m)
                trozos = [("todo", None)] if dato == "vetxray" else [(k, fold == k) for k in range(5)]
                for k, mascara in trozos:
                    f = out / f"pred_{slug}_{metodo}_rep{s}_{k}.npy"
                    if mascara is None:
                        tr, te = idxV, idxU
                    else:
                        tr_u = idxU[~mascara]
                        tr = tr_u if dato == "unne" else np.concatenate([idxV, tr_u])
                        te = idxU[mascara]
                    if f.exists():
                        pk = np.load(f); print(f"salteo (ya hecho): {dato} {metodo} rep{s} {k}", flush=True)
                    else:
                        t = time.time(); pk = predecir(metodo, tr, te, s * 10 + (0 if mascara is None else k)); np.save(f, pk)
                        print(f"{dato} {metodo} rep{s} pliegue {k}: {len(tr)} entrenamiento, {len(te)} validacion ({time.time() - t:.0f} s)", flush=True)
                    if mascara is None:
                        p = pk
                    else:
                        p[mascara] = pk
                r = vu.metricas_unne(u, p); r["auc_por_pliegue"] = auc_por_pliegue(u, p, fold)
                res[f"{metodo}/rep{s}"] = r
                print(f"RESULTADO {dato} {metodo} rep{s}: AUC por estudio {r['est_auc']} IC95 {r['est_auc_ic95_pacientes']} "
                      f"por pliegue {r['auc_por_pliegue']}", flush=True)
                json.dump(res, open(res_path, "w"), indent=1)
        if sesion:
            sesion.cerrar(res_path)
    print("TERMINADO", flush=True)


if __name__ == "__main__":
    main()
