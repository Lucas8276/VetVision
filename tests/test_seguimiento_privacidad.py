"""Privacidad del registro (FR-010, SC-005, Principio IV). Solo valores ficticios."""
import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten

from src.seguimiento import EXPERIMENTOS, PATRONES_IDENTIFICADOR, registrar_medicion, sanear_parametros


def test_las_claves_desconocidas_llevan_prefijo_y_las_conocidas_no():
    limpio, rechazadas = sanear_parametros({"semilla": 0, "epocas": 12, "algo_raro": "x"})
    assert limpio["semilla"] == "0" and limpio["epocas"] == "12"
    assert limpio["param.algo_raro"] == "x" and "algo_raro" not in limpio
    assert rechazadas == []


def test_trunca_valores_largos_a_120_caracteres():
    limpio, _ = sanear_parametros({"brazo": "a" * 500})
    assert len(limpio["brazo"]) == 120


def test_las_rutas_se_reducen_al_nombre_de_archivo():
    limpio, _ = sanear_parametros({"data_dir": "/content/drive/MyDrive/x/particion.csv", "out": "C:\\Users\\alguien\\r\\res.json"})
    assert limpio["param.data_dir"] == "particion.csv" and limpio["param.out"] == "res.json"


@pytest.mark.parametrize("valor", ["0000-1", "PACIENTE^PRUEBA", "FCR1234", "paciente 123-4 control"])
def test_rechaza_valores_con_forma_de_identificador_sin_devolverlos(valor):
    limpio, rechazadas = sanear_parametros({"brazo": valor, "epocas": 3})
    assert "brazo" not in limpio and "param.brazo" not in limpio
    assert rechazadas == ["brazo"]
    assert valor not in repr(limpio) and valor not in repr(rechazadas)
    assert limpio["epocas"] == "3"


def test_none_y_listas_se_normalizan():
    limpio, _ = sanear_parametros({"brazos": ["sonda", "parcial"], "workers": None})
    assert limpio["param.brazos"] == "sonda,parcial" and limpio["param.workers"] == ""


def test_los_patrones_reconocen_ids_ficticios_y_no_numeros_normales():
    assert any(p.search("0000-1") for p in PATRONES_IDENTIFICADOR)
    assert not any(p.search("batch 16, lr 0.001, 12 epocas") for p in PATRONES_IDENTIFICADOR)


def test_un_identificador_en_el_nombre_o_las_etiquetas_no_llega_al_registro(tmp_path):
    registrar_medicion(1, "corrida 0000-1", tmp_path / "mlf",
                       {"script": "PACIENTE^PRUEBA", "datos": "unne", "huella_particion": "abc"}, {"semilla": 0},
                       {"auc": 0.5, "n": 2})
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    fila = mlflow.search_runs(experiment_names=list(EXPERIMENTOS.values())).iloc[0]
    texto = " ".join(str(v) for v in fila.values)
    assert "0000-1" not in texto and "PACIENTE^PRUEBA" not in texto
