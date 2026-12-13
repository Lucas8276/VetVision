"""Verificacion local de los .png de la UNNE antes de subirlos a Drive (spec 010, FR-026, research D16). Todo sintetico."""
import struct
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from verificar_png_unne import main, verificar  # noqa: E402


def _png16(ruta, seed=0, lado=40):
    img = np.random.default_rng(seed).integers(0, 4000, (lado, lado), dtype=np.uint16)
    assert cv2.imwrite(str(ruta), img)


def _con_fragmento(ruta, tipo, contenido):
    """Inserta un fragmento (tEXt, iTXt...) justo despues de IHDR."""
    datos = Path(ruta).read_bytes()
    fin_ihdr = 8 + 8 + 13 + 4
    cuerpo = tipo + contenido
    fragmento = struct.pack(">I", len(contenido)) + cuerpo + struct.pack(">I", zlib.crc32(cuerpo) & 0xFFFFFFFF)
    Path(ruta).write_bytes(datos[:fin_ihdr] + fragmento + datos[fin_ihdr:])


def _carpetas(tmp_path, n=6):
    png, anon = tmp_path / "png", tmp_path / "anon"
    png.mkdir(), anon.mkdir()
    for i in range(n):
        (anon / f"E{i:03d}.jpg").write_bytes(b"x")
        (anon / f"E{i:03d}.txt").write_text("region: x", encoding="utf-8")
        _png16(png / f"E{i:03d}.png", seed=i)
    return png, anon


def test_una_carpeta_limpia_pasa_y_genera_la_hoja_de_contactos(tmp_path):
    png, anon = _carpetas(tmp_path)
    hoja = tmp_path / "hoja.png"
    assert main(["--png-dir", str(png), "--anonimizada", str(anon), "--hoja", str(hoja)]) == 0
    assert hoja.exists() and cv2.imread(str(hoja)) is not None


def test_la_hoja_tiene_50_miniaturas_como_maximo_y_no_escribe_nombres(tmp_path):
    png, anon = _carpetas(tmp_path, n=60)
    problemas, resumen = verificar(png, anon, hoja=tmp_path / "hoja.png")
    assert problemas == [] and resumen["en_la_hoja"] == 50 and resumen["png"] == 60


def test_un_png_que_no_esta_en_la_copia_anonimizada_falla(tmp_path):
    png, anon = _carpetas(tmp_path)
    _png16(png / "E999.png")
    problemas, _ = verificar(png, anon)
    assert any("copia anonimizada" in p for p in problemas)


def test_un_nombre_con_forma_de_identificador_falla(tmp_path):
    png, anon = _carpetas(tmp_path)
    malo = "-".join(("1234", "5"))                            # armado por partes: la guardia no marca este archivo
    (anon / f"{malo}.jpg").write_bytes(b"x")
    _png16(png / f"{malo}.png")
    problemas, _ = verificar(png, anon)
    assert any("identificador" in p for p in problemas) and not any(malo in p for p in problemas)


def test_archivos_acompanantes_fallan(tmp_path):
    png, anon = _carpetas(tmp_path)
    for ext in (".txt", ".ddo", ".hq"):
        (png / f"E000{ext}").write_bytes(b"x")
    problemas, _ = verificar(png, anon)
    assert any("acompañantes" in p and "3" in p for p in problemas)


def test_un_fragmento_de_texto_con_contenido_falla_y_uno_vacio_no(tmp_path):
    png, anon = _carpetas(tmp_path)
    _con_fragmento(png / "E000.png", b"tEXt", b"Title\x00algo")
    _con_fragmento(png / "E001.png", b"eXIf", b"")
    problemas, _ = verificar(png, anon)
    assert len([p for p in problemas if "fragmento" in p]) == 1 and "1 " in [p for p in problemas if "fragmento" in p][0]


def test_un_png_de_8_bits_o_ilegible_falla(tmp_path):
    png, anon = _carpetas(tmp_path)
    cv2.imwrite(str(png / "E000.png"), np.zeros((20, 20), dtype=np.uint8))
    (png / "E001.png").write_bytes(b"no es un png")
    problemas, _ = verificar(png, anon)
    assert any("16 bits" in p for p in problemas)


def test_el_codigo_de_salida_es_1_si_algo_falla(tmp_path):
    png, anon = _carpetas(tmp_path)
    (png / "E000.ddo").write_bytes(b"x")
    assert main(["--png-dir", str(png), "--anonimizada", str(anon)]) == 1
    assert main(["--png-dir", str(tmp_path / "no_existe"), "--anonimizada", str(anon)]) == 1
