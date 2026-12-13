"""Etapa 2 (hallazgos, multi-etiqueta) sobre VetXRay: primera medicion con validacion cruzada por paciente.

Receta fijada de antemano (la ganadora de la Etapa 1, sin ajustarla): DenseNet-121 de TorchXRayVision, ajuste parcial
(denseblock4 + norm5, LR del backbone 0,1x), 12 epocas, mismos 5 folds por paciente de particion.csv. La salida tiene un
logit por hallazgo con al menos 100 placas positivas; BCE con peso por hallazgo (cada hallazgo es una pregunta si/no
independiente, una placa puede tener varios). Las placas sanas entran como todo ceros.

Se mide, por hallazgo, la AUC por imagen con IC95 por bootstrap de pacientes, sobre (a) todas las placas de validacion y
(b) solo las placas NO sanas de validacion (lo que ve la Etapa 2 dentro de la cascada).

Inicializacion: desde los pesos de TorchXRayVision. NO se inicializa desde `modelo_etapa1_final.pt`: ese modelo se entreno
con TODO VetXRay y, dentro de una validacion cruzada, filtraria al modelo los pacientes de validacion. Inicializar desde
la Etapa 1 exigiria entrenar la Etapa 1 de cada fold primero (el doble de tiempo): queda como trabajo futuro.

Reanudable por fold. Con --final entrena con TODO VetXRay y guarda `modelo_etapa2_final.pt`.
"""
import argparse
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path.cwd()))
import vetxray_etapa1 as v  # noqa: E402
import vetxray_variantes as vv  # noqa: E402

CFG = {"nombre": "etapa2", "capas": "parcial", "factor": 0.1, "epocas": 12}
PESO_MAX = 10.0


# ---------- partes sin torch (con tests) ----------
def pesos_positivos(Y, tr, tope=PESO_MAX):
    """pos_weight por hallazgo = (negativos / positivos) en el entrenamiento, acotado a `tope`."""
    pos = Y[tr].mean(axis=0).clip(1e-6, 1 - 1e-6)
    return np.minimum((1 - pos) / pos, tope).astype(np.float32)


def auc_con_ic(d, y, p, B=300, seed=0):
    """AUC por imagen e IC95 remuestreando PACIENTES. `d` debe tener PatientID alineado con y y p."""
    y, p = np.asarray(y), np.asarray(p)
    if len(np.unique(y)) < 2:
        return {"auc": None, "ic95": None, "n": int(len(y)), "positivos": int(y.sum())}
    grupos = d.reset_index(drop=True).groupby("PatientID").indices
    claves = np.array(list(grupos))
    rng = np.random.default_rng(seed)
    aucs = []
    for _ in range(B):
        idx = np.concatenate([grupos[g] for g in rng.choice(claves, len(claves))])
        if len(np.unique(y[idx])) == 2:
            aucs.append(roc_auc_score(y[idx], p[idx]))
    ic = [round(float(np.percentile(aucs, 2.5)), 4), round(float(np.percentile(aucs, 97.5)), 4)] if aucs else None
    return {"auc": round(float(roc_auc_score(y, p)), 4), "ic95": ic, "n": int(len(y)), "positivos": int(y.sum())}


def medir(d, Y, P, hall):
    """Por hallazgo: AUC en todas las placas y solo en las no sanas; mas la media macro de cada una."""
    nosano = d.nosano.values == 1
    r = {"todas": {}, "solo_no_sanas": {}}
    for j, h in enumerate(hall):
        r["todas"][h] = auc_con_ic(d, Y[:, j], P[:, j])
        r["solo_no_sanas"][h] = auc_con_ic(d[nosano], Y[nosano, j], P[nosano, j])
    for k in ("todas", "solo_no_sanas"):
        aucs = [x["auc"] for x in r[k].values() if x["auc"] is not None]
        r[f"macro_{k}"] = round(float(np.mean(aucs)), 4) if aucs else None
    return r


