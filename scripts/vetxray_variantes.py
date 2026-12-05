"""Mejora de la Etapa 1 (sano / no sano) sobre VetXRay, probando cambios EN ORDEN y quedandose solo con los que ayudan.

Se decide SOLO con la validacion cruzada de VetXRay (los mismos 5 folds por paciente de particion.csv); las
placas de la UNNE no se usan aca. Cada cambio se prueba sobre la mejor receta hasta el momento:
  base              ajuste parcial (denseblock4 + norm5), 12 epocas, sin augmentacion  (la corrida ya hecha: AUC 0,79)
  1) multi          objetivos auxiliares: ademas de sano/no sano, aprende los hallazgos (ayuda a la Etapa 2)
  2) aug_cosine_20ep augmentacion suave (rotacion, escala, desplazamiento, brillo/contraste; SIN volteo) + LR cosine + 20 epocas
  3) completo       ajusta todo el backbone (LR del backbone = 0,01 x el de la cabeza)
Regla de aceptacion (fija de antemano): el cambio se acepta si la AUC media por fold sube >= 0,01 Y mejora en >= 4 de 5 folds.
Reanudable por fold. Con --final entrena la receta ganadora con TODO VetXRay y guarda los pesos (para exportar a ONNX).
"""
import argparse
import json
import math
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path.cwd()))
import vetxray_etapa1 as v  # noqa: E402

BASE = {"nombre": "base", "capas": "parcial", "factor": 0.1, "multi": False, "aug": False, "cosine": False, "epocas": 12}
CAMBIOS = [
    ("multi", {"multi": True}),
    ("aug_cosine_20ep", {"aug": True, "cosine": True, "epocas": 20}),
    ("completo", {"capas": "completo", "factor": 0.01}),
]
LAMBDA_AUX = 0.5


# ---------- partes sin torch (con tests) ----------
def hallazgos(d, min_pos=100):
    """Lista de hallazgos con al menos `min_pos` imagenes positivas y su matriz 0/1 (sin `no_finding`)."""
    tags = d.TAG.fillna("").astype(str).str.split("|").apply(lambda xs: {x.strip() for x in xs if x.strip()} - {"no_finding"})
    cont = Counter(t for s in tags for t in s)
    cols = sorted(t for t, n in cont.items() if n >= min_pos)
    return cols, np.array([[int(t in s) for t in cols] for s in tags], dtype=np.float32).reshape(len(d), len(cols))


def mejora_valida(base_folds, cand_folds, umbral=0.01, min_folds=4):
    diff = np.asarray(cand_folds, dtype=float) - np.asarray(base_folds, dtype=float)
    return bool(diff.mean() >= umbral and (diff > 0).sum() >= min_folds)


def auc_paciente(d, p):
    e = d.assign(p=np.asarray(p)).groupby("PatientID").agg(y=("nosano", "max"), p=("p", "mean"))
    return round(v._auc(e.y, e.p), 4)


# ---------- entrenamiento ----------
def aumentar(x):
    """Augmentacion suave sobre un lote (B,1,H,W) en el rango ~[-1024, 1024]. Sin volteo horizontal."""
    import torch
    import torch.nn.functional as F
    B, dev = x.shape[0], x.device
    u = lambda: torch.rand(B, device=dev) * 2 - 1
    ang, esc = u() * math.radians(10), 1 + u() * 0.10
    tx, ty = u() * 0.05, u() * 0.05
    c, s = torch.cos(ang) / esc, torch.sin(ang) / esc
    theta = torch.stack([torch.stack([c, -s, tx], 1), torch.stack([s, c, ty], 1)], 1)
    x = F.grid_sample(x, F.affine_grid(theta, list(x.shape), align_corners=False), padding_mode="border", align_corners=False)
    return x * (1 + u().view(B, 1, 1, 1) * 0.15) + u().view(B, 1, 1, 1) * 100.0


def construir(capas, n_out, device):
    from torch import nn
    from src.model import build_model_etapa0
    m = build_model_etapa0(2, freeze_backbone=True, unfreeze_layers=v.CAPAS[capas])
    m.classifier = nn.Linear(m.classifier.in_features, n_out)
    return m.to(device)


