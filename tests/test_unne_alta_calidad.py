"""scripts/unne_alta_calidad.py: alineacion del PNG con el jpg guia, percentiles y reduccion. Datos sinteticos."""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from unne_alta_calidad import a_8bits_percentiles, alinear_con_guia, procesar_placa, reducir_lado_mayor  # noqa: E402


def _placa_base(alto=240, ancho=180, semilla=0):
    """Imagen asimetrica (no se confunde al rotar o voltear): gradiente, un rectangulo y un circulo."""
    rng = np.random.default_rng(semilla)
    img = np.linspace(100, 3000, ancho, dtype=np.float32)[None, :].repeat(alto, axis=0)
    img[20:80, 30:70] += 1500
    cv2.circle(img, (120, 160), 25, 2500, -1)
    return img + rng.normal(0, 20, img.shape).astype(np.float32)


def test_alinea_cualquier_rotacion_volteo_y_polaridad_invertida():
    base = _placa_base()
    guia = cv2.resize(base, (90, 120), interpolation=cv2.INTER_AREA)
    guia8 = a_8bits_percentiles(guia)
    for k in range(4):
        for volteo in (False, True):
            bruta = np.rot90(base, k)
            bruta = bruta[:, ::-1] if volteo else bruta
            bruta = bruta.max() - bruta                      # polaridad invertida, como en la UNNE
            alineada, info = alinear_con_guia(np.ascontiguousarray(bruta), guia8)
            chica = cv2.resize(alineada, (90, 120), interpolation=cv2.INTER_AREA)
            c = np.corrcoef(chica.ravel(), guia.ravel())[0, 1]
            assert c > 0.95, (k, volteo, c)                  # quedo derecha y con la polaridad de la guia
            assert info["invertida"] is True


def test_sin_inversion_cuando_la_polaridad_ya_coincide():
    base = _placa_base()
    guia8 = a_8bits_percentiles(cv2.resize(base, (90, 120), interpolation=cv2.INTER_AREA))
    _, info = alinear_con_guia(base, guia8)
    assert info["invertida"] is False and info["correlacion"] > 0.95 and info["forma_coincide"] is True


def test_percentiles_da_8_bits_y_reduce_el_lado_mayor():
    img = _placa_base(400, 300)
    s = a_8bits_percentiles(img)
    assert s.dtype == np.uint8 and s.min() == 0 and s.max() == 255
    r = reducir_lado_mayor(s, 200)
    assert max(r.shape) == 200 and r.shape == (200, 150)
    assert reducir_lado_mayor(s, 1024).shape == s.shape       # no agranda


def test_procesar_placa_escribe_un_jpg_sin_nombre_de_paciente(tmp_path):
    base = _placa_base(480, 360)
    bruta = (base.max() - np.rot90(base, 1)).astype(np.uint16)
    guia = a_8bits_percentiles(cv2.resize(base, (180, 240), interpolation=cv2.INTER_AREA))
    cv2.imwrite(str(tmp_path / "FCR1.png"), bruta)
    cv2.imwrite(str(tmp_path / "FCR1.jpg"), guia)
    salida = tmp_path / "out"
    salida.mkdir()
    info = procesar_placa("FCR1", tmp_path, salida, lado=300)
    assert (salida / "FCR1.jpg").is_file() and info["dudosa"] is False
    img = cv2.imread(str(salida / "FCR1.jpg"), cv2.IMREAD_GRAYSCALE)
    assert max(img.shape) == 300
