"""Manifiesto del modelo unico (spec 010, data-model.md). Datos ficticios (SINT...)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from src.manifiesto import (COLUMNAS, COLUMNAS_HALLAZGO, HALLAZGOS, a_manifiesto_final, fuente_vetxray, hallazgos_desde_tag,
                            leer_manifiesto, mascaras, proyeccion_normalizada, validar_manifiesto)
from tests.ayudas_unico import manifiestos_listos


def test_los_seis_hallazgos_de_la_spec():
    assert HALLAZGOS == ("cardiomegaly", "alveolar_pattern", "bronchial_pattern", "pleural_effusion", "mass",
                         "interstitial_pattern")
    assert COLUMNAS_HALLAZGO == tuple(f"y_hallazgo_{h}" for h in HALLAZGOS)


def test_manifiestos_validos_pasan():
    unne, vx = manifiestos_listos()
    validar_manifiesto(unne)
    validar_manifiesto(vx)
    assert list(unne.columns) == list(COLUMNAS)


def test_un_paciente_con_dos_roles_se_rechaza():
    unne, _ = manifiestos_listos()
    g = unne.loc[unne.rol == "entrenamiento", "grupo"].iloc[0]
    unne.loc[unne.index[unne.grupo == g][0], "rol"] = "validacion"
    with pytest.raises(ValueError, match="mas de un rol"):
        validar_manifiesto(unne)


def test_la_unne_no_puede_llevar_etiquetas_de_triaje_ni_hallazgos():
    unne, _ = manifiestos_listos()
    unne.loc[0, "y_triaje"] = 1
    with pytest.raises(ValueError, match="FR-027"):
        validar_manifiesto(unne)
    unne, _ = manifiestos_listos()
    unne.loc[0, COLUMNAS_HALLAZGO[0]] = 0
    with pytest.raises(ValueError, match="FR-027"):
        validar_manifiesto(unne)


def test_en_mezcla_solo_vetxray_entrenamiento_con_region_torax():
    _, vx = manifiestos_listos()
    i = vx.index[(vx.en_mezcla == 1)][0]
    vx.loc[i, "rol"] = "validacion"
    with pytest.raises(ValueError, match="en_mezcla=1"):
        validar_manifiesto(vx)


def test_vetxray_sin_mezcla_no_lleva_region():
    _, vx = manifiestos_listos()
    i = vx.index[(vx.en_mezcla == 0)][0]
    vx.loc[i, "y_region"] = 1
    with pytest.raises(ValueError, match="y_region"):
        validar_manifiesto(vx)


def test_fuentes_gatos_y_roles_invalidos_se_rechazan():
    unne, vx = manifiestos_listos()
    vx.loc[0, "fuente"] = "vx_carestream12"
    with pytest.raises(ValueError, match="fuente"):
        validar_manifiesto(vx)
    unne.loc[0, "especie"] = "gato"
    with pytest.raises(ValueError, match="perros"):
        validar_manifiesto(unne)
    unne, _ = manifiestos_listos()
    unne.loc[0, "rol"] = "prueba"
    with pytest.raises(ValueError, match="rol"):
        validar_manifiesto(unne)


def test_etiquetas_solo_cero_uno_o_vacio():
    _, vx = manifiestos_listos()
    vx.loc[0, "y_triaje"] = 2
    with pytest.raises(ValueError, match="y_triaje"):
        validar_manifiesto(vx)


def test_mascaras_derivadas_de_las_etiquetas_no_vacias():
    unne, vx = manifiestos_listos()
    mu, mv = mascaras(unne), mascaras(vx)
    assert mu["region"].all() and not mu["triaje"].any() and not mu["hallazgos"].any()
    assert (mv["region"] == (vx.en_mezcla == 1).to_numpy()).all()
    assert mv["triaje"].all() and mv["hallazgos"].all()


def test_lectura_desde_csv_valida(tmp_path):
    unne, _ = manifiestos_listos()
    ruta = tmp_path / "manifiesto_unne.csv"
    unne.to_csv(ruta, index=False)
    assert len(leer_manifiesto(ruta)) == len(unne)
    unne.drop(columns=["rol"]).to_csv(ruta, index=False)
    with pytest.raises(ValueError, match="faltan columnas"):
        leer_manifiesto(ruta)


def test_hallazgos_desde_tag():
    sano = hallazgos_desde_tag("no_finding")
    assert sano["y_triaje"] == 0 and all(sano[c] == 0 for c in COLUMNAS_HALLAZGO)
    r = hallazgos_desde_tag("cardiomegaly|pleural_effusion")
    assert r["y_triaje"] == 1 and r["y_hallazgo_cardiomegaly"] == 1 and r["y_hallazgo_pleural_effusion"] == 1
    assert r["y_hallazgo_mass"] == 0
    # solo otros hallazgos (fuera de los seis): cuenta como NO sano, con los seis hallazgos en 0
    otro = hallazgos_desde_tag("pneumothorax")
    assert otro["y_triaje"] == 1 and all(otro[c] == 0 for c in COLUMNAS_HALLAZGO)


@pytest.mark.parametrize("tag", ["exclude", "", None, float("nan"), "no_finding|cardiomegaly"])
def test_placas_sin_anotacion_o_ambiguas_se_descartan(tag):
    assert hallazgos_desde_tag(tag) is None


def test_fuente_y_proyeccion():
    assert fuente_vetxray("14b/MONOCHROME2") == "vx_fuji"
    assert fuente_vetxray("8b/MONOCHROME2") == "vx_carestream8"
    assert fuente_vetxray("12b/MONOCHROME1") == "vx_carestream12"
    assert fuente_vetxray("?") is None
    assert [proyeccion_normalizada(x) for x in ("LL", "ll", "DV", "VD", "oblicua")] == ["LL", "LL", "DV", "VD", "otra"]
    assert proyeccion_normalizada("LAT") == "LL" and proyeccion_normalizada(None) == "otra"


def test_a_manifiesto_final_completa_columnas():
    d = a_manifiesto_final(pd.DataFrame({"archivo": ["a"], "grupo": ["x" * 16]}))
    assert list(d.columns) == list(COLUMNAS) and d.loc[0, "en_mezcla"] == 0


# ---------- armado de punta a punta con datos de origen sinteticos (scripts/preparar_manifiestos.py) ----------
def _origen_sintetico(tmp_path, n_unne=30, n_vx=40):
    import cv2
    import numpy as np

    unne = tmp_path / "unne"
    unne.mkdir()
    rng = np.random.default_rng(0)
    for i in range(n_unne):
        especie = "FELINO" if i % 7 == 0 else "CANINO"
        region = ["CHEST", "ABDOMEN", "CHEST"][i % 3]
        pid = f"SINT{i // 2:04d}"
        (unne / f"E{i:03d}.txt").write_text(
            f"ID del paciente: {pid}\nNombre del menú de exposición: {region} {especie} LL\nRegión anatómica: {region}\n",
            encoding="utf-8")
        cv2.imwrite(str(unne / f"E{i:03d}.jpg"), rng.integers(0, 256, (60, 50), dtype=np.uint8))
    vxjpg = tmp_path / "vx"
    vxjpg.mkdir()
    filas = []
    for i in range(n_vx):
        fuente = "14b/MONOCHROME2" if i % 3 == 0 else "8b/MONOCHROME2"
        if i == 5:
            fuente = "12b/MONOCHROME1"
        tag = "no_finding" if i % 4 == 0 else "cardiomegaly|mass" if i % 4 == 1 else "pneumothorax"
        if i == 7:
            tag = "exclude"
        filas.append({"FileName": f"V{i:03d}.dcm", "PatientID": f"SINT{1000 + i // 2}", "sano": int(tag == "no_finding"),
                      "specie": "Cat" if i == 9 else "Dog", "Projection": "LL" if i % 2 else "DV", "fuente": fuente, "TAG": tag,
                      "fold": (i // 2) % 5})
        if i != 11:
            cv2.imwrite(str(vxjpg / f"V{i:03d}.jpg"), rng.integers(0, 256, (60, 50), dtype=np.uint8))
    pd.DataFrame(filas).to_csv(tmp_path / "particion.csv", index=False)
    return unne, tmp_path / "particion.csv", vxjpg


def test_el_armado_de_punta_a_punta_excluye_lo_que_corresponde_y_valida(tmp_path):
    from preparar_manifiestos import armar

    unne_dir, particion, vxjpg = _origen_sintetico(tmp_path)
    u, v, ru, rv, informe = armar(unne_dir, particion, vxjpg, n_mezcla=10, cuota_fuji=4)
    validar_manifiesto(u)
    validar_manifiesto(v)
    assert set(u.especie) == {"perro"} and informe["unne"]["excluidas_no_perro"] > 0
    d = informe["vetxray"]
    assert d["no_perro"] == 1 and d["sin_anotacion"] == 1 and d["carestream12"] == 1 and d["sin_jpg"] == 1
    assert len(ru) == len(u) and len(rv) == len(v)
    assert informe["mezcla_etapa0"]["n_vx_fuji"] <= 4 and v["en_mezcla"].sum() == sum(informe["mezcla_etapa0"][k] for k in ("n_vx_fuji", "n_vx_carestream"))
    assert not (u[["y_triaje", *COLUMNAS_HALLAZGO]].notna().any().any())
    assert (v.loc[v.archivo == "V000", "y_triaje"] == 0).all()          # no_finding = sano


def test_el_script_escribe_manifiestos_informe_y_cache_sin_identificadores(tmp_path):
    from preparar_manifiestos import main

    unne_dir, particion, vxjpg = _origen_sintetico(tmp_path)
    salida = tmp_path / "salida"
    assert main(["--unne-dir", str(unne_dir), "--particion-vetxray", str(particion), "--vetxray-jpg", str(vxjpg),
                 "--salida", str(salida), "--n-mezcla", "10", "--cuota-fuji", "4", "--cache", "--workers", "2"]) == 0
    u, v = leer_manifiesto(salida / "manifiesto_unne.csv"), leer_manifiesto(salida / "manifiesto_vetxray.csv")
    import numpy as np

    X = np.load(salida / "cache_jpg454_ig1.npy")
    assert X.shape == (len(u) + len(v), 512, 512)
    assert "SINT" not in (salida / "informe_manifiestos.json").read_text(encoding="utf-8")
    assert "SINT" not in (salida / "manifiesto_unne.csv").read_text(encoding="utf-8")
