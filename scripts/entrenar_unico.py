"""Entrenador unico y reanudable del modelo con tres salidas (specs/010-modelo-unico-tres-salidas).

Un solo codigo de datos, particion, procesamiento y evaluacion para todas las alternativas y las lineas base: lo unico
que cambia es `--cabezas` (0 = region/Etapa 0, 1 = triaje/Etapa 1, 2 = hallazgos/Etapa 2). Interfaz y codigos de
salida: contracts/entrenador-cli.md. Cada placa aporta solo a las cabezas cuya etiqueta existe (perdida enmascarada);
las etiquetas sano / no sano de la UNNE NUNCA se leen aca (FR-027: son prueba externa, solo de la evaluacion).

Codigos de salida: 0 termino; 1 error de datos; 2 punto de control de otra particion o de otra semilla.
"""
import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import balanced_accuracy_score, roc_auc_score

sys.path.insert(0, os.getcwd())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.evaluacion_unico import (leer_etiquetas_externas, seleccionar_epoca, tabla_t1, tabla_t2, tabla_t3, tabla_t4,  # noqa: E402
                                  tabla_t5)
from src.decision import etiqueta_regla_decision  # noqa: E402
from src.imagen_comun import ruta_cache  # noqa: E402
from src.manifiesto import COLUMNAS_HALLAZGO, HALLAZGOS, leer_manifiesto, mascaras  # noqa: E402
from src.multitarea import (CABEZAS_VALIDAS, NOMBRES_CABEZA, ModeloMultitarea, base_mini, cabezas_activas,  # noqa: E402
                            perdida_enmascarada, pesos_perdida, pesos_positivos)
from src.particion_unico import grupos_compartidos, huellas  # noqa: E402

try:                                   # el registro es opcional: si falla, se entrena igual
    from src.seguimiento import carpeta_por_defecto
    from src.seguimiento_unico import SeguimientoUnico, SinSeguimiento, hash_modelo_unico
except Exception:  # noqa: BLE001
    carpeta_por_defecto = hash_modelo_unico = None
    SeguimientoUnico = SinSeguimiento = None

ETAPA_DE_CABEZA = {"region": 0, "triaje": 1, "hallazgos": 2}
RECETAS = {"completa": {"lr": 1e-4, "unfreeze": None, "freeze_backbone": False},
           "parcial": {"lr": 1e-3, "unfreeze": ["denseblock4", "norm5"], "freeze_backbone": True}}


class ErrorDatos(Exception):
    """Placas faltantes, grupos compartidos entre roles o manifiesto invalido (salida 1)."""


class ErrorPuntoDeControl(Exception):
    """El punto de control es de otra particion o de otra semilla (salida 2)."""


