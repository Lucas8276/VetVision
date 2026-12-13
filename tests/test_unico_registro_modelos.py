"""Registro de versiones de modelo (spec 010, FR-013/FR-030). ONNX sintetico; MLflow local en un .db temporal."""
import hashlib
from pathlib import Path

import numpy as np
import pytest

mlflow = pytest.importorskip("mlflow")
onnx = pytest.importorskip("onnx")
ort = pytest.importorskip("onnxruntime")
torch = pytest.importorskip("torch")

from src import registro_modelos as rm  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def _onnx_sintetico(ruta, semilla=0):
    torch.manual_seed(semilla)
    m = torch.nn.Sequential(torch.nn.Conv2d(1, 2, 3, stride=8), torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten(),
                            torch.nn.Linear(2, 2)).eval()
    torch.onnx.export(m, torch.zeros(1, 1, 512, 512), str(ruta), input_names=["input"], output_names=["region"],
                      dynamic_axes={"input": {0: "n"}, "region": {0: "n"}}, dynamo=False)
    return ruta


def _hash_carpeta(carpeta):
    h = hashlib.sha256()
    for p in sorted(Path(carpeta).rglob("*")):
        if p.is_file():
            h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()


def test_registrar_crea_una_version_con_firma_y_etiquetas(tmp_path):
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    v = rm.registrar(db, "vetvision-etapa0", f, "corrida-abc", {"huella_validacion": "a" * 12})
    assert v == 1
    cliente, _ = rm._cliente(db)
    ver = cliente.get_model_version("vetvision-etapa0", "1")
    assert ver.tags["corrida_origen"] == "corrida-abc" and ver.tags["rol"] == "retador" and ver.tags["huella_validacion"] == "a" * 12
    info = mlflow.models.get_model_info(ver.source)
    entrada = info.signature.inputs.inputs[0]
    assert list(entrada.shape) == rm.FORMA_ENTRADA and "float32" in str(entrada.type)


def test_recargar_da_la_misma_salida(tmp_path):
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    rm.registrar(db, "vetvision-etapa0", f, "c1")
    cliente, _ = rm._cliente(db)
    carpeta = mlflow.artifacts.download_artifacts(artifact_uri=cliente.get_model_version("vetvision-etapa0", "1").source)
    copia = sorted(Path(carpeta).rglob("*.onnx"))[0]
    x = np.random.default_rng(0).uniform(-1, 1, (3, 1, 512, 512)).astype("float32")
    a = ort.InferenceSession(str(f)).run(None, {"input": x})[0]
    b = ort.InferenceSession(str(copia)).run(None, {"input": x})[0]
    assert np.abs(a - b).max() <= 1e-3 and (a.argmax(1) == b.argmax(1)).all()


@pytest.mark.parametrize("estado,humo", [("fallida", False), ("incompleta", False), ("terminada", True)])
def test_no_se_registran_corridas_fallidas_incompletas_ni_de_humo(tmp_path, estado, humo):
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    assert rm.registrar(db, "vetvision-etapa0", f, "c1", estado=estado, humo=humo) is None
    if db.exists():
        cliente, _ = rm._cliente(db)
        assert cliente.search_registered_models() == []


def test_challenger_queda_en_la_semilla_con_la_mediana_del_grupo(tmp_path):
    db = tmp_path / "mlflow.db"
    for semilla, puntaje in ((42, 0.91), (43, 0.88), (44, 0.95)):
        f = _onnx_sintetico(tmp_path / f"m{semilla}.onnx", semilla)
        rm.registrar(db, "vetvision-etapa0", f, f"c{semilla}", {"grupo_semillas": "g" * 12, "puntaje": str(puntaje)})
    assert rm.alias_mediana(db, "vetvision-etapa0", "g" * 12) == 1          # 0.91 es la mediana (version 1)
    cliente, _ = rm._cliente(db)
    assert int(cliente.get_model_version_by_alias("vetvision-etapa0", "challenger").version) == 1
    assert all(v.tags["rol"] == "retador" for v in cliente.search_model_versions("name = 'vetvision-etapa0'"))


