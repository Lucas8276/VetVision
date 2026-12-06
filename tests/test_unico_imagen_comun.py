"""Procesamiento comun entre fuentes y lectores de variante (spec 010, D3 y D4). Imagenes sinteticas."""
import cv2
import numpy as np
import pytest

from src.imagen_comun import (VERSIONES, a_512, construir_cache, leer_jpg454, leer_png16, preparar, procesar_comun,
                              ruta_cache)
from src.preprocessing import normalizar_jpg_veterinario


def _img(alto=700, ancho=520, seed=0):
    return np.random.default_rng(seed).integers(0, 256, (alto, ancho), dtype=np.uint8)


def test_ig1_es_determinista_y_deja_el_lado_mayor_en_454():
    img = _img()
    a, b = procesar_comun(img, "ig1"), procesar_comun(img, "ig1")
    assert np.array_equal(a, b) and a.dtype == np.uint8 and a.ndim == 2
    assert max(a.shape) == 454 and a.shape == (454, round(520 * 454 / 700))


def test_si_ya_mide_454_no_se_reescala_y_el_percentil_estira_el_rango():
    base = np.random.default_rng(1).integers(80, 120, (454, 300), dtype=np.uint8)
    out = procesar_comun(base, "ig1")
    assert out.shape == base.shape
    assert out.max() - out.min() > 200            # el estiramiento por percentiles 1 a 99 reparte el rango


def test_version_desconocida_o_entrada_invalida_fallan():
    with pytest.raises(ValueError, match="desconocida"):
        procesar_comun(_img(), "ig9")
    with pytest.raises(ValueError, match="uint8"):
        procesar_comun(_img().astype(np.float32), "ig1")
    assert "ig1" in VERSIONES


def test_jpg454_sin_igualar_coincide_con_el_preprocesado_de_siempre(tmp_path):
    ruta = tmp_path / "x.jpg"
    cv2.imwrite(str(ruta), _img(454, 380))
    assert np.array_equal(preparar(leer_jpg454(ruta), version=None), normalizar_jpg_veterinario(ruta))
    assert np.array_equal(a_512(leer_jpg454(ruta)), normalizar_jpg_veterinario(ruta))
    assert preparar(leer_jpg454(ruta), "ig1").shape == (512, 512)


def test_ruta_de_cache_incluye_variante_y_procesamiento(tmp_path):
    assert ruta_cache(tmp_path, "jpg454", "ig1").name == "cache_jpg454_ig1.npy"
    assert ruta_cache(tmp_path, "jpg454", None).name == "cache_jpg454_sin_igualar.npy"
    assert ruta_cache(tmp_path, "png16", "ig1") != ruta_cache(tmp_path, "jpg454", "ig1")
    with pytest.raises(ValueError):
        ruta_cache(tmp_path, "tif", "ig1")


def test_png16_sin_archivos_falla_con_un_error_claro():
    with pytest.raises(ValueError, match="png"):
        leer_png16("x.jpg")


def test_construir_cache_devuelve_n_512_512_uint8(tmp_path):
    rutas = []
    for i in range(3):
        r = tmp_path / f"{i}.jpg"
        cv2.imwrite(str(r), _img(300 + i * 10, 200, seed=i))
        rutas.append(r)
    X = construir_cache(rutas, "jpg454", "ig1", workers=2)
    assert X.shape == (3, 512, 512) and X.dtype == np.uint8
    assert np.array_equal(X[0], preparar(leer_jpg454(rutas[0]), "ig1"))
