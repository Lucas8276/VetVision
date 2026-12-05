"""Entrenamiento rapido y reanudable de la Etapa 0 (TORAX / NO_TORAX) para Colab.

Reutiliza src/ (partido por paciente, modelo, preprocesado); solo cambia COMO se entrena:
  * todas las imagenes se procesan UNA vez (CLAHE + resize) y quedan en memoria (uint8), en la GPU
    si cabe: cada epoca deja de volver a leer y reprocesar miles de JPG;
  * precision mixta (bf16 en A100/L4, fp16 en T4) y channels_last;
  * checkpoint por epoca en --checkpoint-dir (Drive) y --reanudar: un corte de sesion no pierde nada;
  * la particion usa las etiquetas ORIGINALES y --seed-particion (42 por defecto), asi que es la misma de
    las Corridas 4 a 8 (comparable); --seed cambia solo el azar del entrenamiento (mide el ruido);
  * mide val_balanced_acc (etiquetas originales, comparable con corridas viejas) y val_balanced_acc_corr,
    con las placas de HOMBRO que el equipo registra con codigo CHEST reetiquetadas como NO_TORAX;
  * por defecto ENTRENA con esa correccion de hombro (--etiquetas-entrenamiento hombro); con
    'originales' reproduce las Corridas 4 a 8.
El mejor checkpoint se elige por val_balanced_acc (originales), igual que src/train.py.

Seguimiento con MLflow (opcional, nunca detiene el entrenamiento): cada corrida registra parametros, metricas por
epoca, AUC final. En Colab los registros van a Drive (<carpeta de resultados>/mlflow/mlflow.db, experimento vetxray-etapa0), asi sobreviven
al cierre de la sesion y se comparan despues en la computadora con `mlflow ui` (ver docs/MLFLOW.md).
"""
import argparse
import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from torch import nn, optim

sys.path.insert(0, os.getcwd())
from src.dataset import ETIQUETAS_A_IDX, VetVisionEtapa0Dataset  # noqa: E402
from src.model import build_model_etapa0  # noqa: E402
from src.particion import huella_particion, particion_por_grupos  # noqa: E402
from src.preprocessing import normalizar_jpg_veterinario  # noqa: E402

try:                                  # el registro es opcional: si la rama clonada no lo trae, se entrena igual
    from src.seguimiento import Seguimiento, carpeta_por_defecto
except Exception:  # noqa: BLE001
    Seguimiento = carpeta_por_defecto = None


class _SinSeguimiento:
    """Reemplazo sin efecto cuando src/seguimiento.py no esta disponible."""

    def iniciar(self, *a, **k):
        print("MLflow desactivado (src/seguimiento.py no disponible en esta rama). El entrenamiento sigue.", flush=True)
        return False

    def epoca(self, *a, **k):
        pass

    def fin(self, *a, **k):
        pass

    def instalar_gancho(self):
        pass


class _Lector(torch.utils.data.Dataset):
    def __init__(self, rutas):
        self.rutas = rutas

    def __len__(self):
        return len(self.rutas)

    def __getitem__(self, i):
        return torch.from_numpy(normalizar_jpg_veterinario(self.rutas[i]))


def tipo_de_placa(txt_path):
    """'hombro' / 'columna' / 'otro' segun el nombre del estudio (el codigo CHEST los mezcla con torax)."""
    menu = ""
    try:
        for ln in Path(txt_path).read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.startswith("Nombre del menú"):
                menu = ln.split(":", 1)[1].strip().upper()
                break
    except OSError:
        pass
    if re.search(r"HOMBRO|ESCAPUL", menu):
        return "hombro"
    if "COLUMNA" in menu:
        return "columna"
    return "otro"


def construir_cache(rutas, workers):
    t0 = time.time()
    X = torch.empty((len(rutas), 512, 512), dtype=torch.uint8)
    cargador = torch.utils.data.DataLoader(_Lector(rutas), batch_size=64, num_workers=workers, shuffle=False)
    i = 0
    for lote in cargador:
        X[i:i + len(lote)] = lote
        i += len(lote)
    print(f"cache de imagenes listo: {len(rutas)} imagenes, {X.numel() / 1e9:.2f} GB, {time.time() - t0:.0f} s", flush=True)
    return X