def _ficha(tmp_path, promovible):
    import json

    f = tmp_path / "promocion.json"
    f.write_text(json.dumps({"promovible": promovible}), encoding="utf-8")
    return f


def test_promover_sin_aprobador_o_sin_promovible_se_niega_sin_tocar_nada(tmp_path):
    antes = _hash_carpeta(RAIZ / "models")
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    rm.registrar(db, "vetvision-etapa0", f, "c1")
    destino = tmp_path / "oficial.onnx"
    for vacio in ("", "  ", None):
        with pytest.raises(ValueError, match="aprobado-por"):
            rm.promover(db, "vetvision-etapa0", 1, vacio, _ficha(tmp_path, "si"), destino)
    with pytest.raises(ValueError, match="no es promovible"):
        rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "no"), destino)
    with pytest.raises(ValueError, match="no es promovible"):
        rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", None, destino)
    assert rm.main(["promover", "--db", str(db), "--modelo", "vetvision-etapa0", "--version", "1"]) == 1
    cliente, _ = rm._cliente(db)
    with pytest.raises(Exception):
        cliente.get_model_version_by_alias("vetvision-etapa0", "champion")
    assert not destino.exists() and _hash_carpeta(RAIZ / "models") == antes


def test_promover_con_aprobacion_copia_los_archivos_y_mueve_el_alias(tmp_path):
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    rm.registrar(db, "vetvision-etapa0", f, "c1")
    pt = tmp_path / "m.pt"
    pt.write_bytes(b"pesos")
    onnx_dest, pt_dest = tmp_path / "oficial.onnx", tmp_path / "oficial.pt"
    assert rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), onnx_dest, pt_dest, pt, "supera la linea base") == 1
    cliente, _ = rm._cliente(db)
    v = cliente.get_model_version_by_alias("vetvision-etapa0", "champion")
    assert v.tags["aprobado_por"] == "Revisora Prueba" and v.tags["motivo_promocion"] == "supera la linea base"
    assert onnx_dest.exists() and pt_dest.read_bytes() == b"pesos"


def test_si_la_copia_del_registro_se_perdio_se_promueve_con_el_onnx_explicito_solo_si_pesa_lo_mismo(tmp_path):
    import shutil

    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    rm.registrar(db, "vetvision-etapa0", f, "c1", {"tamano_onnx_bytes": str(f.stat().st_size)})
    shutil.rmtree(tmp_path / "modelos_mlflow")                    # como en Colab: la copia del registro quedo en un disco que ya no existe
    shutil.rmtree(tmp_path / "modelos_registrados")               # y tampoco esta el respaldo (versiones registradas antes de que existiera)
    destino = tmp_path / "oficial.onnx"
    with pytest.raises(FileNotFoundError):                         # sin un archivo explicito no hay nada que promover
        rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), destino)
    otro = tmp_path / "otro.onnx"
    otro.write_bytes(f.read_bytes() + b"x")
    with pytest.raises(ValueError, match="no coincide"):           # un archivo de otro tamano no es la version registrada
        rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), destino, onnx=otro)
    cliente, _ = rm._cliente(db)
    with pytest.raises(Exception):
        cliente.get_model_version_by_alias("vetvision-etapa0", "champion")
    assert not destino.exists()
    assert rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), destino, onnx=f) == 1
    assert destino.read_bytes() == f.read_bytes()
    assert cliente.get_model_version_by_alias("vetvision-etapa0", "champion").version in (1, "1")


def test_si_la_copia_falla_no_queda_champion_ni_archivos_a_medias(tmp_path):
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    rm.registrar(db, "vetvision-etapa0", f, "c1")
    onnx_dest = tmp_path / "oficial.onnx"
    with pytest.raises(FileNotFoundError):                         # se pide copiar el .pt pero no existe
        rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), onnx_dest, tmp_path / "x.pt", tmp_path / "no.pt")
    cliente, _ = rm._cliente(db)
    with pytest.raises(Exception):
        cliente.get_model_version_by_alias("vetvision-etapa0", "champion")
    assert not onnx_dest.exists()


