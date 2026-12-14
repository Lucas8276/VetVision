"""Entrenador unico (scripts/entrenar_unico.py): humo con datos sinteticos, reanudacion y errores (spec 010)."""
import json
import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import entrenar_unico as eu  # noqa: E402


def _correr(tmp, *extra, mlflow="no", carpeta="res"):
    return eu.main(["--prueba", "--carpeta-resultados", str(tmp / carpeta), "--mlflow", mlflow, "--mlflow-dir", str(tmp / "mlf"),
                    "--batch", "8", *extra])


def _resultado(tmp, carpeta="res", semilla=42):
    r = json.loads((tmp / carpeta / f"resultados_{semilla}.json").read_text(encoding="utf-8"))
    r.pop("segundos")
    return r


@pytest.mark.parametrize("cabezas", ["0+1+2", "0", "1", "2", "1+2"])
def test_humo_de_cada_alternativa_termina_con_codigo_0_y_deja_sus_archivos(tmp_path, cabezas):
    assert _correr(tmp_path, "--cabezas", cabezas, "--epocas", "1") == 0
    res = tmp_path / "res"
    for nombre in ("resultados_42.json", "probs_42.npz", "modelo_42.pt", "reanudar.pt"):
        assert (res / nombre).exists(), nombre
    metricas = _resultado(tmp_path)["metricas"]
    esperadas = {"0+1+2": {"0", "1", "2"}, "0": {"0"}, "1": {"1"}, "2": {"2"}, "1+2": {"1", "2"}}[cabezas]
    assert set(metricas) == esperadas


def test_con_mlflow_no_y_si_el_archivo_de_resultados_es_identico(tmp_path):
    mlflow = pytest.importorskip("mlflow")
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--epocas", "2", carpeta="a", mlflow="no") == 0
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--epocas", "2", carpeta="b", mlflow="si") == 0
    a, b = _resultado(tmp_path, "a"), _resultado(tmp_path, "b")
    assert a == b
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    for etapa in ("vetxray-etapa0", "vetxray-etapa1", "vetxray-etapa2"):
        runs = mlflow.search_runs(experiment_names=[etapa], output_format="list")
        assert len(runs) == 1 and runs[0].data.tags["estado_medicion"] == "terminada" and runs[0].data.tags["humo"] == "si"
        assert runs[0].data.tags["cabezas"] == "0+1+2" and len(runs[0].data.tags["modelo_unico"]) == 12
        assert runs[0].data.tags["regla_decision"].startswith("v2:") and len(runs[0].data.tags["regla_decision"]) == 15


def test_reanudar_no_crea_corridas_nuevas(tmp_path):
    mlflow = pytest.importorskip("mlflow")
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--epocas", "1", mlflow="si") == 0
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--epocas", "1", "--reanudar", mlflow="si") == 0
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    for etapa in ("vetxray-etapa0", "vetxray-etapa1", "vetxray-etapa2"):
        assert len(mlflow.search_runs(experiment_names=[etapa], output_format="list")) == 1


def test_un_punto_de_control_de_otra_semilla_sale_con_codigo_2(tmp_path):
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "1", "--semilla", "42") == 0
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "2", "--semilla", "43", "--reanudar") == 2


def test_un_punto_de_control_de_otra_particion_sale_con_codigo_2(tmp_path):
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "1") == 0
    ck = torch.load(tmp_path / "res" / "reanudar.pt", weights_only=False)
    ck["huella_particion"] = "otra"
    torch.save(ck, tmp_path / "res" / "reanudar.pt")
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "2", "--reanudar") == 2


def test_reanudar_continua_desde_la_ultima_epoca_completa(tmp_path):
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "1") == 0
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "2", "--reanudar") == 0
    assert len(_resultado(tmp_path)["historial"]) == 2


def _datos(tmp, **cambios):
    """Carpeta de manifiestos sinteticos lista para usar sin --prueba (con la cache de 64 x 64)."""
    import argparse

    carpeta = tmp / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    return carpeta


