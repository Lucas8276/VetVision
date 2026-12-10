"""Registro de versiones de modelo (specs/010, FR-013 y FR-030, research D14). Complementa a src/seguimiento.py.

Cada ONNX entrenado y TERMINADO se registra como una version de un modelo registrado (`vetvision-etapa0|1|2|unico`) en
el experimento aparte `vetvision-modelos`, con la firma fijada a mano (float32 [-1, 1, 512, 512]), la corrida de origen
como etiqueta y `rol=retador`. Nunca promueve: `promover` es una orden aparte que exige `aprobado_por` y no se llama desde
ninguna otra parte del codigo. Registrar nunca interrumpe: ante cualquier falla avisa y devuelve None.

CLI: python -m src.registro_modelos {registrar,listar,promover} --db <mlflow.db> ...
"""
import argparse
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

from src.seguimiento import _avisar, valor_seguro

EXPERIMENTO_MODELOS = "vetvision-modelos"
MODELOS = ("vetvision-etapa0", "vetvision-etapa1", "vetvision-etapa2", "vetvision-unico")
ETIQUETAS_DE_VERSION = ("corrida_origen", "huella_validacion", "variante_imagen", "procesamiento", "rol", "promovible",
                        "grupo_semillas", "puntaje", "alternativa", "receta", "ponderacion", "cabezas", "tamano_onnx_bytes", "candidato")
FORMA_ENTRADA = [-1, 1, 512, 512]
NO_REGISTRABLES = ("fallida", "incompleta")


def _uri(db):
    return "sqlite:///" + str(Path(db).resolve()).replace("\\", "/")


def _firma():
    import numpy as np
    from mlflow.models import ModelSignature
    from mlflow.types import Schema, TensorSpec

    return ModelSignature(inputs=Schema([TensorSpec(np.dtype("float32"), tuple(FORMA_ENTRADA), "input")]))


def _volcar(db, destino):
    """Copia atomica de la base local a su destino (Drive), como Seguimiento._volcar."""
    if not destino or Path(destino).resolve() == Path(db).resolve():
        return
    tmp = Path(str(destino) + ".tmp")
    a, b = sqlite3.connect(db), sqlite3.connect(tmp)
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    os.replace(tmp, destino)


CARPETA_RESPALDO = "modelos_registrados"


def ruta_de_respaldo(db, nombre_modelo, version):
    """Donde queda la copia del ONNX de una version, al lado de la base (`db`)."""
    return Path(db).resolve().parent / CARPETA_RESPALDO / f"{nombre_modelo}_v{version}.onnx"


def _respaldar(onnx, db, nombre_modelo, version):
    """Copia el ONNX al lado de la base de destino (Drive). En Colab la copia propia del registro queda en el disco de la
    sesion y se pierde al cerrarla; esta es la que sobrevive. Si falla se avisa, pero no se interrumpe nada."""
    try:
        destino = ruta_de_respaldo(db, nombre_modelo, version)
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".tmp")
        shutil.copyfile(onnx, tmp)
        os.replace(tmp, destino)
    except Exception as e:  # noqa: BLE001
        _avisar(f"no se pudo respaldar el ONNX de la version {version} ({type(e).__name__}: {str(e)[:120]}).")


def _cliente(db, carpeta_artefactos=None):
    import mlflow
    from mlflow import MlflowClient

    uri = _uri(db)
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    cliente = MlflowClient(tracking_uri=uri, registry_uri=uri)
    exp = cliente.get_experiment_by_name(EXPERIMENTO_MODELOS)
    if exp is None:
        destino = Path(carpeta_artefactos or Path(db).resolve().parent / "modelos_mlflow").resolve()
        destino.mkdir(parents=True, exist_ok=True)
        exp_id = cliente.create_experiment(EXPERIMENTO_MODELOS, artifact_location=destino.as_uri())
    else:
        exp_id = exp.experiment_id
    return cliente, exp_id


