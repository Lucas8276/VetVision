"""Linea base por etapa y su uso como referencia (spec 010, US1, SC-001). Registros sinteticos en un .db temporal."""
import pytest

pytest.importorskip("mlflow")

from src.decision import ErrorLineaBase, clasificar, linea_base, main, umbral  # noqa: E402
from src.seguimiento import EXPERIMENTOS  # noqa: E402

HUELLA = "a" * 12


def _registrar(db, etapa, semilla, valor, estado="terminada", huella=HUELLA, alternativa="linea_base", humo=None, grupo="g" * 12):
    import mlflow

    uri = "sqlite:///" + str(db).replace("\\", "/")
    mlflow.set_tracking_uri(uri)
    c = mlflow.MlflowClient(uri)
    exp = c.get_experiment_by_name(EXPERIMENTOS[etapa])
    exp_id = exp.experiment_id if exp else c.create_experiment(EXPERIMENTOS[etapa])
    r = c.create_run(exp_id, run_name=f"lb{etapa}")
    rid = r.info.run_id
    for k, v in {"alternativa": alternativa, "estado_medicion": estado, "huella_particion": huella, "grupo_semillas": grupo,
                 **({"humo": humo} if humo else {})}.items():
        c.set_tag(rid, k, v)
    c.log_param(rid, "semilla", str(semilla))
    if valor is not None:
        c.log_metric(rid, {0: "val_balanced_acc"}.get(etapa, "auc"), valor)
    c.set_terminated(rid)
    return rid


def _tres(db, etapa, valores=(0.90, 0.92, 0.94), **k):
    return [_registrar(db, etapa, 42 + i, v, **k) for i, v in enumerate(valores)]


def test_tres_semillas_dan_media_desvio_y_huella(tmp_path):
    db = tmp_path / "m.db"
    ids = _tres(db, 0)
    b = linea_base(db, 0)
    assert b["suficiente"] and b["n_terminadas"] == 3 and b["semillas"] == ["42", "43", "44"]
    assert b["media"] == pytest.approx(0.92) and b["desvio"] == pytest.approx(0.02) and b["huella"] == HUELLA
    assert sorted(b["corridas"]) == sorted(ids) and b["metrica"] == "val_balanced_acc"


def test_cada_etapa_lee_su_propio_experimento(tmp_path):
    db = tmp_path / "m.db"
    _tres(db, 0)
    _tres(db, 1, (0.7, 0.8, 0.9))
    assert linea_base(db, 1)["media"] == pytest.approx(0.8) and linea_base(db, 0)["media"] == pytest.approx(0.92)
    assert linea_base(db, 2)["suficiente"] is False


def test_menos_de_tres_semillas_es_insuficiente_y_la_comparacion_se_rechaza(tmp_path):
    db = tmp_path / "m.db"
    _tres(db, 0, (0.9, 0.92))
    b = linea_base(db, 0)
    assert not b["suficiente"] and "insuficiente" in b["aviso"]
    with pytest.raises(ErrorLineaBase):
        clasificar(0.95, b)


def test_particiones_distintas_no_se_promedian(tmp_path):
    db = tmp_path / "m.db"
    _registrar(db, 0, 42, 0.9)
    _registrar(db, 0, 43, 0.92)
    _registrar(db, 0, 44, 0.94, huella="b" * 12)
    b = linea_base(db, 0)
    assert not b["suficiente"] and b["media"] is None and "particiones distintas" in b["aviso"]


def test_una_semilla_fallida_figura_y_no_se_promedia(tmp_path):
    db = tmp_path / "m.db"
    _tres(db, 0)
    _registrar(db, 0, 45, None, estado="fallida")
    b = linea_base(db, 0)
    assert b["n_fallidas"] == 1 and b["n_terminadas"] == 3 and "fallida" in b["aviso"] and b["media"] == pytest.approx(0.92)


def test_una_sola_semilla_se_informa_sin_repeticion(tmp_path):
    db = tmp_path / "m.db"
    _registrar(db, 0, 42, 0.9)
    b = linea_base(db, 0)
    assert b["desvio"] is None and "sin repeticion" in b["aviso"] and not b["suficiente"]


def test_las_corridas_de_humo_y_de_otras_alternativas_no_cuentan(tmp_path):
    db = tmp_path / "m.db"
    _tres(db, 0, humo="si")
    _tres(db, 0, alternativa="mezclada")
    assert linea_base(db, 0)["n_terminadas"] == 0


def test_sin_base_de_datos_devuelve_insuficiente(tmp_path):
    b = linea_base(tmp_path / "no_existe.db", 0)
    assert not b["suficiente"] and "no hay corridas" in b["aviso"]


def test_clasificar_usa_el_maximo_entre_desvio_y_piso(tmp_path):
    db = tmp_path / "m.db"
    _tres(db, 0)                                        # media 0,92; desvio 0,02 > piso 0,005
    b = linea_base(db, 0)
    assert umbral(b["desvio"]) == pytest.approx(0.02)
    assert clasificar(0.95, b) == "mejor" and clasificar(0.93, b) == "no_peor" and clasificar(0.905, b) == "no_peor"
    assert clasificar(0.89, b) == "peor"
    base_sin_ruido = {"suficiente": True, "media": 0.9, "desvio": 0.0}
    assert umbral(0.0) == pytest.approx(0.005) and clasificar(0.9049, base_sin_ruido) == "no_peor" and clasificar(0.906, base_sin_ruido) == "mejor"


def test_el_cli_sale_con_1_si_alguna_linea_base_es_insuficiente(tmp_path, capsys):
    db = tmp_path / "m.db"
    _tres(db, 0)
    assert main(["linea-base", "--db", str(db)]) == 1
    assert "Etapa 0" in capsys.readouterr().out
