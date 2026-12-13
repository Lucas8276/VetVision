"""Núcleo del seguimiento con MLflow (specs/009-seguimiento-mediciones-mlflow, fundamentos).

Todo con datos sintéticos; ningún identificador real.
"""
import sqlite3

import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten
import yaml

from src import seguimiento as seg_mod
from src.seguimiento import (
    ETIQUETAS_OBLIGATORIAS,
    EXPERIMENTOS,
    VALORES_PERMITIDOS,
    Seguimiento,
    huella_pares,
    registrar_medicion,
)


@pytest.fixture(autouse=True)
def _cerrar_runs():
    yield
    while mlflow.active_run():
        mlflow.end_run()


def _runs(db):
    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    return mlflow.search_runs(experiment_names=list(EXPERIMENTOS.values()), output_format="pandas")


def _etiquetas(**extra):
    return {"script": "prueba.py", "datos": "unne", "huella_particion": "abc123def456", **extra}


def test_un_experimento_por_etapa_en_un_mismo_registro(tmp_path):
    for etapa in (0, 1, 2):
        assert registrar_medicion(etapa, f"corrida_{etapa}", tmp_path / "mlf", _etiquetas(), {"semilla": 0},
                                  {"auc": 0.8, "n": 10})
    filas = _runs(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 3
    cliente = mlflow.MlflowClient()
    nombres = {cliente.get_experiment(e).name for e in filas["experiment_id"]}
    assert nombres == set(EXPERIMENTOS.values())
    assert set(EXPERIMENTOS.values()) == {"vetxray-etapa0", "vetxray-etapa1", "vetxray-etapa2"}


def test_toda_corrida_lleva_las_etiquetas_obligatorias_con_valores_permitidos(tmp_path):
    registrar_medicion(1, "c", tmp_path / "mlf", _etiquetas(), {"semilla": 3}, {"auc": 0.7, "n": 5})
    fila = _runs(tmp_path / "mlf" / "mlflow.db").iloc[0]
    for etiqueta in ETIQUETAS_OBLIGATORIAS:
        assert fila[f"tags.{etiqueta}"], etiqueta
    for etiqueta, validos in VALORES_PERMITIDOS.items():
        assert fila[f"tags.{etiqueta}"] in validos
    assert fila["tags.origen"] == "registrada" and fila["tags.estado_medicion"] == "terminada"
    assert fila["params.semilla"] == "3"


def test_las_constantes_coinciden_con_el_contrato():
    from pathlib import Path

    ruta = Path(__file__).resolve().parent.parent / "specs/009-seguimiento-mediciones-mlflow/contracts/registro-medicion.yaml"
    contrato = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    assert list(ETIQUETAS_OBLIGATORIAS) == contrato["etiquetas_obligatorias"]
    assert sorted(EXPERIMENTOS.values()) == sorted(contrato["experimentos"])
    assert {k: list(v) for k, v in VALORES_PERMITIDOS.items()} == contrato["valores_permitidos"]


def test_registro_por_epoca(tmp_path):
    seg = Seguimiento(0)
    assert seg.iniciar(tmp_path / "mlf", "c0", tmp_path / "ck", False, _etiquetas(), {"semilla": 42})
    seg.epoca({"epoca": 1, "val_balanced_acc": 0.9, "aceptacion_extra": None}, 0)
    seg.epoca({"epoca": 2, "val_balanced_acc": 0.95}, 1)
    seg.fin({"auc": 0.95, "n": 100, "sin_dato": None})
    fila = _runs(tmp_path / "mlf" / "mlflow.db").iloc[0]
    assert fila["tags.estado_medicion"] == "terminada" and fila["status"] == "FINISHED"
    assert fila["metrics.val_balanced_acc"] == pytest.approx(0.95)
    assert "metrics.sin_dato" not in fila.index
    historia = mlflow.MlflowClient().get_metric_history(fila["run_id"], "val_balanced_acc")
    assert [m.step for m in historia] == [0, 1]


def test_reanudar_continua_la_misma_corrida(tmp_path):
    kw = dict(carpeta=tmp_path / "mlf", nombre="c", ckpt_dir=tmp_path / "ck", reanudando=True,
              etiquetas=_etiquetas(), params={"semilla": 1})
    a = Seguimiento(0)
    a.iniciar(**kw)
    a.epoca({"val_loss": 0.5}, 0)
    mlflow.end_run()  # corte de la sesión
    b = Seguimiento(0)
    b.iniciar(**kw)
    b.epoca({"val_loss": 0.4}, 1)
    b.fin({"auc": 0.9, "n": 4})
    filas = _runs(tmp_path / "mlf" / "mlflow.db")
    assert len(filas) == 1 and filas.iloc[0]["tags.estado_medicion"] == "terminada"


def test_un_fallo_al_iniciar_no_lanza_y_desactiva_el_registro(tmp_path):
    bloqueo = tmp_path / "archivo"
    bloqueo.write_text("no es una carpeta")
    seg = Seguimiento(0)
    assert seg.iniciar(bloqueo / "dentro", "x", None, False, _etiquetas(), {}) is False
    assert seg.mlflow is None
    seg.epoca({"val_loss": 1.0}, 0)
    seg.fin({"auc": 1.0, "n": 1})
    assert registrar_medicion(0, "x", bloqueo / "dentro", _etiquetas(), {}, {"auc": 1.0, "n": 1}) is False


def test_volcado_atomico_a_drive(tmp_path):
    drive = tmp_path / "drive" / "mlflow"
    seg = Seguimiento(1, en_drive=True, ruta_trabajo=tmp_path / "trabajo.db")
    assert seg.iniciar(drive, "c", None, False, _etiquetas(), {"semilla": 0})
    seg.epoca({"val_loss": 0.3}, 0)
    destino = drive / "mlflow.db"
    assert destino.exists() and not list(drive.glob("*.tmp"))
    con = sqlite3.connect(destino)
    try:
        assert con.execute("select count(*) from runs").fetchone()[0] == 1
    finally:
        con.close()
    seg.fin({"auc": 0.8, "n": 3})
    assert len(_runs(destino)) == 1


def test_huella_pares_es_estable_y_no_expone_identificadores():
    pares = [("PACIENTE^PRUEBA", 0), ("0000-1", 1), ("otro", 2)]
    h = huella_pares(pares)
    assert len(h) == 12
    assert h == huella_pares(list(reversed(pares)))
    assert h != huella_pares([("PACIENTE^PRUEBA", 1), ("0000-1", 1), ("otro", 2)])
    assert "PACIENTE" not in h and "0000" not in h
    assert huella_pares([]) == "desconocida"


def test_grupo_de_semillas_no_depende_de_la_semilla():
    base = dict(etapa=1, script="s.py", nombre="parcial", datos="vetxray", huella="h" * 12)
    g0 = seg_mod.grupo_semillas(**base, parametros={"semilla": 0, "epocas": 12})
    g1 = seg_mod.grupo_semillas(**base, parametros={"semilla": 1, "epocas": 12})
    g2 = seg_mod.grupo_semillas(**base, parametros={"semilla": 1, "epocas": 20})
    assert g0 == g1 and g0 != g2 and len(g0) == 12