def test_marcar_champion_solo_mueve_el_alias_y_permite_volver_atras(tmp_path):
    db = tmp_path / "mlflow.db"
    for i in (1, 2):
        rm.registrar(db, "vetvision-etapa0", _onnx_sintetico(tmp_path / f"m{i}.onnx", i), f"c{i}")
    with pytest.raises(ValueError, match="aprobado-por"):
        rm.marcar_champion(db, "vetvision-etapa0", 1, "")
    rm.marcar_champion(db, "vetvision-etapa0", 2, "Revisora Prueba", "nuevo oficial")
    rm.marcar_champion(db, "vetvision-etapa0", 1, "Revisora Prueba", "se vuelve atras")
    cliente, _ = rm._cliente(db)
    assert int(cliente.get_model_version_by_alias("vetvision-etapa0", "champion").version) == 1


def test_registrar_nunca_lanza_con_una_base_inaccesible(tmp_path):
    f = _onnx_sintetico(tmp_path / "m.onnx")
    assert rm.registrar(tmp_path / "no" / "existe" / "x" / "mlflow.db", "vetvision-etapa0", f, "c1",
                        carpeta_artefactos="Z:/inaccesible/ni/creable\0") is None
    assert rm.registrar(tmp_path / "mlflow.db", "modelo-inventado", f, "c1") is None


def test_el_codigo_no_promueve_desde_ninguna_otra_parte():
    for ruta in ("scripts/entrenar_unico.py", "scripts/medir_confianza.py", "scripts/evaluar_corrida4.py", "src/evaluacion_unico.py",
                 "src/decision.py", "harness/promocion.py"):
        p = RAIZ / ruta
        if p.exists():
            assert "promover(" not in p.read_text(encoding="utf-8"), ruta


def test_el_respaldo_al_lado_de_la_base_alcanza_para_promover_si_la_copia_del_registro_se_perdio(tmp_path):
    import shutil

    local, drive = tmp_path / "sesion" / "mlflow.db", tmp_path / "drive" / "mlflow.db"
    local.parent.mkdir()
    drive.parent.mkdir()
    f = _onnx_sintetico(tmp_path / "m.onnx")
    assert rm.registrar(local, "vetvision-etapa0", f, "c1", {"tamano_onnx_bytes": str(f.stat().st_size)}, destino_db=drive) == 1
    respaldo = rm.ruta_de_respaldo(drive, "vetvision-etapa0", 1)
    assert respaldo.read_bytes() == f.read_bytes() and respaldo.parent.name == "modelos_registrados"
    shutil.rmtree(local.parent / "modelos_mlflow")                # se cerro la sesion: la copia del registro ya no esta
    destino = tmp_path / "oficial.onnx"
    assert rm.promover(drive, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), destino) == 1
    assert destino.read_bytes() == f.read_bytes()


def test_al_promover_otra_version_la_anterior_deja_de_figurar_como_vigente(tmp_path):
    db, f = tmp_path / "mlflow.db", _onnx_sintetico(tmp_path / "m.onnx")
    rm.registrar(db, "vetvision-etapa0", f, "c1")
    rm.registrar(db, "vetvision-etapa0", f, "c2")
    rm.promover(db, "vetvision-etapa0", 1, "Revisora Prueba", _ficha(tmp_path, "si"), tmp_path / "oficial1.onnx", motivo="primera")
    rm.promover(db, "vetvision-etapa0", 2, "Revisora Prueba", _ficha(tmp_path, "si"), tmp_path / "oficial2.onnx", motivo="segunda")
    cliente, _ = rm._cliente(db)
    assert int(cliente.get_model_version_by_alias("vetvision-etapa0", "champion").version) == 2
    v1, v2 = (cliente.get_model_version("vetvision-etapa0", str(n)) for n in (1, 2))
    assert v2.tags["rol"] == "champion" and v1.tags["rol"] == "retador" and v1.tags["reemplazada_por"] == "v2"

