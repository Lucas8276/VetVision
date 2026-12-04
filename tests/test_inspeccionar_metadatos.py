"""Inspector de metadatos (scripts/inspeccionar_metadatos.py): no debe mostrar datos personales.

Todo con datos ficticios. La regresión que cubre: sin pydicom, los tags del .ddo quedaban sin
nombre y la lista de campos sensibles (que se decidía por nombre) salía vacía, así que el nombre
y el ID del paciente se imprimían en claro aunque el script prometía ocultarlos.
"""
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import inspeccionar_metadatos as insp  # noqa: E402

NOMBRE = "PACIENTE^PRUEBA"
ID = "0000-1"
INSTITUCION = "INSTITUCION FICTICIA"
FECHA = "20180411"


def _elemento(group, elem, vr, value: bytes) -> bytes:
    return struct.pack("<HH", group, elem) + vr.encode("ascii") + struct.pack("<I", len(value)) + value


@pytest.fixture
def ddo(tmp_path):
    datos = (
        _elemento(0x0010, 0x0020, "LO", ID.encode())
        + _elemento(0x0010, 0x0010, "PN", NOMBRE.encode())
        + _elemento(0x0010, 0x0040, "CS", b"O")
        + _elemento(0x0008, 0x0022, "DA", FECHA.encode())
        + _elemento(0x0018, 0x0015, "CS", b"TORAX")
        + _elemento(0x0018, 0x1400, "LO", b"TORAX VD CANINO")
        + _elemento(0x0008, 0x0060, "CS", b"CR")
        + _elemento(0x0008, 0x0080, "LO", INSTITUCION.encode())
    )
    ruta = tmp_path / "FCR0.ddo"
    ruta.write_bytes(datos)
    return ruta


@pytest.fixture
def sin_pydicom(monkeypatch):
    """Simula un entorno sin pydicom: el import falla y no hay nombres de tags."""
    monkeypatch.setitem(sys.modules, "pydicom", None)
    monkeypatch.setitem(sys.modules, "pydicom.datadict", None)


def _todo_el_texto(resultado) -> str:
    return json.dumps(resultado, ensure_ascii=False)


def test_tag_sensible_por_numero():
    assert insp.tag_sensible(0x0010, 0x0010)      # nombre del paciente
    assert insp.tag_sensible(0x0010, 0x4000)      # cualquier tag del grupo Paciente
    assert insp.tag_sensible(0x0008, 0x0080)      # institución
    assert insp.tag_sensible(0x0008, 0x0022)      # fecha
    assert not insp.tag_sensible(0x0018, 0x0015)  # región anatómica: es lo que usa el modelo
    assert not insp.tag_sensible(0x0008, 0x0060)  # modalidad


def test_ddo_sin_pydicom_oculta_datos_personales(ddo, sin_pydicom):
    r = insp.ocultar_sensibles(insp.leer_ddo(ddo))
    texto = _todo_el_texto(r)

    for secreto in (NOMBRE, ID, INSTITUCION, FECHA):
        assert secreto not in texto
    assert r["sensibles"], "debe haber detectado campos sensibles aun sin pydicom"


def test_ddo_oculta_datos_personales_pero_conserva_lo_que_usa_el_modelo(ddo, sin_pydicom):
    r = insp.ocultar_sensibles(insp.leer_ddo(ddo))
    texto = _todo_el_texto(r)

    assert "TORAX" in texto            # región anatómica
    assert "TORAX VD CANINO" in texto  # menú de exposición
    assert r["resumen"]["Región (equipo)"] == "TORAX"


def test_cli_no_imprime_datos_personales_ni_los_guarda_en_el_json(ddo, sin_pydicom, tmp_path, monkeypatch, capsys):
    salida = tmp_path / "salida.json"
    monkeypatch.setattr(sys, "argv", ["inspeccionar_metadatos.py", str(ddo), "--json", str(salida)])
    insp.main()

    impreso = capsys.readouterr().out
    guardado = salida.read_text(encoding="utf-8")
    for secreto in (NOMBRE, ID, INSTITUCION, FECHA):
        assert secreto not in impreso
        assert secreto not in guardado
    assert "<oculto>" in impreso


def test_mostrar_sensibles_los_deja_a_la_vista(ddo, sin_pydicom, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["inspeccionar_metadatos.py", str(ddo), "--mostrar-sensibles"])
    insp.main()

    assert ID in capsys.readouterr().out


def test_txt_fcr_oculta_datos_personales(ddo, tmp_path):
    from src.ddo_parser import generar_txt_desde_ddo

    txt = tmp_path / "FCR0.txt"
    generar_txt_desde_ddo(ddo, txt)

    r = insp.ocultar_sensibles(insp.leer_txt_fcr(txt))
    texto = _todo_el_texto(r)

    assert "PACIENTE PRUEBA" not in texto  # el .txt reemplaza '^' por espacio
    assert ID not in texto
    assert INSTITUCION not in texto
    assert r["resumen"]["Región (normalizada)"]  # lo que usa el modelo sigue disponible
