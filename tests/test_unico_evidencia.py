"""Evidencia de las compuertas G5, G7, G8 y G9 (spec 010, FR-012 a FR-014). Datos ficticios; sin modelos reales."""
import sys
from pathlib import Path

import numpy as np
import pytest

from harness.promocion import evaluar_compuertas
from src import evidencia_promocion as ev

RAIZ = Path(__file__).resolve().parent.parent


def _validacion():
    """10 placas de la UNNE (6 no torax, 4 torax) y 6 de VetXRay (todas torax)."""
    y = np.array([0] * 6 + [1] * 4 + [1] * 6)
    fuente = np.array(["unne"] * 10 + ["vetxray"] * 6)
    return y, fuente


def test_el_control_solo_mira_la_fuente_y_un_modelo_perfecto_lo_supera():
    y, fuente = _validacion()
    r = ev.control_fuente(y, y.astype(float), fuente, p_referencia_unne=y[:10].astype(float), margen=0.005)
    # El control acierta todo VetXRay y los 6 no torax de la UNNE, y falla los 4 torax de la UNNE.
    assert r["solo_fuente"] == pytest.approx((1.0 + 6 / 10) / 2)
    assert r["modelo"] == 1.0 and r["unne_baja"] is False and r["n_por_fuente"] == {"unne": 10, "vetxray": 6}


def test_un_modelo_que_solo_aprendio_la_fuente_no_supera_al_control():
    y, fuente = _validacion()
    p = (fuente == "vetxray").astype(float)                      # dice torax solo si la placa es de VetXRay
    r = ev.control_fuente(y, p, fuente, p_referencia_unne=y[:10].astype(float), margen=0.005)
    assert r["modelo"] == pytest.approx(r["solo_fuente"]) and r["unne_baja"] is True
    c = evaluar_compuertas({"control_fuente": r})
    assert {g["id"]: g["estado"] for g in c["compuertas"]}["G5"] == "falla"


def test_la_unne_baja_solo_si_cae_mas_que_el_margen():
    y, fuente = _validacion()
    p = y.astype(float).copy()
    p[0] = 1.0                                                   # un error en la UNNE
    ref = y[:10].astype(float)
    assert ev.control_fuente(y, p, fuente, ref, margen=0.005)["unne_baja"] is True
    assert ev.control_fuente(y, p, fuente, ref, margen=0.20)["unne_baja"] is False
    with pytest.raises(ValueError, match="referencia"):
        ev.control_fuente(y, p, fuente, ref[:3], margen=0.005)


def test_paridad_mide_la_diferencia_maxima_y_la_decision():
    a = {"region": np.array([[2.0, -1.0], [0.1, 0.3]]), "triaje": np.array([[0.5], [-0.5]])}
    b = {"region": a["region"] + 0.0004, "triaje": a["triaje"] - 0.0002}
    r = ev.paridad(a, b)
    assert r["max_dif"] == pytest.approx(0.0004) and r["decision_identica"] is True and r["n"] == 2
    b["triaje"] = np.array([[0.5], [0.0001]])                    # cambia de lado del umbral
    assert ev.paridad(a, b)["decision_identica"] is False
    with pytest.raises(ValueError, match="nombres"):
        ev.paridad(a, {"region": a["region"]})


def test_latencia_informa_el_percentil_95():
    p95, detalle = ev.latencia([0.2] * 19 + [1.0])
    assert p95 == pytest.approx(np.percentile([0.2] * 19 + [1.0], 95)) and detalle["mediana_s"] == pytest.approx(0.2) and detalle["n"] == 20


def test_felinos_sale_del_informe_de_manifiestos():
    r = ev.felinos({"unne": {"excluidas_no_perro": 12}, "vetxray": {"no_perro": 3}})
    assert r["informe"] is True and r["excluidos"] == 12 and r["excluidos_vetxray_no_perro"] == 3
    assert ev.felinos({}) == {"informe": False, "excluidos": None}


def test_la_evidencia_completa_deja_en_verde_las_cuatro_compuertas():
    y, fuente = _validacion()
    a = {"region": np.array([[2.0, -1.0]])}
    evidencia = {"control_fuente": ev.control_fuente(y, y.astype(float), fuente, y[:10].astype(float), 0.005),
                 "paridad": ev.paridad(a, a), "latencia_s": ev.latencia([0.3, 0.4])[0],
                 "felinos": ev.felinos({"unne": {"excluidas_no_perro": 5}})}
    estados = {g["id"]: g["estado"] for g in evaluar_compuertas(evidencia)["compuertas"]}
    assert [estados[g] for g in ("G5", "G7", "G8", "G9")] == ["ok"] * 4


def test_las_salidas_de_pytorch_y_del_onnx_de_un_modelo_chico_son_parejas(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    sys.path.insert(0, str(RAIZ / "scripts"))
    import medir_evidencia_promocion as me
    from src.export_onnx import exportar_onnx_unico
    from src.multitarea import ModeloMultitarea, base_mini

    torch.manual_seed(0)
    m = ModeloMultitarea("0+1+2", base=base_mini(), n_features=8).eval()
    torch.save(m.state_dict(), tmp_path / "m.pt")
    exportar_onnx_unico(m.state_dict(), tmp_path / "m.onnx", "0+1+2", base=base_mini(), n_features=8)
    x = me.a_tensor(np.random.default_rng(1).integers(0, 256, (5, 512, 512), dtype=np.uint8))
    assert x.shape == (5, 1, 512, 512) and x.dtype == np.float32 and x.min() >= -1024 and x.max() <= 1024
    r = ev.paridad(me.salidas_pytorch(tmp_path / "m.pt", x, base=base_mini(), n_features=8), me.salidas_onnx(me.sesion_cpu(tmp_path / "m.onnx"), x))
    assert set(r["por_salida"]) == {"region", "triaje", "hallazgos"} and r["max_dif"] <= 1e-3 and r["decision_identica"] is True
