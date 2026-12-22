"""Mide el control de calidad de imagen (app/calidad.py) sobre la bateria de region y sobre degradaciones sinteticas.

Que informa (sin datos de pacientes; solo conteos y porcentajes):
  1. Por grupo de la bateria: cuantas imagenes quedan «apta», «dudosa» y «no apta».
  2. Falsas alarmas: de las placas REALES (UNNE y VetXRay, sin las que estan en blanco), cuantas se marcan.
  3. Sensibilidad: de esas mismas placas degradadas a proposito (borrosa, poco contraste, sobre y subexpuesta, con ruido),
     cuantas se marcan. La degradacion es sintetica: dice si el control ve lo EVIDENTE, no si coincide con un radiologo.

Uso:  python scripts/medir_calidad_bateria.py --bateria <carpeta con imagenes y manifiesto.csv> [--salida resultados.json]
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import calidad  # noqa: E402

GRUPOS_REALES = ("unne_hallazgo", "unne_sano", "unne_no_sano", "unne_no_torax", "vetxray_sano", "vetxray_hallazgo",
                 "canino_otro_torax", "gato_otro_torax")


def degradar(gris, tipo, semilla=0):
    b = calidad._reducir(gris).astype(np.float32)
    if tipo == "borrosa_leve":
        o = cv2.GaussianBlur(b, (0, 0), 1.5)
    elif tipo == "borrosa":
        o = cv2.GaussianBlur(b, (0, 0), 3)
    elif tipo == "borrosa_fuerte":
        o = cv2.GaussianBlur(b, (0, 0), 6)
    elif tipo == "contraste_50":
        o = (b - b.mean()) * 0.5 + b.mean()
    elif tipo == "contraste_35":
        o = (b - b.mean()) * 0.35 + b.mean()
    elif tipo == "contraste_15":
        o = (b - b.mean()) * 0.15 + b.mean()
    elif tipo == "sobreexpuesta_leve":
        o = 255 * (b / 255) ** 0.5
    elif tipo == "sobreexpuesta":
        o = 255 * (b / 255) ** 0.25
    elif tipo == "subexpuesta_leve":
        o = 255 * (b / 255) ** 2
    elif tipo == "subexpuesta":
        o = 255 * (b / 255) ** 4
    elif tipo == "ruido_10":
        o = b + np.random.default_rng(semilla).normal(0, 10, b.shape)
    elif tipo == "ruido_20":
        o = b + np.random.default_rng(semilla).normal(0, 20, b.shape)
    elif tipo == "ruido_30":
        o = b + np.random.default_rng(semilla).normal(0, 30, b.shape)
    else:
        raise ValueError(tipo)
    return np.clip(o, 0, 255).astype(np.uint8)


DEGRADACIONES = ("borrosa_leve", "borrosa", "borrosa_fuerte", "contraste_50", "contraste_35", "contraste_15",
                 "sobreexpuesta_leve", "sobreexpuesta", "subexpuesta_leve", "subexpuesta", "ruido_10", "ruido_20", "ruido_30")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bateria", required=True, help="carpeta con las imagenes y manifiesto.csv")
    ap.add_argument("--salida", default=None, help="archivo .json donde guardar el resumen")
    a = ap.parse_args()
    d = Path(a.bateria)
    filas = list(csv.DictReader(open(d / "manifiesto.csv", encoding="utf-8-sig")))

    por_grupo = defaultdict(Counter)
    reales = []
    en_blanco = 0
    for f in filas:
        gris = cv2.imread(str(d / f["ruta"]), cv2.IMREAD_GRAYSCALE)
        if gris is None:
            continue
        r = calidad.evaluar(gris)
        por_grupo[f["grupo"]][r["nivel"]] += 1
        if f["grupo"] in GRUPOS_REALES:
            if float(gris.std()) <= 1.0:
                en_blanco += 1
            else:
                reales.append((gris, r))

    print(f"Criterios {calidad.VERSION_CRITERIOS}. Bateria: {len(filas)} imagenes.\n")
    print("Por grupo (apta / dudosa / no apta):")
    for g, c in por_grupo.items():
        print(f"  {g:26s} n={sum(c.values()):3d}   {c['apta']:3d} / {c['dudosa']:3d} / {c['no_apta']:3d}")
    n = len(reales)
    dud = sum(1 for _, r in reales if r["nivel"] == "dudosa")
    no = sum(1 for _, r in reales if r["nivel"] == "no_apta")
    print(f"\nPlacas reales (sin {en_blanco} totalmente en blanco): n={n}; marcadas dudosa {dud} ({100 * dud / n:.1f} %), "
          f"no apta {no} ({100 * no / n:.1f} %).")
    motivos = Counter(m["codigo"] for _, r in reales for m in r["motivos"])
    print("Motivos entre las reales:", dict(motivos))

    print("\nSensibilidad sobre degradaciones sinteticas de las mismas placas reales (% marcadas):")
    resumen = {}
    for tipo in DEGRADACIONES:
        niveles = Counter(calidad.evaluar(degradar(g, tipo))["nivel"] for g, _ in reales)
        marcadas = 100 * (niveles["dudosa"] + niveles["no_apta"]) / n
        resumen[tipo] = {"dudosa": niveles["dudosa"], "no_apta": niveles["no_apta"], "pct_marcadas": round(marcadas, 1)}
        print(f"  {tipo:20s} dudosa {niveles['dudosa']:3d}  no apta {niveles['no_apta']:3d}  -> marcadas {marcadas:5.1f} %")

    if a.salida:
        Path(a.salida).write_text(json.dumps({
            "criterios": calidad.VERSION_CRITERIOS, "n_reales": n, "en_blanco": en_blanco,
            "reales_dudosa": dud, "reales_no_apta": no, "degradaciones": resumen,
            "por_grupo": {g: dict(c) for g, c in por_grupo.items()}}, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
