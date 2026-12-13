"""Prueba de fuente (spec 010, research D7): cuanto se puede adivinar la fuente de una placa. Imagenes sinteticas."""
from pathlib import Path

import numpy as np
import yaml

from src.fuente import (condiciones_de_la_prueba, estadisticas_bajo_nivel, evaluar_condicion, sonda_balanced_accuracy, veredicto)
from src.imagen_comun import preparar
from src.sintetico_unico import imagenes_por_fuente

PROTOCOLO = yaml.safe_load((Path(__file__).resolve().parent.parent / "specs" / "010-modelo-unico-tres-salidas" / "contracts" / "protocolo.yaml")
                           .read_text(encoding="utf-8"))["prueba_fuente"]


def _items(n=30):
    imgs = imagenes_por_fuente(n_por_fuente=n, seed=0)
    return [(f, f"{f}{i // 3}", im) for f, lista in imgs.items() for i, im in enumerate(lista)]


def _extractor(imagenes):
    """Embeddings falsos: media y energia de gradiente de cada bloque de 128 x 128 (no hace falta torch para probar la logica)."""
    def uno(im):
        x = im.astype(np.float32)
        g = np.abs(np.diff(x, axis=1, prepend=x[:, :1]))
        return np.r_[x.reshape(4, 128, 4, 128).mean(axis=(1, 3)).ravel(), g.reshape(4, 128, 4, 128).mean(axis=(1, 3)).ravel()]
    return np.stack([uno(im) for im in imagenes])


def _condiciones():
    return {"sin_igualar": lambda im: preparar(im, None), "ig1": lambda im: preparar(im, "ig1")}


def test_la_sonda_de_estadisticas_tiene_un_vector_fijo_y_finito():
    v = estadisticas_bajo_nivel(preparar(_items(3)[0][2], "ig1"))
    assert v.ndim == 1 and len(v) == len(estadisticas_bajo_nivel(preparar(_items(3)[-1][2], None))) and np.isfinite(v).all()


def test_la_sonda_separa_dos_clases_distintas_y_no_las_que_son_iguales():
    rng = np.random.default_rng(0)
    grupos = [f"g{i // 2}" for i in range(80)]
    y = np.array([0, 1] * 40)
    separables = np.c_[rng.normal(0, 1, 80) + 5 * y, rng.normal(0, 1, 80)]
    ruido = rng.normal(0, 1, (80, 4))
    assert sonda_balanced_accuracy(separables, y, grupos) > 0.9
    assert sonda_balanced_accuracy(ruido, y, grupos) < 0.7


def test_antes_de_igualar_las_fuentes_se_separan_y_con_ig1_deja_de_ser_posible():
    res = {c: evaluar_condicion(_items(), prep, _extractor) for c, prep in _condiciones().items()}
    assert res["sin_igualar"]["estadisticas"]["global"] > 0.9
    assert res["sin_igualar"]["embeddings"]["global"] > 0.9
    assert res["ig1"]["estadisticas"]["global"] <= res["sin_igualar"]["estadisticas"]["global"] - 0.10
    assert res["ig1"]["embeddings"]["global"] <= res["sin_igualar"]["embeddings"]["global"] - 0.10


def test_se_informan_los_pares_y_los_conteos_sin_nombres():
    r = evaluar_condicion(_items(), _condiciones()["ig1"], _extractor)
    assert {"global", "unne_vs_vx_fuji", "unne_vs_vx_carestream8"} <= set(r["embeddings"])
    assert r["n_por_fuente"] == {"unne": 30, "vx_fuji": 30, "vx_carestream8": 30} and r["n_pacientes"] == 30
    assert "SINT" not in str(r)


def test_el_veredicto_exige_ba_baja_y_baja_minima_leidas_del_protocolo():
    def res(ba):
        return {"embeddings": {"global": ba}, "estadisticas": {"global": 0.5}}

    sin = res(0.95)
    assert veredicto({"sin_igualar": sin, "ig1+variaciones": res(0.65)}, PROTOCOLO)["ig1+variaciones"] == "suficiente"
    assert veredicto({"sin_igualar": sin, "ig1+variaciones": res(0.75)}, PROTOCOLO)["ig1+variaciones"] == "insuficiente"      # arriba de 0,70
    assert veredicto({"sin_igualar": res(0.72), "ig1+variaciones": res(0.66)}, PROTOCOLO)["ig1+variaciones"] == "insuficiente"  # baja < 0,10
    assert veredicto({"sin_igualar": sin, "ig1+variaciones": res(0.70)}, PROTOCOLO)["ig1+variaciones"] == "suficiente"          # el borde cuenta
    assert PROTOCOLO["ba_maxima"] == 0.70 and PROTOCOLO["baja_minima"] == 0.10


