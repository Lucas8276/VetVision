"""Importación de mediciones ya hechas (US3: FR-008, FR-009, SC-006). Todo sintético."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

mlflow = pytest.importorskip("mlflow")   # CI minimo (spec 003): sin mlflow estos tests se omiten

from src.seguimiento import EXPERIMENTOS, importar_archivo, resumir_grupos

ETAPA1 = {
    "sonda": {"n": 100, "img_auc": 0.77, "ic95_auc": [0.7, 0.8], "auc_por_fold": [0.7, 0.8]},
    "parcial": {"n": 100, "img_auc": 0.81, "ic95_auc": [0.75, 0.85]},
}
RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _cerrar():
    yield
    while mlflow.active_run():
        mlflow.end_run()


def _filas(carpeta):
    mlflow.set_tracking_uri("sqlite:///" + str(carpeta / "mlflow.db").replace("\\", "/"))
    return mlflow.search_runs(experiment_names=list(EXPERIMENTOS.values()), output_format="pandas")


def _archivo(tmp_path, nombre="resultados.json", datos=ETAPA1):
    ruta = tmp_path / nombre
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_la_corrida_importada_lleva_la_marca_y_sus_parametros(tmp_path):
    r = importar_archivo(_archivo(tmp_path), 1, tmp_path / "mlf", parametros={"epocas": 12, "batch": 16},
                         datos="vetxray", script="vetxray_etapa1.py", fuente_nombre="Resultados de ejemplo")
    assert (r["nuevas"], r["ya_importadas"]) == (2, 0)
    filas = _filas(tmp_path / "mlf")
    assert set(filas["tags.origen"]) == {"importada"} and set(filas["tags.estado_medicion"]) == {"terminada"}
    f = filas[filas["tags.mlflow.runName"] == "parcial"].iloc[0]
    assert f["tags.parametros_reconstruidos"] == "batch,epocas"
    assert set(f["tags.parametros_desconocidos"].split(",")) == {"semilla", "lr_cabeza"}
    assert f["tags.clave_importacion"] and f["tags.fuente_importacion"] == "Resultados de ejemplo"
    assert f["params.epocas"] == "12"


def test_los_parametros_no_suministrados_quedan_desconocidos_y_no_se_inventan(tmp_path):
    importar_archivo(_archivo(tmp_path), 1, tmp_path / "mlf")
    f = _filas(tmp_path / "mlf").iloc[0]
    assert f["tags.parametros_reconstruidos"] == "ninguno"
    assert set(f["tags.parametros_desconocidos"].split(",")) == {"semilla", "epocas", "batch", "lr_cabeza"}
    assert f["tags.datos"] == "desconocido" and f["tags.huella_particion"] == "desconocida"
    assert not [c for c in f.index if c.startswith("params.") and f[c] not in (None, "") and "medicion" not in c]


def test_las_metricas_coinciden_exactamente_con_el_archivo(tmp_path):
    importar_archivo(_archivo(tmp_path), 1, tmp_path / "mlf")
    f = _filas(tmp_path / "mlf")
    p = f[f["tags.mlflow.runName"] == "parcial"].iloc[0]
    assert (p["metrics.auc"], p["metrics.auc_ic95_inf"], p["metrics.auc_ic95_sup"], p["metrics.n"]) == (0.81, 0.75, 0.85, 100)


def test_importar_dos_veces_no_duplica_ni_desde_otra_carpeta(tmp_path):
    a = _archivo(tmp_path)
    otra = tmp_path / "copia"
    otra.mkdir()
    b = Path(shutil.copy(a, otra / "renombrado.json"))
    assert importar_archivo(a, 1, tmp_path / "mlf")["nuevas"] == 2
    r2 = importar_archivo(a, 1, tmp_path / "mlf")
    r3 = importar_archivo(b, 1, tmp_path / "mlf")
    assert (r2["nuevas"], r2["ya_importadas"]) == (0, 2) and (r3["nuevas"], r3["ya_importadas"]) == (0, 2)
    assert len(_filas(tmp_path / "mlf")) == 2


def test_un_archivo_con_forma_desconocida_se_omite_y_la_carpeta_sigue(tmp_path):
    (tmp_path / "carpeta").mkdir()
    _archivo(tmp_path / "carpeta", "bueno.json")
    _archivo(tmp_path / "carpeta", "raro.json", {"config": {"epocas": 3}})
    (tmp_path / "carpeta" / "roto.json").write_text("{no es json", encoding="utf-8")
    r = importar_archivo(tmp_path / "carpeta", 1, tmp_path / "mlf")
    assert r["nuevas"] == 2 and r["omitidos"] == 2


def test_las_importadas_no_forman_grupos_de_semillas_entre_si(tmp_path):
    a = _archivo(tmp_path, "a.json")
    b = _archivo(tmp_path, "b.json", {"parcial": {"n": 100, "img_auc": 0.60}})
    importar_archivo(a, 1, tmp_path / "mlf")
    importar_archivo(b, 1, tmp_path / "mlf")
    grupos = resumir_grupos(tmp_path / "mlf" / "mlflow.db")
    assert all(g["n_terminadas"] == 1 and g["desvio"] is None for g in grupos)


def test_un_identificador_en_los_parametros_no_llega_al_registro(tmp_path):
    importar_archivo(_archivo(tmp_path), 1, tmp_path / "mlf", parametros={"epocas": "0000-1"}, fuente_nombre="PACIENTE^PRUEBA")
    texto = " ".join(str(v) for v in _filas(tmp_path / "mlf").values.ravel())
    assert "0000-1" not in texto and "PACIENTE^PRUEBA" not in texto


def test_la_linea_de_comandos_importa_y_la_repeticion_informa_cero_nuevas(tmp_path):
    a = _archivo(tmp_path)
    cmd = [sys.executable, str(RAIZ / "scripts" / "importar_mediciones_mlflow.py"), str(a), "--etapa", "1",
           "--db", str(tmp_path / "mlf" / "mlflow.db"), "--param", "epocas=12", "--datos", "vetxray"]
    env = {"MLFLOW_DISABLE_AGENT_HINT": "1", "PATH": "", "SYSTEMROOT": "C:\\Windows"}
    primero = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, env={**__import__("os").environ, **env})
    segundo = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, env={**__import__("os").environ, **env})
    assert primero.returncode == 0 and "2 nuevas" in primero.stdout
    assert segundo.returncode == 0 and "0 nuevas" in segundo.stdout and "2 ya importadas" in segundo.stdout