def _sin_prueba(tmp, carpeta, *extra):
    return eu.main(["--manifiestos", str(carpeta), "--carpeta-resultados", str(tmp / "r"), "--mlflow", "no", "--base", "mini",
                    "--cabezas", "0", "--epocas", "1", "--batch", "8", *extra])


def test_cache_sin_todas_las_placas_sale_con_codigo_1(tmp_path):
    import numpy as np

    carpeta = _datos(tmp_path)
    ruta = carpeta / "cache_jpg454_ig1.npy"
    np.save(ruta, np.load(ruta)[:-3])
    assert _sin_prueba(tmp_path, carpeta) == 1


def test_falta_la_cache_sale_con_codigo_1(tmp_path):
    carpeta = _datos(tmp_path)
    (carpeta / "cache_jpg454_ig1.npy").unlink()
    assert _sin_prueba(tmp_path, carpeta) == 1


def test_grupos_compartidos_entre_roles_salen_con_codigo_1(tmp_path):
    import pandas as pd

    carpeta = _datos(tmp_path)
    m = pd.read_csv(carpeta / "manifiesto_unne.csv", dtype={"grupo": str})
    g = m.loc[m.rol == "entrenamiento", "grupo"].iloc[0]
    m.loc[m.index[m.grupo == g][0], "rol"] = "validacion"
    m.to_csv(carpeta / "manifiesto_unne.csv", index=False)
    assert _sin_prueba(tmp_path, carpeta) == 1


def test_el_manifiesto_invalido_sale_con_codigo_1(tmp_path):
    carpeta = _datos(tmp_path)
    (carpeta / "manifiesto_vetxray.csv").write_text("archivo\nx\n", encoding="utf-8")
    assert _sin_prueba(tmp_path, carpeta) == 1


def test_la_variante_n_vx_cero_deja_la_region_solo_con_la_unne(tmp_path):
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "1", "--n-vx", "0") == 0
    p = _resultado(tmp_path)["params"]
    assert p["n_vx_fuji"] == 0 and p["n_vx_carestream"] == 0


def test_sin_vetxray_region_quita_la_etiqueta_de_region_pero_deja_a_vetxray_en_los_lotes(tmp_path):
    """La region solo con la UNNE no puede dejar sin entrenar al triaje y los hallazgos (que solo aprenden de VetXRay)."""
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--epocas", "1", carpeta="ref") == 0
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--epocas", "1", "--sin-vetxray-region", carpeta="var") == 0
    ref, var = _resultado(tmp_path, "ref")["params"], _resultado(tmp_path, "var")["params"]
    assert ref["proporcion_vx_lote"] > 0
    assert var["proporcion_vx_lote"] == ref["proporcion_vx_lote"]          # mismos lotes que la referencia
    assert var["n_vx_fuji"] == 0 and var["n_vx_carestream"] == 0           # y ninguna placa de VetXRay aporta a la region


def test_el_entrenador_nunca_lee_las_etiquetas_sano_no_sano_de_la_unne():
    for ruta in ("scripts/entrenar_unico.py", "src/manifiesto.py", "src/multitarea.py", "src/particion_unico.py"):
        texto = (RAIZ / ruta).read_text(encoding="utf-8")
        assert "etiquetas_etapa1" not in texto and "anonimas.csv" not in texto, ruta     # el archivo de veredictos


def test_registra_la_version_retadora_solo_si_la_corrida_no_es_de_humo(tmp_path):
    mlflow = pytest.importorskip("mlflow")
    pytest.importorskip("onnx")
    carpeta = _datos(tmp_path)
    base = ["--manifiestos", str(carpeta), "--mlflow", "si", "--mlflow-dir", str(tmp_path / "mlf"), "--base", "mini", "--cabezas", "0",
            "--epocas", "1", "--batch", "8"]
    assert eu.main([*base, "--carpeta-resultados", str(tmp_path / "r1")]) == 0
    assert (tmp_path / "r1" / "modelo_42.onnx").exists()
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    cliente = mlflow.MlflowClient()
    vs = cliente.search_model_versions("name = 'vetvision-etapa0'")
    assert len(vs) == 1 and vs[0].tags["rol"] == "retador" and int(cliente.get_model_version_by_alias("vetvision-etapa0", "challenger").version) == 1
    assert eu.main([*base, "--carpeta-resultados", str(tmp_path / "r2"), "--registrar-modelo", "no", "--semilla", "43"]) == 0
    assert len(cliente.search_model_versions("name = 'vetvision-etapa0'")) == 1
    # la corrida de humo (--prueba) no registra versiones
    assert _correr(tmp_path, "--cabezas", "0", "--epocas", "1", mlflow="si", carpeta="humo") == 0
    assert len(cliente.search_model_versions("name = 'vetvision-etapa0'")) == 1


