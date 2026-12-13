"""Confianza por fuente con las mismas imagenes en dos modelos (spec 010, FR-032). Modelos falsos, datos ficticios."""
import numpy as np
import pytest

from src.confianza import comparar, grupos_de_confianza, resumen_por_grupo
from tests.ayudas_unico import manifiestos_listos


def _M():
    import pandas as pd

    u, v = manifiestos_listos()
    return pd.concat([u[u.rol == "validacion"], v[v.rol == "validacion"]], ignore_index=True)


def test_los_cuatro_grupos():
    M = _M()
    assert set(grupos_de_confianza(M)) == {"unne_torax", "unne_no_torax", "vx_fuji", "vx_carestream8"}


def test_las_mismas_placas_pasan_por_los_dos_modelos():
    M = _M()
    vistos = {}

    def falso(nombre, valor):
        def f(idx):
            vistos[nombre] = idx
            return np.full(len(idx), valor)
        return f

    r = comparar(M, np.arange(len(M)), {"c4": falso("c4", 0.95), "unico": falso("unico", 0.6)})
    assert np.array_equal(vistos["c4"], vistos["unico"]) and len(vistos["c4"]) == len(M)
    assert set(r) == {"c4", "unico"}


def test_mediana_y_fracciones_por_grupo():
    p = np.array([0.99, 0.95, 0.8, 0.55, 0.05, 0.4])
    r = resumen_por_grupo(p, ["vx_fuji"] * 6)
    f = r["vx_fuji"]
    assert f["n"] == 6 and f["frac_conf_090"] == pytest.approx(3 / 6) and f["frac_conf_070"] == pytest.approx(4 / 6)
    assert f["mediana_confianza"] == pytest.approx(np.median([0.99, 0.95, 0.8, 0.55, 0.95, 0.6]))
    assert f["aceptacion_torax"] == pytest.approx(4 / 6) and "ece" not in f


def test_el_ece_solo_aparece_en_la_unne():
    M = _M()
    r = comparar(M, np.arange(len(M)), {"m": lambda idx: np.full(len(idx), 0.8)})["m"]
    assert "ece" in r["unne_torax"] and "ece" in r["unne_no_torax"] and "ece" not in r["vx_fuji"]


def test_un_modelo_que_falla_se_informa_y_no_bloquea():
    M = _M()

    def roto(idx):
        raise RuntimeError("peso corrupto")

    r = comparar(M, np.arange(len(M)), {"roto": roto, "ok": lambda idx: np.full(len(idx), 0.9)})
    assert "error" in r["roto"] and "n" in r["ok"]["vx_fuji"]
