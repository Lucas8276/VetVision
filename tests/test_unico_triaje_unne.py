"""Triaje de un modelo guardado sobre las placas de la UNNE con veredicto (scripts/medir_triaje_unne.py, tabla T5)."""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

torch = pytest.importorskip("torch")

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import entrenar_unico as eu  # noqa: E402
import medir_triaje_unne as mt  # noqa: E402


def _preparar(tmp_path):
    carpeta = tmp_path / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    assert eu.main(["--manifiestos", str(carpeta), "--mlflow", "no", "--base", "mini", "--epocas", "1", "--batch", "8",
                    "--cabezas", "0+1+2", "--carpeta-resultados", str(tmp_path / "res")]) == 0
    unne = pd.read_csv(carpeta / "manifiesto_unne.csv", dtype=str)
    filas = unne.head(40)
    etiquetas = pd.DataFrame({"stem": list(filas["archivo"]) + ["no_esta_en_el_manifiesto"],
                              "grupo": [f"g{i // 2}" for i in range(40)] + ["g99"],
                              "y_nosano": [i % 2 for i in range(40)] + [1],
                              "estado": ["ALTA" if i % 4 else "MEDIA" for i in range(40)] + ["ALTA"],
                              "especie": ["CANINO" if i < 34 else "FELINO" for i in range(40)] + ["CANINO"]})
    ruta = tmp_path / "etiquetas.csv"
    etiquetas.to_csv(ruta, index=False)
    return carpeta, ruta


def test_mide_el_triaje_del_modelo_guardado_y_separa_perros(tmp_path, capsys):
    carpeta, etiquetas = _preparar(tmp_path)
    salida = tmp_path / "salida"
    assert mt.main(["--manifiestos", str(carpeta), "--modelo-pt", str(tmp_path / "res" / "modelo_42.pt"), "--etiquetas", str(etiquetas),
                    "--salida", str(salida), "--base", "mini"]) == 0
    r = json.loads((salida / "triaje_unne.json").read_text(encoding="utf-8"))
    assert r["n_etiquetas"] == 41 and r["sin_imagen"] == 1 and r["exploratoria"] is True
    assert r["todas"]["n"] == 40 and r["todas"]["n_pacientes"] == 20 and 0.0 <= r["todas"]["auc"] <= 1.0
    assert r["perros"]["n"] == 34 and r["veredicto_alta"]["n"] + r["veredicto_media"]["n"] == 40
    assert sum(r["placas_por_rol"].values()) == 40
    texto = (salida / "triaje_unne.json").read_text(encoding="utf-8") + capsys.readouterr().out
    assert "no_esta_en_el_manifiesto" not in texto                 # ni el archivo ni la pantalla repiten identificadores


def test_coincide_con_la_medicion_del_entrenador(tmp_path):
    carpeta, etiquetas = _preparar(tmp_path)
    assert eu.main(["--manifiestos", str(carpeta), "--mlflow", "no", "--base", "mini", "--epocas", "1", "--batch", "8", "--cabezas", "0+1+2",
                    "--etiquetas-externas", str(etiquetas), "--carpeta-resultados", str(tmp_path / "con")]) == 0
    t5 = json.loads((tmp_path / "con" / "resultados_42.json").read_text(encoding="utf-8"))["tablas"]["T5"]
    M = pd.concat([mt.leer_manifiesto(carpeta / "manifiesto_unne.csv"), mt.leer_manifiesto(carpeta / "manifiesto_vetxray.csv")], ignore_index=True)
    import numpy as np

    from src.multitarea import base_mini

    X = np.load(mt.ruta_cache(carpeta, "jpg454", "ig1"), mmap_mode="r")
    r = mt.medir(M, X, mt.leer_etiquetas_externas(etiquetas), tmp_path / "con" / "modelo_42.pt", base=base_mini(), n_features=8)
    assert r["todas"]["n"] == t5["n"] and r["todas"]["auc"] == pytest.approx(t5["auc"], abs=1e-6)


def test_sin_ninguna_coincidencia_avisa_y_sale_con_codigo_1(tmp_path):
    carpeta, _ = _preparar(tmp_path)
    vacio = tmp_path / "otras.csv"
    pd.DataFrame({"stem": ["x1", "x2"], "grupo": ["a", "b"], "y_nosano": [0, 1]}).to_csv(vacio, index=False)
    assert mt.main(["--manifiestos", str(carpeta), "--modelo-pt", str(tmp_path / "res" / "modelo_42.pt"), "--etiquetas", str(vacio),
                    "--salida", str(tmp_path / "s"), "--base", "mini"]) == 1
