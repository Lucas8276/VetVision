"""Adaptadores: JSON de resultados de cada script -> mediciones normalizadas (research.md, D2/D3).

Los JSON sintéticos respetan las formas reales de los seis scripts; ningún dato real.
"""
import math

import pytest

from src.seguimiento_adaptadores import adaptar, detectar_forma


def _por_nombre(mediciones):
    return {m["nombre"]: m for m in mediciones}


ETAPA1 = {  # scripts/vetxray_etapa1.py
    "sonda": {"n": 5899, "img_auc": 0.7712, "img_bal": 0.70, "auc/fuente=X": {"auc": 0.75, "n": 800},
              "ic95_auc": [0.76, 0.78], "auc_por_fold": [0.77, 0.78, 0.76, 0.77, 0.78]},
    "parcial": {"n": 5899, "img_auc": 0.8125, "img_bal": 0.74, "ic95_auc": [0.80, 0.825], "auc_por_fold": [0.8, 0.81, 0.82, 0.81, 0.82]},
    "ensamble": {"n": 5899, "img_auc": 0.815, "ic95_auc": [0.80, 0.83], "brazos": ["sonda", "parcial"]},
    "CONTROL_baseline_metadatos": {"n": 5899, "img_auc": 0.62, "ic95_auc": [0.60, 0.64]},
    "CONTROL_barajado_sonda": {"img_auc": 0.5012},
}

ETAPA2 = {  # scripts/vetxray_etapa2.py
    "config": {"epocas": 12, "factor": 0.1}, "hallazgos": ["masa", "derrame"], "n_imagenes": 5899, "n_pacientes": 4100,
    "todas": {"masa": {"auc": 0.84, "ic95": [0.80, 0.88], "n": 5899, "positivos": 336},
              "derrame": {"auc": 0.90, "ic95": [0.87, 0.93], "n": 5899, "positivos": 210}},
    "solo_no_sanas": {"masa": {"auc": 0.70, "ic95": [0.65, 0.75], "n": 2600, "positivos": 336},
                      "derrame": {"auc": 0.81, "ic95": [0.77, 0.85], "n": 2600, "positivos": 210}},
    "macro_todas": 0.87, "macro_solo_no_sanas": 0.755,
}

VARIANTES = {  # scripts/vetxray_variantes.py
    "base": {"n": 5899, "img_auc": 0.79, "auc_por_fold": [0.78, 0.79, 0.80, 0.79, 0.79]},
    "v1_multi": {"n": 5899, "img_auc": 0.80, "auc_por_fold": [0.79, 0.80, 0.81, 0.80, 0.80]},
    "decisiones": [{"variante": "v1_multi", "auc": 0.80, "aceptada": False}],
    "mejor_config": {"nombre": "base", "epocas": 12},
}

A_UNNE = {  # scripts/vetxray_a_unne.py
    "parcial": {"est_auc": 0.5689, "est_bal": 0.55, "img_auc": 0.56, "n_estudios": 334, "n_imagenes": 600,
                "est_auc_ic95_pacientes": [0.50, 0.64], "est_auc/CANINO": {"auc": 0.57, "n": 280}},
}

COMPARACION = {  # scripts/etapa1_comparacion.py
    "sonda/rep0": {"est_auc": 0.55, "est_auc_ic95_pacientes": [0.48, 0.62], "n_estudios": 334, "auc_por_pliegue": [0.5, 0.6, 0.55, 0.52, 0.58]},
    "parcial/rep1": {"est_auc": 0.57, "est_auc_ic95_pacientes": [0.50, 0.64], "n_estudios": 334, "auc_por_pliegue": [0.5, 0.6, 0.57, 0.55, 0.58]},
}

COLAB = {  # scripts/etapa1_colab.py: las métricas de varias repeticiones llegan como [media, desvío]
    "sonda/xrv/todo": {"img_auc": [0.60, 0.01], "est_auc": [0.62, 0.02], "n_estudios": [334, 0],
                       "est_auc_ic95_bootstrap_pacientes": [0.55, 0.69]},
    "sonda/xrv/CONTROL_barajado": {"img_auc": 0.51, "est_auc": 0.49},
    "finetune/xrv/rep0": {"img_auc": 0.58, "est_auc": 0.60, "n_estudios": 334},
    "finetune/xrv/rep1": {"img_auc": 0.59, "est_auc": 0.61, "n_estudios": 334},
    "finetune/xrv/RESUMEN": {"img_auc": [0.585, 0.005], "est_auc": [0.605, 0.005]},
}


