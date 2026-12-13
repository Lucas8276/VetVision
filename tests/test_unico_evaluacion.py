"""Tablas de evaluacion separadas del modelo unico (spec 010, FR-022, research D10 y D11). Datos ficticios."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.evaluacion_unico import (ece, ic95_auc, leer_etiquetas_externas, seleccionar_epoca, tabla_t1, tabla_t2, tabla_t3, tabla_t4,
                                  tabla_t5, wilson)
from src.manifiesto import COLUMNAS_HALLAZGO, HALLAZGOS

RAIZ = Path(__file__).resolve().parent.parent


def _unne_val(n=200, seed=0, separacion=3.0):
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, n)
    p = 1 / (1 + np.exp(-(separacion * (y - 0.5) + rng.normal(0, 1, n))))
    sub = pd.DataFrame({"y_region": y, "grupo": [f"g{i // 3}" for i in range(n)], "fuente": "unne", "dataset": "unne"})
    return sub, p


def test_t1_oficial_trae_todas_las_metricas_y_el_ece_solo_aca():
    sub, p = _unne_val()
    t1 = tabla_t1(sub, p)
    assert {"n", "n_pacientes", "balanced_accuracy", "auc", "auc_ic95_inf", "auc_ic95_sup", "sensibilidad", "especificidad", "ece"} <= set(t1)
    assert t1["n"] == 200 and t1["n_pacientes"] == len(set(sub.grupo)) and 0 < t1["auc_ic95_inf"] < t1["auc"] < t1["auc_ic95_sup"] < 1
    assert 0 <= t1["ece"] <= 1


def test_t2_aceptacion_por_fuente_sin_ece_y_con_intervalo_de_wilson():
    vx = pd.DataFrame({"fuente": ["vx_fuji"] * 40 + ["vx_carestream8"] * 60})
    p = np.r_[np.full(40, 0.9), np.r_[np.full(30, 0.9), np.full(30, 0.1)]]
    t2 = tabla_t2(vx, p)
    assert t2["vx_fuji"]["aceptacion"] == 1.0 and t2["vx_carestream8"]["aceptacion"] == 0.5
    assert t2["vx_carestream8"]["n"] == 60 and "ece" not in str(t2)
    lo, hi = wilson(30, 60)
    assert t2["vx_carestream8"]["ic95_inf"] == pytest.approx(lo) and t2["vx_carestream8"]["ic95_sup"] == pytest.approx(hi)


def test_t1_y_t2_nunca_se_promedian_son_estructuras_separadas():
    sub, p = _unne_val()
    t1, t2 = tabla_t1(sub, p), tabla_t2(pd.DataFrame({"fuente": ["vx_fuji"] * 5}), np.ones(5))
    assert "aceptacion" not in t1 and "balanced_accuracy" not in str(t2)


def test_t3_triaje_global_y_por_fuente():
    rng = np.random.default_rng(1)
    n = 300
    y = rng.integers(0, 2, n)
    sub = pd.DataFrame({"y_triaje": y, "grupo": [f"g{i // 3}" for i in range(n)], "fuente": rng.choice(["vx_fuji", "vx_carestream8"], n)})
    t3 = tabla_t3(sub, np.clip(y * 0.4 + rng.random(n) * 0.6, 0, 1))
    assert t3["auc"] > 0.8 and set(t3["por_fuente"]) == {"vx_fuji", "vx_carestream8"} and t3["auc_ic95_inf"] < t3["auc"] < t3["auc_ic95_sup"]


def test_t4_seis_hallazgos_y_macro():
    rng = np.random.default_rng(2)
    n = 400
    Y = (rng.random((n, 6)) < 0.3).astype(int)
    sub = pd.DataFrame(Y, columns=list(COLUMNAS_HALLAZGO))
    sub["grupo"] = [f"g{i // 3}" for i in range(n)]
    t4 = tabla_t4(sub, np.clip(Y * 0.5 + rng.random((n, 6)) * 0.5, 0, 1))
    assert set(t4["por_hallazgo"]) == set(HALLAZGOS) and 0.5 < t4["auc_macro"] <= 1
    assert all("auc_ic95_inf" in v for v in t4["por_hallazgo"].values())
    # protocolo v2: `mass` se calcula pero no se informa ni entra en el macro
    informados = [h for h, v in t4["por_hallazgo"].items() if v["informado"]]
    assert "mass" not in informados and len(informados) == 5 and t4["hallazgos_excluidos"] == ["mass"]
    assert t4["auc_macro"] == pytest.approx(np.mean([t4["por_hallazgo"][h]["auc"] for h in informados]))


def test_un_hallazgo_con_una_sola_clase_no_tiene_auc_ni_rompe_el_macro():
    n = 100
    Y = np.zeros((n, 6), dtype=int)
    Y[:50, 0] = 1
    sub = pd.DataFrame(Y, columns=list(COLUMNAS_HALLAZGO))
    sub["grupo"] = [f"g{i}" for i in range(n)]
    t4 = tabla_t4(sub, np.random.default_rng(0).random((n, 6)))
    assert np.isnan(t4["por_hallazgo"]["mass"]["auc"]) and t4["auc_macro"] == t4["por_hallazgo"]["cardiomegaly"]["auc"]


def test_t5_externa_exploratoria_se_calcula_con_etiquetas_leidas_solo_aca(tmp_path):
    ruta = tmp_path / "externas.csv"
    pd.DataFrame({"stem": [f"E{i}" for i in range(40)], "grupo": [f"g{i // 2}" for i in range(40)], "y_nosano": [0, 1] * 20}).to_csv(ruta, index=False)
    ext = leer_etiquetas_externas(ruta)
    p = np.where(ext["y_nosano"] == 1, 0.8, 0.2)
    t5 = tabla_t5(p, ext["y_nosano"].to_numpy(), ext["grupo"].to_numpy())
    assert t5["auc"] == 1.0 and t5["n"] == 40 and t5["exploratoria"] is True


def test_el_selector_de_epoca_usa_solo_el_puntaje_de_ajuste():
    h = [{"epoca": 1, "puntaje_ajuste": 0.6}, {"epoca": 2, "puntaje_ajuste": 0.8}, {"epoca": 3, "puntaje_ajuste": 0.7}]
    assert seleccionar_epoca(h) == 2
    assert seleccionar_epoca([{"epoca": 1, "puntaje_ajuste": float("nan")}, {"epoca": 2, "puntaje_ajuste": 0.1}]) == 2
    assert seleccionar_epoca([{"epoca": 1, "puntaje_ajuste": float("nan")}]) is None
    assert seleccionar_epoca([{"epoca": 1, "puntaje_ajuste": 0.5}, {"epoca": 2, "puntaje_ajuste": 0.5}]) == 1      # empate: la primera


def test_ic95_y_ece_casos_borde():
    assert np.isnan(ic95_auc(np.zeros(10), np.random.rand(10), np.arange(10))[0])
    assert ece(np.array([0.9, 0.9]), np.array([1, 1])) == pytest.approx(0.1)
    assert ece(np.array([1.0, 1.0]), np.array([1, 1])) == 0.0


def test_cambiar_las_etiquetas_de_validacion_no_cambia_la_epoca_elegida(tmp_path):
    """Propiedad de punta a punta: la validacion oficial no entra al entrenamiento ni a la eleccion de la epoca."""
    torch = pytest.importorskip("torch")  # noqa: F841
    import argparse

    sys.path.insert(0, str(RAIZ / "scripts"))
    import entrenar_unico as eu

    def correr(carpeta, alterar):
        datos = tmp_path / f"d{carpeta}"
        eu.escribir_cache_de_prueba(datos, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
        if alterar:
            for nombre, cols in (("manifiesto_unne.csv", ["y_region"]), ("manifiesto_vetxray.csv", ["y_triaje", *COLUMNAS_HALLAZGO])):
                m = pd.read_csv(datos / nombre, dtype={"grupo": str, "archivo": str})
                v = m.rol == "validacion"
                for c in cols:
                    m.loc[v, c] = 1 - m.loc[v, c]
                m.to_csv(datos / nombre, index=False)
        assert eu.main(["--manifiestos", str(datos), "--carpeta-resultados", str(tmp_path / f"r{carpeta}"), "--mlflow", "no", "--base", "mini",
                        "--cabezas", "0+1+2", "--epocas", "3", "--batch", "8", "--variaciones-aspecto", "no"]) == 0
        import json
        return json.loads((tmp_path / f"r{carpeta}" / "resultados_42.json").read_text(encoding="utf-8"))

    a, b = correr("a", False), correr("b", True)
    assert a["mejor_epoca"] == b["mejor_epoca"] and a["historial"] == b["historial"]
    assert a["metricas"] != b["metricas"]                      # lo unico que cambia es la medicion sobre la validacion


def test_el_entrenador_calcula_la_t5_externa_solo_si_se_le_da_el_archivo(tmp_path):
    pytest.importorskip("torch")
    import argparse
    import json

    sys.path.insert(0, str(RAIZ / "scripts"))
    import entrenar_unico as eu

    datos = tmp_path / "d"
    eu.escribir_cache_de_prueba(datos, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    unne = pd.read_csv(datos / "manifiesto_unne.csv", dtype={"archivo": str, "grupo": str}).head(30)
    ext = tmp_path / "ext.csv"
    pd.DataFrame({"stem": list(unne.archivo) + ["no_esta"], "grupo": list(unne.grupo) + ["z" * 16],
                  "y_nosano": [i % 2 for i in range(31)]}).to_csv(ext, index=False)
    base = ["--manifiestos", str(datos), "--mlflow", "no", "--base", "mini", "--cabezas", "1", "--epocas", "1", "--batch", "8"]
    assert eu.main([*base, "--carpeta-resultados", str(tmp_path / "con"), "--etiquetas-externas", str(ext)]) == 0
    assert eu.main([*base, "--carpeta-resultados", str(tmp_path / "sin")]) == 0
    con = json.loads((tmp_path / "con" / "resultados_42.json").read_text(encoding="utf-8"))
    sin = json.loads((tmp_path / "sin" / "resultados_42.json").read_text(encoding="utf-8"))
    assert con["tablas"]["T5"]["exploratoria"] is True and con["tablas"]["T5"]["n"] == 30 and con["tablas"]["T5"]["sin_imagen"] == 1
    assert "T5" not in sin["tablas"] and "auc_unne_externa" in con["metricas"]["1"] and "auc_unne_externa" not in sin["metricas"]["1"]
