"""Datos sinteticos para las pruebas y la corrida de humo (`--prueba`) del modelo unico (spec 010).

Todo es ficticio: los identificadores sinteticos son `SINT0001`, `SINT0002`... (nunca una forma que la guardia
de datos personales reconozca) y las imagenes son ruido con rasgos distintos por fuente.
"""
import hashlib

import numpy as np
import pandas as pd

from src.manifiesto import COLUMNAS_HALLAZGO, HALLAZGOS


def grupo_sintetico(i, prefijo="SINT"):
    return hashlib.sha256(f"{prefijo}{i:04d}".encode()).hexdigest()[:16]


def unne_crudo(n_pacientes=60, seed=0):
    """Tabla de TODAS las especies de la UNNE sin rol (entrada de la particion). Una fila por placa."""
    rng = np.random.default_rng(seed)
    filas = []
    for i in range(n_pacientes):
        especie = "perro" if rng.random() < 0.8 else "gato"
        for k in range(int(rng.integers(2, 7))):
            filas.append({"archivo": f"E{i:03d}_{k}", "dataset": "unne", "fuente": "unne", "especie": especie,
                          "grupo": grupo_sintetico(i), "y_region": int(rng.random() < 0.4),
                          "proyeccion": str(rng.choice(["LL", "DV", "VD"]))})
    return pd.DataFrame(filas)


def vetxray_crudo(n_pacientes=150, seed=1, fuji=0.3, carestream12=0.02):
    """Tabla de VetXRay (solo perros) con `fold` 0 a 4 por paciente, antes de asignar rol."""
    rng = np.random.default_rng(seed)
    filas = []
    for i in range(n_pacientes):
        u = rng.random()
        fuente = "vx_fuji" if u < fuji else "vx_carestream12" if u < fuji + carestream12 else "vx_carestream8"
        fold = int(rng.integers(0, 5))
        for k in range(int(rng.integers(2, 8))):
            tags = rng.random(len(HALLAZGOS)) < 0.12
            fila = {"archivo": f"V{i:03d}_{k}", "dataset": "vetxray", "fuente": fuente, "especie": "perro",
                    "grupo": grupo_sintetico(1000 + i), "fold": fold, "y_region": None,
                    "proyeccion": str(rng.choice(["LL", "DV", "VD"], p=[0.5, 0.3, 0.2])),
                    "y_triaje": int(tags.any() or rng.random() < 0.15)}
            for col, v in zip(COLUMNAS_HALLAZGO, tags):
                fila[col] = int(v)
            filas.append(fila)
    return pd.DataFrame(filas)


def manifiestos_listos(seed=0):
    """(unne, vetxray) en forma de manifiesto final: con rol, `en_mezcla` y sin las columnas auxiliares."""
    from src.manifiesto import a_manifiesto_final
    from src.particion_unico import particion_tres_vias_unne, particion_tres_vias_vetxray, seleccionar_mezcla

    unne, _ = particion_tres_vias_unne(unne_crudo(seed=seed))
    vx = particion_tres_vias_vetxray(vetxray_crudo(seed=seed + 1))
    vx = seleccionar_mezcla(vx, n=80, cuota_fuji=40, semilla=0)
    return a_manifiesto_final(unne), a_manifiesto_final(vx)


def imagen_sintetica(fuente, rng, lado=96, realista=False):
    """Imagen uint8 2D cuyo tamano y rango delatan la fuente (para probar que `ig1` las acerca).

    `realista=True` usa tamanos del orden de los reales (UNNE 454, Fuji 700, Carestream 1024): campos suaves, asi que
    tras reducir a 454 y re-estirar las tres fuentes quedan estadisticamente parecidas. Mas lento: solo para la prueba de fuente."""
    lados = {"unne": 454, "vx_fuji": 700}.get(fuente, 1024) if realista else lado
    # campo suave (ruido de 48 x 48 ampliado): tiene la misma estructura relativa a cualquier tamano, asi que lo que
    # separa las fuentes es el rango y el tamano, justo lo que el procesamiento comun debe igualar
    import cv2

    base = cv2.resize(rng.normal(0, 1, (48, 48)).astype(np.float32), (lados, lados), interpolation=cv2.INTER_CUBIC)
    base = (base - base.min()) / (np.ptp(base) + 1e-6)
    if fuente == "unne":
        img = base * 140 + 60                                            # rango medio y estrecho
    elif fuente == "vx_fuji":
        img = base * 90 + 10                                             # oscuro
    else:
        img = base * 255                                                 # todo el rango
    return np.clip(img, 0, 255).astype(np.uint8)


def imagenes_por_fuente(n_por_fuente=30, seed=0, fuentes=("unne", "vx_fuji", "vx_carestream8"), realista=True):
    rng = np.random.default_rng(seed)
    return {f: [imagen_sintetica(f, rng, realista=realista) for _ in range(n_por_fuente)] for f in fuentes}
