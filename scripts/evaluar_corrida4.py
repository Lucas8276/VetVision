"""Re-mide la Corrida 4 (el modelo oficial de la Etapa 0) con las tablas de la spec 010 (T1, T2 y confianza por fuente).

No reentrena ni modifica `models/`. Mide el checkpoint fijo `models/etapa0_region_c4_paciente.pt` dos veces sobre las
MISMAS placas de validacion (perros): (a) con el procesamiento con el que se entreno (CLAHE y 512 sobre el jpg tal cual) y
(b) sobre `ig1` (procesamiento comun, la cache del manifiesto). Registra UNA corrida puntual (`alternativa=linea_base`, sin
semillas: el checkpoint es fijo). Solo con `--registrar-champion --aprobado-por <persona>` anota `models/etapa0_region.onnx`
como version de `vetvision-etapa0` con alias `champion` (es documentar lo vigente: la aprobacion la da una persona).

Uso (Colab, carpeta de manifiestos ya preparada por preparar_manifiestos.py --cache):
    python scripts/evaluar_corrida4.py --manifiestos <carpeta> --unne-dir <CONSERVADOS> --salida <carpeta> [--vetxray-jpg <jpgs>]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from src.confianza import grupos_de_confianza, resumen_por_grupo  # noqa: E402
from src.evaluacion_unico import tabla_t1, tabla_t2  # noqa: E402
from src.imagen_comun import ruta_cache  # noqa: E402
from src.manifiesto import leer_manifiesto  # noqa: E402

MODELO_C4 = "models/etapa0_region_c4_paciente.pt"
ONNX_VIGENTE = "models/etapa0_region.onnx"
IDX_TORAX = 1                                      # src/dataset.py: ETIQUETAS_A_IDX = {"NO_TORAX": 0, "TORAX": 1}


def cargar_modelo_c4(ruta):
    import torch

    from src.dataset import ETIQUETAS_A_IDX
    from src.model import build_model_etapa0

    m = build_model_etapa0(num_classes=len(ETIQUETAS_A_IDX), freeze_backbone=False)
    m.load_state_dict(torch.load(ruta, map_location="cpu", weights_only=False))
    return m.eval()


def dispositivo():
    """GPU si hay (en CPU de Colab la re-medicion tarda mas de una hora); la medicion es la misma en ambos."""
    import torch

    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def p_torax(modelo, imagenes, lote=32):
    """Probabilidad de TORAX para imagenes uint8 (N, 512, 512), con la normalizacion de xrv.utils.normalize."""
    import torch

    disp = dispositivo()
    modelo = modelo.to(disp)
    salida = []
    with torch.no_grad():
        for i in range(0, len(imagenes), lote):
            x = torch.from_numpy(np.ascontiguousarray(imagenes[i:i + lote])).float().div(255.0).mul(2).sub(1).mul(1024).unsqueeze(1)
            salida.append(torch.softmax(modelo(x.to(disp)), dim=1)[:, IDX_TORAX].cpu().numpy())
    return np.concatenate(salida) if salida else np.zeros(0)


def imagenes_propias(M, idx, unne_dir, vetxray_jpg=None):
    """Procesamiento con el que se entreno la Corrida 4: normalizar_jpg_veterinario (CLAHE y 512) sobre el jpg original."""
    from src.preprocessing import normalizar_jpg_veterinario

    fuera = []
    for i in idx:
        fila = M.iloc[i]
        carpeta = Path(unne_dir) if fila["dataset"] == "unne" else Path(vetxray_jpg) if vetxray_jpg else None
        if carpeta is None:
            raise FileNotFoundError("faltan --vetxray-jpg para medir las placas de VetXRay con el procesamiento propio")
        fuera.append(normalizar_jpg_veterinario(carpeta / f"{fila['archivo']}.jpg"))
    return np.stack(fuera)


def evaluar(M, idx_val, p):
    """T1 (UNNE), T2 (VetXRay por fuente) y confianza por grupo para las probabilidades `p` de las filas `idx_val`."""
    sub = M.iloc[idx_val].reset_index(drop=True)
    u = ((sub["dataset"] == "unne") & sub["y_region"].notna()).to_numpy()
    vx = (sub["dataset"] == "vetxray").to_numpy()
    p = np.asarray(p)
    return {"T1": tabla_t1(sub[u], p[u]), "T2": tabla_t2(sub[vx], p[vx]),
            "confianza": resumen_por_grupo(p, grupos_de_confianza(sub), sub["y_region"].to_numpy())}


def medir(M, X_ig1, predecir, imagenes_de_propias=None):
    """`predecir(imagenes uint8) -> p_torax`. Devuelve {"propio": ..., "ig1": ...}; `propio` solo si hay una fuente de imagenes."""
    idx = np.flatnonzero((M["rol"] == "validacion").to_numpy())
    out = {"n_validacion": int(len(idx))}
    if imagenes_de_propias is not None:
        print(f"procesamiento propio: leyendo y midiendo {len(idx)} placas de validacion...", flush=True)
        out["propio"] = evaluar(M, idx, predecir(imagenes_de_propias(idx)))
    print(f"ig1: midiendo {len(idx)} placas de validacion...", flush=True)
    out["ig1"] = evaluar(M, idx, predecir(np.asarray(X_ig1[idx])))
    return out


def _limpio(x):
    if isinstance(x, dict):
        return {k: _limpio(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpio(v) for v in x]
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x.item() if hasattr(x, "item") else x


def _registrar_corrida(args, tabla):
    """UNA corrida puntual (linea_base, sin semillas) en el experimento de la Etapa 0. Nunca interrumpe."""
    try:
        from src.seguimiento_unico import SeguimientoUnico, hash_modelo_unico

        t1 = tabla["ig1"]["T1"]
        huella = hash_modelo_unico("c4", tabla["n_validacion"])
        seg = SeguimientoUnico([0])
        if seg.iniciar(args.mlflow_dir or str(Path(args.salida) / "mlflow"), "corrida4_remedida", False,
                       {0: {"script": "evaluar_corrida4.py", "datos": "unne", "huella_particion": huella,
                            "alternativa": "linea_base", "cabezas": "0", "procesamiento": "ig1", "variante_imagen": "jpg454",
                            "especie": "perro", "rol": "champion", "estado_medicion": "terminada"}},
                       {"checkpoint": Path(args.modelo).name, "n_val": tabla["n_validacion"]}):
            seg.fin({0: {"val_balanced_acc": t1["balanced_accuracy"], "auc": t1["auc"], "auc_ic95_inf": t1["auc_ic95_inf"],
                         "auc_ic95_sup": t1["auc_ic95_sup"], "val_sensibilidad": t1["sensibilidad"],
                         "val_especificidad": t1["especificidad"], "val_ece": t1["ece"], "n": t1["n"]}})
        return seg
    except Exception as e:  # noqa: BLE001
        print(f"MLflow: no se registro la corrida ({type(e).__name__}: {str(e)[:120]})", file=sys.stderr)
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifiestos", required=True)
    ap.add_argument("--unne-dir", default="", help="jpg originales de la UNNE (procesamiento propio de la Corrida 4).")
    ap.add_argument("--vetxray-jpg", default="")
    ap.add_argument("--modelo", default=str(RAIZ / MODELO_C4))
    ap.add_argument("--salida", required=True)
    ap.add_argument("--mlflow", choices=["si", "no"], default="si")
    ap.add_argument("--mlflow-dir", default="")
    ap.add_argument("--registrar-champion", action="store_true")
    ap.add_argument("--aprobado-por", default="")
    a = ap.parse_args(argv)
    carpeta, salida = Path(a.manifiestos), Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    M = pd.concat([leer_manifiesto(carpeta / "manifiesto_unne.csv"), leer_manifiesto(carpeta / "manifiesto_vetxray.csv")], ignore_index=True)
    ruta = ruta_cache(carpeta, "jpg454", "ig1")
    if not ruta.exists():
        print(f"ERROR: falta la cache {ruta.name}", file=sys.stderr)
        return 1
    X = np.load(ruta, mmap_mode="r")
    modelo = cargar_modelo_c4(a.modelo)
    propias = (lambda idx: imagenes_propias(M, idx, a.unne_dir, a.vetxray_jpg or None)) if a.unne_dir else None
    tabla = medir(M, X, lambda im: p_torax(modelo, im), propias)
    (salida / "evaluacion_corrida4.json").write_text(json.dumps(_limpio(tabla), indent=1, sort_keys=True), encoding="utf-8")
    t1 = tabla["ig1"]["T1"]
    print(f"Corrida 4 sobre ig1: balanced accuracy {t1['balanced_accuracy']:.4f}, AUC {t1['auc']:.4f} (n={t1['n']})")
    if "propio" in tabla:
        print(f"Corrida 4 con su procesamiento propio: balanced accuracy {tabla['propio']['T1']['balanced_accuracy']:.4f}")
    if a.mlflow == "si":
        _registrar_corrida(a, tabla)
    if a.registrar_champion:
        from src.registro_modelos import marcar_champion, registrar

        db = Path(a.mlflow_dir or salida / "mlflow") / "mlflow.db"
        v = registrar(db, "vetvision-etapa0", RAIZ / ONNX_VIGENTE, "corrida4_remedida",
                      {"rol": "champion", "huella_validacion": "0" * 12})
        if v is not None:
            marcar_champion(db, "vetvision-etapa0", v, a.aprobado_por, "modelo oficial vigente (Corrida 4)")   # sin --aprobado-por lanza ValueError
    return 0


if __name__ == "__main__":
    sys.exit(main())
