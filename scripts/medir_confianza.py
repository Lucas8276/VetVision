"""Confianza por fuente con las MISMAS placas en dos modelos (spec 010, FR-032, research D12). Informativo.

Compara la Corrida 4 (con su procesamiento) y un modelo entrenado por `entrenar_unico.py` (sobre `ig1`) en cuatro grupos:
UNNE torax, UNNE no torax, VetXRay Fuji y VetXRay Carestream 8 bits (mediana de la confianza y fracciones sobre 0,90 y 0,70).
No bloquea ni decide nada: sirve para ver si el modelo mezclado sigue tan seguro como la Corrida 4 donde acierta.

Uso: python scripts/medir_confianza.py --manifiestos <carpeta> --modelo-unico <modelo_42.pt> --salida <carpeta> [--unne-dir <jpgs>]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from evaluar_corrida4 import MODELO_C4, _limpio, cargar_modelo_c4, dispositivo, imagenes_propias, p_torax  # noqa: E402
from src.confianza import comparar  # noqa: E402
from src.imagen_comun import ruta_cache  # noqa: E402
from src.manifiesto import leer_manifiesto  # noqa: E402


def p_unico(modelo_pt, X, idx, base=None, n_features=None, lote=32):
    """P(TORAX) de la cabeza `region` de un modelo guardado por entrenar_unico.py (state_dict)."""
    import torch

    from src.multitarea import ModeloMultitarea

    estado = torch.load(modelo_pt, map_location="cpu", weights_only=False)
    codigos = {"region": "0", "triaje": "1", "hallazgos": "2"}
    cabezas = "+".join(c for n, c in codigos.items() if f"{n}.weight" in estado)
    if "0" not in cabezas.split("+"):
        raise ValueError("el modelo no tiene la cabeza de region")
    m = ModeloMultitarea(cabezas, base=base, n_features=n_features)
    m.load_state_dict(estado)
    disp = dispositivo()
    m.eval().to(disp)
    salida = []
    with torch.no_grad():
        for i in range(0, len(idx), lote):
            x = torch.from_numpy(np.ascontiguousarray(X[idx[i:i + lote]])).float().div(255.0).mul(2).sub(1).mul(1024).unsqueeze(1)
            salida.append(torch.softmax(m(x.to(disp))["region"], dim=1)[:, 1].cpu().numpy())
    return np.concatenate(salida)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifiestos", required=True)
    ap.add_argument("--modelo-unico", required=True)
    ap.add_argument("--modelo-c4", default=str(RAIZ / MODELO_C4))
    ap.add_argument("--unne-dir", default="")
    ap.add_argument("--vetxray-jpg", default="")
    ap.add_argument("--salida", required=True)
    a = ap.parse_args(argv)
    carpeta, salida = Path(a.manifiestos), Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    M = pd.concat([leer_manifiesto(carpeta / "manifiesto_unne.csv"), leer_manifiesto(carpeta / "manifiesto_vetxray.csv")], ignore_index=True)
    X = np.load(ruta_cache(carpeta, "jpg454", "ig1"), mmap_mode="r")
    idx = np.flatnonzero((M["rol"] == "validacion").to_numpy())
    c4 = cargar_modelo_c4(a.modelo_c4)
    if a.unne_dir:
        def f_c4(ix):
            return p_torax(c4, imagenes_propias(M, ix, a.unne_dir, a.vetxray_jpg or None))
    else:
        def f_c4(ix):
            return p_torax(c4, np.asarray(X[ix]))
    resultado = comparar(M, idx, {"corrida4": f_c4, "unico": lambda ix: p_unico(a.modelo_unico, X, ix)})
    (salida / "confianza_por_fuente.json").write_text(json.dumps(_limpio(resultado), indent=1, sort_keys=True), encoding="utf-8")
    for nombre, r in resultado.items():
        print(nombre, "ERROR " + r["error"] if "error" in r else {g: round(v["mediana_confianza"], 3) for g, v in r.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