def razon_de_no_registro(estado, humo):
    """Texto si la corrida NO debe registrarse como version, o None si corresponde registrarla."""
    if humo:
        return "corrida de humo"
    if estado in NO_REGISTRABLES:
        return f"corrida {estado}"
    if estado != "terminada":
        return f"estado desconocido {estado!r}"
    return None


def registrar(db, nombre_modelo, onnx, corrida_origen, etiquetas=None, estado="terminada", humo=False,
              carpeta_artefactos=None, destino_db=None):
    """Registra `onnx` como version de `nombre_modelo`. Devuelve el numero de version (int) o None (nunca lanza)."""
    try:
        razon = razon_de_no_registro(estado, humo)
        if razon:
            _avisar(f"no se registra la version ({razon}).")
            return None
        if nombre_modelo not in MODELOS:
            raise ValueError(f"modelo desconocido {nombre_modelo!r} (validos: {', '.join(MODELOS)})")
        import mlflow
        import onnx as onnx_lib

        cliente, exp_id = _cliente(db, carpeta_artefactos)
        modelo = onnx_lib.load(str(onnx))
        limpias = {}
        for k, v in {**(etiquetas or {}), "corrida_origen": corrida_origen}.items():
            seguro = valor_seguro(v)
            if seguro is None:
                _avisar(f"etiqueta '{k}' descartada (con forma de identificador).")
                continue
            limpias[str(k)] = seguro
        limpias.setdefault("rol", "retador")
        limpias.setdefault("promovible", "no")
        with mlflow.start_run(experiment_id=exp_id, run_name=f"{nombre_modelo}-{limpias['corrida_origen'][:20]}") as run:
            info = mlflow.onnx.log_model(modelo, name="modelo", signature=_firma(), registered_model_name=nombre_modelo)
            for k, v in limpias.items():
                mlflow.set_tag(k, v)
            version = int(info.registered_model_version)
        for k, v in limpias.items():
            if k in ETIQUETAS_DE_VERSION:
                cliente.set_model_version_tag(nombre_modelo, str(version), k, v)
        _respaldar(onnx, destino_db or db, nombre_modelo, version)
        _volcar(db, destino_db)
        print(f"MLflow: version {version} de '{nombre_modelo}' registrada (rol={limpias['rol']}).", flush=True)
        return version
    except Exception as e:  # noqa: BLE001 - registrar nunca interrumpe
        _avisar(f"no se pudo registrar la version ({type(e).__name__}: {str(e)[:160]}).")
        return None


