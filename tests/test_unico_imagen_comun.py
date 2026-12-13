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


# ---------- escalera ig2 (tarea T034): se prueba solo si la prueba de fuente de ig1 da `insuficiente` ----------
IG2 = ("ig2a", "ig2b", "ig2c", "ig2d")


def _con_marco(alto=600, ancho=400, banda=40, seed=3):
    """Placa con una banda uniforme blanca alrededor de un interior con textura."""
    img = np.full((alto, ancho), 255, dtype=np.uint8)
    img[banda:-banda, banda:-banda] = np.random.default_rng(seed).integers(0, 200, (alto - 2 * banda, ancho - 2 * banda), dtype=np.uint8)
    return img


def test_ig1_no_cambia_y_las_versiones_ig2_son_conocidas_y_deterministas():
    assert set(VERSIONES["ig1"]) == {"lado", "p_bajo", "p_alto", "calidad_jpeg"}      # ig1 no recibio ningun paso nuevo
    img = _con_marco()
    for v in IG2:
        assert v in VERSIONES
        a, b = procesar_comun(img, v), procesar_comun(img, v)
        assert np.array_equal(a, b) and a.dtype == np.uint8 and a.ndim == 2 and max(a.shape) <= 454


def test_ig2a_recorta_la_banda_uniforme_y_ig1_no():
    from src.imagen_comun import recortar_bordes

    img = _con_marco()
    out = recortar_bordes(img)
    assert out.shape[0] < 600 - 2 * 40 and out.shape[1] < 400 - 2 * 40          # saco la banda y ademas el margen fijo
    assert out.std(axis=1)[0] > 3 and out.std(axis=0)[0] > 3                      # el borde que queda ya es tejido, no banda
    assert procesar_comun(img, "ig1").shape[1] / procesar_comun(img, "ig1").shape[0] == pytest.approx(400 / 600, abs=0.01)
    ig2a = procesar_comun(img, "ig2a")
    assert ig2a.shape[1] / ig2a.shape[0] < 400 / 600 - 0.03                       # la proporcion cambio: sin el marco queda mas angosta


def test_el_recorte_no_destruye_una_placa_sin_bordes_y_no_corta_mas_de_la_mitad():
    from src.imagen_comun import recortar_bordes

    uniforme = np.full((300, 300), 128, dtype=np.uint8)                          # todo es "banda": el tope lo frena
    assert recortar_bordes(uniforme).shape[0] >= 150 and recortar_bordes(uniforme).shape[1] >= 150
    textura = _img(300, 300, seed=5)
    assert recortar_bordes(textura).shape == (300 - 2 * round(0.04 * 300), 300 - 2 * round(0.04 * 300))


def test_ig2b_ecualiza_el_histograma_y_ig1_solo_lo_estira():
    sesgada = (np.random.default_rng(1).exponential(1.0, (454, 300)) * 30).clip(0, 255).astype(np.uint8)
    assert procesar_comun(sesgada, "ig2b").std() > procesar_comun(sesgada, "ig1").std() + 10
    assert procesar_comun(sesgada, "ig2b").std() > 65                              # una distribucion uniforme tiene desvio ~73,6


def test_ig2c_quita_detalle_fino_y_ig2d_deja_la_placa_cuadrada():
    ruido = _img(454, 454, seed=2)
    energia = lambda x: float(cv2.Laplacian(x.astype(np.float32), cv2.CV_32F).var())  # noqa: E731
    assert energia(procesar_comun(ruido, "ig2c")) < energia(procesar_comun(ruido, "ig2b")) * 0.5
    d = procesar_comun(_img(700, 520, seed=4), "ig2d")
    assert d.shape[0] == d.shape[1] and d.shape[0] < 454                          # recorte central cuadrado, sin reescalar de mas
    assert procesar_comun(_img(700, 520, seed=4), "ig2c").shape != d.shape


def test_toda_version_ig2_termina_en_512_y_se_puede_cachear(tmp_path):
    rutas = []
    for i in range(2):
        r = tmp_path / f"{i}.jpg"
        cv2.imwrite(str(r), _con_marco(520 + i * 20, 380, seed=i))
        rutas.append(r)
    for v in IG2:
        X = construir_cache(rutas, "jpg454", v, workers=2)
        assert X.shape == (2, 512, 512) and X.dtype == np.uint8
    assert ruta_cache(tmp_path, "jpg454", "ig2a") != ruta_cache(tmp_path, "jpg454", "ig1")
