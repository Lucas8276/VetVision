"""Registro de mediciones a partir de los archivos de resultados (US1) y listado (CLI)."""
import hashlib
import json

import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten

from src.seguimiento import EXPERIMENTOS, ETIQUETAS_OBLIGATORIAS, abrir_medicion, listar, registrar_resultados

ETAPA1 = {
    "sonda": {"n": 100, "img_auc": 0.77, "ic95_auc": [0.7, 0.8], "auc_por_fold": [0.7, 0.8]},
    "parcial": {"n": 100, "img_auc": 0.81, "ic95_auc": [0.75, 0.85]},
    "CONTROL_barajado_sonda": {"img_auc": 0.5},
}
ETAPA2 = {"hallazgos": ["masa"], "n_imagenes": 50, "n_pacientes": 20,
          "todas": {"masa": {"auc": 0.84, "ic95": [0.8, 0.88], "n": 50, "positivos": 6}},
          "solo_no_sanas": {"masa": {"auc": 0.7, "ic95": [0.6, 0.8], "n": 30, "positivos": 6}},
          "macro_todas": 0.84, "macro_solo_no_sanas": 0.7}


def _filas(db):
    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    return mlflow.search_runs(experiment_names=list(EXPERIMENTOS.values()), output_format="pandas")


@pytest.fixture(autouse=True)
def _cerrar_runs():
    yield
    while mlflow.active_run():
        mlflow.end_run()


def test_registra_una_corrida_por_medicion_con_todos_los_campos(tmp_path):
    res = tmp_path / "resultados.json"
    res.write_text(json.dumps(ETAPA1), encoding="utf-8")
    n = registrar_resultados("vetxray_etapa1.py", 1, res, {"semilla": 0, "epocas": 12}, "vetxray", "h" * 12,
                             n_pacientes=60, carpeta=tmp_path / "mlf")
    assert n == 3
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 3 and set(filas["tags.estado_medicion"]) == {"terminada"}
    for etiqueta in ETIQUETAS_OBLIGATORIAS:
        assert filas[f"tags.{etiqueta}"].notna().all(), etiqueta
    parcial = filas[filas["tags.mlflow.runName"] == "parcial"].iloc[0]
    assert parcial["metrics.auc"] == pytest.approx(0.81) and parcial["metrics.auc_ic95_sup"] == pytest.approx(0.85)
    assert parcial["metrics.n"] == 100 and parcial["metrics.n_pacientes"] == 60
    assert parcial["tags.datos"] == "vetxray" and parcial["tags.huella_particion"] == "h" * 12
    assert parcial["params.semilla"] == "0" and parcial["params.medicion"] == "parcial"
    control = filas[filas["tags.mlflow.runName"] == "CONTROL_barajado_sonda"].iloc[0]
    assert control["tags.control"] == "si"


def test_repetir_el_registro_no_duplica_corridas(tmp_path):
    res = tmp_path / "resultados.json"
    res.write_text(json.dumps(ETAPA1), encoding="utf-8")
    for _ in range(2):
        registrar_resultados("vetxray_etapa1.py", 1, res, {"semilla": 0}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf")
    assert len(_filas(tmp_path / "mlf" / "mlflow.db")) == 3


def test_etapa2_va_a_su_experimento(tmp_path):
    res = tmp_path / "resultados_etapa2.json"
    res.write_text(json.dumps(ETAPA2), encoding="utf-8")
    assert registrar_resultados("vetxray_etapa2.py", 2, res, {"semilla": 1}, "vetxray", "h" * 12,
                                carpeta=tmp_path / "mlf") == 1
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    cliente = mlflow.MlflowClient()
    assert cliente.get_experiment(filas.iloc[0]["experiment_id"]).name == "vetxray-etapa2"
    assert filas.iloc[0]["metrics.auc/masa"] == pytest.approx(0.84)


def test_el_listado_muestra_las_corridas(tmp_path, capsys):
    res = tmp_path / "resultados.json"
    res.write_text(json.dumps(ETAPA1), encoding="utf-8")
    registrar_resultados("vetxray_etapa1.py", 1, res, {"semilla": 0}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf")
    assert listar(tmp_path / "mlf" / "mlflow.db") == 3
    salida = capsys.readouterr().out
    assert "parcial" in salida and "0.81" in salida and "vetxray-etapa1" in salida


def test_los_resultados_son_identicos_con_y_sin_registro(tmp_path):
    """SC-004: registrar no toca el archivo de resultados del script."""
    res = tmp_path / "resultados.json"
    res.write_text(json.dumps(ETAPA1, indent=1), encoding="utf-8")
    antes = hashlib.sha256(res.read_bytes()).hexdigest()
    registrar_resultados("vetxray_etapa1.py", 1, res, {}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf")
    registrar_resultados("vetxray_etapa1.py", 1, res, {}, "vetxray", "h" * 12, carpeta=tmp_path / "no" / "es" / "archivo.txt" / "x")
    assert hashlib.sha256(res.read_bytes()).hexdigest() == antes


def test_archivo_inexistente_o_ilegible_no_lanza(tmp_path):
    assert registrar_resultados("x.py", 1, tmp_path / "no_existe.json", {}, "vetxray", "h", carpeta=tmp_path / "mlf") == 0
    (tmp_path / "roto.json").write_text("{no es json", encoding="utf-8")
    assert registrar_resultados("x.py", 1, tmp_path / "roto.json", {}, "vetxray", "h", carpeta=tmp_path / "mlf") == 0


def test_abrir_medicion_deja_una_corrida_incompleta_hasta_cerrar(tmp_path):
    res = tmp_path / "resultados.json"
    sesion = abrir_medicion("vetxray_etapa1.py", 1, "vetxray_etapa1", {"semilla": 0}, "vetxray", "h" * 12,
                            carpeta=tmp_path / "mlf")
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 1 and filas.iloc[0]["tags.estado_medicion"] == "incompleta"
    res.write_text(json.dumps(ETAPA1), encoding="utf-8")
    assert sesion.cerrar(res) == 3
    filas = _filas(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 3 and set(filas["tags.estado_medicion"]) == {"terminada"}


def test_un_control_sin_n_usa_el_tamano_del_conjunto_medido(tmp_path):
    res = tmp_path / "resultados.json"
    res.write_text(json.dumps({"CONTROL_barajado_sonda": {"img_auc": 0.5}}), encoding="utf-8")
    registrar_resultados("vetxray_etapa1.py", 1, res, {}, "vetxray", "h" * 12, carpeta=tmp_path / "mlf", n_por_defecto=120)
    assert _filas(tmp_path / "mlf" / "mlflow.db").iloc[0]["metrics.n"] == 120
