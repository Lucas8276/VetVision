"""Medición de la puerta por fuente (scripts/medir_puerta_por_fuente.py): funciones puras. Datos sintéticos."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import medir_puerta_por_fuente as mp  # noqa: E402


class _DS(dict):
    """Imita lo mínimo de un dataset de pydicom: .get(clave, defecto)."""


def test_wilson_contiene_la_proporcion_y_se_ajusta_con_n():
    lo, hi = mp.wilson(282, 300)
    assert lo < 282 / 300 < hi
    assert 0.90 < lo < 0.93 and 0.95 < hi < 0.97          # ~94 % con 300 imágenes
    lo2, hi2 = mp.wilson(2820, 3000)
    assert (hi2 - lo2) < (hi - lo)                       # más imágenes, intervalo más angosto


def test_wilson_casos_borde():
    assert mp.wilson(0, 0) == (0.0, 0.0)
    lo, hi = mp.wilson(0, 50)
    assert lo == 0.0 and 0 < hi < 0.1
    lo, hi = mp.wilson(50, 50)
    assert hi == 1.0 and 0.9 < lo < 1.0


def test_fuente_tecnica_por_fabricante_y_formato():
    fuji = _DS(Manufacturer="FUJI PHOTO FILM Co., ltd.", BitsStored=14, PhotometricInterpretation="MONOCHROME1")
    carestream = _DS(Manufacturer="Carestream Health, Inc.", BitsStored=8, PhotometricInterpretation="MONOCHROME2")
    otra = _DS(Manufacturer="Otra Marca", BitsStored=12, PhotometricInterpretation="MONOCHROME2")

    assert mp.fuente_tecnica(fuji) == ("Fuji", "14b/MONOCHROME1")
    assert mp.fuente_tecnica(carestream) == ("Carestream", "8b/MONOCHROME2")
    assert mp.fuente_tecnica(otra)[0] == "Otra"
    assert mp.fuente_tecnica(_DS())[0] == "Otra"        # sin datos: no rompe
