"""Etapa 1 (sano / no sano) entrenada sobre VetXRay, tres brazos comparables, para Colab (GPU).

Entrada: `particion.csv` (de scripts/vetxray_particion.py: FileName, PatientID, sano, specie, Projection,
fuente, TAG, fold) y las imagenes {FileName sin .dcm}.jpg de la conversion.

Brazos (mismos folds, mismas metricas, misma semilla):
  sonda    backbone congelado + regresion logistica sobre los embeddings (barato, es el piso);
  parcial  fine-tuning de denseblock4 + norm5, LR del backbone = 0,1 x el de la cabeza;
  completo fine-tuning de todo el backbone, LR del backbone = 0,01 x el de la cabeza (estimacion, sin probar).
Ademas: ensamble (promedio de probabilidades de los brazos corridos) y dos controles:
  * baseline de metadatos: predice solo con fuente + especie + proyeccion. Si el modelo apenas lo supera,
    esta aprendiendo de donde viene la placa y no la patologia;
  * control barajado: etiquetas mezcladas por paciente, tiene que dar ~0,5.

Validacion cruzada por paciente con los folds de la particion. No se elige epoca ni umbral mirando el
fold de validacion (ultima epoca, umbral 0,5). La metrica se reporta por imagen y por subgrupo
(fuente, especie, proyeccion); y = NO SANO (1), asi coincide con la Etapa 1 sobre las placas de la UNNE.
Reanudable: cada fold terminado queda en --out y se salta al volver a correr.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CAPAS = {
    "sonda": [],
    "parcial": ["denseblock4", "norm5"],
    "completo": ["conv0", "norm0", "denseblock1", "transition1", "denseblock2", "transition2",
                 "denseblock3", "transition3", "denseblock4", "norm5"],
}
FACTOR_BACKBONE = {"parcial": 0.1, "completo": 0.01}


# ---------- metricas (sin torch, se prueban en tests/test_vetxray_etapa1.py) ----------
def _auc(y, p):
    y = np.asarray(y)
    return float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else float("nan")


def metricas(d, p, minimo=50):
    """d: DataFrame con `nosano`, `fuente`, `specie`, `Projection`; p: probabilidad de NO sano fuera de muestra."""
    p = np.asarray(p)
    y = d.nosano.values
    out = {"n": int(len(d)), "img_auc": round(_auc(y, p), 4), "img_bal": round(float(balanced_accuracy_score(y, p >= 0.5)), 4)}
    t = d.assign(p=p)
    for cols in (["fuente"], ["specie"], ["Projection"], ["fuente", "specie"]):
        for v, g in t.groupby(cols):
            if len(g) >= minimo and g.nosano.nunique() == 2:
                clave = "auc/" + "+".join(f"{c}={x}" for c, x in zip(cols, v if isinstance(v, tuple) else (v,)))
                out[clave] = {"auc": round(_auc(g.nosano, g.p), 4), "n": int(len(g))}
    return out


def ic_bootstrap_pacientes(d, p, B=500, seed=0):
    """IC95 de la AUC por imagen remuestreando PACIENTES (no imagenes sueltas)."""
    y, p = d.nosano.values, np.asarray(p)
    grupos = d.groupby("PatientID").indices
    claves = np.array(list(grupos))
    rng = np.random.default_rng(seed)
    aucs = []
    for _ in range(B):
        idx = np.concatenate([grupos[g] for g in rng.choice(claves, len(claves))])
        if len(np.unique(y[idx])) == 2:
            aucs.append(roc_auc_score(y[idx], p[idx]))
    return [round(float(np.percentile(aucs, 2.5)), 4), round(float(np.percentile(aucs, 97.5)), 4)]


def baseline_metadatos(d):
    """Probabilidad de NO sano usando solo fuente + especie + proyeccion, con los mismos folds."""
    X = pd.get_dummies(d[["fuente", "specie", "Projection"]].astype(str)).values.astype(float)
    y = d.nosano.values
    p = np.zeros(len(d))
    for k in sorted(d.fold.unique()):
        te = (d.fold == k).values
        clf = LogisticRegression(max_iter=1000, class_weight="balanced").fit(X[~te], y[~te])
        p[te] = clf.predict_proba(X[te])[:, 1]
    return p


def barajar_por_paciente(d, seed=0):
    rng = np.random.default_rng(seed)
    por_pac = d.groupby("PatientID").nosano.max()
    nuevo = dict(zip(por_pac.index, rng.permutation(por_pac.values)))
    return d.assign(nosano=d.PatientID.map(nuevo).values)


# ---------- modelo ----------
def a_tensor(x_uint8, device):
    """Igual que xrv.utils.normalize(maxval=255): ~[-1024, 1024], 1 canal."""
    return ((2.0 * (x_uint8.to(device).float() / 255.0) - 1.0) * 1024.0).unsqueeze(1)


def construir(brazo, device):
    from torch import nn
    from src.model import build_model_etapa0
    m = build_model_etapa0(2, freeze_backbone=True, unfreeze_layers=CAPAS[brazo])
    m.classifier = nn.Linear(m.classifier.in_features, 1)          # cabeza nueva: P(no sano)
    return m.to(device)


def embeddings(X, device, bs=64):
    import torch
    m = construir("sonda", device).eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(X), bs):
            f = torch.relu(m.features(a_tensor(X[i:i + bs], device)))
            out.append(m.pool(f).flatten(1).float().cpu().numpy())
    return np.concatenate(out)


def sonda_fold(E, d, tr, te, C=0.01):
    clf = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000, class_weight="balanced"))
    clf.fit(E[tr], d.nosano.values[tr])
    return clf.predict_proba(E[te])[:, 1]


def finetune_fold(brazo, X, d, tr, te, args, seed, device, dtype):
    import torch
    from torch import nn, optim
    torch.manual_seed(seed); np.random.seed(seed)
    m = construir(brazo, device).to(memory_format=torch.channels_last)
    y = torch.tensor(d.nosano.values, dtype=torch.float32, device=device)
    cab = [p for n, p in m.named_parameters() if p.requires_grad and n.startswith("classifier")]
    bb = [p for n, p in m.named_parameters() if p.requires_grad and not n.startswith("classifier")]
    opt = optim.Adam([{"params": cab, "lr": args.lr_cabeza}, {"params": bb, "lr": args.lr_cabeza * FACTOR_BACKBONE[brazo]}])
    pos = float(y[tr].mean())
    perdida = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([(1 - pos) / pos], device=device))
    g = torch.Generator().manual_seed(seed)
    for ep in range(args.epocas):
        m.train()
        perm = tr[torch.randperm(len(tr), generator=g).numpy()]
        for i in range(0, len(perm), args.batch):
            idx = perm[i:i + args.batch]
            if len(idx) < 2:
                continue
            with torch.autocast("cuda", dtype=dtype, enabled=(device == "cuda")):
                loss = perdida(m(a_tensor(X[idx], device)).squeeze(1).float(), y[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
    m.eval()
    out = []
    with torch.no_grad(), torch.autocast("cuda", dtype=dtype, enabled=(device == "cuda")):
        for i in range(0, len(te), 64):
            out.append(torch.sigmoid(m(a_tensor(X[te[i:i + 64]], device)).squeeze(1).float()).cpu().numpy())
    return np.concatenate(out)


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, help="carpeta con los .jpg")
    ap.add_argument("--particion", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--brazos", default="sonda,parcial", help="coma: sonda,parcial,completo")
    ap.add_argument("--epocas", type=int, default=12)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr-cabeza", type=float, default=1e-3)
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--muestra", type=int, default=0, help="prueba de humo: usa solo N imagenes al azar")
    args = ap.parse_args()
    for r in (Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent, Path.cwd()):
        sys.path.insert(0, str(r))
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
    if args.muestra:
        d = d.sample(args.muestra, random_state=0)
    d = d.reset_index(drop=True)
    d["nosano"] = 1 - d.sano
    rutas = [Path(args.data_dir) / (Path(f).stem + ".jpg") for f in d.FileName]
    faltan = [r.name for r in rutas if not r.exists()]
    assert not faltan, f"faltan {len(faltan)} imagenes, ej. {faltan[:3]}"
    print(f"{len(d)} imagenes | {d.PatientID.nunique()} pacientes | no sano: {d.nosano.mean():.1%}", flush=True)
    sesion = (_seg.abrir_para_script("vetxray_etapa1.py", 1, args, "vetxray", list(zip(d.PatientID, d.fold)), int(d.PatientID.nunique()), n=len(d))
              if _seg else None)
    t = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        X = torch.from_numpy(np.stack(list(ex.map(lambda r: normalizar_jpg_veterinario(str(r)), rutas))))
    X = X.to(device) if device == "cuda" else X
    print(f"cache de imagenes listo: {tuple(X.shape)} en {time.time() - t:.0f} s", flush=True)

    folds = sorted(d.fold.unique())
    res_path = out / "resultados.json"
    res = json.load(open(res_path)) if res_path.exists() else {}
    oof = {}
    brazos = [b.strip() for b in args.brazos.split(",") if b.strip()]
    for brazo in brazos:
        p = np.zeros(len(d))
        if brazo == "sonda":
            emb = out / "embeddings.npy"
            E = np.load(emb) if emb.exists() and len(np.load(emb)) == len(d) else None
            if E is None:
                E = embeddings(X, device); np.save(emb, E)
        for k in folds:
            te = np.where(d.fold.values == k)[0]; tr = np.where(d.fold.values != k)[0]
            f = out / f"oof_{brazo}_fold{k}.npy"
            if f.exists():
                p[te] = np.load(f); print(f"salteo (ya hecho): {brazo} fold {k}", flush=True); continue
            t = time.time()
            p[te] = sonda_fold(E, d, tr, te) if brazo == "sonda" else finetune_fold(brazo, X, d, tr, te, args, args.semilla * 10 + int(k), device, dtype)
            np.save(f, p[te])
            print(f"{brazo} fold {k + 1}/{len(folds)} listo ({time.time() - t:.0f} s) | AUC fold {_auc(d.nosano.values[te], p[te]):.4f}", flush=True)
        oof[brazo] = p
        res[brazo] = {**metricas(d, p), "ic95_auc": ic_bootstrap_pacientes(d, p),
                      "auc_por_fold": [round(_auc(d.nosano.values[d.fold.values == k], p[d.fold.values == k]), 4) for k in folds]}
        np.save(out / f"oof_{brazo}.npy", p)
        print(brazo, {k: v for k, v in res[brazo].items() if not k.startswith("auc/")}, flush=True)
        json.dump(res, open(res_path, "w"), indent=1)

    if len(oof) > 1:
        pe = np.mean(list(oof.values()), axis=0)
        res["ensamble"] = {**metricas(d, pe), "ic95_auc": ic_bootstrap_pacientes(d, pe), "brazos": list(oof)}
        print("ensamble", {k: v for k, v in res["ensamble"].items() if not k.startswith("auc/")}, flush=True)
    pb = baseline_metadatos(d)
    res["CONTROL_baseline_metadatos"] = {**metricas(d, pb), "ic95_auc": ic_bootstrap_pacientes(d, pb)}
    print("CONTROL baseline metadatos (solo fuente+especie+proyeccion):", res["CONTROL_baseline_metadatos"]["img_auc"], flush=True)
    if "sonda" in oof:
        dc = barajar_por_paciente(d)
        E = np.load(out / "embeddings.npy")
        pc = np.zeros(len(d))
        for k in folds:
            te = np.where(d.fold.values == k)[0]; tr = np.where(d.fold.values != k)[0]
            pc[te] = sonda_fold(E, dc, tr, te)
        res["CONTROL_barajado_sonda"] = {"img_auc": round(_auc(dc.nosano.values, pc), 4)}
        print("CONTROL barajado (debe dar ~0,5):", res["CONTROL_barajado_sonda"], flush=True)
    json.dump(res, open(res_path, "w"), indent=1)
    if sesion:
        sesion.cerrar(res_path)
    print("TERMINADO", flush=True)


if __name__ == "__main__":
    main()
