"""Puerta de region de un modelo guardado sobre una bateria de imagenes (scripts/medir_region_bateria.py)."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import entrenar_unico as eu  # noqa: E402
import medir_region_bateria as mrb  # noqa: E402


def test_resumir_cuenta_lo_que_acepta_cada_corte():
    filas = pd.DataFrame({"grupo": ["a", "a", "a", "b", "b"], "es_torax": [1, 1, 1, 0, 0],
                          "p_torax": [0.95, 0.85, 0.6, 0.73, 0.1]})
    r = mrb.resumir(filas)
    assert r["grupos"]["a"]["acepta"] == {"0.5": 3, "0.8": 2, "0.9": 1}
    assert r["grupos"]["b"]["acepta"] == {"0.5": 1, "0.8": 0, "0.9": 0}      # la foto ajena (0,73) deja de pasar con 0,8
    assert r["resumen"]["torax_real"]["n"] == 3 and r["resumen"]["no_torax"]["acepta"]["0.8"] == 0


def test_mide_un_modelo_guardado_sobre_una_bateria(tmp_path):
    from PIL import Image

    carpeta = tmp_path / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    assert eu.main(["--manifiestos", str(carpeta), "--mlflow", "no", "--base", "mini", "--epocas", "1", "--batch", "8",
                    "--cabezas", "0+1+2", "--carpeta-resultados", str(tmp_path / "res")]) == 0
    bateria = tmp_path / "bateria"
    bateria.mkdir()
    azar = np.random.default_rng(0)
    filas = []
    for i in range(6):
        Image.fromarray(azar.integers(0, 255, (300, 260), dtype=np.uint8)).save(bateria / f"{i}.jpg")
        filas.append({"ruta": f"{i}.jpg", "grupo": "g1" if i < 3 else "g2", "es_torax": int(i < 3)})
    filas.append({"ruta": "no_existe.jpg", "grupo": "g2", "es_torax": 0})            # se omite sin fallar
    pd.DataFrame(filas).to_csv(bateria / "manifiesto.csv", index=False)
    salida = tmp_path / "salida"
    assert mrb.main(["--modelo-pt", str(tmp_path / "res" / "modelo_42.pt"), "--bateria", str(bateria),
                     "--salida", str(salida), "--base", "mini"]) == 0
    r = json.loads((salida / "region_bateria.json").read_text(encoding="utf-8"))
    assert r["resumen"]["torax_real"]["n"] == 3 and r["resumen"]["no_torax"]["n"] == 3
    assert (salida / "region_bateria.md").exists()
    por_imagen = pd.read_csv(salida / "region_bateria_por_imagen.csv")
    assert list(por_imagen.columns) == ["ruta", "grupo", "es_torax", "p_torax"] and len(por_imagen) == 6
