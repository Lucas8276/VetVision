"""Registrar nunca rompe una medición (US4: FR-004, FR-012, FR-013, SC-004)."""
import builtins
import json
import sys

import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten

from src import seguimiento
from src.seguimiento import EXPERIMENTOS, abrir_medicion, registrar_resultados

RESULTADOS = {"sonda": {"n": 10, "img_auc": 0.7, "ic95_auc": [0.6, 0.8]}}


@pytest.fixture(autouse=True)
def _limpiar():
    previo = sys.excepthook
    yield
    sys.excepthook = previo
    while mlflow.active_run():
        mlflow.end_run()


def _filas(db):
    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    return mlflow.search_runs(experiment_names=list(EXPERIMENTOS.values()), output_format="pandas")


def _res(tmp_path):
    ruta = tmp_path / "resultados.json"
    ruta.write_text(json.dumps(RESULTADOS), encoding="utf-8")
    return ruta


def test_sin_mlflow_instalado_no_lanza(tmp_path, monkeypatch):
    real = builtins.__import__

    def sin_mlflow(nombre, *a, **k):
        if nombre == "mlflow" or nombre.startswith("mlflow."):
            raise ImportError("mlflow ausente (simulado)")
        return real(nombre, *a, **k)

    monkeypatch.setattr(builtins, "__import__", sin_mlflow)
    sesion = abrir_medicion("x.py", 1, "x", {"semilla": 0}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf")
    assert sesion.cerrar(_res(tmp_path)) == 0


def test_carpeta_imposible_no_lanza(tmp_path):
    archivo = tmp_path / "archivo"
    archivo.write_text("x")
    sesion = abrir_medicion("x.py", 1, "x", {}, "vetxray", "h", carpeta=archivo / "dentro")
    assert sesion.cerrar(_res(tmp_path)) == 0


def test_una_excepcion_del_script_marca_fallida_y_se_propaga(tmp_path):
    llamadas = []
    sys.excepthook = lambda *a: llamadas.append(a)             # gancho previo (el de pytest/Python)
    abrir_medicion("x.py", 1, "x", {"semilla": 0}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf")
    try:
        raise RuntimeError("fallo de la medicion")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    assert len(llamadas) == 1 and llamadas[0][0] is RuntimeError          # la excepción sigue su curso
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 1 and filas.iloc[0]["tags.estado_medicion"] == "fallida"


def test_un_proceso_que_muere_sin_cerrar_deja_la_corrida_incompleta(tmp_path):
    abrir_medicion("x.py", 1, "x", {"semilla": 0}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf")
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 1 and filas.iloc[0]["tags.estado_medicion"] == "incompleta"


def test_reanudar_reutiliza_la_corrida_y_no_duplica(tmp_path):
    kw = dict(script="x.py", etapa=1, nombre="x", parametros={"semilla": 0, "workers": 8}, datos="vetxray",
              huella="h" * 12, carpeta=tmp_path / "mlf")
    abrir_medicion(**kw)                                      # primera ejecución: se corta
    while mlflow.active_run():
        mlflow.end_run()
    kw["parametros"] = {"semilla": 0, "workers": 2}           # los hilos no cambian la identidad de la medición
    sesion = abrir_medicion(**kw)
    assert sesion.cerrar(_res(tmp_path)) == 1
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 1 and filas.iloc[0]["tags.estado_medicion"] == "terminada"


def test_con_el_registro_apagado_no_se_crea_nada(tmp_path, monkeypatch):
    monkeypatch.setenv("VETVISION_MLFLOW", "no")
    sesion = abrir_medicion("x.py", 1, "x", {}, "vetxray", "h", carpeta=tmp_path / "mlf")
    assert sesion.cerrar(_res(tmp_path)) == 0
    assert not (tmp_path / "mlf").exists()


def test_los_resultados_no_dependen_del_registro(tmp_path):
    """SC-004: el archivo de resultados queda idéntico con el registro sano, roto o apagado."""
    ruta = _res(tmp_path)
    antes = ruta.read_bytes()
    registrar_resultados("x.py", 1, ruta, {}, "vetxray", "h", carpeta=tmp_path / "mlf")
    registrar_resultados("x.py", 1, ruta, {}, "vetxray", "h", carpeta=ruta / "imposible")
    assert ruta.read_bytes() == antes
    assert seguimiento.registrar_medicion(1, "x", ruta / "imposible", {}, {}, {"auc": 1.0, "n": 1}) is False
