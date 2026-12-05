"""Análisis agregado de datasets (scripts/analizar_datasets.py). Datos ficticios y sintéticos."""
import json
import struct
import sys
from pathlib import Path

import pandas as pd
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import analizar_datasets as ad  # noqa: E402


def _elem(group, elem, vr, value: bytes) -> bytes:
    return struct.pack("<HH", group, elem) + vr.encode("ascii") + struct.pack("<I", len(value)) + value


def _ddo(pid, region, menu, fecha="20230411"):
    return (
        _elem(0x0010, 0x0020, "LO", pid.encode())
        + _elem(0x0010, 0x0010, "PN", b"PACIENTE^PRUEBA")
        + _elem(0x0008, 0x0022, "DA", fecha.encode())
        + _elem(0x0018, 0x0015, "CS", region.encode())
        + _elem(0x0018, 0x1400, "LO", menu.encode())
        + _elem(0x0008, 0x0060, "CS", b"CR")
    )


def _carpeta_unne(tmp_path):
    estudios = [
        ("FCR1", "0000-1", "CHEST", "TORAX LAT CANINO", True),
        ("FCR2", "0000-1", "CHEST", "TORAX VD/DV FELINO", True),
        ("FCR3", "ID-FICTICIO-B", "PELVIS", "PELVIS VD CANINO", True),
        ("FCR4", "ID-FICTICIO-C", "HEAD", "CRANEO VD/DV CANINO", False),  # sin jpg
    ]
    for nombre, pid, region, menu, con_jpg in estudios:
        (tmp_path / f"{nombre}.ddo").write_bytes(_ddo(pid, region, menu))
        if con_jpg:
            Image.new("L", (300, 400)).save(tmp_path / f"{nombre}.jpg")
    return tmp_path


def test_unne_cuenta_regiones_etiquetas_y_jpg(tmp_path):
    u = ad.analizar_unne(_carpeta_unne(tmp_path))

    assert u["ddo_leidos"] == 4 and u["estudios_con_jpg"] == 3 and u["estudios_sin_jpg"] == 1
    assert u["region"] == {"TORAX": 2, "PELVIS": 1, "CRANEO": 1}
    assert u["etiqueta_binaria"] == {"TORAX": 2, "NO_TORAX": 2}
    assert u["etiqueta_binaria_usable_con_jpg"] == {"TORAX": 2, "NO_TORAX": 1}  # el de CRANEO no tiene jpg
    assert u["pacientes_distintos"] == 3
    assert u["especie"] == {"CANINO": 3, "FELINO": 1}
    assert u["lado_min_jpg"]["min"] == 300


def test_unne_informe_y_json_no_contienen_identificadores(tmp_path):
    u = ad.analizar_unne(_carpeta_unne(tmp_path))
    texto = ad.informe_unne(u)
    u.pop("_filas")
    salida = texto + json.dumps(u, ensure_ascii=False, default=str)

    for secreto in ("0000-1", "ID-FICTICIO-B", "ID-FICTICIO-C", "PACIENTE", "FCR1"):
        assert secreto not in salida


def test_vetxray_cascada_y_conteos(tmp_path):
    hoja = pd.DataFrame([
        {"FileName": "a.dcm", "breed": "x", "specie": "Dog", "Projection": "LL", "Quality": "correct", "TAG": "no_finding"},
        {"FileName": "b.dcm", "breed": "x", "specie": "Dog", "Projection": "DV", "Quality": "correct", "TAG": "cardiomegaly"},
        {"FileName": "c.dcm", "breed": "y", "specie": "Cat", "Projection": "LL", "Quality": "exclude", "TAG": "no_finding"},
        {"FileName": "d.dcm", "breed": "y", "specie": "Cat", "Projection": "VD", "Quality": "correct", "TAG": "exclude"},
    ])
    folds = pd.DataFrame({"FileName": ["a.dcm", "b.dcm", "c.dcm", "d.dcm"], "PatientID": [1, 1, 2, 3]})
    hoja.to_csv(tmp_path / "hoja.csv", index=False)
    folds.to_csv(tmp_path / "folds.csv", index=False)

    v = ad.analizar_vetxray(tmp_path / "hoja.csv", tmp_path / "folds.csv")

    assert v["imagenes"] == 4 and v["pacientes"] == 3
    assert v["especie"] == {"Dog": 2, "Cat": 2}
    assert v["cascada_descartes"]["calidad_exclude"] == 1
    assert v["cascada_descartes"]["sin_anotacion_lesion_tag_exclude"] == 1
    assert v["cascada_descartes"]["imagenes_finales"] == 2
    assert v["finales_por_especie"]["Dog"] == {"imagenes": 2, "sano": 1, "no_sano": 1}


def test_formato_es_ar():
    assert ad.m(12345) == "12.345"
    assert ad.pct(1, 8) == "12,5 %"
    assert ad.pct(1, 0) == "-"