def guardar_atomico(obj, destino):
    tmp = str(destino) + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, destino)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--backbone-lr-factor", type=float, default=0.1)
    ap.add_argument("--unfreeze-layers", default="")
    ap.add_argument("--seed", type=int, default=42, help="Azar del entrenamiento (inicializacion de la cabeza, orden de los lotes).")
    ap.add_argument("--seed-particion", type=int, default=42,
                    help="Semilla de la particion por paciente. Dejarla en 42 mantiene el MISMO conjunto de validacion de las "
                         "Corridas 4 a 8; cambiar solo --seed mide el ruido del entrenamiento sin cambiar la validacion.")
    ap.add_argument("--model-path", required=True)
    ap.add_argument("--checkpoint-dir", default="", help="Carpeta (Drive) para el punto de control por epoca y el historial.")
    ap.add_argument("--reanudar", action="store_true")
    ap.add_argument("--scheduler", choices=["ninguno", "coseno"], default="ninguno")
    ap.add_argument("--amp", choices=["auto", "no"], default="auto")
    ap.add_argument("--etiquetas-entrenamiento", choices=["originales", "hombro"], default="hombro",
                    help="hombro (por defecto): las placas de HOMBRO con codigo CHEST se entrenan como NO_TORAX (correccion de un error "
                         "de etiquetado). originales: reproduce las Corridas 4 a 8.")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 2))
    ap.add_argument("--max-muestras", type=int, default=0, help="Solo para pruebas rapidas: usa un subconjunto repartido.")
    ap.add_argument("--extra-torax-dir", default="", help="Carpeta con jpg de TORAX de otra fuente (VetXRay): se suman como positivos. "
                    "La metrica de validacion sigue siendo la de la UNNE (comparable con las corridas anteriores).")
    ap.add_argument("--extra-torax-particion", default="", help="particion.csv de VetXRay (FileName, PatientID) para elegir y separar por paciente.")
    ap.add_argument("--extra-n", type=int, default=2500, help="Cantidad de placas extra de torax a sumar.")
    ap.add_argument("--mlflow", choices=["si", "no"], default="si", help="Registrar la corrida en MLflow (por defecto si).")
    ap.add_argument("--mlflow-dir", default="", help="Carpeta del registro de MLflow. Vacio: <resultados en Drive>/mlflow en Colab, ./mlflow afuera.")
    ap.add_argument("--nombre-corrida", default="", help="Nombre de la corrida en MLflow. Vacio: el nombre del archivo del modelo.")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        torch.backends.cudnn.benchmark = True
        print("GPU:", torch.cuda.get_device_name(0), flush=True)

    ds = VetVisionEtapa0Dataset(args.data_dir)
    samples, grupos = list(ds.samples), list(ds.grupos)
    if args.max_muestras and args.max_muestras < len(samples):
        sel = np.linspace(0, len(samples) - 1, args.max_muestras).astype(int)
        samples, grupos = [samples[i] for i in sel], [grupos[i] for i in sel]
    rutas = [p for p, _ in samples]
    y_orig = np.array([l for _, l in samples], dtype=np.int64)
    tipos = np.array([tipo_de_placa(Path(p).with_suffix(".txt")) for p in rutas])
    y_corr = y_orig.copy()
    y_corr[(tipos == "hombro") & (y_orig == ETIQUETAS_A_IDX["TORAX"])] = ETIQUETAS_A_IDX["NO_TORAX"]
    y_entren = y_corr if args.etiquetas_entrenamiento == "hombro" else y_orig
    print(f"{len(samples)} imagenes | hombro etiquetado torax: {int(((tipos == 'hombro') & (y_orig == 1)).sum())} | "
          f"columna etiquetada torax: {int(((tipos == 'columna') & (y_orig == 1)).sum())}", flush=True)

    # misma particion que las corridas anteriores: por paciente, con las etiquetas originales
    idx_train, idx_val = particion_por_grupos(list(y_orig), grupos, val_split=0.2, seed=args.seed_particion)
    compartidos = len(({grupos[i] for i in idx_train} & {grupos[i] for i in idx_val}) - {None})
    print(f"particion 'paciente': {len(idx_train)} train / {len(idx_val)} val - grupos de paciente compartidos: {compartidos}", flush=True)
    huella = huella_particion(idx_val)

    # Placas extra de TORAX de otra fuente: positivos, separados por paciente (80 % entrenamiento / 20 % validacion aparte).
    idx_extra_train, idx_extra_val = [], []
    if args.extra_torax_dir:
        import pandas as pd
        part = pd.read_csv(args.extra_torax_particion)
        base_extra = Path(args.extra_torax_dir)
        disponibles = [(base_extra / (Path(f).stem + ".jpg"), str(pid)) for f, pid in zip(part.FileName, part.PatientID)
                       if (base_extra / (Path(f).stem + ".jpg")).exists()]
        rng_extra = np.random.default_rng(args.seed_particion)
        elegidos = [disponibles[i] for i in rng_extra.permutation(len(disponibles))[:args.extra_n]]
        pacientes = np.array(sorted({g for _, g in elegidos}))
        val_pac = set(rng_extra.permutation(pacientes)[:max(1, int(0.2 * len(pacientes)))])
        n_unne = len(rutas)
        rutas = list(rutas) + [str(pth) for pth, _ in elegidos]
        grupos = list(grupos) + ["VX" + g for _, g in elegidos]
        unos = np.ones(len(elegidos), dtype=np.int64)
        y_orig, y_corr, y_entren = (np.concatenate([a_, unos]) for a_ in (y_orig, y_corr, y_entren))
        idx_extra_val = [n_unne + i for i, (_, g) in enumerate(elegidos) if g in val_pac]
        idx_extra_train = [n_unne + i for i, (_, g) in enumerate(elegidos) if g not in val_pac]
        idx_train = list(idx_train) + idx_extra_train
        print(f"extra TORAX: {len(elegidos)} placas de {len(pacientes)} pacientes ({len(idx_extra_train)} entrenamiento / "
              f"{len(idx_extra_val)} validacion aparte)", flush=True)

    model_path = Path(args.model_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    json.dump([int(i) for i in idx_val], open(model_path.with_name(model_path.stem + "_val_indices.json"), "w"))
    ckpt_dir = Path(args.checkpoint_dir) if args.checkpoint_dir else None
    if ckpt_dir:
        ckpt_dir.mkdir(parents=True, exist_ok=True)

    # ---------- datos en memoria ----------
    X = construir_cache(rutas, args.workers)
    try:
        X = X.to(device)
        print("imagenes en", device, flush=True)
    except RuntimeError:
        print("no cabe en la GPU: quedan en CPU", flush=True)
    yt = torch.as_tensor(y_entren, device=X.device)
    it_train = torch.as_tensor(idx_train, device=X.device)
    it_val = torch.as_tensor(idx_val, device=X.device)

    def lote(idx):
        x = X[idx].to(device, non_blocking=True).float()
        x = ((2.0 * (x / 255.0) - 1.0) * 1024.0).unsqueeze(1)   # igual a xrv.utils.normalize(maxval=255)
        return x.contiguous(memory_format=torch.channels_last)

    # ---------- modelo ----------
    capas = [s for s in args.unfreeze_layers.split(",") if s]
    model = build_model_etapa0(num_classes=len(ETIQUETAS_A_IDX), freeze_backbone=True, unfreeze_layers=capas).to(device)
    model = model.to(memory_format=torch.channels_last)
    criterion = nn.CrossEntropyLoss()
    back = [p for p in model.features.parameters() if p.requires_grad]
    grupos_opt = [{"params": model.classifier.parameters(), "lr": args.lr}]
    if back:
        grupos_opt.append({"params": back, "lr": args.lr * args.backbone_lr_factor})
    optimizer = optim.Adam(grupos_opt)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs) if args.scheduler == "coseno" else None

    dtype = None
    if args.amp == "auto" and device.type == "cuda":
        dtype = torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16
    scaler = torch.amp.GradScaler("cuda") if dtype == torch.float16 else None
    print("precision:", {None: "fp32", torch.bfloat16: "bf16", torch.float16: "fp16"}[dtype], "| scheduler:", args.scheduler, flush=True)

    seg = Seguimiento(0) if (Seguimiento and args.mlflow == "si") else _SinSeguimiento()
    if args.mlflow == "si":
        params = {("semilla" if k == "seed" else k): v for k, v in vars(args).items()
                  if k not in ("mlflow", "mlflow_dir", "nombre_corrida", "seed")}
        params["semilla"] = args.seed
        params.update({"n_total": len(rutas), "n_train": len(idx_train), "n_val": len(idx_val), "grupos_compartidos": compartidos,
                       "n_extra_train": len(idx_extra_train), "n_extra_val": len(idx_extra_val),
                       "precision": {None: "fp32", torch.bfloat16: "bf16", torch.float16: "fp16"}[dtype]})
        etiquetas = {"script": "entrenar_rapido_colab.py", "datos": "vetxray+unne" if args.extra_torax_dir else "unne",
                     "huella_particion": huella}
        seg.iniciar(args.mlflow_dir or (carpeta_por_defecto() if carpeta_por_defecto else "mlflow"),
                    args.nombre_corrida or Path(args.model_path).stem, ckpt_dir, args.reanudar, etiquetas, params)
        seg.instalar_gancho()

    def contexto():
        return torch.autocast(device_type="cuda", dtype=dtype) if dtype else contextlib.nullcontext()

    # ---------- reanudar ----------
    historial, mejor_acc, mejor_epoca, mejor_estado, ini = [], -1.0, -1, None, 0
    resume_path = ckpt_dir / "reanudar.pt" if ckpt_dir else None
    if args.reanudar and resume_path and resume_path.exists():
        r = torch.load(resume_path, map_location="cpu", weights_only=False)
        if r["huella_particion"] != huella:
            sys.exit("el punto de control es de otra particion: no se reanuda")
        if r.get("seed", args.seed) != args.seed:
            sys.exit(f"el punto de control es de la semilla {r['seed']} y se pidio la {args.seed}: no se reanuda")
        model.load_state_dict(r["modelo"])
        optimizer.load_state_dict(r["optimizador"])
        if scheduler and r.get("scheduler"):
            scheduler.load_state_dict(r["scheduler"])
        if scaler and r.get("scaler"):
            scaler.load_state_dict(r["scaler"])
        historial, mejor_acc, mejor_epoca, mejor_estado, ini = r["historial"], r["mejor_acc"], r["mejor_epoca"], r["mejor_estado"], r["epoca"]
        print(f"REANUDANDO desde la epoca {ini + 1} (mejor hasta ahora: epoca {mejor_epoca}, {mejor_acc:.4f})", flush=True)

    def evaluar():
        model.eval()
        probs, perdida = [], 0.0
        with torch.no_grad():
            for i in range(0, len(it_val), 32):
                ix = it_val[i:i + 32]
                with contexto():
                    out = model(lote(ix))
                perdida += criterion(out.float(), yt[ix]).item() * len(ix)
                probs.append(torch.softmax(out.float(), 1)[:, 1].cpu())
        p = torch.cat(probs).numpy()
        return p, perdida / max(len(it_val), 1)

    it_val_extra = torch.as_tensor(idx_extra_val, device=X.device, dtype=torch.long)

    def aceptacion_extra():
        """Fraccion de las placas extra de validacion (todas son torax) que el modelo acepta como TORAX."""
        if not len(idx_extra_val):
            return None
        model.eval()
        ps = []
        with torch.no_grad():
            for i in range(0, len(it_val_extra), 32):
                with contexto():
                    out = model(lote(it_val_extra[i:i + 32]))
                ps.append(torch.softmax(out.float(), 1)[:, 1].cpu())
        return float((torch.cat(ps).numpy() >= 0.5).mean())

    yv_orig, yv_corr = y_orig[idx_val], y_corr[idx_val]
    for epoca in range(ini, args.epochs):
        t0 = time.time()
        model.train()
        g = torch.Generator().manual_seed(args.seed * 1000 + epoca)
        orden = it_train[torch.randperm(len(it_train), generator=g).to(it_train.device)]
        perdida_train = 0.0
        for i in range(0, len(orden), args.batch_size):
            ix = orden[i:i + args.batch_size]
            optimizer.zero_grad(set_to_none=True)
            with contexto():
                out = model(lote(ix))
            loss = criterion(out.float(), yt[ix])
            if scaler:
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                optimizer.step()
            perdida_train += loss.item() * len(ix)
        if scheduler:
            scheduler.step()
        perdida_train /= max(len(orden), 1)

        p, perdida_val = evaluar()
        pred = (p >= 0.5).astype(np.int64)
        acc = float((pred == yv_orig).mean())
        bal = float(balanced_accuracy_score(yv_orig, pred))
        bal_corr = float(balanced_accuracy_score(yv_corr, pred))
        seg_epoca = time.time() - t0
        acc_extra = aceptacion_extra()
        # con placas extra, el mejor checkpoint pesa por igual la UNNE (balanced accuracy) y la aceptacion de las extra
        puntaje = bal if acc_extra is None else 0.5 * bal + 0.5 * acc_extra
        if puntaje > mejor_acc:
            mejor_acc, mejor_epoca = puntaje, epoca + 1
            mejor_estado = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            guardar_atomico(mejor_estado, model_path)
            np.savez(model_path.with_name(model_path.stem + "_val_probs.npz"), y=yv_orig, y_corr=yv_corr, p=p, idx=np.array(idx_val))
        historial.append({"epoca": epoca + 1, "train_loss": perdida_train, "val_loss": perdida_val, "val_acc": acc,
                          "val_balanced_acc": bal, "val_balanced_acc_corr": bal_corr, "aceptacion_extra": acc_extra,
                          "puntaje": puntaje, "segundos": seg_epoca})
        print(f"epoch {epoca + 1}/{args.epochs} - train_loss {perdida_train:.4f} - val_loss {perdida_val:.4f} - val_acc {acc:.4f} "
              f"- val_balanced_acc {bal:.4f} - val_balanced_acc_corr {bal_corr:.4f}"
              + ("" if acc_extra is None else f" - aceptacion_extra {acc_extra:.4f}") + f" - {seg_epoca:.0f} s ({len(orden) / seg_epoca:.0f} img/s)", flush=True)
        seg.epoca(historial[-1], epoca)
        if ckpt_dir:
            guardar_atomico({"epoca": epoca + 1, "huella_particion": huella, "seed": args.seed, "modelo": model.state_dict(), "optimizador": optimizer.state_dict(),
                             "scheduler": scheduler.state_dict() if scheduler else None, "scaler": scaler.state_dict() if scaler else None,
                             "historial": historial, "mejor_acc": mejor_acc, "mejor_epoca": mejor_epoca, "mejor_estado": mejor_estado}, resume_path)
            json.dump(historial, open(ckpt_dir / "historial.json", "w"), indent=1)

    try:
        auc = roc_auc_score(yv_orig, np.load(model_path.with_name(model_path.stem + "_val_probs.npz"))["p"])
    except Exception:
        auc = float("nan")
    h_mejor = historial[mejor_epoca - 1] if 0 < mejor_epoca <= len(historial) else {}
    extra_txt = "" if h_mejor.get("aceptacion_extra") is None else f", aceptacion_extra {h_mejor['aceptacion_extra']:.4f}"
    print(f"mejor epoch: {mejor_epoca}/{args.epochs} (val_balanced_acc {h_mejor.get('val_balanced_acc', mejor_acc):.4f}{extra_txt}, "
          f"roc_auc {auc:.4f}) - guardando ese checkpoint, no el ultimo", flush=True)
    guardar_atomico(mejor_estado, model_path)
    n_pac_val = len({grupos[i] for i in idx_val} - {None})
    seg.fin({"auc": auc, "n": len(idx_val), "n_pacientes": n_pac_val,
             "mejor_epoca": mejor_epoca, "mejor_val_balanced_acc": h_mejor.get("val_balanced_acc", mejor_acc),
             "mejor_val_balanced_acc_corr": h_mejor.get("val_balanced_acc_corr"), "mejor_aceptacion_extra": h_mejor.get("aceptacion_extra"),
             "mejor_puntaje": mejor_acc, "roc_auc": auc},
            motivo_sin_auc=None if auc == auc else "una sola clase en la validacion")


if __name__ == "__main__":
    main()
