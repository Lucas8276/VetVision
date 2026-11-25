"""Metricas por estudio de scripts/vetxray_a_unne.py. Datos ficticios."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from vetxray_a_unne import metricas_unne, por_estudio  # noqa: E402


def _u(n_est=80, por=3, seed=0):
    rng = np.random.default_rng(seed)
    filas = []
    for e in range(n_est):
        y = int(rng.integers(0, 2))
        for _ in range(por):
            filas.append({"estudio": f"E{e}", "grupo": f"P{e // 2}", "y_nosano": y, "especie": "CANINO" if e % 3 else "FELINO"})
    return pd.DataFrame(filas)


def test_agrega_por_estudio_y_da_auc_perfecta_si_la_prediccion_lo_es():
    u = _u()
    p = u.y_nosano.values.astype(float) * 0.8 + 0.1
    e = por_estudio(u, p)
    assert len(e) == 80
    m = metricas_unne(u, p, B=100)
    assert m["est_auc"] == 1.0 and m["n_estudios"] == 80 and m["n_imagenes"] == 240
    assert m["est_auc_ic95_pacientes"][0] > 0.9 and "est_auc/CANINO" in m


def test_prediccion_al_azar_da_auc_cercana_a_05_y_el_ic_la_contiene():
    u = _u(300)
    p = np.random.default_rng(1).random(len(u))
    m = metricas_unne(u, p, B=200)
    lo, hi = m["est_auc_ic95_pacientes"]
    assert 0.4 < m["est_auc"] < 0.6 and lo <= m["est_auc"] <= hi