def test_las_condiciones_de_la_prueba_son_tres():
    assert list(condiciones_de_la_prueba(variacion=lambda im, rng: im)) == ["sin_igualar", "ig1", "ig1+variaciones"]


def test_el_script_de_humo_mide_las_tres_condiciones_y_registra_sin_identificadores(tmp_path):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import json

    import pytest

    pytest.importorskip("torch")
    from medir_fuente import main

    assert main(["--prueba", "--salida", str(tmp_path / "s"), "--mlflow", "no"]) == 0
    r = json.loads((tmp_path / "s" / "prueba_fuente.json").read_text(encoding="utf-8"))
    assert set(r["resultados"]) == {"sin_igualar", "ig1", "ig1+variaciones"} and set(r["veredicto"]) == {"ig1", "ig1+variaciones"}
    assert "SINT" not in json.dumps(r)
    mlflow = pytest.importorskip("mlflow")
    assert main(["--prueba", "--salida", str(tmp_path / "s2"), "--mlflow", "si", "--mlflow-dir", str(tmp_path / "mlf")]) == 0
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    runs = mlflow.search_runs(experiment_names=["vetxray-etapa0"], output_format="list")
    assert len(runs) == 3 and all(r_.data.tags["alternativa"] == "prueba_fuente" and "fuente_ba_embeddings" in r_.data.metrics for r_ in runs)


# ---------- escalera ig2 y diagnostico de la fuga (tarea T034) ----------
def test_enmascarar_deja_solo_la_zona_pedida():
    from src.fuente import enmascarar

    img = np.random.default_rng(0).integers(0, 256, (512, 512), dtype=np.uint8)
    m = round(512 * 0.15)
    centro, periferia = enmascarar(img, "centro"), enmascarar(img, "periferia")
    assert np.array_equal(centro[m:-m, m:-m], img[m:-m, m:-m]) and (centro[:m] == centro[0, 0]).all()
    assert np.array_equal(periferia[:m], img[:m]) and (periferia[m:-m, m:-m] == periferia[256, 256]).all()
    assert img.shape == centro.shape == periferia.shape


def test_el_diagnostico_informa_solo_balanced_accuracy_y_conteos():
    from src.fuente import diagnostico_de_fuga

    r = diagnostico_de_fuga(_items(), _extractor, "ig1")
    assert set(r) == {"geometria", "periferia", "centro"}
    assert {"global", "unne_vs_vx_fuji", "unne_vs_vx_carestream8"} <= set(r["geometria"]["embeddings"])
    assert all(0.0 <= r[z]["embeddings"]["global"] <= 1.0 for z in r)
    assert "SINT" not in str(r)


def test_la_geometria_delata_la_fuente_si_las_proporciones_son_distintas():
    from src.fuente import diagnostico_de_fuga

    rng = np.random.default_rng(0)
    items = [("unne" if i % 2 else "vx_fuji", f"p{i}", rng.integers(0, 256, (300, 200 if i % 2 else 260), dtype=np.uint8)) for i in range(60)]
    assert diagnostico_de_fuga(items, _extractor, "ig1")["geometria"]["embeddings"]["unne_vs_vx_fuji"] > 0.95


def test_el_script_mide_la_escalera_ig2_y_el_diagnostico(tmp_path):
    import json
    import sys

    import pytest

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    pytest.importorskip("torch")
    from medir_fuente import main

    assert main(["--prueba", "--salida", str(tmp_path / "s"), "--mlflow", "no", "--versiones", "ig1,ig2a,ig2b,ig2c,ig2d", "--diagnostico"]) == 0
    r = json.loads((tmp_path / "s" / "prueba_fuente.json").read_text(encoding="utf-8"))
    esperadas = {"sin_igualar"} | {f"{v}{s}" for v in ("ig1", "ig2a", "ig2b", "ig2c", "ig2d") for s in ("", "+variaciones")}
    assert set(r["resultados"]) == esperadas and set(r["veredicto"]) == esperadas - {"sin_igualar"}
    assert r["versiones"] == ["ig1", "ig2a", "ig2b", "ig2c", "ig2d"] and set(r["diagnostico"]) == {"version", "geometria", "periferia", "centro"}
    assert "SINT" not in json.dumps(r)


def test_cada_version_ig2_queda_registrada_como_una_corrida(tmp_path):
    import sys

    import pytest

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    pytest.importorskip("torch")
    mlflow = pytest.importorskip("mlflow")
    from medir_fuente import main

    assert main(["--prueba", "--salida", str(tmp_path / "s"), "--mlflow", "si", "--mlflow-dir", str(tmp_path / "mlf"), "--versiones", "ig1,ig2a"]) == 0
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    runs = mlflow.search_runs(experiment_names=["vetxray-etapa0"], output_format="list")
    assert len(runs) == 5 and {r_.data.tags["procesamiento"] for r_ in runs} == {"sin_igualar", "ig1", "ig2a"}
