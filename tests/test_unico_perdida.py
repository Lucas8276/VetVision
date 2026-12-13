"""Modelo de tres cabezas y perdida enmascarada (spec 010, D9). Base diminuta: no descarga pesos."""
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
from torch import nn  # noqa: E402

from src.multitarea import ModeloMultitarea, base_mini, perdida_enmascarada, pesos_perdida, pesos_positivos  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def _modelo(cabezas="0+1+2"):
    return ModeloMultitarea(cabezas, base=base_mini(), n_features=8)


def _x(b=4):
    return torch.randn(b, 1, 32, 32)


def test_salidas_con_las_tres_cabezas():
    m = _modelo()
    out = m(_x())
    assert out["region"].shape == (4, 2) and out["triaje"].shape == (4, 1) and out["hallazgos"].shape == (4, 6)


@pytest.mark.parametrize("cabezas,esperadas", [("0", {"region"}), ("1", {"triaje"}), ("2", {"hallazgos"}),
                                               ("1+2", {"triaje", "hallazgos"}), ("0+1+2", {"region", "triaje", "hallazgos"})])
def test_una_cabeza_ausente_no_se_crea(cabezas, esperadas):
    m = _modelo(cabezas)
    assert set(m(_x())) == esperadas
    assert {n for n in ("region", "triaje", "hallazgos") if hasattr(m, n)} == esperadas


def test_cabezas_invalidas_fallan():
    with pytest.raises(ValueError):
        ModeloMultitarea("3", base=base_mini(), n_features=8)


def _lote(b=6):
    et = {"region": torch.zeros(b, dtype=torch.long), "triaje": torch.zeros(b), "hallazgos": torch.zeros(b, 6)}
    return et


def test_lote_sin_etiquetas_para_una_cabeza_da_perdida_cero_sin_nan():
    m = _modelo()
    out = m(_x(6))
    masc = {"region": torch.zeros(6, dtype=torch.bool), "triaje": torch.ones(6, dtype=torch.bool),
            "hallazgos": torch.zeros(6, dtype=torch.bool)}
    total, por_cabeza = perdida_enmascarada(out, _lote(), masc, {"region": 1.0, "triaje": 1.0, "hallazgos": 1.0})
    assert por_cabeza["region"].item() == 0.0 and por_cabeza["hallazgos"].item() == 0.0
    assert torch.isfinite(total) and por_cabeza["triaje"].item() > 0


def test_una_placa_sin_etiqueta_de_region_no_genera_gradiente_en_esa_cabeza():
    m = _modelo()
    out = m(_x(6))
    masc = {"region": torch.zeros(6, dtype=torch.bool), "triaje": torch.ones(6, dtype=torch.bool),
            "hallazgos": torch.ones(6, dtype=torch.bool)}
    total, _ = perdida_enmascarada(out, _lote(), masc, {"region": 1.0, "triaje": 1.0, "hallazgos": 1.0})
    total.backward()
    assert torch.count_nonzero(m.region.weight.grad) == 0
    assert torch.count_nonzero(m.triaje.weight.grad) > 0 and torch.count_nonzero(m.hallazgos.weight.grad) > 0


def test_total_es_la_suma_ponderada_de_las_cabezas():
    m = _modelo()
    out = m(_x(6))
    masc = {k: torch.ones(6, dtype=torch.bool) for k in ("region", "triaje", "hallazgos")}
    pesos = {"region": 0.5, "triaje": 2.0, "hallazgos": 1.5}
    total, por_cabeza = perdida_enmascarada(out, _lote(), masc, pesos)
    esperado = sum(pesos[k] * por_cabeza[k] for k in pesos)
    assert torch.allclose(total, esperado)


def test_la_perdida_solo_cuenta_las_cabezas_que_el_modelo_tiene():
    m = _modelo("0")
    out = m(_x(6))
    masc = {k: torch.ones(6, dtype=torch.bool) for k in ("region", "triaje", "hallazgos")}
    total, por_cabeza = perdida_enmascarada(out, _lote(), masc, {"region": 1.0})
    assert set(por_cabeza) == {"region"} and torch.isfinite(total)


def test_pesos_positivos_coinciden_con_los_de_la_etapa_2():
    from vetxray_etapa2 import pesos_positivos as de_etapa2
    rng = np.random.default_rng(0)
    Y = (rng.random((500, 6)) < np.array([0.3, 0.1, 0.02, 0.5, 0.001, 0.05])).astype(np.float32)
    assert np.allclose(pesos_positivos(Y), de_etapa2(Y, np.arange(500)))
    assert pesos_positivos(Y).max() <= 10.0


def test_pesos_de_perdida_igual_y_equilibrada():
    n = {"region": 3600, "triaje": 4000, "hallazgos": 4000}
    assert pesos_perdida("igual", n) == {"region": 1.0, "triaje": 1.0, "hallazgos": 1.0}
    w = pesos_perdida("equilibrada", n)
    assert sum(w.values()) == pytest.approx(3.0)
    assert w["region"] / w["triaje"] == pytest.approx((4000 / 3600) ** 0.5)
    w2 = pesos_perdida("equilibrada", {"triaje": 100, "hallazgos": 400})
    assert sum(w2.values()) == pytest.approx(2.0)          # normalizada a la cantidad de cabezas
    with pytest.raises(ValueError):
        pesos_perdida("rara", n)
