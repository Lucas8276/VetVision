"""Tres semillas por medición: grupos, media y dispersión de la AUC (US2: FR-005 a FR-007)."""
import statistics

import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten

from src.seguimiento import registrar_medicion, resumir_grupos

HUELLA = "a" * 12


@pytest.fixture(autouse=True)
def _cerrar():
    yield
    while mlflow.active_run():
        mlflow.end_run()


def _reg(carpeta, semilla, auc, huella=HUELLA, nombre="parcial", estado="terminada", extra=None, epocas=12):
    return registrar_medicion(1, nombre, carpeta, {"script": "s.py", "datos": "vetxray", "huella_particion": huella, **(extra or {})},
                              {"semilla": semilla, "epocas": epocas}, {"auc": auc, "n": 100} if auc is not None else {"n": 100},
                              estado=estado)


def _db(carpeta):
    return carpeta / "mlflow.db"


def test_tres_semillas_forman_un_grupo_con_media_y_desvio(tmp_path):
    for s, a in ((0, 0.80), (1, 0.82), (2, 0.78)):
        assert _reg(tmp_path, s, a)
    (g,) = resumir_grupos(_db(tmp_path))
    assert g["n_terminadas"] == 3 and g["semillas"] == ["0", "1", "2"]
    assert g["media"] == pytest.approx(0.80) and g["desvio"] == pytest.approx(statistics.stdev([0.80, 0.82, 0.78]))
    assert (g["minimo"], g["maximo"]) == (0.78, 0.82)
    assert g["huellas"] == [HUELLA] and g["avisos"] == []


def test_distinta_receta_es_otro_grupo(tmp_path):
    _reg(tmp_path, 0, 0.8, epocas=12)
    _reg(tmp_path, 1, 0.8, epocas=20)
    assert len(resumir_grupos(_db(tmp_path))) == 2


def test_huellas_distintas_en_un_grupo_se_avisan_y_no_se_promedian(tmp_path):
    # la huella entra en la identidad del grupo; si aun así llegan mezcladas (grupo forzado), el resumen lo detecta
    comun = {"grupo_semillas": "g" * 12}
    _reg(tmp_path, 0, 0.8, huella="a" * 12, extra=comun)
    _reg(tmp_path, 1, 0.9, huella="b" * 12, extra=comun)
    (g,) = resumir_grupos(_db(tmp_path))
    assert g["media"] is None and any("partici" in a for a in g["avisos"]) and len(g["huellas"]) == 2


def test_una_semilla_fallida_figura_y_las_otras_se_resumen(tmp_path):
    _reg(tmp_path, 0, 0.8)
    _reg(tmp_path, 1, 0.82)
    _reg(tmp_path, 2, None, estado="fallida")
    (g,) = resumir_grupos(_db(tmp_path))
    assert g["n_terminadas"] == 2 and g["n_fallidas"] == 1 and g["media"] == pytest.approx(0.81)


def test_una_sola_semilla_se_informa_sin_repeticion_y_sin_desvio(tmp_path):
    _reg(tmp_path, 0, 0.8)
    (g,) = resumir_grupos(_db(tmp_path))
    assert g["desvio"] is None and any("sin repetici" in a for a in g["avisos"])


def test_las_corridas_de_humo_no_cuentan(tmp_path):
    _reg(tmp_path, 0, 0.8)
    _reg(tmp_path, 1, 0.1, extra={"humo": "si"})
    (g,) = resumir_grupos(_db(tmp_path))
    assert g["n_terminadas"] == 1
    assert len(resumir_grupos(_db(tmp_path), incluir_humo=True)[0]["semillas"]) == 2


def test_registro_inexistente_da_lista_vacia(tmp_path):
    assert resumir_grupos(tmp_path / "no_existe.db") == []
