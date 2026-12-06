"""Particion de tres vias y seleccion de las placas de VetXRay (spec 010, SC-010). Datos ficticios."""
import numpy as np
import pytest

from src.particion import particion_por_grupos
from src.particion_unico import (grupos_compartidos, huellas, particion_tres_vias_unne, particion_tres_vias_vetxray,
                                 seleccionar_mezcla)
from tests.ayudas_unico import unne_crudo, vetxray_crudo


def test_unne_sin_pacientes_compartidos_y_solo_perros():
    crudo = unne_crudo()
    d, info = particion_tres_vias_unne(crudo)
    assert set(d.especie) == {"perro"}
    assert grupos_compartidos(d) == 0
    assert info["excluidas_no_perro"] == int((crudo.especie != "perro").sum())
    assert {"entrenamiento", "ajuste", "validacion"} == set(d.rol)


def test_unne_la_validacion_de_perros_es_un_subconjunto_exacto_de_la_oficial():
    crudo = unne_crudo()
    _, idx_val = particion_por_grupos(list(crudo.y_region), list(crudo.grupo), val_split=0.2, seed=42)
    oficial_perros = {a for a, e in zip(crudo.archivo.iloc[idx_val], crudo.especie.iloc[idx_val]) if e == "perro"}
    d, _ = particion_tres_vias_unne(crudo)
    assert set(d.loc[d.rol == "validacion", "archivo"]) == oficial_perros


def test_unne_el_ajuste_es_el_10_por_ciento_de_los_pacientes_de_entrenamiento_y_es_determinista():
    d, _ = particion_tres_vias_unne(unne_crudo())
    pac_entren = d.loc[d.rol != "validacion", "grupo"].nunique()
    pac_ajuste = d.loc[d.rol == "ajuste", "grupo"].nunique()
    assert pac_ajuste == max(1, round(0.1 * pac_entren))
    otra, _ = particion_tres_vias_unne(unne_crudo())
    assert list(d.rol) == list(otra.rol)


def test_vetxray_validacion_es_el_pliegue_0_y_ajuste_el_10_por_ciento_del_resto():
    crudo = vetxray_crudo()
    d = particion_tres_vias_vetxray(crudo)
    assert set(d.loc[d.rol == "validacion", "archivo"]) == set(crudo.loc[crudo.fold == 0, "archivo"])
    assert grupos_compartidos(d) == 0
    resto = d.loc[d.rol != "validacion", "grupo"].nunique()
    assert d.loc[d.rol == "ajuste", "grupo"].nunique() == max(1, round(0.1 * resto))
    assert list(particion_tres_vias_vetxray(crudo).rol) == list(d.rol)


def _vx_con_entrenamiento(n_fuji, n_cares, seed=3):
    rng = np.random.default_rng(seed)
    base = vetxray_crudo(n_pacientes=10, seed=seed).iloc[:1]
    filas = []
    for i in range(n_fuji + n_cares):
        f = base.iloc[0].copy()
        f["archivo"], f["fuente"], f["rol"] = f"M{i}", "vx_fuji" if i < n_fuji else "vx_carestream8", "entrenamiento"
        f["proyeccion"] = str(rng.choice(["LL", "DV", "VD"], p=[0.5, 0.3, 0.2]))
        filas.append(f)
    d = base.iloc[0:0].copy()
    d = d.reindex(columns=base.columns)
    import pandas as pd
    d = pd.DataFrame(filas).reset_index(drop=True)
    d["y_region"] = np.nan
    return d


def test_mezcla_toma_todas_las_fuji_si_no_llegan_a_la_cuota_y_completa_con_carestream():
    d = seleccionar_mezcla(_vx_con_entrenamiento(60, 400), n=200, cuota_fuji=100, semilla=0)
    sel = d[d.en_mezcla == 1]
    assert len(sel) == 200
    assert (sel.fuente == "vx_fuji").sum() == 60 and (sel.fuente == "vx_carestream8").sum() == 140
    assert (sel.y_region == 1).all() and d.loc[d.en_mezcla == 0, "y_region"].isna().all()
    assert d.attrs["mezcla"]["n_vx_fuji"] == 60


def test_mezcla_respeta_la_cuota_cuando_hay_de_sobra_y_la_proporcion_de_proyecciones():
    base = _vx_con_entrenamiento(300, 600)
    d = seleccionar_mezcla(base, n=200, cuota_fuji=100, semilla=0)
    sel = d[d.en_mezcla == 1]
    assert (sel.fuente == "vx_fuji").sum() == 100 and (sel.fuente == "vx_carestream8").sum() == 100
    for fuente in ("vx_fuji", "vx_carestream8"):
        natural = base[base.fuente == fuente].proyeccion.value_counts(normalize=True)
        elegido = sel[sel.fuente == fuente].proyeccion.value_counts(normalize=True)
        for p in natural.index:
            assert abs(natural[p] - elegido.get(p, 0.0)) < 0.08


def test_mezcla_reproducible_y_distinta_con_otra_semilla():
    base = _vx_con_entrenamiento(300, 600)
    a = seleccionar_mezcla(base, n=200, cuota_fuji=100, semilla=0)
    b = seleccionar_mezcla(base, n=200, cuota_fuji=100, semilla=0)
    c = seleccionar_mezcla(base, n=200, cuota_fuji=100, semilla=5)
    assert list(a.en_mezcla) == list(b.en_mezcla)
    assert list(a.en_mezcla) != list(c.en_mezcla)


def test_mezcla_ignora_carestream_12_bits_y_lo_que_no_es_entrenamiento():
    base = _vx_con_entrenamiento(50, 50)
    base.loc[:9, "fuente"] = "vx_carestream12"
    base.loc[10:19, "rol"] = "validacion"
    sel = seleccionar_mezcla(base, n=80, cuota_fuji=40).query("en_mezcla == 1")
    assert not set(sel.fuente) & {"vx_carestream12"} and set(sel.rol) == {"entrenamiento"}


def test_huellas_de_12_caracteres_estables_y_sensibles_al_rol():
    d, _ = particion_tres_vias_unne(unne_crudo())
    h = huellas(d)
    assert set(h) == {"huella_entrenamiento", "huella_ajuste", "huella_validacion"}
    assert all(len(v) == 12 for v in h.values())
    assert huellas(d.sample(frac=1, random_state=0)) == h
    d2 = d.copy()
    g = d2.loc[d2.rol == "entrenamiento", "grupo"].iloc[0]
    d2.loc[d2.grupo == g, "rol"] = "ajuste"
    assert huellas(d2)["huella_ajuste"] != h["huella_ajuste"]