def _args(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifiestos", default="", help="Carpeta con manifiesto_unne.csv, manifiesto_vetxray.csv y la cache.")
    ap.add_argument("--cabezas", choices=CABEZAS_VALIDAS, default="0+1+2")
    ap.add_argument("--alternativa", choices=["a", "b", "c", "mezclada", "linea_base"], default="a")
    ap.add_argument("--receta", choices=list(RECETAS), default="parcial")
    ap.add_argument("--ponderacion", choices=["igual", "equilibrada"], default="igual")
    ap.add_argument("--semilla", type=int, default=42, help="Azar del entrenamiento; NO cambia la particion.")
    ap.add_argument("--epocas", type=int, default=0, help="Por defecto 15 con la cabeza 0 y 12 sin ella.")
    ap.add_argument("--procesamiento", default="ig1")
    ap.add_argument("--variante-imagen", choices=["jpg454", "png16"], default="jpg454")
    ap.add_argument("--carpeta-resultados", required=True)
    ap.add_argument("--reanudar", action="store_true")
    ap.add_argument("--prueba", action="store_true", help="Humo: datos sinteticos, base diminuta, 1 epoca, humo=si.")
    ap.add_argument("--mlflow", choices=["si", "no"], default="si")
    ap.add_argument("--mlflow-dir", default="")
    ap.add_argument("--nombre-corrida", default="")
    ap.add_argument("--n-vx", type=int, default=2500, help="Placas de VetXRay para la cabeza de region (0 = linea base solo UNNE).")
    ap.add_argument("--sin-vetxray-region", action="store_true", help="Igual que --n-vx 0.")
    ap.add_argument("--negativos-prop", type=float, default=0.0, help="Negativos extra para la region por cada placa real del lote "
                    "(0,25 = 4 por lote de 16): imagenes que no son torax (src/negativos.py). Solo la cabeza de region las usa. 0 = ninguno.")
    ap.add_argument("--negativos-carpeta", default="", help="Carpeta opcional con imagenes propias que no son torax (otras regiones, "
                    "otras fuentes, fotos); se suman a las sinteticas y a las fotos de scikit-image.")
    ap.add_argument("--etiquetas-externas", default="", help="CSV anonimo (stem, grupo, y_nosano) de la UNNE: solo la evaluacion lo lee (T5).")
    ap.add_argument("--variaciones-aspecto", choices=["si", "no"], default="si")
    ap.add_argument("--variaciones-geometria", choices=["si", "no"], default="no", help="Giro, acercamiento y corrimiento leves, iguales para toda placa.")
    ap.add_argument("--candidato", default="", help="Sufijo del candidato dentro de su alternativa (p. ej. e60: la misma receta con 60 epocas). "
                    "Es una corrida DEL PROTOCOLO (registra version y entra en la tabla de decision), pero en un grupo de semillas aparte.")
    ap.add_argument("--variante", default="", help="Nombre de una prueba de exploracion (FR-036): la corrida queda aparte, no entra "
                    "en la tabla de decision y no registra version.")
    ap.add_argument("--registrar-modelo", choices=["si", "no"], default="si", help="Registra el ONNX como version retadora (solo corridas terminadas).")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr", type=float, default=0.0, help="LR de las cabezas; 0 = el de la receta.")
    ap.add_argument("--backbone-lr-factor", type=float, default=0.1)
    ap.add_argument("--base", choices=["densenet", "mini"], default="densenet")
    ap.add_argument("--amp", choices=["auto", "no"], default="auto")
    a = ap.parse_args(argv)
    if a.prueba:
        a.base, a.amp = "mini", "no"
        a.epocas = a.epocas or 1
    a.epocas = a.epocas or (15 if "0" in a.cabezas.split("+") else 12)
    if a.sin_vetxray_region:
        a.n_vx = 0
    return a


# ---------- datos ----------
def _huella_archivos(df):
    import hashlib

    return hashlib.sha256("\n".join(df["archivo"].astype(str)).encode("utf-8")).hexdigest()[:12]


def escribir_cache_de_prueba(carpeta, args):
    """Manifiestos y cache sinteticos (64 x 64) para la corrida de humo y los tests."""
    import cv2

    from src.sintetico_unico import imagen_sintetica, manifiestos_listos

    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    unne, vx = manifiestos_listos()
    unne.to_csv(carpeta / "manifiesto_unne.csv", index=False)
    vx.to_csv(carpeta / "manifiesto_vetxray.csv", index=False)
    rng = np.random.default_rng(0)
    todos = pd.concat([unne, vx], ignore_index=True)
    X = np.stack([cv2.resize(imagen_sintetica(f, rng), (64, 64), interpolation=cv2.INTER_AREA) for f in todos["fuente"]])
    ruta = ruta_cache(carpeta, args.variante_imagen, args.procesamiento)
    np.save(ruta, X)
    ruta.with_suffix(".json").write_text(json.dumps({"n": len(todos), "huella_archivos": _huella_archivos(todos)}), encoding="utf-8")


def cargar_datos(args):
    carpeta = Path(args.manifiestos)
    try:
        unne = leer_manifiesto(carpeta / "manifiesto_unne.csv")
        vx = leer_manifiesto(carpeta / "manifiesto_vetxray.csv")
    except (ValueError, OSError) as e:
        raise ErrorDatos(f"manifiesto: {e}") from e
    M = pd.concat([unne, vx], ignore_index=True)
    if grupos_compartidos(M):
        raise ErrorDatos(f"{grupos_compartidos(M)} paciente(s) con mas de un rol: la particion tiene fuga")
    ruta = ruta_cache(carpeta, args.variante_imagen, args.procesamiento)
    if not ruta.exists():
        raise ErrorDatos(f"falta la cache de imagenes {ruta.name} en la carpeta de manifiestos")
    X = np.load(ruta, mmap_mode="r")
    meta = ruta.with_suffix(".json")
    if X.shape[0] != len(M):
        raise ErrorDatos(f"la cache tiene {X.shape[0]} placas y los manifiestos {len(M)}: faltan o sobran placas")
    if meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("huella_archivos") != _huella_archivos(M):
        raise ErrorDatos("la cache no corresponde al orden de los manifiestos")
    # --n-vx: cuantas de las placas de la mezcla aportan a la cabeza de region (orden fijo por hash, no por azar de la corrida)
    mezcla = np.flatnonzero((M["en_mezcla"] == 1).to_numpy())
    if args.n_vx < len(mezcla):
        orden = sorted(mezcla, key=lambda i: M.loc[i, "archivo"])[args.n_vx:]
        if args.sin_vetxray_region:
            # Solo se quita la etiqueta de region: las placas de VetXRay siguen en los lotes (con la misma proporcion que la
            # configuracion de referencia) porque son las unicas que entrenan el triaje y los hallazgos. Con `en_mezcla = 0`
            # el muestreo no las traia y esas dos cabezas quedaban sin entrenar (AUC de 0,5, cuaderno 10, 2026-12-13).
            M.loc[orden, "y_region"] = np.nan
        else:
            M.loc[orden, ["y_region", "en_mezcla"]] = [np.nan, 0]
    return M, X


def filas_de_entrenamiento(M, activas):
    m = mascaras(M)
    util = np.zeros(len(M), dtype=bool)
    for h in activas:
        util |= m[h]
    return np.flatnonzero(util & (M["rol"] == "entrenamiento").to_numpy())


def etiquetas_tensor(M, device):
    m = mascaras(M)
    et = {"region": torch.as_tensor(M["y_region"].fillna(0).to_numpy(), dtype=torch.long, device=device),
          "triaje": torch.as_tensor(M["y_triaje"].fillna(0).to_numpy(), dtype=torch.float32, device=device),
          "hallazgos": torch.as_tensor(M[list(COLUMNAS_HALLAZGO)].fillna(0).to_numpy(), dtype=torch.float32, device=device)}
    ms = {k: torch.as_tensor(v, device=device) for k, v in m.items()}
    return et, ms


# ---------- evaluacion ----------
def _auc(y, p):
    y = np.asarray(y)
    return float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else float("nan")


def predecir(modelo, X, idx, normalizar, device, contexto, activas, lote=64):
    salida = {h: [] for h in activas}
    modelo.eval()
    with torch.no_grad():
        for i in range(0, len(idx), lote):
            ix = idx[i:i + lote]
            with contexto():
                out = modelo(normalizar(X, ix))
            for h in activas:
                o = out[h].float()
                salida[h].append((torch.softmax(o, 1)[:, 1] if h == "region" else torch.sigmoid(o)).cpu().numpy())
    return {h: (np.concatenate(v) if v else np.zeros((0,) + ((6,) if h == "hallazgos" else ()))) for h, v in salida.items()}


def metricas_de_cabeza(M, idx, probs, activas):
    """Metricas por cabeza sobre las filas `idx` (ajuste o validacion). Sin tablas oficiales: eso es evaluacion_unico."""
    sub = M.iloc[idx]
    r = {}
    if "region" in activas:
        unne = (sub["dataset"] == "unne").to_numpy() & sub["y_region"].notna().to_numpy()
        vx = (sub["dataset"] == "vetxray").to_numpy()
        p = probs["region"]
        if unne.any():
            y = sub["y_region"].to_numpy()[unne].astype(int)
            pred = (p[unne] >= 0.5).astype(int)
            r["region_bal"] = float(balanced_accuracy_score(y, pred)) if len(np.unique(y)) == 2 else float("nan")
            r["region_auc"] = _auc(y, p[unne])
            r["region_sens"] = float((pred[y == 1] == 1).mean()) if (y == 1).any() else float("nan")
            r["region_espec"] = float((pred[y == 0] == 0).mean()) if (y == 0).any() else float("nan")
        if vx.any():
            r["aceptacion_vx"] = float((p[vx] >= 0.5).mean())          # todo VetXRay es torax
            for f in ("vx_fuji", "vx_carestream8"):
                s = vx & (sub["fuente"] == f).to_numpy()
                if s.any():
                    r[f"aceptacion_{f}"] = float((p[s] >= 0.5).mean())
    if "triaje" in activas:
        ok = sub["y_triaje"].notna().to_numpy()
        r["triaje_auc"] = _auc(sub["y_triaje"].to_numpy()[ok].astype(int), probs["triaje"][ok]) if ok.any() else float("nan")
        r["triaje_n"] = int(ok.sum())
    if "hallazgos" in activas:
        ok = sub[list(COLUMNAS_HALLAZGO)].notna().all(axis=1).to_numpy()
        Y = sub[list(COLUMNAS_HALLAZGO)].to_numpy()[ok].astype(int)
        aucs = [_auc(Y[:, j], probs["hallazgos"][ok][:, j]) for j in range(len(HALLAZGOS))]
        for h, a in zip(HALLAZGOS, aucs):
            r[f"auc/{h}"] = a
        validos = [a for a in aucs if a == a]
        r["hallazgos_auc_macro"] = float(np.mean(validos)) if validos else float("nan")
        r["hallazgos_n"] = int(ok.sum())
    return r


def puntaje_de_ajuste(r, activas, con_vx_en_region):
    partes = []
    if "region" in activas:
        bal, acc = r.get("region_bal", float("nan")), r.get("aceptacion_vx", float("nan"))
        partes.append(np.nanmean([bal, acc]) if con_vx_en_region else bal)
    if "triaje" in activas:
        partes.append(r.get("triaje_auc", float("nan")))
    if "hallazgos" in activas:
        partes.append(r.get("hallazgos_auc_macro", float("nan")))
    partes = [p for p in partes if p == p]
    return float(np.mean(partes)) if partes else float("nan")


def _limpio(x):
    """NaN -> None y numpy -> Python, para que el JSON sea valido y comparable byte a byte."""
    if isinstance(x, dict):
        return {k: _limpio(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpio(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if x != x else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def tablas_y_metricas(M, idx_val, probs, activas, mejor_epoca, t5=None):
    """Tablas T1 a T5 separadas y las metricas finales de cada etapa para el registro (nunca se promedian entre si)."""
    sub = M.iloc[idx_val].reset_index(drop=True)
    tablas, out, motivos = {}, {}, {}
    vx = (sub["dataset"] == "vetxray").to_numpy()
    if "region" in activas:
        u = ((sub["dataset"] == "unne") & sub["y_region"].notna()).to_numpy()
        t1 = tablas["T1"] = tabla_t1(sub[u], probs["region"][u])
        t2 = tablas["T2"] = tabla_t2(sub[vx], probs["region"][vx])
        out[0] = {"n": t1["n"], "n_pacientes": t1["n_pacientes"], "auc": t1["auc"], "auc_ic95_inf": t1["auc_ic95_inf"],
                  "auc_ic95_sup": t1["auc_ic95_sup"], "val_balanced_acc": t1["balanced_accuracy"], "val_sensibilidad": t1["sensibilidad"],
                  "val_especificidad": t1["especificidad"], "val_ece": t1["ece"], "mejor_epoca": mejor_epoca,
                  "aceptacion_vx_fuji": t2.get("vx_fuji", {}).get("aceptacion"),
                  "aceptacion_vx_carestream": t2.get("vx_carestream8", {}).get("aceptacion")}
    if "triaje" in activas:
        ok = vx & sub["y_triaje"].notna().to_numpy()
        t3 = tablas["T3"] = tabla_t3(sub[ok], probs["triaje"][ok])
        out[1] = {"n": t3["n"], "auc": t3["auc"], "auc_ic95_inf": t3["auc_ic95_inf"], "auc_ic95_sup": t3["auc_ic95_sup"],
                  "auc_vx_fuji": t3["por_fuente"].get("vx_fuji", {}).get("auc"),
                  "auc_vx_carestream": t3["por_fuente"].get("vx_carestream8", {}).get("auc"), "mejor_epoca": mejor_epoca}
        if t5:
            tablas["T5"] = t5
            out[1]["auc_unne_externa"] = t5["auc"]
    if "hallazgos" in activas:
        ok = vx & sub[list(COLUMNAS_HALLAZGO)].notna().all(axis=1).to_numpy()
        t4 = tablas["T4"] = tabla_t4(sub[ok], probs["hallazgos"][ok])
        out[2] = {"n": t4["n"], "auc": t4["auc_macro"], "mejor_epoca": mejor_epoca}
        for h_, v in t4["por_hallazgo"].items():
            out[2][f"auc/{h_}"], out[2][f"auc_ic95_inf/{h_}"] = v["auc"], v["auc_ic95_inf"]
    for etapa, m in out.items():
        if m.get("auc") is None or m["auc"] != m["auc"]:
            motivos[etapa] = "una sola clase en la validacion"
    return tablas, out, motivos


def calcular_t5(args, modelo, M, Xt, normalizar, device, contexto):
    """AUC exploratoria del triaje sobre los veredictos de la UNNE (98 pacientes). El archivo solo se lee aca."""
    ext = leer_etiquetas_externas(args.etiquetas_externas)
    unne = M[M["dataset"] == "unne"]
    pos = {a: i for i, a in zip(unne.index, unne["archivo"].astype(str))}
    filas = [(pos[st], y, g) for st, y, g in zip(ext["stem"], ext["y_nosano"], ext["grupo"]) if st in pos]
    if not filas:
        return None
    idx = np.array([f[0] for f in filas])
    p = predecir(modelo, Xt, idx, normalizar, device, contexto, ["triaje"])["triaje"]
    return {**tabla_t5(p, np.array([f[1] for f in filas]).astype(int), np.array([f[2] for f in filas])), "sin_imagen": int(len(ext) - len(filas))}


# ---------- entrenamiento ----------
def guardar_atomico(obj, destino):
    tmp = str(destino) + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, destino)


def datos_del_registro(activas, n_vx):
    unne = "region" in activas and True
    if activas == ["region"] and n_vx == 0:
        return "unne"
    if not unne:
        return "vetxray"
    return "vetxray+unne"


def nombre_de_corrida(args):
    """Nombre de la corrida en el registro; una exploracion lleva su variante para no mezclarse con el protocolo."""
    base = args.nombre_corrida or f"unico_{args.alternativa}_{args.cabezas}_{args.receta}"
    if args.candidato:
        base = f"{base}_{args.candidato}"
    return f"{base}_x_{args.variante}" if args.variante else base


def registrar_version(args, seg, activas, estado, puntaje, out_dir, hash_grupo, huella_ckpt, h):
    """Exporta el ONNX y lo registra como version RETADORA (nunca promueve). Nunca interrumpe el entrenamiento."""
    try:
        from src.export_onnx import exportar_onnx_unico
        from src.registro_modelos import alias_mediana, registrar

        base = n_feat = None
        if args.base == "mini":
            base, n_feat = base_mini(), 8
        onnx_ruta = out_dir / f"modelo_{args.semilla}.onnx"
        exportar_onnx_unico(estado, onnx_ruta, args.cabezas, base=base, n_features=n_feat)
        nombre = f"vetvision-etapa{ETAPA_DE_CABEZA[activas[0]]}" if len(activas) == 1 else "vetvision-unico"
        # Sin --candidato el hash es el de siempre (las versiones ya registradas no cambian de grupo).
        grupo = hash_grupo(args.cabezas, args.alternativa, args.receta, args.ponderacion, args.variante_imagen, args.procesamiento,
                           huella_ckpt, *([f"candidato={args.candidato}"] if args.candidato else []))
        corrida = nombre_de_corrida(args)
        etiquetas = {"grupo_semillas": grupo, "puntaje": f"{puntaje:.6f}", "huella_validacion": h["huella_validacion"],
                     "variante_imagen": args.variante_imagen, "procesamiento": args.procesamiento,
                     "alternativa": args.alternativa, "receta": args.receta, "cabezas": args.cabezas,
                     "ponderacion": args.ponderacion if len(activas) > 1 else "no_aplica",
                     "tamano_onnx_bytes": str(sum(f.stat().st_size for f in out_dir.glob(f"modelo_{args.semilla}.onnx*"))),
                     "corrida_origen": f"{corrida}-s{args.semilla}", **({"candidato": args.candidato} if args.candidato else {})}
        v = registrar(seg.local, nombre, onnx_ruta, etiquetas["corrida_origen"], etiquetas, estado="terminada", humo=args.prueba,
                      destino_db=seg.destino)
        if v is not None:
            alias_mediana(seg.local, nombre, grupo, destino_db=seg.destino)
    except Exception as e:  # noqa: BLE001 - registrar la version nunca interrumpe
        print(f"MLflow: no se registro la version del modelo ({type(e).__name__}: {str(e)[:120]})", file=sys.stderr, flush=True)


def entrenar(args):
    out_dir = Path(args.carpeta_resultados)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.prueba:
        args.manifiestos = str(out_dir / "datos_de_prueba")
        escribir_cache_de_prueba(args.manifiestos, args)
    if not args.manifiestos:
        raise ErrorDatos("falta --manifiestos")
    activas = cabezas_activas(args.cabezas)
    etapas = [ETAPA_DE_CABEZA[h] for h in activas]
    M, X = cargar_datos(args)

    torch.manual_seed(args.semilla)
    np.random.seed(args.semilla)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        torch.backends.cudnn.benchmark = True

    idx_train = filas_de_entrenamiento(M, activas)
    if not len(idx_train):
        raise ErrorDatos("ninguna placa de entrenamiento tiene etiquetas para las cabezas pedidas")
    idx_ajuste = np.flatnonzero((M["rol"] == "ajuste").to_numpy())
    idx_val = np.flatnonzero((M["rol"] == "validacion").to_numpy())
    et, ms = etiquetas_tensor(M, device)
    h = huellas(M)
    por_dataset = {d: huellas(M[M["dataset"] == d]) for d in ("unne", "vetxray")}
    # la huella de la particion que decide cada etapa: UNNE para la region, VetXRay para triaje y hallazgos
    huella_etapa = {0: por_dataset["unne"]["huella_validacion"], 1: por_dataset["vetxray"]["huella_validacion"],
                    2: por_dataset["vetxray"]["huella_validacion"]}
    huella_ckpt = f"{h['huella_validacion']}-{h['huella_ajuste']}-{h['huella_entrenamiento']}"

    n_mezcla = int(((M["en_mezcla"] == 1) & (M["rol"] == "entrenamiento")).sum())
    n_unne_tr = int(((M["dataset"] == "unne").to_numpy()[idx_train]).sum())
    n_vx_tr = len(idx_train) - n_unne_tr
    mixto = n_unne_tr > 0 and n_vx_tr > 0
    # proporcion de VetXRay por lote: la natural de la Etapa 0 mezclada (placas de la mezcla frente a las de la UNNE)
    p_vx = n_mezcla / max(n_mezcla + n_unne_tr, 1) if mixto else (1.0 if n_vx_tr else 0.0)
    es_vx = torch.as_tensor((M["dataset"] == "vetxray").to_numpy()[idx_train], device=device)
    n_por_cabeza = {h_: int(ms[h_][torch.as_tensor(idx_train, device=device)].sum()) for h_ in activas}
    w = pesos_perdida(args.ponderacion if len(activas) > 1 else "igual", n_por_cabeza)
    pos_w = None
    if "hallazgos" in activas:
        Yh = M.iloc[idx_train][list(COLUMNAS_HALLAZGO)].dropna().to_numpy()
        pos_w = torch.as_tensor(pesos_positivos(Yh), device=device)

    Xt = torch.from_numpy(np.ascontiguousarray(X))
    try:
        Xt = Xt.to(device)
    except RuntimeError:
        pass

    def normalizar(Xc, ix):
        ixt = torch.as_tensor(ix, device=Xc.device)
        x = Xc[ixt].to(device, non_blocking=True).float()
        x = ((2.0 * (x / 255.0) - 1.0) * 1024.0).unsqueeze(1)              # igual a xrv.utils.normalize(maxval=255)
        return x.contiguous(memory_format=torch.channels_last) if x.shape[-1] > 1 else x

    negativos = None
    if args.negativos_prop > 0 and "region" in activas:
        from src.negativos import FuenteNegativos

        negativos = FuenteNegativos(lado=int(X.shape[-1]), carpeta=args.negativos_carpeta or None, version=args.procesamiento)
        print(f"negativos para la region: {args.negativos_prop} por placa real; {negativos.resumen()}", flush=True)
    variacion = None
    if args.variaciones_aspecto == "si":
        from src.multitarea import variaciones_aspecto as variacion
    if args.variaciones_geometria == "si":
        from src.multitarea import variaciones_geometria

        aspecto = variacion

        def variacion(x, g):                       # primero la geometria, despues el aspecto (si esta activo)
            x = variaciones_geometria(x, g)
            return aspecto(x, g) if aspecto else x

    # ---------- modelo ----------
    receta = RECETAS[args.receta]
    if args.base == "mini":
        modelo = ModeloMultitarea(args.cabezas, base=base_mini(), n_features=8)
    else:
        modelo = ModeloMultitarea(args.cabezas, unfreeze_layers=receta["unfreeze"], freeze_backbone=receta["freeze_backbone"])
    modelo = modelo.to(device)
    if args.base != "mini":
        modelo = modelo.to(memory_format=torch.channels_last)
    lr = args.lr or receta["lr"]
    cabezas_p = [p for n in activas for p in getattr(modelo, n).parameters()]
    back = [p for p in modelo.features.parameters() if p.requires_grad]
    grupos_opt = [{"params": cabezas_p, "lr": lr}] + ([{"params": back, "lr": lr * args.backbone_lr_factor}] if back else [])
    optimizador = torch.optim.Adam(grupos_opt)
    dtype = None
    if args.amp == "auto" and device.type == "cuda":
        dtype = torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16
    scaler = torch.amp.GradScaler("cuda") if dtype == torch.float16 else None

    def contexto():
        return torch.autocast(device_type="cuda", dtype=dtype) if dtype else contextlib.nullcontext()

    # ---------- registro (nunca interrumpe) ----------
    params = {"semilla": args.semilla, "epocas": args.epocas, "batch": args.batch, "lr_cabeza": lr, "receta": args.receta,
              "cabezas": args.cabezas, "ponderacion": args.ponderacion if len(activas) > 1 else "no_aplica",
              "variante_imagen": args.variante_imagen, "procesamiento": args.procesamiento,
              "n_vx_fuji": int(((M["fuente"] == "vx_fuji") & (M["en_mezcla"] == 1) & M["y_region"].notna()).sum()),
              "n_vx_carestream": int(((M["fuente"] == "vx_carestream8") & (M["en_mezcla"] == 1) & M["y_region"].notna()).sum()),
              "proporcion_vx_lote": round(p_vx, 4), "negativos_prop": args.negativos_prop,
              "negativos_propias": len(negativos.propias) if negativos is not None else 0,
              "negativos_fotos": len(negativos.fotos) if negativos is not None else 0, "pesos_perdida": ",".join(f"{k}={v:.3f}" for k, v in w.items()),
              "n_train": int(len(idx_train)), "n_val": int(len(idx_val)), "grupos_compartidos": 0,
              "unfreeze_layers": ",".join(receta["unfreeze"] or ["todo"]), "backbone_lr_factor": args.backbone_lr_factor,
              "n_total": int(len(M)), "precision": {None: "fp32", torch.bfloat16: "bf16", torch.float16: "fp16"}[dtype]}
    if args.variante:                              # solo en exploracion: las corridas del protocolo conservan su grupo de semillas
        params.update({"variante": args.variante, "variaciones_aspecto": args.variaciones_aspecto,
                       "variaciones_geometria": args.variaciones_geometria})
    seg = SinSeguimiento() if SinSeguimiento else None
    if args.mlflow == "si" and SeguimientoUnico:
        seg = SeguimientoUnico(etapas)
        unico = hash_modelo_unico(args.cabezas, args.alternativa, args.receta, args.ponderacion, args.semilla, huella_ckpt)
        regla = etiqueta_regla_decision()
        etiquetas = {}
        for etapa in etapas:
            etiquetas[etapa] = {"script": "entrenar_unico.py", "datos": datos_del_registro(activas, args.n_vx),
                                "huella_particion": huella_etapa[etapa], "alternativa": args.alternativa, "cabezas": args.cabezas,
                                "variante_imagen": args.variante_imagen, "procesamiento": args.procesamiento, "receta": args.receta,
                                "ponderacion": params["ponderacion"], "especie": "perro",
                                "huella_ajuste": h["huella_ajuste"], "huella_validacion": huella_etapa[etapa], "modelo_unico": unico,
                                **({"regla_decision": regla} if regla else {}),
                                **({"variante": args.variante} if args.variante else {}),
                                **({"candidato": args.candidato} if args.candidato else {}),
                                **({"humo": "si"} if args.prueba else {})}
        seg.iniciar(args.mlflow_dir or (carpeta_por_defecto() if carpeta_por_defecto else str(out_dir / "mlflow")),
                    nombre_de_corrida(args), args.reanudar, etiquetas, params)
        seg.instalar_gancho()

    # ---------- reanudar ----------
    resume = out_dir / "reanudar.pt"
    historial, mejor_puntaje, mejor_epoca, mejor_estado, ini = [], -1.0, 0, None, 0
    if args.reanudar and resume.exists():
        r = torch.load(resume, map_location="cpu", weights_only=False)
        if r["huella_particion"] != huella_ckpt:
            raise ErrorPuntoDeControl("el punto de control es de otra particion: no se reanuda")
        if r["semilla"] != args.semilla:
            raise ErrorPuntoDeControl(f"el punto de control es de la semilla {r['semilla']} y se pidio la {args.semilla}: no se reanuda")
        modelo.load_state_dict(r["modelo"])
        optimizador.load_state_dict(r["optimizador"])
        if scaler and r.get("scaler"):
            scaler.load_state_dict(r["scaler"])
        historial, mejor_puntaje, mejor_epoca, mejor_estado, ini = (r["historial"], r["mejor_puntaje"], r["mejor_epoca"],
                                                                    r["mejor_estado"], r["epoca"])
        print(f"REANUDANDO desde la epoca {ini + 1}", flush=True)

    # ---------- bucle ----------
    it_train = np.asarray(idx_train)
    con_vx_region = args.n_vx > 0 and "region" in activas
    for epoca in range(ini, args.epocas):
        t0 = time.time()
        modelo.train()
        g = torch.Generator().manual_seed(args.semilla * 1000 + epoca)
        if mixto:
            peso = torch.where(es_vx.cpu(), p_vx / max(int(es_vx.sum()), 1), (1 - p_vx) / max(int((~es_vx).sum()), 1)).float()
            orden = it_train[torch.multinomial(peso, len(it_train), replacement=True, generator=g).numpy()]
        else:
            orden = it_train[torch.randperm(len(it_train), generator=g).numpy()]
        perdida_tr, por_cab = 0.0, {k: 0.0 for k in activas}
        for i in range(0, len(orden), args.batch):
            ix = orden[i:i + args.batch]
            ixt = torch.as_tensor(ix, device=device)
            x = normalizar(Xt, ix)
            etb, msb = {k: v[ixt] for k, v in et.items()}, {k: v[ixt] for k, v in ms.items()}
            if negativos is not None:
                # Negativos extra: solo cuentan para la region (etiqueta NO_TORAX); sin etiqueta de triaje ni de hallazgos.
                n_neg = max(1, round(len(ix) * args.negativos_prop))
                rng_neg = np.random.default_rng(args.semilla * 1000003 + epoca * 10007 + i)
                xn = torch.from_numpy(negativos.muestrear(n_neg, rng_neg)).to(device).float()
                xn = ((2.0 * (xn / 255.0) - 1.0) * 1024.0).unsqueeze(1)
                x = torch.cat([x, xn.to(x.dtype)])
                x = x.contiguous(memory_format=torch.channels_last) if x.shape[-1] > 1 else x
                etb = {k: torch.cat([v, torch.zeros((n_neg,) + tuple(v.shape[1:]), dtype=v.dtype, device=v.device)]) for k, v in etb.items()}
                msb = {k: torch.cat([v, torch.full((n_neg,), k == "region", dtype=torch.bool, device=v.device)]) for k, v in msb.items()}
            if variacion:
                x = variacion(x, g)
            optimizador.zero_grad(set_to_none=True)
            with contexto():
                salidas = modelo(x)
            total, pc = perdida_enmascarada(salidas, etb, msb, w, pos_w)
            if scaler:
                scaler.scale(total).backward()
                scaler.step(optimizador)
                scaler.update()
            else:
                total.backward()
                optimizador.step()
            perdida_tr += total.item() * len(ix)
            for k in activas:
                por_cab[k] += pc[k].item() * len(ix)
        perdida_tr /= max(len(orden), 1)
        pa = predecir(modelo, Xt, idx_ajuste, normalizar, device, contexto, activas)
        r = metricas_de_cabeza(M, idx_ajuste, pa, activas)
        puntaje = puntaje_de_ajuste(r, activas, con_vx_region)
        fila = {"epoca": epoca + 1, "train_loss": perdida_tr, **{f"train_loss_{k}": v / max(len(orden), 1) for k, v in por_cab.items()},
                "puntaje_ajuste": puntaje, "ajuste_region": r.get("region_bal"), "ajuste_aceptacion_vx": r.get("aceptacion_vx"),
                "ajuste_auc_triaje": r.get("triaje_auc"), "ajuste_auc_macro_hallazgos": r.get("hallazgos_auc_macro"),
                "segundos": time.time() - t0}
        historial.append(fila)
        if seleccionar_epoca(historial) == epoca + 1:          # solo mira el ajuste: la validacion oficial no decide
            mejor_puntaje, mejor_epoca = puntaje, epoca + 1
            mejor_estado = {k: v.detach().cpu().clone() for k, v in modelo.state_dict().items()}
            guardar_atomico(mejor_estado, out_dir / f"modelo_{args.semilla}.pt")
        print(f"epoca {epoca + 1}/{args.epocas} - train_loss {perdida_tr:.4f} - puntaje_ajuste {puntaje:.4f} - {fila['segundos']:.0f} s", flush=True)
        seg.epoca({ETAPA_DE_CABEZA[k]: {kk: vv for kk, vv in fila.items() if kk in ("train_loss", "puntaje_ajuste", f"train_loss_{k}")
                                           or kk.startswith("ajuste")} for k in activas}, epoca)
        guardar_atomico({"epoca": epoca + 1, "huella_particion": huella_ckpt, "semilla": args.semilla, "modelo": modelo.state_dict(),
                         "optimizador": optimizador.state_dict(), "scaler": scaler.state_dict() if scaler else None,
                         "historial": historial, "mejor_puntaje": mejor_puntaje, "mejor_epoca": mejor_epoca,
                         "mejor_estado": mejor_estado}, resume)

    # ---------- resultado ----------
    if mejor_estado is None:                        # sin puntaje valido en ninguna epoca: se conserva la ultima
        mejor_estado, mejor_epoca = {k: v.detach().cpu().clone() for k, v in modelo.state_dict().items()}, len(historial)
    modelo.load_state_dict(mejor_estado)
    guardar_atomico(mejor_estado, out_dir / f"modelo_{args.semilla}.pt")
    idx_eval = np.concatenate([idx_ajuste, idx_val])
    pe = predecir(modelo, Xt, idx_eval, normalizar, device, contexto, activas)
    np.savez(out_dir / f"probs_{args.semilla}.npz", idx=idx_eval, rol=M["rol"].to_numpy()[idx_eval].astype(str),
             fuente=M["fuente"].to_numpy()[idx_eval].astype(str), **{f"p_{k}": v for k, v in pe.items()})
    n_aj = len(idx_ajuste)
    pv = {k: v[n_aj:] for k, v in pe.items()}
    t5 = calcular_t5(args, modelo, M, Xt, normalizar, device, contexto) if (args.etiquetas_externas and "triaje" in activas) else None
    tablas, por_etapa, motivos = tablas_y_metricas(M, idx_val, pv, activas, mejor_epoca, t5)
    resultado = {"cabezas": args.cabezas, "alternativa": args.alternativa, "receta": args.receta, "semilla": args.semilla,
                 "procesamiento": args.procesamiento, "variante_imagen": args.variante_imagen, "mejor_epoca": mejor_epoca,
                 "huellas": {**h, "validacion_por_etapa": {str(k): v for k, v in huella_etapa.items() if k in etapas}},
                 "params": {k: v for k, v in params.items()}, "metricas": {str(k): v for k, v in por_etapa.items()}, "tablas": tablas,
                 "historial": [{k: v for k, v in f.items() if k != "segundos"} for f in historial],
                 "segundos": [round(f["segundos"], 1) for f in historial]}
    (out_dir / f"resultados_{args.semilla}.json").write_text(json.dumps(_limpio(resultado), indent=1, sort_keys=True), encoding="utf-8")
    seguia = bool(getattr(seg, "activa", False))
    seg.fin(por_etapa, motivos_sin_auc=motivos)
    if args.variante and args.registrar_modelo == "si":
        print("exploracion: no se registra version del modelo (FR-036)", flush=True)
    elif args.registrar_modelo == "si" and seguia:
        registrar_version(args, seg, activas, mejor_estado, mejor_puntaje, out_dir, hash_modelo_unico, huella_ckpt, h)
    print(f"mejor epoca: {mejor_epoca}/{args.epocas} - resultados en {out_dir.name}", flush=True)
    return resultado


def main(argv=None):
    args = _args(argv)
    try:
        entrenar(args)
    except ErrorDatos as e:
        print(f"ERROR de datos: {e}", file=sys.stderr)
        return 1
    except ErrorPuntoDeControl as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