def entrenar(cfg, X, y, Yaux, tr, seed, args, device, dtype):
    import torch
    from torch import nn, optim
    torch.manual_seed(seed); np.random.seed(seed)
    n_out = 1 + (Yaux.shape[1] if cfg["multi"] else 0)
    m = construir(cfg["capas"], n_out, device).to(memory_format=torch.channels_last)
    yt = torch.tensor(y, dtype=torch.float32, device=device)
    Ya = torch.tensor(Yaux, device=device) if cfg["multi"] else None
    cab = [p for n, p in m.named_parameters() if p.requires_grad and n.startswith("classifier")]
    bb = [p for n, p in m.named_parameters() if p.requires_grad and not n.startswith("classifier")]
    opt = optim.Adam([{"params": cab, "lr": args.lr_cabeza}, {"params": bb, "lr": args.lr_cabeza * cfg["factor"]}])
    pos = float(yt[tr].mean())
    bce_main = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([(1 - pos) / pos], device=device))
    bce_aux = nn.BCEWithLogitsLoss()
    sched = optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg["epocas"] * math.ceil(len(tr) / args.batch)) if cfg["cosine"] else None
    g = torch.Generator().manual_seed(seed)
    for ep in range(cfg["epocas"]):
        m.train()
        perm = tr[torch.randperm(len(tr), generator=g).numpy()]
        for i in range(0, len(perm), args.batch):
            idx = perm[i:i + args.batch]
            if len(idx) < 2:
                continue
            x = v.a_tensor(X[idx], device)
            if cfg["aug"]:
                x = aumentar(x)
            with torch.autocast("cuda", dtype=dtype, enabled=(device == "cuda")):
                out = m(x).float()
            loss = bce_main(out[:, 0], yt[idx])
            if cfg["multi"]:
                loss = loss + LAMBDA_AUX * bce_aux(out[:, 1:], Ya[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
            if sched:
                sched.step()
    return m


def predecir(m, X, te, device, dtype):
    import torch
    m.eval(); out = []
    with torch.no_grad(), torch.autocast("cuda", dtype=dtype, enabled=(device == "cuda")):
        for i in range(0, len(te), 64):
            out.append(torch.sigmoid(m(v.a_tensor(X[te[i:i + 64]], device)).float()).cpu().numpy())
    return np.concatenate(out)


def correr_variante(cfg, d, X, y, Yaux, hall, args, device, dtype, out):
    import torch
    folds = sorted(d.fold.unique())
    n_out = 1 + (Yaux.shape[1] if cfg["multi"] else 0)
    P = np.zeros((len(d), n_out), dtype=np.float32)
    for k in folds:
        te = np.where(d.fold.values == k)[0]; tr = np.where(d.fold.values != k)[0]
        f = out / f"oof_{cfg['nombre']}_fold{k}.npy"
        if f.exists():
            P[te] = np.load(f); print(f"salteo (ya hecho): {cfg['nombre']} fold {k}", flush=True); continue
        t = time.time()
        m = entrenar(cfg, X, y, Yaux, tr, args.semilla * 10 + int(k), args, device, dtype)
        P[te] = predecir(m, X, te, device, dtype); np.save(f, P[te])
        del m
        if device == "cuda":
            torch.cuda.empty_cache()
        print(f"{cfg['nombre']} fold {k + 1}/{len(folds)} listo ({time.time() - t:.0f} s) | AUC fold {v._auc(y[te], P[te, 0]):.4f}", flush=True)
    p = P[:, 0]
    r = {**v.metricas(d, p), "ic95_auc": v.ic_bootstrap_pacientes(d, p), "auc_paciente": auc_paciente(d, p), "config": cfg,
         "auc_por_fold": [round(v._auc(y[d.fold.values == k], p[d.fold.values == k]), 4) for k in folds]}
    if cfg["multi"]:
        r["auc_hallazgos"] = {h: round(v._auc(Yaux[:, j], P[:, 1 + j]), 4) for j, h in enumerate(hall)}
    return r


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True); ap.add_argument("--particion", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-json", default=None, help="resultados.json de la corrida base (usa su 'parcial/auc_por_fold')")
    ap.add_argument("--batch", type=int, default=16); ap.add_argument("--lr-cabeza", type=float, default=1e-3)
    ap.add_argument("--semilla", type=int, default=0); ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--final", action="store_true", help="entrena la receta ganadora con TODO VetXRay y guarda los pesos")
    ap.add_argument("--prueba", action="store_true", help="humo: 600 imagenes, 1 epoca por variante")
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
    y = d.nosano.values
    hall, Yaux = hallazgos(d, min_pos=10 if args.prueba else 100)
    rutas = [Path(args.data_dir) / (Path(f).stem + ".jpg") for f in d.FileName]
    assert not [r for r in rutas if not r.exists()], "faltan imagenes"
    print(f"{len(d)} imagenes | {d.PatientID.nunique()} pacientes | no sano {y.mean():.1%} | hallazgos auxiliares ({len(hall)}): {hall}", flush=True)
    sesion = (_seg.abrir_para_script("vetxray_variantes.py", 1, args, "vetxray", list(zip(d.PatientID, d.fold)), int(d.PatientID.nunique()))
              if _seg else None)
    t = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        X = torch.from_numpy(np.stack(list(ex.map(lambda r: normalizar_jpg_veterinario(str(r)), rutas))))
    X = X.to(device) if device == "cuda" else X
    print(f"cache listo: {tuple(X.shape)} en {time.time() - t:.0f} s", flush=True)

    res_path = out / "resultados_variantes.json"
    res = json.load(open(res_path)) if res_path.exists() else {}

    def guardar():
        json.dump(res, open(res_path, "w"), indent=1)

    def ajustar(c):
        return {**c, "epocas": 1} if args.prueba else c

    mejor = ajustar(dict(BASE))
    if args.base_json and Path(args.base_json).exists() and not args.prueba:
        folds_mejor = json.load(open(args.base_json))["parcial"]["auc_por_fold"]
        print("base tomada de", args.base_json, "-> AUC por fold", folds_mejor, flush=True)
    else:
        res["base"] = res.get("base") or correr_variante(mejor, d, X, y, Yaux, hall, args, device, dtype, out)
        folds_mejor = res["base"]["auc_por_fold"]; guardar()
        print("base:", res["base"]["img_auc"], res["base"]["auc_por_fold"], flush=True)
    decisiones = []
    for i, (nombre, cambio) in enumerate(CAMBIOS, 1):
        cfg = ajustar({**mejor, **cambio, "nombre": f"v{i}_{nombre}"})
        if cfg["nombre"] not in res:
            res[cfg["nombre"]] = correr_variante(cfg, d, X, y, Yaux, hall, args, device, dtype, out); guardar()
        r = res[cfg["nombre"]]
        ok = mejora_valida(folds_mejor, r["auc_por_fold"])
        dif = float(np.mean(np.array(r["auc_por_fold"]) - np.array(folds_mejor)))
        decisiones.append({"variante": cfg["nombre"], "auc": r["img_auc"], "auc_por_fold": r["auc_por_fold"], "dif_media_vs_mejor": round(dif, 4), "aceptada": ok})
        print(f"DECISION {cfg['nombre']}: AUC {r['img_auc']} ({dif:+.4f} vs la mejor hasta ahora) -> {'ACEPTADA' if ok else 'descartada'}", flush=True)
        if ok:
            mejor, folds_mejor = cfg, r["auc_por_fold"]
    res["decisiones"], res["mejor_config"] = decisiones, mejor
    guardar()
    print("RECETA GANADORA:", mejor, flush=True)
    if sesion:
        sesion.cerrar(res_path)

    if args.final and not args.prueba:
        t = time.time()
        m = entrenar(mejor, X, y, Yaux, np.arange(len(d)), args.semilla, args, device, dtype)
        torch.save({"state_dict": m.state_dict(), "config": mejor, "hallazgos": hall}, out / "modelo_etapa1_final.pt")
        print(f"modelo final entrenado con todo VetXRay y guardado en modelo_etapa1_final.pt ({time.time() - t:.0f} s)", flush=True)
    print("TERMINADO", flush=True)


if __name__ == "__main__":
    main()
