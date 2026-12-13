"""Piezas de scripts/vetxray_etapa2.py que no necesitan GPU. Datos ficticios."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from vetxray_etapa2 import auc_con_ic, medir, pesos_positivos  # noqa: E402


def test_pesos_positivos_son_negativos_sobre_positivos_y_estan_acotados():
    Y = np.array([[1, 0], [0, 0], [0, 0], [0, 1], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0]], dtype=np.float32)
    w = pesos_positivos(Y, np.arange(10))
    assert np.allclose(w, [9.0, 9.0])
    Y2 = np.zeros((1000, 1), dtype=np.float32); Y2[0] = 1
    assert pesos_positivos(Y2, np.arange(1000))[0] == 10.0      # 999 sin tope, acotado a 10


def _datos(n=200, seed=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"PatientID": [f"P{i // 2}" for i in range(n)], "nosano": rng.integers(0, 2, n)})
    y = rng.integers(0, 2, n)
    p = np.clip(y * 0.5 + rng.random(n) * 0.5, 0, 1)             # separa bien
    return d, y, p


def test_auc_con_ic_rango_y_sin_una_clase():
    d, y, p = _datos()
    r = auc_con_ic(d, y, p, B=50)
    assert r["auc"] > 0.8 and r["ic95"][0] <= r["auc"] <= r["ic95"][1] and r["n"] == 200
    s = auc_con_ic(d, np.zeros(200), p, B=10)                    # una sola clase: no hay AUC
    assert s["auc"] is None and s["ic95"] is None


def test_medir_devuelve_las_dos_vistas_y_la_media_macro():
    d, y, p = _datos()
    Y = np.stack([y, 1 - y], axis=1).astype(np.float32); P = np.stack([p, 1 - p], axis=1)
    r = medir(d, Y, P, ["a", "b"])
    assert set(r["todas"]) == {"a", "b"} and set(r["solo_no_sanas"]) == {"a", "b"}
    assert r["macro_todas"] > 0.8