@pytest.mark.parametrize("cabezas,extra", [("0", ["--n-vx", "0", "--receta", "completa"]), ("1", ["--receta", "parcial"]),
                                           ("2", ["--receta", "parcial"])])
def test_las_lineas_base_usan_las_mismas_rutas_de_codigo_y_la_misma_particion(tmp_path, cabezas, extra):
    mlflow = pytest.importorskip("mlflow")
    assert _correr(tmp_path, "--cabezas", cabezas, "--alternativa", "linea_base", *extra, "--epocas", "1", mlflow="si", carpeta="lb") == 0
    assert _correr(tmp_path, "--cabezas", "0+1+2", "--alternativa", "a", "--epocas", "1", mlflow="si", carpeta="alt") == 0
    mlflow.set_tracking_uri("sqlite:///" + str(tmp_path / "mlf" / "mlflow.db").replace("\\", "/"))
    etapa = {"0": 0, "1": 1, "2": 2}[cabezas]
    runs = mlflow.search_runs(experiment_names=[f"vetxray-etapa{etapa}"], output_format="list")
    por_alt = {r.data.tags["alternativa"]: r for r in runs}
    assert set(por_alt) == {"linea_base", "a"}
    assert por_alt["linea_base"].data.tags["huella_particion"] == por_alt["a"].data.tags["huella_particion"]
    assert por_alt["linea_base"].data.tags["procesamiento"] == "ig1" == por_alt["a"].data.tags["procesamiento"]
    assert por_alt["linea_base"].data.tags["cabezas"] == cabezas
    if cabezas == "2":
        assert sum(k.startswith("auc/") for k in por_alt["linea_base"].data.metrics) == 6


# ---------- corridas de exploracion (FR-036) ----------

def test_una_exploracion_queda_aparte_y_no_registra_version(tmp_path, capsys):
    mlflow = pytest.importorskip("mlflow")
    from src.decision import recolectar

    comun = ["--cabezas", "0+1+2", "--epocas", "1"]
    assert _correr(tmp_path, *comun, carpeta="normal", mlflow="si") == 0
    assert _correr(tmp_path, *comun, "--variante", "geometria", "--variaciones-geometria", "si", carpeta="expl", mlflow="si") == 0
    assert "no se registra version" in capsys.readouterr().out
    assert not (tmp_path / "expl" / "modelo_42.onnx").exists() and (tmp_path / "expl" / "modelo_42.pt").exists()
    assert _resultado(tmp_path, "expl")["params"]["variante"] == "geometria"
    assert "variante" not in _resultado(tmp_path, "normal")["params"]            # el protocolo conserva su grupo de semillas
    db = tmp_path / "mlf" / "mlflow.db"
    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    runs = mlflow.search_runs(experiment_names=["vetxray-etapa1"], output_format="list")
    por_variante = {r.data.tags.get("variante", ""): r for r in runs}
    assert set(por_variante) == {"", "geometria"}
    assert por_variante[""].data.tags["grupo_semillas"] != por_variante["geometria"].data.tags["grupo_semillas"]
    assert por_variante["geometria"].info.run_name.endswith("_x_geometria")


