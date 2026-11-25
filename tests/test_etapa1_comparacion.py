"""Pliegues de la UNNE compartidos entre cuadernos (scripts/etapa1_comparacion.py). Datos ficticios."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from etapa1_comparacion import auc_por_pliegue, pliegues_unne  # noqa: E402


def _u(n_est=200, seed=0):
    rng = np.random.default_rng(seed)
    filas = []
    for e in range(n_est):
        y = int(rng.random() < 0.68)
        for _ in range(int(rng.integers(1, 4))):
            filas.append({"estudio": f"E{e}", "grupo": f"P{e // 2}", "y_nosano": y, "especie": "CANINO"})
    return pd.DataFrame(filas)


def test_pliegues_por_paciente_y_por_estudio_y_deterministas():
    u = _u()
    f = pliegues_unne(u)
    assert (f == pliegues_unne(u)).all()                                   # misma semilla, mismos pliegues
    assert pd.Series(f).groupby(u.estudio).nunique().max() == 1            # un estudio, un pliegue
    assert pd.Series(f).groupby(u.grupo).nunique().max() == 1              # un paciente, un pliegue
    assert sorted(set(f)) == [0, 1, 2, 3, 4]


def test_auc_por_pliegue_perfecta_si_la_prediccion_lo_es():
    u = _u()
    f = pliegues_unne(u)
    p = u.y_nosano.values * 0.8 + 0.1
    assert auc_por_pliegue(u, p, f) == [1.0] * 5
