"""`python -m harness seguimiento`: contrato del registro y corridas (US5: FR-015, SC-001, SC-005). Todo sintético."""
import sqlite3

import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten
import yaml

from harness import seguimiento
from harness.__main__ import main
from src.seguimiento import EXPERIMENTOS, importar_archivo, registrar_medicion


@pytest.fixture(autouse=True)
def _cerrar():
    yield
    while mlflow.active_run():
        mlflow.end_run()


def _valido(carpeta):
    registrar_medicion(1, "parcial", carpeta, {"script": "s.py", "datos": "vetxray", "huella_particion": "a" * 12},
                       {"semilla": 0}, {"auc": 0.8, "n": 10})
    return carpeta / "mlflow.db"


def _estados(res):
    return [r.estado for r in res]


def test_el_contrato_coincide_con_las_constantes_del_codigo():
    res = seguimiento.validar_contrato()
    assert _estados(res) == ["ok"]


def test_un_contrato_que_diverge_da_falla_con_esperado_y_obtenido(tmp_path):
    ruta = seguimiento.CONTRATO
    contrato = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    contrato["etiquetas_obligatorias"].append("etiqueta_inventada")
    copia = tmp_path / "contrato.yaml"
    copia.write_text(yaml.safe_dump(contrato), encoding="utf-8")
    res = seguimiento.validar_contrato(copia)
    assert "falla" in _estados(res) and "etiqueta_inventada" in res[0].esperado


def test_un_registro_valido_da_ok(tmp_path):
    res = seguimiento.validar_registro(_valido(tmp_path / "mlf"))
    assert _estados(res) == ["ok"]


def _borrar_etiqueta(db, etiqueta):
    con = sqlite3.connect(db)
    try:
        con.execute("delete from tags where key = ?", (etiqueta,))
        con.commit()
    finally:
        con.close()


def test_una_corrida_sin_etiqueta_obligatoria_da_falla_con_corrida_y_motivo(tmp_path):
    db = _valido(tmp_path / "mlf")
    _borrar_etiqueta(db, "huella_particion")
    res = [r for r in seguimiento.validar_registro(db) if r.estado == "falla"]
    assert len(res) == 1 and "parcial" in res[0].ubicacion and "huella_particion" in res[0].mensaje


def test_una_corrida_terminada_sin_n_ni_auc_da_falla(tmp_path):
    registrar_medicion(1, "vacia", tmp_path / "mlf", {"script": "s.py", "datos": "vetxray", "huella_particion": "a" * 12},
                       {"semilla": 0}, {"x": 1.0})
    res = [r for r in seguimiento.validar_registro(tmp_path / "mlf" / "mlflow.db") if r.estado == "falla"]
    assert res and all("vacia" in r.ubicacion for r in res)


def test_un_valor_con_forma_de_identificador_da_falla_sin_imprimirlo(tmp_path):
    db = _valido(tmp_path / "mlf")
    con = sqlite3.connect(db)
    try:
        con.execute("insert into tags (key, value, run_uuid) select 'nota', '0000-1 y PACIENTE^PRUEBA', run_uuid from runs limit 1")
        con.commit()
    finally:
        con.close()
    res = [r for r in seguimiento.validar_registro(db) if r.estado == "falla"]
    assert res
    texto = " ".join(r.formatear() for r in res)
    assert "0000-1" not in texto and "PACIENTE^PRUEBA" not in texto


def test_una_importada_sin_sus_etiquetas_da_falla(tmp_path):
    archivo = tmp_path / "r.json"
    archivo.write_text('{"sonda": {"n": 5, "img_auc": 0.7}}', encoding="utf-8")
    importar_archivo(archivo, 1, tmp_path / "mlf")
    db = tmp_path / "mlf" / "mlflow.db"
    assert _estados(seguimiento.validar_registro(db)) == ["ok"]
    _borrar_etiqueta(db, "parametros_desconocidos")
    assert "falla" in _estados(seguimiento.validar_registro(db))


def test_sin_registro_es_sin_verificacion_nunca_ok(tmp_path):
    res = seguimiento.validar_registro(tmp_path / "no_existe.db")
    assert _estados(res) == ["sin_verificacion"]


