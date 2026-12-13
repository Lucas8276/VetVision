"""Reglas y piezas de scripts/vetxray_variantes.py (sin GPU). Datos ficticios."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from vetxray_variantes import aumentar, auc_paciente, hallazgos, mejora_valida  # noqa: E402


def test_mejora_valida_exige_umbral_y_consistencia_entre_folds():
    base = [0.78, 0.79, 0.80, 0.79, 0.80]
    assert mejora_valida(base, [b + 0.02 for b in base])
    assert not mejora_valida(base, [b + 0.005 for b in base])                      # sube poco
    assert not mejora_valida(base, [0.90, 0.90, 0.70, 0.70, 0.70])                 # media sube pero no es consistente
    assert not mejora_valida(base, [0.84, 0.84, 0.84, 0.78, 0.79])                 # media +0,026 pero solo 3 de 5 folds mejoran
    assert mejora_valida(base, [0.80, 0.81, 0.82, 0.81, 0.79])                     # media +0,012, 4 de 5 folds mejoran


def test_hallazgos_ignora_no_finding_y_filtra_por_frecuencia():
    d = pd.DataFrame({"TAG": ["no_finding"] * 5 + ["mass|bronchial"] * 3 + ["mass"] * 2 + ["rara"]})
    cols, Y = hallazgos(d, min_pos=3)
    assert cols == ["bronchial", "mass"] and Y.shape == (11, 2)
    assert Y[:5].sum() == 0 and Y[5:8].tolist() == [[1.0, 1.0]] * 3


def test_aumentar_conserva_forma_y_valores_finitos():
    x = torch.zeros(4, 1, 64, 64) + 100.0
    y = aumentar(x)
    assert y.shape == x.shape and torch.isfinite(y).all()
    assert (y - x).abs().max() <= 0.15 * 100 + 100 + 1e-3                          # solo brillo/contraste: limitado


def test_auc_paciente_promedia_por_paciente():
    d = pd.DataFrame({"PatientID": ["a", "a", "b", "b"], "nosano": [1, 1, 0, 0]})
    assert auc_paciente(d, np.array([0.9, 0.7, 0.2, 0.4])) == 1.0
