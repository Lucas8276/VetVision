"""Partición por paciente de VetXRay (scripts/vetxray_particion.py). Datos ficticios."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from vetxray_particion import construir_tabla, particionar  # noqa: E402


def _datos(n_pac=60, por_pac=4):
    filas, folds, rep = [], [], []
    k = 0
    for p in range(n_pac):
        for j in range(por_pac):
            nombre = f"IM-{k:04d}.dcm"
            tag = "no_finding" if (p + j) % 2 == 0 else "bronchial|alveolar"
            filas.append({"FileName": nombre, "specie": "Dog", "breed": "x", "Projection": "LL", "Quality": "correct", "TAG": tag})
            folds.append({"FileName": nombre, "PatientID": p})
            rep.append({"FileName": nombre, "ok": 1, "filas": 1500, "columnas": 1500,
                        "bits": 8 if p % 3 else 14, "fotometria": "MONOCHROME2" if p % 3 else "MONOCHROME1"})
            k += 1
    return pd.DataFrame(filas), pd.DataFrame(folds), pd.DataFrame(rep)


def test_ningun_paciente_en_dos_folds():
    hoja, folds, rep = _datos()
    tabla, _ = construir_tabla(hoja, folds, rep)
    out = particionar(tabla, n_folds=5, semilla=1)
    assert out.groupby("PatientID").fold.nunique().max() == 1
    assert sorted(out.fold.unique()) == [0, 1, 2, 3, 4]


def test_id_combinado_une_a_sus_pacientes_en_un_solo_grupo():
    hoja, folds, rep = _datos(n_pac=60)
    folds["PatientID"] = folds.PatientID.astype(str)
    folds.loc[folds.PatientID == "3", "PatientID"] = "3/7"          # '3/7' junto a '3' y '7'
    tabla, _ = construir_tabla(hoja, folds, rep)
    out = particionar(tabla, n_folds=5, semilla=2)
    assert out.groupby("PatientID").fold.nunique().max() == 1
    assert len(set(out[out.PatientID.isin(["3", "7"])].PatientID)) == 1


def test_descartes_duplicados_exclude_diminutas_y_ambiguas():
    hoja, folds, rep = _datos(n_pac=10)
    hoja = pd.concat([hoja, hoja.iloc[[0]]], ignore_index=True)              # fila duplicada
    hoja.loc[1, "Quality"] = "exclude"
    rep.loc[2, "columnas"] = 5                                                 # imagen diminuta
    hoja.loc[3, "TAG"] = "no_finding|mass"                                     # ambigua
    tabla, d = construir_tabla(hoja, folds, rep)
    assert d["duplicadas_en_hoja"] == 1
    assert d["calidad_exclude"] == 1
    assert d["imagen_diminuta"] == 1
    assert d["etiqueta_ambigua_o_vacia"] == 1
    assert len(tabla) == 40 - 3
    assert set(tabla.sano) <= {0, 1}


def test_tag_exclude_no_es_no_sano_se_descarta_aunque_la_calidad_sea_buena():
    hoja, folds, rep = _datos(n_pac=10)
    hoja.loc[0, ["TAG", "Quality"]] = ["exclude", "positioning"]    # sin anotacion de lesiones, calidad no 'exclude'
    hoja.loc[1, ["TAG", "Quality"]] = ["exclude", "correct"]
    tabla, d = construir_tabla(hoja, folds, rep)
    assert d["sin_anotacion_lesion_tag_exclude"] == 2
    assert not tabla.FileName.isin(hoja.FileName[:2]).any()
    assert not tabla.TAG.eq("exclude").any()


def test_sano_solo_si_la_unica_etiqueta_es_no_finding():
    hoja, folds, rep = _datos(n_pac=4)
    tabla, _ = construir_tabla(hoja, folds, rep)
    esperado = (hoja.set_index("FileName").TAG == "no_finding").astype(int)
    assert (tabla.set_index("FileName").sano == esperado.loc[tabla.FileName]).all()