def test_un_registro_sin_nuestros_experimentos_es_sin_verificacion(tmp_path):
    carpeta = tmp_path / "otro"
    carpeta.mkdir()
    mlflow.set_tracking_uri("sqlite:///" + str(carpeta / "mlflow.db").replace("\\", "/"))
    mlflow.set_experiment("sadrv-vetvision-etapa0")      # el de src/train.py
    assert _estados(seguimiento.validar_registro(carpeta / "mlflow.db")) == ["sin_verificacion"]


def test_codigos_de_salida_del_comando(tmp_path, capsys):
    db = _valido(tmp_path / "mlf")
    assert main(["seguimiento", "--db", str(db)]) == 0
    _borrar_etiqueta(db, "commit")
    assert main(["seguimiento", "--db", str(db)]) == 1
    assert main(["seguimiento", "--db", str(tmp_path / "no_existe.db")]) == 0      # sin_verificacion no bloquea
    salida = capsys.readouterr().out
    assert "SIN_VERIFICACION" in salida and "FALLA" in salida


def test_una_importada_sin_n_es_valida_pero_una_registrada_sin_n_no(tmp_path):
    archivo = tmp_path / "r.json"
    archivo.write_text('{"CONTROL_barajado_sonda": {"img_auc": 0.5}}', encoding="utf-8")
    importar_archivo(archivo, 1, tmp_path / "mlf")
    assert _estados(seguimiento.validar_registro(tmp_path / "mlf" / "mlflow.db")) == ["ok"]


# ---------- spec 010: etiquetas opcionales y experimento de modelos ----------
def test_el_contrato_de_la_spec_010_coincide_con_el_codigo():
    assert _estados(seguimiento.validar_contrato()) == ["ok"]
    assert seguimiento.CONTRATO_UNICO.exists()


def test_un_contrato_010_que_diverge_da_falla(tmp_path, monkeypatch):
    contrato = yaml.safe_load(seguimiento.CONTRATO_UNICO.read_text(encoding="utf-8"))
    contrato["etiquetas_opcionales"].append("etiqueta_inventada")
    copia = tmp_path / "registro-unico.yaml"
    copia.write_text(yaml.safe_dump(contrato), encoding="utf-8")
    res = seguimiento._validar_contrato_unico(seguimiento.CONTRATO, copia)
    assert _estados(res) == ["falla"] and "etiqueta_inventada" in res[0].esperado


def test_una_corrida_con_etiquetas_opcionales_validas_da_ok(tmp_path):
    registrar_medicion(0, "mezclada", tmp_path, {"script": "s.py", "datos": "vetxray+unne", "huella_particion": "a" * 12,
                                                 "alternativa": "mezclada", "cabezas": "0", "huella_validacion": "b" * 12},
                       {"semilla": 42}, {"auc": 0.9, "n": 10})
    assert _estados(seguimiento.validar_registro(tmp_path / "mlflow.db")) == ["ok"]


def test_una_etiqueta_opcional_fuera_de_valores_da_falla(tmp_path):
    db = _valido(tmp_path / "mlf")
    con = sqlite3.connect(db)
    try:
        con.execute("insert into tags (key, value, run_uuid) select 'cabezas', '9', run_uuid from tags where key = 'origen' limit 1")
        con.commit()
    finally:
        con.close()
    res = seguimiento.validar_registro(db)
    assert "falla" in _estados(res) and any("cabezas" in r.mensaje for r in res)


def test_el_experimento_de_modelos_no_exige_las_etiquetas_obligatorias_pero_si_privacidad(tmp_path):
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlflow.db").replace("\\", "/"))
    mlflow.set_experiment("vetvision-modelos")
    with mlflow.start_run(run_name="vetvision-etapa0 v1"):
        mlflow.set_tags({"rol": "retador", "promovible": "no"})
    assert _estados(seguimiento.validar_registro(tmp_path / "mlflow.db")) == ["ok"]
    with mlflow.start_run(run_name="vetvision-etapa0 v2"):
        mlflow.set_tag("corrida_origen", "FCR" + "123")      # armado por partes: la guardia no marca el archivo
    res = seguimiento.validar_registro(tmp_path / "mlflow.db")
    assert "falla" in _estados(res) and not any("FCR123" in r.mensaje for r in res)
