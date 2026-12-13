"""Etapa 1 EXPLORATORIA (sano / no sano) para Colab, con las imagenes ya diagnosticadas.

Con ~270 estudios (~237 pacientes) esto NO es un resultado clinico: es una medicion de si hay senal.
Por eso:
  * validacion cruzada AGRUPADA POR PACIENTE (StratifiedGroupKFold): ninguna placa de un paciente esta
    en entrenamiento y validacion a la vez;
  * la metrica se calcula sobre predicciones fuera de muestra, por imagen y por ESTUDIO (promedio de las
    imagenes del estudio: el diagnostico es por estudio);
  * no se elige epoca ni umbral mirando la validacion (se usa la ultima epoca y 0,5);
  * control con etiquetas barajadas por paciente: tiene que dar ~0,5; si da mas, hay un error.

Dos enfoques, cada uno desde dos inicializaciones (TorchXRayVision y Etapa 0 ya entrenada):
  A) sonda lineal: embeddings congelados + regresion logistica (rapido, casi sin sobreajuste);
  B) fine-tuning parcial (denseblock4 + norm5) por pliegue.

Entrada: CSV anonimo (stem, estudio, grupo, y_nosano, estado, especie) + las imagenes {stem}.jpg del
dataset anonimizado. y_nosano = 1 si el estudio es NO sano.
Reanudable: guarda cada corrida terminada en --out y la salta si ya esta.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from torch import nn, optim

for _r in (Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent, Path.cwd()):
    sys.path.insert(0, str(_r))
from src.model import build_model_etapa0  # noqa: E402
from src.preprocessing import normalizar_jpg_veterinario  # noqa: E402


def metricas(d, p):
    """d: DataFrame con y_nosano, estudio; p: probabilidad fuera de muestra por imagen."""
    y = d.y_nosano.values
    e = d.assign(p=p).groupby("estudio").agg(y=("y_nosano", "first"), p=("p", "mean"))
    pred = e.p.values >= 0.5
    return {
        "img_auc": roc_auc_score(y, p), "img_bal": balanced_accuracy_score(y, p >= 0.5),
        "est_auc": roc_auc_score(e.y, e.p), "est_bal": balanced_accuracy_score(e.y, pred),
        "est_sens_nosano": float(pred[e.y.values == 1].mean()), "est_espec_sano": float((~pred[e.y.values == 0]).mean()),
        "n_estudios": int(len(e)),
    }


def ic_bootstrap_pacientes(d, p, B=1000, seed=0):
    """IC95 de la AUC por estudio remuestreando PACIENTES (no estudios sueltos)."""
    e = d.assign(p=p).groupby("estudio").agg(y=("y_nosano", "first"), p=("p", "mean"), g=("grupo", "first"))
    por_g = {g: x for g, x in e.groupby("g")}
    gs = np.array(list(por_g)); rng = np.random.default_rng(seed); aucs = []
    for _ in range(B):
        m = pd.concat([por_g[g] for g in rng.choice(gs, len(gs))])
        if m.y.nunique() == 2:
            aucs.append(roc_auc_score(m.y, m.p))
    return [float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))]


def a_tensor(x_uint8, device):
    """Igual que xrv.utils.normalize(maxval=255): ~[-1024, 1024], 1 canal."""
    return ((2.0 * (x_uint8.to(device).float() / 255.0) - 1.0) * 1024.0).unsqueeze(1)


def cargar_modelo(init, pesos_etapa0, device):
    m = build_model_etapa0(2, freeze_backbone=True, unfreeze_layers=["denseblock4", "norm5"])
    if init == "etapa0":
        sd = torch.load(pesos_etapa0, map_location="cpu")
        print("  carga Etapa 0:", m.load_state_dict(sd, strict=True), flush=True)
    m.classifier = nn.Linear(m.classifier.in_features, 1)      # cabeza nueva: P(no sano)
    return m.to(device)


@torch.no_grad()
def embeddings(m, X, device, bs=64):
    m.eval(); out = []
    for i in range(0, len(X), bs):
        f = torch.relu(m.features(a_tensor(X[i:i + bs], device)))
        out.append(m.pool(f).flatten(1).float().cpu().numpy())
    return np.concatenate(out)


def sonda_lineal(d, E, seed, C=0.01):
    y, g = d.y_nosano.values, d.grupo.values
    p = np.zeros(len(d))
    for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(E, y, g):
        clf = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000, class_weight="balanced"))
        clf.fit(E[tr], y[tr]); p[te] = clf.predict_proba(E[te])[:, 1]
    return p


def finetune_pliegue(d, X, tr, te, init, args, seed, device, dtype):
    torch.manual_seed(seed); np.random.seed(seed)
    m = cargar_modelo(init, args.pesos_etapa0, device).to(memory_format=torch.channels_last)
    y = torch.tensor(d.y_nosano.values, dtype=torch.float32, device=device)
    cab = [p for n, p in m.named_parameters() if p.requires_grad and n.startswith("classifier")]
    bb = [p for n, p in m.named_parameters() if p.requires_grad and not n.startswith("classifier")]
    opt = optim.Adam([{"params": cab, "lr": args.lr_cabeza}, {"params": bb, "lr": args.lr_cabeza * args.factor_backbone}])
    pos = float(y[tr].mean()); pesos = torch.tensor([(1 - pos) / pos], device=device)   # balancea clases
    perdida = nn.BCEWithLogitsLoss(pos_weight=pesos)
    g = torch.Generator().manual_seed(seed)
    for ep in range(args.epocas):
        m.train(); perm = tr[torch.randperm(len(tr), generator=g).numpy()]
        for i in range(0, len(perm), args.batch):
            idx = perm[i:i + args.batch]
            if len(idx) < 2:
                continue
            with torch.autocast("cuda", dtype=dtype):
                loss = perdida(m(a_tensor(X[idx], device)).squeeze(1).float(), y[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
    m.eval(); out = []
    with torch.no_grad(), torch.autocast("cuda", dtype=dtype):
        for i in range(0, len(te), 64):
            out.append(torch.sigmoid(m(a_tensor(X[te[i:i + 64]], device)).squeeze(1).float()).cpu().numpy())
    return np.concatenate(out)


def finetune_cv(d, X, init, args, seed, device, dtype):
    y, g = d.y_nosano.values, d.grupo.values
    p = np.zeros(len(d))
    for k, (tr, te) in enumerate(StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(np.zeros(len(d)), y, g)):
        t = time.time(); p[te] = finetune_pliegue(d, X, tr, te, init, args, seed * 10 + k, device, dtype)
        print(f"    pliegue {k + 1}/5 listo ({time.time() - t:.0f} s)", flush=True)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True); ap.add_argument("--etiquetas", required=True)
    ap.add_argument("--pesos-etapa0", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--repeticiones", type=int, default=3, help="repeticiones de la CV con otra semilla")
    ap.add_argument("--epocas", type=int, default=12); ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr-cabeza", type=float, default=1e-3); ap.add_argument("--factor-backbone", type=float, default=0.1)
    ap.add_argument("--solo-sonda", action="store_true", help="omite el fine-tuning (prueba rapida)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    try:                       # el registro con MLflow es opcional (specs/009): si falta, la medicion sigue igual
        from src import seguimiento as _seg
    except Exception:  # noqa: BLE001
        _seg = None
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if (device == "cuda" and torch.cuda.get_device_capability()[0] >= 8) else torch.float16
    print("dispositivo:", device, "| precision:", dtype, flush=True)

    d = pd.read_csv(args.etiquetas)
    rutas = [Path(args.data_dir) / f"{s}.jpg" for s in d.stem]
    faltan = [r.name for r in rutas if not r.exists()]
    assert not faltan, f"faltan {len(faltan)} imagenes, ej. {faltan[:3]}"
    sesion = (_seg.abrir_para_script("etapa1_colab.py", 1, args, "unne", [(g, "unne") for g in d.grupo], int(d.grupo.nunique()), n=int(d.estudio.nunique()))
              if _seg else None)
    print(f"{len(d)} imagenes | {d.estudio.nunique()} estudios | {d.grupo.nunique()} pacientes | "
          f"no sano: {d.y_nosano.mean():.1%}", flush=True)
    t = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        X = torch.from_numpy(np.stack(list(ex.map(lambda r: normalizar_jpg_veterinario(str(r)), rutas))))
    X = X.to(device) if device == "cuda" else X
    print(f"cache de imagenes listo: {tuple(X.shape)} en {time.time() - t:.0f} s", flush=True)

    subconj = {"todo": np.ones(len(d), bool), "solo_ALTA": (d.estado == "ALTA").values,
               "solo_canino": (d.especie == "CANINO").values}
    res_path = out / "resultados.json"
    res = json.load(open(res_path)) if res_path.exists() else {}

    def guardar():
        json.dump(res, open(res_path, "w"), indent=1)

    for init in ("xrv", "etapa0"):
        # ---- A) sonda lineal ----
        clave = f"sonda/{init}"
        if clave not in res:
            m = cargar_modelo(init, args.pesos_etapa0, device); E = embeddings(m, X, device); del m
            for sub, mask in subconj.items():
                runs = []
                for s in range(args.repeticiones):
                    ds = d[mask].reset_index(drop=True); runs.append((ds, sonda_lineal(ds, E[mask], s)))
                ms = [metricas(a, b) for a, b in runs]
                res[f"{clave}/{sub}"] = {k: [round(float(np.mean([x[k] for x in ms])), 4), round(float(np.std([x[k] for x in ms])), 4)] for k in ms[0]}
                if sub == "todo":
                    pm = np.mean([b for _, b in runs], axis=0)
                    res[f"{clave}/todo"]["est_auc_ic95_bootstrap_pacientes"] = ic_bootstrap_pacientes(d, pm)
                print(clave, sub, res[f"{clave}/{sub}"], flush=True)
            # control: etiquetas barajadas por paciente (tiene que dar ~0,5)
            rng = np.random.default_rng(0); mapa = d.groupby("grupo").y_nosano.first()
            dc = d.assign(y_nosano=d.grupo.map(dict(zip(mapa.index, rng.permutation(mapa.values)))).values)
            ms = [metricas(dc, sonda_lineal(dc, E, s)) for s in range(args.repeticiones)]
            res[f"{clave}/CONTROL_barajado"] = {k: round(float(np.mean([x[k] for x in ms])), 4) for k in ("img_auc", "est_auc", "est_bal")}
            print(clave, "CONTROL barajado", res[f"{clave}/CONTROL_barajado"], flush=True); guardar()
        # ---- B) fine-tuning parcial ----
        if args.solo_sonda:
            continue
        for s in range(args.repeticiones):
            clave = f"finetune/{init}/rep{s}"
            if clave in res:
                print("salteo (ya hecho):", clave, flush=True); continue
            print(f"== {clave}: {args.epocas} epocas por pliegue", flush=True)
            p = finetune_cv(d, X, init, args, s, device, dtype)
            res[clave] = metricas(d, p); np.save(out / f"oof_{init}_rep{s}.npy", p)
            print(clave, res[clave], flush=True); guardar()
        reps = [res[f"finetune/{init}/rep{s}"] for s in range(args.repeticiones) if f"finetune/{init}/rep{s}" in res]
        if reps:
            res[f"finetune/{init}/RESUMEN"] = {k: [round(float(np.mean([x[k] for x in reps])), 4), round(float(np.std([x[k] for x in reps])), 4)] for k in reps[0]}
            P = [np.load(out / f"oof_{init}_rep{s}.npy") for s in range(args.repeticiones) if (out / f"oof_{init}_rep{s}.npy").exists()]
            res[f"finetune/{init}/RESUMEN"]["est_auc_ic95_bootstrap_pacientes"] = ic_bootstrap_pacientes(d, np.mean(P, axis=0))
            print(f"finetune/{init} RESUMEN", res[f"finetune/{init}/RESUMEN"], flush=True)
        guardar()
    if sesion:
        sesion.cerrar(res_path)
    print("TERMINADO", flush=True)


if __name__ == "__main__":
    main()
