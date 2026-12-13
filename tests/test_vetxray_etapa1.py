"""Metricas y controles de scripts/vetxray_etapa1.py (sin torch). Datos ficticios."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from vetxray_etapa1 import baseline_metadatos, barajar_por_paciente, ic_bootstrap_pacientes, metricas  # noqa: E402


def _d(n=600, seed=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({
        "PatientID": rng.integers(0, 200, n).astype(str),
        "fuente": rng.choice(["8b/MONOCHROME2", "14b/MONOCHROME1"], n),
        "specie": rng.choice(["Dog", "Cat"], n),
        "Projection": rng.choice(["LL", "DV"], n),
        "fold": rng.integers(0, 5, n),
    })
    d["nosano"] = rng.integers(0, 2, n)
    return d


def test_metricas_con_prediccion_perfecta_y_por_subgrupo():
    d = _d()
    m = metricas(d, d.nosano.values.astype(float))
    assert m["img_auc"] == 1.0 and m["img_bal"] == 1.0
    assert "auc/fuente=8b/MONOCHROME2" in m and "auc/fuente=14b/MONOCHROME1+specie=Dog" in m


def test_prediccion_al_azar_da_auc_cercana_a_05_y_el_ic_la_contiene():
    d = _d(2000)
    p = np.random.default_rng(1).random(len(d))
    auc = metricas(d, p)["img_auc"]
    lo, hi = ic_bootstrap_pacientes(d, p, B=200)
    assert 0.45 < auc < 0.55 and lo <= auc <= hi


def test_baseline_de_metadatos_detecta_etiqueta_que_depende_de_la_fuente():
    d = _d(3000)
    d["nosano"] = (d.fuente == "14b/MONOCHROME1").astype(int)       # la etiqueta ES la fuente
    assert metricas(d, baseline_metadatos(d))["img_auc"] > 0.99


def test_barajado_conserva_un_valor_por_paciente():
    d = _d()
    d["nosano"] = d.PatientID.astype(int) % 2                        # etiqueta constante por paciente
    b = barajar_por_paciente(d)
    assert b.groupby("PatientID").nosano.nunique().max() == 1
    assert not (b.nosano.values == d.nosano.values).all()