# ---------- entrenamiento ----------
def entrenar(X, Y, tr, seed, args, device, dtype, cfg=CFG):
    import torch
    from torch import nn, optim
    torch.manual_seed(seed); np.random.seed(seed)
    m = vv.construir(cfg["capas"], Y.shape[1], device).to(memory_format=torch.channels_last)
    Yt = torch.tensor(Y, device=device)
    cab = [p for n, p in m.named_parameters() if p.requires_grad and n.startswith("classifier")]
    bb = [p for n, p in m.named_parameters() if p.requires_grad and not n.startswith("classifier")]
    opt = optim.Adam([{"params": cab, "lr": args.lr_cabeza}, {"params": bb, "lr": args.lr_cabeza * cfg["factor"]}])
    bce = nn.BCEWithLogitsLoss(pos_weight=torch.tensor(pesos_positivos(Y, tr), device=device))
    g = torch.Generator().manual_seed(seed)
    for ep in range(cfg["epocas"]):
        m.train()
        perm = tr[torch.randperm(len(tr), generator=g).numpy()]
        for i in range(0, len(perm), args.batch):
            idx = perm[i:i + args.batch]
            if len(idx) < 2:
                continue
            with torch.autocast("cuda", dtype=dtype, enabled=(device == "cuda")):
                out = m(v.a_tensor(X[idx], device)).float()
            loss = bce(out, Yt[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
    return m


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True); ap.add_argument("--particion", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch", type=int, default=16); ap.add_argument("--lr-cabeza", type=float, default=1e-3)
    ap.add_argument("--semilla", type=int, default=0); ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--final", action="store_true", help="entrena con TODO VetXRay y guarda los pesos")
    ap.add_argument("--prueba", action="store_true", help="humo: 600 imagenes, 1 epoca")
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

    d = pd.read_csv(args.particion)
    if args.prueba:
        d = d.sample(600, random_state=0)
    d = d.reset_index(drop=True); d["nosano"] = 1 - d.sano
    hall, Y = vv.hallazgos(d, min_pos=10 if args.prueba else 100)
    rutas = [Path(args.data_dir) / (Path(f).stem + ".jpg") for f in d.FileName]
    assert not [r for r in rutas if not r.exists()], "faltan imagenes"
    print(f"{len(d)} imagenes | {d.PatientID.nunique()} pacientes | no sano {d.nosano.mean():.1%} | hallazgos ({len(hall)}): {hall}", flush=True)
    sesion = (_seg.abrir_para_script("vetxray_etapa2.py", 2, args, "vetxray", list(zip(d.PatientID, d.fold)), int(d.PatientID.nunique()))
              if _seg else None)
    t = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        X = torch.from_numpy(np.stack(list(ex.map(lambda r: normalizar_jpg_veterinario(str(r)), rutas))))
    X = X.to(device) if device == "cuda" else X
    print(f"cache listo: {tuple(X.shape)} en {time.time() - t:.0f} s", flush=True)

    cfg = {**CFG, "epocas": 1} if args.prueba else dict(CFG)
    folds = sorted(d.fold.unique())
    P = np.zeros((len(d), len(hall)), dtype=np.float32)
    for k in folds:
        te = np.where(d.fold.values == k)[0]; tr = np.where(d.fold.values != k)[0]
        f = out / f"oof_etapa2_fold{k}.npy"
        if f.exists():
            P[te] = np.load(f); print(f"salteo (ya hecho): fold {k}", flush=True); continue
        t = time.time()
        m = entrenar(X, Y, tr, args.semilla * 10 + int(k), args, device, dtype, cfg)
        P[te] = vv.predecir(m, X, te, device, dtype); np.save(f, P[te])
        del m
        if device == "cuda":
            torch.cuda.empty_cache()
        print(f"etapa2 fold {k + 1}/{len(folds)} listo ({time.time() - t:.0f} s)", flush=True)
    res = {"config": cfg, "hallazgos": hall, "n_imagenes": int(len(d)), "n_pacientes": int(d.PatientID.nunique()), **medir(d, Y, P, hall)}
    json.dump(res, open(out / "resultados_etapa2.json", "w"), indent=1)
    if sesion:
        sesion.cerrar(out / "resultados_etapa2.json")
    for h in hall:
        a, b = res["todas"][h], res["solo_no_sanas"][h]
        print(f"{h}: AUC todas {a['auc']} IC95 {a['ic95']} (n+={a['positivos']}) | solo no sanas {b['auc']} IC95 {b['ic95']}", flush=True)
    print("MACRO todas:", res["macro_todas"], "| MACRO solo no sanas:", res["macro_solo_no_sanas"], flush=True)

    if args.final and not args.prueba:
        t = time.time()
        m = entrenar(X, Y, np.arange(len(d)), args.semilla, args, device, dtype, cfg)
        torch.save({"state_dict": m.state_dict(), "config": cfg, "hallazgos": hall}, out / "modelo_etapa2_final.pt")
        print(f"modelo final de Etapa 2 entrenado con todo VetXRay ({time.time() - t:.0f} s)", flush=True)
    print("TERMINADO", flush=True)


if __name__ == "__main__":
    main()
