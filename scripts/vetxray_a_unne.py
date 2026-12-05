"""Etapa 1: entrena con TODO VetXRay y mide sobre las placas de la UNNE con diagnostico. UNA sola medicion.

Las placas de la UNNE no se usaron para entrenar ni para elegir el brazo (eso se decidio mirando solo
VetXRay). Aqui se mide si lo aprendido en otro hospital y otro equipo se sostiene en nuestras placas:
  * metrica por ESTUDIO (promedio de las placas del estudio: el diagnostico es por estudio);
  * IC95 por bootstrap de PACIENTES;
  * y = NO SANO (1), igual que antes. El umbral 0,5 viene de VetXRay (56 % no sano) y la UNNE tiene ~68 %:
    la AUC es la medida principal; sensibilidad / especificidad a 0,5 son orientativas.
Entrada UNNE: CSV anonimo (stem, estudio, grupo, y_nosano, estado, especie) + imagenes {stem}.jpg.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path.cwd()))
import vetxray_etapa1 as v  # noqa: E402


def por_estudio(u, p):
    return u.assign(p=np.asarray(p)).groupby("estudio").agg(
        y=("y_nosano", "first"), p=("p", "mean"), g=("grupo", "first"), esp=("especie", "first"))


def metricas_unne(u, p, B=1000, seed=0, minimo=30):
    e = por_estudio(u, p)
    pred = e.p.values >= 0.5
    out = {
        "est_auc": round(v._auc(e.y, e.p), 4),
        "est_bal": round(float(balanced_accuracy_score(e.y, pred)), 4),
        "est_sens_nosano": round(float(pred[e.y.values == 1].mean()), 4),
        "est_espec_sano": round(float((~pred[e.y.values == 0]).mean()), 4),
        "img_auc": round(v._auc(u.y_nosano, p), 4),
        "n_estudios": int(len(e)), "n_imagenes": int(len(u)), "prob_media_nosano": round(float(np.mean(p)), 4),
    }
    grupos = e.groupby("g").indices
    claves = np.array(list(grupos)); rng = np.random.default_rng(seed); aucs = []
    y, pe = e.y.values, e.p.values
    for _ in range(B):
        idx = np.concatenate([grupos[g] for g in rng.choice(claves, len(claves))])
        if len(np.unique(y[idx])) == 2:
            aucs.append(roc_auc_score(y[idx], pe[idx]))
    out["est_auc_ic95_pacientes"] = [round(float(np.percentile(aucs, 2.5)), 4), round(float(np.percentile(aucs, 97.5)), 4)]
    for esp, g in e.groupby("esp"):
        if len(g) >= minimo and g.y.nunique() == 2:
            out[f"est_auc/{esp}"] = {"auc": round(v._auc(g.y, g.p), 4), "n": int(len(g))}
    return out


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--vetxray-jpg", required=True); ap.add_argument("--particion", required=True)
    ap.add_argument("--unne-dir", required=True); ap.add_argument("--unne-csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--brazos", default="sonda,parcial")
    ap.add_argument("--epocas", type=int, default=12); ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr-cabeza", type=float, default=1e-3); ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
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

    d = pd.read_csv(args.particion).reset_index(drop=True); d["nosano"] = 1 - d.sano
    u = pd.read_csv(args.unne_csv)
    rv = [Path(args.vetxray_jpg) / (Path(f).stem + ".jpg") for f in d.FileName]
    ru = [Path(args.unne_dir) / f"{s}.jpg" for s in u.stem]
    faltan = [r.name for r in rv + ru if not r.exists()]
    assert not faltan, f"faltan {len(faltan)} imagenes, ej. {faltan[:3]}"
    print(f"VetXRay: {len(d)} imagenes | UNNE: {len(u)} imagenes, {u.estudio.nunique()} estudios, "
          f"{u.grupo.nunique()} pacientes, no sano {u.y_nosano.mean():.1%}", flush=True)
    t = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        X = torch.from_numpy(np.stack(list(ex.map(lambda r: normalizar_jpg_veterinario(str(r)), rv + ru))))
    X = X.to(device) if device == "cuda" else X
    print(f"cache listo: {tuple(X.shape)} en {time.time() - t:.0f} s", flush=True)

    sesion = (_seg.abrir_para_script("vetxray_a_unne.py", 1, args, "vetxray", [(g, "unne") for g in u.grupo], int(u.grupo.nunique()))
              if _seg else None)
    n, m = len(d), len(u)
    tr, te = np.arange(n), np.arange(n, n + m)        # entrena con VetXRay, predice UNNE
    res_path = out / "resultados_unne.json"
    res = json.load(open(res_path)) if res_path.exists() else {}
    preds = {}
    for brazo in [b.strip() for b in args.brazos.split(",") if b.strip()]:
        f = out / f"pred_unne_{brazo}.npy"
        if f.exists():
            preds[brazo] = np.load(f); print("salteo (ya hecho):", brazo, flush=True)
        else:
            t = time.time()
            if brazo == "sonda":
                preds[brazo] = v.sonda_fold(v.embeddings(X, device), d, tr, te)
            else:
                preds[brazo] = v.finetune_fold(brazo, X, d, tr, te, args, args.semilla, device, dtype)
            np.save(f, preds[brazo]); print(f"{brazo} entrenado y predicho ({time.time() - t:.0f} s)", flush=True)
        res[brazo] = metricas_unne(u, preds[brazo]); print(brazo, res[brazo], flush=True)
        json.dump(res, open(res_path, "w"), indent=1)
    if len(preds) > 1:
        res["ensamble"] = metricas_unne(u, np.mean(list(preds.values()), axis=0))
        print("ensamble", res["ensamble"], flush=True)
    pd.DataFrame({"estudio": u.estudio, **{f"p_{k}": p for k, p in preds.items()}}).to_csv(out / "predicciones_unne.csv", index=False)
    json.dump(res, open(res_path, "w"), indent=1)
    if sesion:
        sesion.cerrar(res_path)
    print("TERMINADO", flush=True)


if __name__ == "__main__":
    main()
