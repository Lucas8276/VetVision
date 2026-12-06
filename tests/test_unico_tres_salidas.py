"""Escenarios de la historia de usuario 2 (spec 010): cada placa aporta solo a las salidas cuya etiqueta existe."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import entrenar_unico as eu  # noqa: E402
from src.manifiesto import mascaras  # noqa: E402
from src.multitarea import ModeloMultitarea, base_mini, perdida_enmascarada  # noqa: E402
from tests.ayudas_unico import manifiestos_listos  # noqa: E402


def _grad_de_una_placa(modelo, x, etiquetas_y, mascaras_b, i):
    """Gradiente de la perdida total respecto de la placa `i` (0 si esa placa no aporta a ninguna cabeza)."""
    x = x.clone().requires_grad_(True)
    total, _ = perdida_enmascarada(modelo(x), etiquetas_y, mascaras_b, {"region": 1.0, "triaje": 1.0, "hallazgos": 1.0},
                                   pos_weight=torch.ones(6))
    total.backward()
    return x.grad[i].abs().sum().item()


def _lote(mask_region, mask_triaje, mask_hall):
    torch.manual_seed(0)
    m = ModeloMultitarea("0+1+2", base=base_mini(), n_features=8)
    x = torch.randn(3, 1, 32, 32)
    y = {"region": torch.tensor([1, 0, 1]), "triaje": torch.tensor([0.0, 1.0, 0.0]), "hallazgos": torch.zeros(3, 6)}
    ms = {"region": torch.tensor(mask_region), "triaje": torch.tensor(mask_triaje), "hallazgos": torch.tensor(mask_hall)}
    return m, x, y, ms


def test_una_placa_de_vetxray_sin_region_aporta_a_triaje_y_hallazgos_pero_no_a_region():
    m, x, y, ms = _lote([False, False, False], [True, True, True], [False, False, False])
    ya = _grad_de_una_placa(m, x, y, ms, 0)
    y2 = {**y, "region": torch.tensor([0, 0, 1])}                      # cambiar la etiqueta de region de la placa 0 no cambia nada
    assert _grad_de_una_placa(m, x, y2, ms, 0) == pytest.approx(ya)
    _, por = perdida_enmascarada(m(x), y, ms, {"region": 1, "triaje": 1, "hallazgos": 1}, pos_weight=torch.ones(6))
    assert por["region"].item() == 0.0 and por["triaje"].item() > 0
    ms2 = {**ms, "hallazgos": torch.tensor([True, False, False])}
    _, por2 = perdida_enmascarada(m(x), y, ms2, {"region": 1, "triaje": 1, "hallazgos": 1}, pos_weight=torch.ones(6))
    assert por2["hallazgos"].item() > 0


def test_una_placa_de_la_unne_aporta_solo_a_region_aunque_tenga_veredicto():
    unne, _ = manifiestos_listos()
    ms = mascaras(unne)
    assert ms["region"].all() and not ms["triaje"].any() and not ms["hallazgos"].any()
    m, x, y, mk = _lote([True, True, True], [False, False, False], [False, False, False])
    y2 = {**y, "triaje": torch.tensor([1.0, 0.0, 1.0])}                  # un veredicto sano / no sano no cambia el gradiente
    assert _grad_de_una_placa(m, x, y, mk, 0) == pytest.approx(_grad_de_una_placa(m, x, y2, mk, 0))


@pytest.mark.parametrize("cabezas,claves", [("0", {"region"}), ("1+2", {"triaje", "hallazgos"}), ("0+1+2", {"region", "triaje", "hallazgos"})])
def test_cada_alternativa_crea_solo_las_cabezas_pedidas(cabezas, claves):
    m = ModeloMultitarea(cabezas, base=base_mini(), n_features=8)
    assert {k.split(".")[0] for k in m.state_dict() if k.split(".")[0] in {"region", "triaje", "hallazgos"}} == claves
    assert set(m(torch.zeros(1, 1, 32, 32))) == claves


def _correr(tmp, semilla, carpeta="g", extra=()):
    return eu.main(["--prueba", "--carpeta-resultados", str(tmp / carpeta / str(semilla)), "--mlflow", "si", "--mlflow-dir", str(tmp / "mlf"),
                    "--batch", "8", "--cabezas", "0+1+2", "--epocas", "1", "--semilla", str(semilla), *extra])


def test_tres_semillas_forman_un_grupo_por_etapa_con_media_y_desvio(tmp_path):
    pytest.importorskip("mlflow")
    from src.seguimiento import resumir_grupos

    for s in (42, 43, 44):
        assert _correr(tmp_path, s) == 0
    filas = resumir_grupos(tmp_path / "mlf" / "mlflow.db", incluir_humo=True)
    assert sorted(f["experimento"] for f in filas) == ["vetxray-etapa0", "vetxray-etapa1", "vetxray-etapa2"]
    for f in filas:
        assert f["n_terminadas"] == 3 and f["semillas"] == ["42", "43", "44"] and len(f["huellas"]) == 1


def test_la_ponderacion_registrada_coincide_con_la_usada(tmp_path):
    for pond in ("igual", "equilibrada"):
        assert _correr(tmp_path, 42, carpeta=pond, extra=("--ponderacion", pond)) == 0
        p = json.loads((tmp_path / pond / "42" / "resultados_42.json").read_text(encoding="utf-8"))["params"]
        assert p["ponderacion"] == pond
        pesos = dict(x.split("=") for x in p["pesos_perdida"].split(","))
        if pond == "igual":
            assert {float(v) for v in pesos.values()} == {1.0}
        else:
            assert sum(float(v) for v in pesos.values()) == pytest.approx(3.0, abs=0.01) and len({float(v) for v in pesos.values()}) > 1