def test_detecta_la_forma():
    assert detectar_forma(ETAPA2) == "etapa2"
    for r in (ETAPA1, VARIANTES, A_UNNE, COMPARACION, COLAB):
        assert detectar_forma(r) == "generico"
    assert detectar_forma({"config": {"epocas": 1}}) is None
    assert detectar_forma([]) is None


def test_etapa1_brazos_y_controles():
    m = _por_nombre(adaptar(ETAPA1))
    assert set(m) == {"sonda", "parcial", "ensamble", "CONTROL_baseline_metadatos", "CONTROL_barajado_sonda"}
    p = m["parcial"]
    assert p["auc"] == pytest.approx(0.8125) and (p["auc_ic95_inf"], p["auc_ic95_sup"]) == (0.80, 0.825)
    assert p["n"] == 5899 and p["control"] is False
    assert p["metricas"]["img_bal"] == pytest.approx(0.74)
    assert [p["metricas"][f"auc_fold_{k}"] for k in range(5)] == [0.8, 0.81, 0.82, 0.81, 0.82]
    assert m["sonda"]["metricas"]["auc/fuente=X"] == pytest.approx(0.75)
    assert m["CONTROL_baseline_metadatos"]["control"] is True and m["CONTROL_barajado_sonda"]["control"] is True
    assert m["CONTROL_barajado_sonda"]["n"] is None


def test_etapa2_una_medicion_con_las_auc_por_hallazgo():
    (m,) = adaptar(ETAPA2)
    assert m["nombre"] == "etapa2" and m["auc"] == pytest.approx(0.87)
    assert m["n"] == 5899 and m["n_pacientes"] == 4100
    assert m["metricas"]["auc/masa"] == pytest.approx(0.84)
    assert m["metricas"]["auc_ic95_inf/masa"] == pytest.approx(0.80) and m["metricas"]["auc_ic95_sup/masa"] == pytest.approx(0.88)
    assert m["metricas"]["positivos/derrame"] == 210
    assert m["metricas"]["auc_solo_no_sanas/derrame"] == pytest.approx(0.81)
    assert m["metricas"]["macro_solo_no_sanas"] == pytest.approx(0.755)
    assert m["extra_params"]["n_hallazgos"] == 2


def test_variantes_ignora_decisiones_y_configuracion():
    m = _por_nombre(adaptar(VARIANTES))
    assert set(m) == {"base", "v1_multi"}
    assert m["v1_multi"]["auc"] == pytest.approx(0.80)


def test_a_unne_usa_la_auc_por_estudio_y_su_ic95_por_pacientes():
    (m,) = adaptar(A_UNNE)
    assert m["nombre"] == "parcial" and m["auc"] == pytest.approx(0.5689)
    assert (m["auc_ic95_inf"], m["auc_ic95_sup"]) == (0.50, 0.64) and m["n"] == 334
    assert m["metricas"]["img_auc"] == pytest.approx(0.56) and m["metricas"]["est_auc/CANINO"] == pytest.approx(0.57)


def test_comparacion_las_repeticiones_son_semillas_de_la_misma_medicion():
    m = adaptar(COMPARACION)
    assert [(x["nombre"], x["extra_params"]) for x in m] == [("sonda", {"semilla": 0}), ("parcial", {"semilla": 1})]
    assert m[1]["metricas"]["auc_fold_2"] == pytest.approx(0.57)


def test_colab_media_y_desvio_entre_repeticiones():
    m = _por_nombre(adaptar(COLAB))
    t = m["sonda/xrv/todo"]
    assert t["auc"] == pytest.approx(0.62) and t["auc_desvio"] == pytest.approx(0.02)
    assert (t["auc_ic95_inf"], t["auc_ic95_sup"]) == (0.55, 0.69) and t["n"] == 334
    assert m["sonda/xrv/CONTROL_barajado"]["control"] is True
    reps = [x for x in adaptar(COLAB) if x["nombre"] == "finetune/xrv"]
    assert [x["extra_params"]["semilla"] for x in reps] == [0, 1] and not reps[0]["control"]
    assert not any("RESUMEN" in x["nombre"] for x in adaptar(COLAB))      # el derivado no se registra aparte


def test_auc_no_calculable_se_registra_sin_valor_y_con_motivo():
    (m,) = adaptar({"parcial": {"n": 40, "img_auc": float("nan"), "ic95_auc": None}})
    assert m["auc"] is None and m["motivo_sin_auc"] and m["n"] == 40
    assert not any(isinstance(v, float) and math.isnan(v) for v in m["metricas"].values())


def test_claves_desconocidas_no_rompen():
    (m,) = adaptar({"brazo": {"img_auc": 0.7, "n": 3, "algo_nuevo": {"x": 1}, "otra": "texto", "lista": [1, 2, 3, 4]}})
    assert m["auc"] == pytest.approx(0.7)