def alias_mediana(db, nombre_modelo, grupo, destino_db=None):
    """`challenger` queda en la version de la semilla con la MEDIANA del puntaje dentro de su grupo (empate par: la menor).

    Las demas versiones del grupo conservan `rol=retador` sin alias (un alias apunta a una sola version)."""
    try:
        cliente, _ = _cliente(db)
        versiones = [v for v in cliente.search_model_versions(f"name = '{nombre_modelo}'")
                     if v.tags.get("grupo_semillas") == grupo and v.tags.get("puntaje") not in (None, "")]
        if not versiones:
            return None
        ordenadas = sorted(versiones, key=lambda v: (float(v.tags["puntaje"]), int(v.version)))
        elegida = ordenadas[(len(ordenadas) - 1) // 2]
        cliente.set_registered_model_alias(nombre_modelo, "challenger", elegida.version)
        _volcar(db, destino_db)
        return int(elegida.version)
    except Exception as e:  # noqa: BLE001
        _avisar(f"no se pudo fijar el alias ({type(e).__name__}: {str(e)[:160]}).")
        return None


def listar(db, salida=print):
    cliente, _ = _cliente(db)
    n = 0
    for m in cliente.search_registered_models():
        alias = {}
        for a, v in (m.aliases or {}).items():
            alias.setdefault(str(v), []).append(a)
        for v in sorted(cliente.search_model_versions(f"name = '{m.name}'"), key=lambda v: int(v.version)):
            salida(f"{m.name} v{v.version}  rol={v.tags.get('rol', '-')}  alias={','.join(alias.get(str(v.version), [])) or '-'}"
                   f"  origen={v.tags.get('corrida_origen', '-')}")
            n += 1
    return n


def _exigir_aprobacion(aprobado_por):
    if not aprobado_por or not str(aprobado_por).strip():
        raise ValueError("promover exige --aprobado-por (la aprobacion humana no se omite)")
    persona = valor_seguro(aprobado_por)
    if persona is None:
        raise ValueError("--aprobado-por no puede tener forma de identificador de paciente")
    return persona


def _retirar_champion_anterior(cliente, nombre_modelo, nueva_version):
    """La version que tenia el alias `champion` y lo pierde vuelve a `rol=retador` (no queda dos versiones marcadas como vigentes)."""
    try:
        anterior = cliente.get_model_version_by_alias(nombre_modelo, "champion")
    except Exception:  # noqa: BLE001 - sin champion previo no hay nada que retirar
        return
    if str(anterior.version) != str(nueva_version):
        cliente.set_model_version_tag(nombre_modelo, str(anterior.version), "rol", "retador")
        cliente.set_model_version_tag(nombre_modelo, str(anterior.version), "reemplazada_por", f"v{nueva_version}")


def promover(db, nombre_modelo, version, aprobado_por, promocion, copiar_onnx_a, copiar_pt_a=None, pt=None, motivo="", destino_db=None, onnx=None):
    """Promueve una version a `champion`: copia el ONNX (y el .pt si se da) y mueve el alias en UNA operacion que registra el motivo.

    El ONNX sale de la copia que guarda el registro. Si esa copia ya no existe (en Colab queda en el disco de la sesion y se
    pierde al cerrarla), se usa el respaldo que `registrar` deja al lado de la base (`modelos_registrados/`) o, si se da,
    `onnx` (el archivo que dejo el entrenamiento); en los dos casos solo si pesa lo mismo que la version registrada
    (`tamano_onnx_bytes`); si no coincide, se niega.

    Exige `aprobado_por` (una persona) y un `promocion.json` con `promovible=si` (harness promocion). Sin eso se NIEGA sin tocar
    nada. Volver atras es mover el alias a la version anterior (`marcar_champion`). NO lo llama ninguna otra parte del codigo."""
    persona = _exigir_aprobacion(aprobado_por)
    ficha = json.loads(Path(promocion).read_text(encoding="utf-8")) if promocion and Path(promocion).exists() else {}
    if ficha.get("promovible") != "si":
        raise ValueError("el candidato no es promovible: falta promocion.json con promovible=si (compuertas G1 a G9)")
    cliente, _ = _cliente(db)
    v = cliente.get_model_version(nombre_modelo, str(version))
    import mlflow

    try:
        onnxs = sorted(Path(mlflow.artifacts.download_artifacts(artifact_uri=v.source)).rglob("*.onnx"))
    except Exception:  # noqa: BLE001 - la copia del registro puede no existir mas; se intenta con el archivo explicito
        onnxs = []
    if not onnxs:
        respaldos = [r for r in (ruta_de_respaldo(d, nombre_modelo, version) for d in (destino_db, db) if d) if r.exists()]
        if not onnx and respaldos:
            onnx = respaldos[0]                            # la copia que `registrar` dejo al lado de la base
        if not onnx or not Path(onnx).exists():
            raise FileNotFoundError("la copia del registro no esta disponible y no se dio un --onnx que exista")
        esperado, real = v.tags.get("tamano_onnx_bytes"), Path(onnx).stat().st_size
        if esperado is None or int(esperado) != real:
            raise ValueError(f"el --onnx no coincide con la version registrada (pesa {real} bytes; la version registra {esperado})")
        onnxs = [Path(onnx)]
    if copiar_pt_a and (not pt or not Path(pt).exists()):
        raise FileNotFoundError("falta el .pt de la version para copiarlo")
    copiado = []
    try:                                                   # todo o nada: si algo falla se deshace lo copiado
        for origen, destino in ((onnxs[0], copiar_onnx_a), (pt, copiar_pt_a)):
            if destino:
                destino = Path(destino)
                previo = destino.read_bytes() if destino.exists() else None
                shutil.copy(origen, destino)
                copiado.append((destino, previo))
        _retirar_champion_anterior(cliente, nombre_modelo, v.version)
        cliente.set_registered_model_alias(nombre_modelo, "champion", v.version)
        for k, val in (("rol", "champion"), ("aprobado_por", persona), ("motivo_promocion", valor_seguro(motivo) or "sin motivo")):
            cliente.set_model_version_tag(nombre_modelo, str(v.version), k, val)
    except Exception:
        for destino, previo in copiado:
            if previo is None:
                destino.unlink(missing_ok=True)
            else:
                destino.write_bytes(previo)
        raise
    _volcar(db, destino_db)
    return int(v.version)


def marcar_champion(db, nombre_modelo, version, aprobado_por, motivo="", destino_db=None):
    """Mueve SOLO el alias `champion` (no copia nada): documenta el modelo vigente (Corrida 4 = version 1) o vuelve atras
    a una version anterior. Exige aprobacion humana igual que `promover`."""
    persona = _exigir_aprobacion(aprobado_por)
    cliente, _ = _cliente(db)
    v = cliente.get_model_version(nombre_modelo, str(version))
    _retirar_champion_anterior(cliente, nombre_modelo, v.version)
    cliente.set_registered_model_alias(nombre_modelo, "champion", v.version)
    for k, val in (("rol", "champion"), ("aprobado_por", persona), ("motivo_promocion", valor_seguro(motivo) or "sin motivo")):
        cliente.set_model_version_tag(nombre_modelo, str(v.version), k, val)
    _volcar(db, destino_db)
    return int(v.version)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m src.registro_modelos", description="Versiones de modelo (spec 010)")
    sub = ap.add_subparsers(dest="comando", required=True)
    r = sub.add_parser("registrar")
    r.add_argument("--db", required=True)
    r.add_argument("--modelo", required=True, choices=MODELOS)
    r.add_argument("--onnx", required=True)
    r.add_argument("--corrida-origen", required=True)
    r.add_argument("--grupo-semillas", default=None)
    r.add_argument("--puntaje", default=None)
    l = sub.add_parser("listar")
    l.add_argument("--db", required=True)
    p = sub.add_parser("promover")
    p.add_argument("--db", required=True)
    p.add_argument("--modelo", required=True, choices=MODELOS)
    p.add_argument("--version", required=True, type=int)
    p.add_argument("--aprobado-por", default="")
    p.add_argument("--promocion", default=None, help="promocion.json con promovible=si (harness promocion)")
    p.add_argument("--copiar-onnx-a", default=None)
    p.add_argument("--copiar-pt-a", default=None)
    p.add_argument("--pt", default=None)
    p.add_argument("--onnx", default=None, help="ONNX del entrenamiento, si la copia del registro ya no existe (se verifica su tamano)")
    p.add_argument("--motivo", default="")
    p.add_argument("--solo-alias", action="store_true", help="solo mueve el alias champion (documentar lo vigente o volver atras)")
    a = ap.parse_args(argv)
    if a.comando == "registrar":
        et = {k: v for k, v in (("grupo_semillas", a.grupo_semillas), ("puntaje", a.puntaje)) if v}
        return 0 if registrar(a.db, a.modelo, a.onnx, a.corrida_origen, et) else 1
    if a.comando == "listar":
        listar(a.db)
        return 0
    try:
        if a.solo_alias:
            v = marcar_champion(a.db, a.modelo, a.version, a.aprobado_por, a.motivo)
        else:
            v = promover(a.db, a.modelo, a.version, a.aprobado_por, a.promocion, a.copiar_onnx_a, a.copiar_pt_a, a.pt, a.motivo, onnx=a.onnx)
    except (ValueError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"'{a.modelo}' v{v} es ahora champion (aprobado por {a.aprobado_por}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
