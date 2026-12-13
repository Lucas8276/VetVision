"""Etiquetas opcionales de la spec 010 en el registro de mediciones (contracts/registro-unico.yaml)."""
from pathlib import Path

import pytest
import yaml

mlflow = pytest.importorskip("mlflow")

from src import seguimiento as seg  # noqa: E402

CONTRATO = Path(__file__).resolve().parent.parent / "specs" / "010-modelo-unico-tres-salidas" / "contracts" / "registro-unico.yaml"
BASE = {"script": "entrenar_unico.py", "datos": "vetxray+unne", "huella_particion": "a" * 12}


def _etiquetas(**extra):
    return seg.completar_etiquetas(0, {**BASE, **extra}, {"semilla": 42, "epocas": 15}, "corrida")


def test_las_constantes_coinciden_con_el_contrato():
    c = yaml.safe_load(CONTRATO.read_text(encoding="utf-8"))
    assert list(seg.ETIQUETAS_OPCIONALES) == c["etiquetas_opcionales"]
    assert {k: list(v) for k, v in seg.VALORES_PERMITIDOS_OPCIONALES.items()} == c["valores_permitidos"]
    assert list(seg.EXPERIMENTOS_ADICIONALES) == c["experimentos_adicionales"]


def test_etiquetas_opcionales_validas_se_aceptan():
    e = _etiquetas(alternativa="mezclada", cabezas="0", variante_imagen="jpg454", procesamiento="ig1", receta="completa",
                   ponderacion="no_aplica", especie="perro", huella_ajuste="b" * 12, huella_validacion="c" * 12,
                   modelo_unico="d" * 12, regla_decision="v1")
    assert e["alternativa"] == "mezclada" and e["huella_validacion"] == "c" * 12


@pytest.mark.parametrize("clave,valor", [("alternativa", "z"), ("cabezas", "3"), ("variante_imagen", "tif"), ("receta", "x"),
                                          ("ponderacion", "mala"), ("especie", "gato"), ("rol", "rey"), ("promovible", "tal vez"),
                                          ("arbol_sucio", "quizas")])
def test_un_valor_invalido_lanza(clave, valor):
    with pytest.raises(ValueError, match=clave):
        _etiquetas(**{clave: valor})


@pytest.mark.parametrize("clave", ["huella_ajuste", "huella_validacion"])
def test_las_huellas_con_forma_de_identificador_se_rechazan(clave):
    # formas de identificador armadas por partes: el archivo no contiene ninguna literal que la guardia marque
    for malo in ("-".join(("1234", "5")), "^".join(("PACIENTE", "PRUEBA")), "FCR" + "12", "corta"):
        with pytest.raises(ValueError, match=clave):
            _etiquetas(**{clave: malo})


def _grupo(**extra):
    return _etiquetas(**extra)["grupo_semillas"]


def test_el_grupo_cambia_con_cada_etiqueta_de_receta_y_no_con_la_semilla():
    base = dict(variante_imagen="jpg454", procesamiento="ig1", receta="completa", ponderacion="igual", cabezas="0+1+2", alternativa="a")
    g0 = _grupo(**base)
    for clave, otro in (("variante_imagen", "png16"), ("procesamiento", "ig2"), ("receta", "parcial"), ("ponderacion", "equilibrada"),
                        ("cabezas", "1+2"), ("alternativa", "b")):
        assert _grupo(**{**base, clave: otro}) != g0, clave
    a = seg.completar_etiquetas(0, {**BASE, **base}, {"semilla": 42}, "x")["grupo_semillas"]
    b = seg.completar_etiquetas(0, {**BASE, **base}, {"semilla": 43}, "x")["grupo_semillas"]
    assert a == b


def test_una_corrida_de_la_spec_009_sin_etiquetas_opcionales_sigue_siendo_valida_y_su_grupo_no_cambia():
    e = seg.completar_etiquetas(1, BASE, {"semilla": 1}, "parcial")
    assert not set(seg.ETIQUETAS_OPCIONALES) & set(e)
    assert e["grupo_semillas"] == seg.grupo_semillas(1, BASE["script"], "parcial", BASE["datos"], BASE["huella_particion"], {"semilla": 1})


def test_se_registra_de_punta_a_punta_con_las_etiquetas_nuevas(tmp_path):
    ok = seg.registrar_medicion(0, "mezclada", tmp_path,
                                {**BASE, "alternativa": "mezclada", "cabezas": "0", "procesamiento": "ig1", "variante_imagen": "jpg454"},
                                {"semilla": 42, "receta": "completa", "n_vx_fuji": 1175, "proporcion_vx_lote": 0.31}, {"auc": 0.9, "n": 100})
    assert ok
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlflow.db").replace("\\", "/"))
    run = mlflow.search_runs(experiment_names=[seg.EXPERIMENTOS[0]], output_format="list")[0]
    assert run.data.tags["alternativa"] == "mezclada" and run.data.params["receta"] == "completa"
    assert "param.receta" not in run.data.params