def test_la_tabla_de_decision_no_cuenta_las_exploraciones(tmp_path):
    pytest.importorskip("mlflow")
    import argparse

    from src.decision import recolectar

    carpeta = tmp_path / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    comun = ["--manifiestos", str(carpeta), "--mlflow", "si", "--mlflow-dir", str(tmp_path / "mlf"), "--base", "mini", "--epocas", "1",
             "--batch", "8", "--cabezas", "0+1+2", "--alternativa", "a", "--receta", "parcial", "--registrar-modelo", "no"]
    assert eu.main([*comun, "--semilla", "42", "--carpeta-resultados", str(tmp_path / "a42")]) == 0
    assert eu.main([*comun, "--semilla", "42", "--variante", "e30", "--carpeta-resultados", str(tmp_path / "x42")]) == 0
    cand = recolectar(tmp_path / "mlf" / "mlflow.db")["candidatos"]
    assert [c["nombre"] for c in cand] == ["a_parcial_igual"]
    assert all(c["etapas"][e]["n_terminadas"] == 1 for c in cand for e in (0, 1, 2))   # la exploracion no suma una semilla


def test_un_candidato_con_sufijo_queda_en_su_propio_grupo_y_en_su_propia_fila(tmp_path):
    """--candidato e60: corrida del protocolo (registra version y entra en la tabla) pero sin mezclarse con la misma receta sin sufijo."""
    pytest.importorskip("mlflow")
    pytest.importorskip("onnx")
    import argparse

    import mlflow

    from src.decision import recolectar

    carpeta = tmp_path / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    comun = ["--manifiestos", str(carpeta), "--mlflow", "si", "--mlflow-dir", str(tmp_path / "mlf"), "--base", "mini", "--epocas", "1",
             "--batch", "8", "--cabezas", "0+1+2", "--alternativa", "a", "--receta", "parcial", "--semilla", "42"]
    assert eu.main([*comun, "--carpeta-resultados", str(tmp_path / "a42")]) == 0
    assert eu.main([*comun, "--candidato", "e60", "--carpeta-resultados", str(tmp_path / "e42")]) == 0
    db = tmp_path / "mlf" / "mlflow.db"
    cand = recolectar(db)["candidatos"]
    assert [c["nombre"] for c in cand] == ["a_parcial_igual", "a_parcial_igual_e60"]
    assert all(c["etapas"][e]["n_terminadas"] == 1 for c in cand for e in (0, 1, 2))        # cada fila tiene SU semilla, no la suma
    assert all(isinstance(c["tamano"], int) and c["tamano"] > 0 for c in cand)
    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    mlflow.set_registry_uri("sqlite:///" + str(db).replace("\\", "/"))
    versiones = mlflow.MlflowClient().search_model_versions("name = 'vetvision-unico'")
    grupos = {v.tags.get("candidato", ""): v.tags["grupo_semillas"] for v in versiones}
    assert set(grupos) == {"", "e60"} and grupos[""] != grupos["e60"]                     # el alias de la mediana no mezcla los dos
    assert {v.tags["corrida_origen"] for v in versiones} == {"unico_a_0+1+2_parcial-s42", "unico_a_0+1+2_parcial_e60-s42"}
    # lo que busca el cuaderno 08: las corridas de la Etapa 0 con la etiqueta del candidato, con sus parametros y su balanced accuracy
    cliente = mlflow.MlflowClient()
    exp = cliente.get_experiment_by_name("vetxray-etapa0")
    corridas = cliente.search_runs([exp.experiment_id], filter_string="tags.candidato = 'e60'")
    assert len(corridas) == 1 and corridas[0].data.tags["estado_medicion"] == "terminada"
    assert corridas[0].data.params["semilla"] == "42" and "val_balanced_acc" in corridas[0].data.metrics


def test_el_grupo_de_una_version_sin_candidato_no_cambia():
    """La huella del grupo de las versiones ya registradas (sin --candidato) tiene que seguir siendo la de siempre."""
    from src.seguimiento_unico import hash_modelo_unico

    antes = hash_modelo_unico("0+1+2", "a", "parcial", "igual", "jpg454", "ig1", "abc")
    assert antes == hash_modelo_unico("0+1+2", "a", "parcial", "igual", "jpg454", "ig1", "abc", *[])
    assert antes != hash_modelo_unico("0+1+2", "a", "parcial", "igual", "jpg454", "ig1", "abc", "candidato=e60")
