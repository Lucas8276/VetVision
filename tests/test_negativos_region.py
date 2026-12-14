"""Negativos extra para la region (src/negativos.py y --negativos-prop del entrenador, cuaderno 11)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))


def test_los_negativos_son_imagenes_validas_y_variadas():
    from src.negativos import FuenteNegativos

    fuente = FuenteNegativos(lado=64)
    x = fuente.muestrear(60, np.random.default_rng(0))
    assert x.shape == (60, 64, 64) and x.dtype == np.uint8
    assert (x.reshape(60, -1).std(axis=1) > 1).all()                 # ninguna imagen plana
    assert len({x[i].tobytes() for i in range(60)}) == 60            # ninguna repetida


def test_los_negativos_son_reproducibles_con_la_misma_semilla():
    from src.negativos import FuenteNegativos

    fuente = FuenteNegativos(lado=64)
    a = fuente.muestrear(8, np.random.default_rng(7))
    b = fuente.muestrear(8, np.random.default_rng(7))
    assert np.array_equal(a, b)


def test_la_carpeta_propia_se_procesa_como_las_placas_reales(tmp_path):
    import cv2

    from src.negativos import FuenteNegativos

    rng = np.random.default_rng(0)
    for i in range(3):
        cv2.imwrite(str(tmp_path / f"otra_region_{i}.jpg"), rng.integers(0, 256, (300, 400)).astype(np.uint8))
    (tmp_path / "no_es_imagen.txt").write_text("x", encoding="utf-8")
    fuente = FuenteNegativos(lado=512, carpeta=tmp_path)
    assert len(fuente.propias) == 3 and fuente.propias[0].shape == (512, 512) and fuente.omitidas == 0


def test_no_se_usan_las_fotos_de_la_bateria():
    """La bateria de medicion usa las fotos china y flor de scikit-learn: no pueden entrar al entrenamiento."""
    from src import negativos

    assert not {"china", "flower", "flor"} & set(negativos.FOTOS_SKIMAGE)
    fuente_src = Path(negativos.__file__).read_text(encoding="utf-8")
    assert "load_sample_images" not in fuente_src.replace('"load_sample_images"', "").split('"""', 2)[2]


torch = pytest.importorskip("torch")
import entrenar_unico as eu  # noqa: E402


def _correr(tmp, *extra, carpeta="res"):
    return eu.main(["--prueba", "--carpeta-resultados", str(tmp / carpeta), "--mlflow", "no", "--batch", "8", "--cabezas", "0+1+2",
                    "--epocas", "1", *extra])


def _params(tmp, carpeta):
    return json.loads((tmp / carpeta / "resultados_42.json").read_text(encoding="utf-8"))["params"]


def test_el_entrenador_corre_con_negativos_y_los_registra(tmp_path):
    assert _correr(tmp_path, "--negativos-prop", "0.5", carpeta="neg") == 0
    p = _params(tmp_path, "neg")
    assert p["negativos_prop"] == 0.5 and p["negativos_fotos"] > 0
    assert _correr(tmp_path, carpeta="sin") == 0
    assert _params(tmp_path, "sin")["negativos_prop"] == 0.0         # sin la opcion, nada cambia


def test_los_negativos_solo_tocan_la_region(tmp_path):
    """Con solo triaje y hallazgos (sin cabeza de region) la opcion se ignora."""
    assert _correr(tmp_path, "--negativos-prop", "0.5", "--cabezas", "1+2", carpeta="sr") == 0
    assert _params(tmp_path, "sr")["negativos_fotos"] == 0
