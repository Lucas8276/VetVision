"""Exportacion ONNX del modelo de varias cabezas y paridad con PyTorch (spec 010, FR-014, G7)."""
import hashlib
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
ort = pytest.importorskip("onnxruntime")

from src.export_onnx import ARCHIVO_POR_CABEZA, exportar_onnx_por_cabeza, exportar_onnx_unico  # noqa: E402
from src.multitarea import ModeloMultitarea, base_mini  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
ATOL = 1e-3


def _modelo(cabezas="0+1+2"):
    torch.manual_seed(0)
    return ModeloMultitarea(cabezas, base=base_mini(), n_features=8).eval()


def _x(n=6):
    return np.random.default_rng(1).uniform(-1024, 1024, (n, 1, 512, 512)).astype("float32")


def test_las_salidas_nombradas_y_la_paridad_con_pytorch(tmp_path):
    m = _modelo()
    nombres = exportar_onnx_unico(m.state_dict(), tmp_path / "u.onnx", "0+1+2", base=base_mini(), n_features=8)
    assert nombres == ["region", "triaje", "hallazgos"]
    sesion = ort.InferenceSession(str(tmp_path / "u.onnx"))
    assert [o.name for o in sesion.get_outputs()] == nombres
    x = _x()
    salidas = dict(zip(nombres, sesion.run(None, {"input": x})))
    with torch.no_grad():
        ref = {k: v.numpy() for k, v in m(torch.from_numpy(x)).items()}
    assert salidas["region"].shape == (6, 2) and salidas["triaje"].shape == (6, 1) and salidas["hallazgos"].shape == (6, 6)
    for k in nombres:
        assert np.abs(salidas[k] - ref[k]).max() <= ATOL, k
    assert (salidas["region"].argmax(1) == ref["region"].argmax(1)).all()
    assert ((salidas["triaje"] > 0) == (ref["triaje"] > 0)).all() and ((salidas["hallazgos"] > 0) == (ref["hallazgos"] > 0)).all()


def test_solo_se_exportan_las_cabezas_pedidas(tmp_path):
    m = _modelo("1+2")
    assert exportar_onnx_unico(m.state_dict(), tmp_path / "b.onnx", "1+2", base=base_mini(), n_features=8) == ["triaje", "hallazgos"]


def test_los_onnx_por_cabeza_tienen_el_formato_de_la_app_y_paridad(tmp_path):
    m = _modelo()
    rutas = exportar_onnx_por_cabeza(m.state_dict(), tmp_path, "0+1+2", base=base_mini(), n_features=8)
    assert {k: v.name for k, v in rutas.items()} == ARCHIVO_POR_CABEZA
    x = _x(4)
    with torch.no_grad():
        ref = {k: v.numpy() for k, v in m(torch.from_numpy(x)).items()}
    for cabeza, ruta in rutas.items():
        s = ort.InferenceSession(str(ruta))
        assert [i.name for i in s.get_inputs()] == ["input"] and [o.name for o in s.get_outputs()] == ["output"]
        y = s.run(None, {"input": x})[0]
        esperado = np.concatenate([np.zeros_like(ref["triaje"]), ref["triaje"]], axis=1) if cabeza == "triaje" else ref[cabeza]
        assert y.shape == esperado.shape and np.abs(y - esperado).max() <= ATOL
        assert (y.argmax(1) == esperado.argmax(1)).all() if cabeza != "hallazgos" else ((y > 0) == (esperado > 0)).all()


def test_exportar_no_toca_models(tmp_path):
    def huella():
        h = hashlib.sha256()
        for p in sorted((RAIZ / "models").glob("*")):
            if p.is_file():
                h.update(p.name.encode() + str(p.stat().st_size).encode() + str(p.stat().st_mtime_ns).encode())
        return h.hexdigest()

    antes = huella()
    exportar_onnx_por_cabeza(_modelo("0").state_dict(), tmp_path, "0", base=base_mini(), n_features=8)
    assert huella() == antes
