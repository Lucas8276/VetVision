"""Variante `png16` (spec 010, FR-025, SC-012): solo cambia el lector de imagen. Datos sinteticos."""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from src.imagen_comun import construir_cache, leer_png16, ruta_cache  # noqa: E402
from tests.test_unico_manifiesto import _origen_sintetico  # noqa: E402


def _escena(alto=120, ancho=90):
    y, x = np.mgrid[0:alto, 0:ancho]
    base = (x * 3 + (y // 8) * 40 + 100 * (x < 20)).astype(np.float32)
    return base


def _par(tmp_path, stem="E001", rot=1, volteo=True, bits16=True):
    """jpg guia (orientacion correcta, 8 bits, mas chico) + png16 rotado/volteado y mas grande (la alineacion debe deshacerlo)."""
    esc = _escena()
    guia = cv2.resize(((esc - esc.min()) / (esc.max() - esc.min()) * 255).astype(np.uint8), (45, 60), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(tmp_path / f"{stem}.jpg"), guia)
    grande = np.rot90(esc, rot)
    grande = grande[:, ::-1] if volteo else grande
    png = (grande * 20).astype(np.uint16) if bits16 else grande.astype(np.uint8)
    assert cv2.imwrite(str(tmp_path / f"{stem}.png"), np.ascontiguousarray(png))
    return tmp_path / f"{stem}.jpg", guia


def test_leer_png16_alinea_con_la_guia_y_pasa_a_8_bits(tmp_path):
    jpg, guia = _par(tmp_path)
    img = leer_png16(jpg)
    assert img.dtype == np.uint8 and img.ndim == 2 and max(img.shape) <= 454
    chica = cv2.resize(img, (guia.shape[1], guia.shape[0]), interpolation=cv2.INTER_AREA).astype(np.float32)
    assert np.corrcoef(chica.ravel(), guia.astype(np.float32).ravel())[0, 1] > 0.9


def test_el_png_puede_estar_en_otra_carpeta(tmp_path):
    jpg, _ = _par(tmp_path)
    otra = tmp_path / "png"
    otra.mkdir()
    (tmp_path / "E001.png").rename(otra / "E001.png")
    assert leer_png16(jpg, png_dir=otra).dtype == np.uint8


def test_un_png_no_procesable_falla_con_un_error_claro(tmp_path):
    jpg, _ = _par(tmp_path)
    (tmp_path / "E001.png").write_bytes(b"no es un png")
    with pytest.raises(ValueError, match="png"):
        leer_png16(jpg)
    (tmp_path / "E001.png").unlink()
    with pytest.raises(ValueError, match="png"):
        leer_png16(jpg)


def test_construir_cache_png16_usa_png_para_la_unne_y_jpg_para_el_resto(tmp_path):
    jpg, _ = _par(tmp_path)
    otro = tmp_path / "vx.jpg"
    cv2.imwrite(str(otro), np.random.default_rng(0).integers(0, 256, (60, 50), dtype=np.uint8))
    X = construir_cache([jpg, otro], "png16", "ig1", workers=2, es_unne=[True, False])
    assert X.shape == (2, 512, 512) and X.dtype == np.uint8
    Y = construir_cache([jpg, otro], "jpg454", "ig1", workers=2)
    assert not np.array_equal(X[0], Y[0]) and np.array_equal(X[1], Y[1])


def _armar(origen, png_dir):
    from preparar_manifiestos import armar

    unne_dir, particion, vxjpg = origen
    return armar(unne_dir, particion, vxjpg, n_mezcla=10, cuota_fuji=4, png_dir=png_dir)


def test_un_png_no_procesable_se_cuenta_y_se_excluye_de_las_dos_variantes(tmp_path):
    origen = _origen_sintetico(tmp_path)
    unne_dir = origen[0]
    png_dir = tmp_path / "png"
    png_dir.mkdir()
    for jpg in sorted(unne_dir.glob("*.jpg")):
        _par_png = cv2.imread(str(jpg), cv2.IMREAD_GRAYSCALE).astype(np.uint16) * 20
        cv2.imwrite(str(png_dir / f"{jpg.stem}.png"), _par_png)
    (png_dir / "E000.png").write_bytes(b"corrupto")
    (png_dir / "E001.png").unlink()
    u, v, ru, rv, informe = _armar(origen, png_dir)
    assert informe["unne"]["png_no_procesables"] == 2
    assert "E000" not in set(u["archivo"]) and "E001" not in set(u["archivo"])
    sin = _armar(origen, None)[4]
    assert "png_no_procesables" not in sin["unne"]


def test_la_variante_no_cambia_particion_ni_etiquetas_pero_si_el_grupo_de_semillas(tmp_path):
    from src.seguimiento import grupo_semillas

    origen = _origen_sintetico(tmp_path)
    u1, v1, *_, i1 = _armar(origen, None)
    u2, v2, *_, i2 = _armar(origen, None)
    assert u1.equals(u2) and v1.equals(v2) and i1["unne"]["huellas"] == i2["unne"]["huellas"]
    g = lambda var: grupo_semillas(0, "entrenar_unico.py", "n", "unne", "h" * 12, {"semilla": 42}, {"variante_imagen": var})
    assert g("jpg454") != g("png16") and g("png16") == g("png16")


def test_el_entrenador_acepta_png16_con_la_misma_particion(tmp_path):
    import argparse

    import entrenar_unico as eu

    carpeta = tmp_path / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="png16", procesamiento="ig1"))
    assert ruta_cache(carpeta, "png16", "ig1").exists()
    assert eu.main(["--manifiestos", str(carpeta), "--variante-imagen", "png16", "--carpeta-resultados", str(tmp_path / "r"), "--mlflow", "no",
                    "--base", "mini", "--cabezas", "0", "--epocas", "1", "--batch", "8"]) == 0
    import json

    r = json.loads((tmp_path / "r" / "resultados_42.json").read_text(encoding="utf-8"))
    assert r["variante_imagen"] == "png16"
