"""Verificacion del registro de mediciones con MLflow (specs/009-seguimiento-mediciones-mlflow, US5).

Dos comprobaciones:
  * contrato: specs/009-.../contracts/registro-medicion.yaml coincide con las constantes de src/seguimiento.py;
  * registro: cada corrida de un `mlflow.db` tiene las etiquetas obligatorias, valores permitidos, n y AUC (o el motivo)
    si esta terminada, las etiquetas de importacion si es importada, y NINGUN valor con forma de identificador de
    paciente. Los valores detectados nunca se imprimen.

Un registro inexistente o sin corridas es `sin_verificacion`, nunca `ok`.
"""
from pathlib import Path

import yaml

from harness import Resultado

RAIZ = Path(__file__).resolve().parent.parent
CONTRATO = RAIZ / "specs" / "009-seguimiento-mediciones-mlflow" / "contracts" / "registro-medicion.yaml"
REGISTROS_POR_DEFECTO = (RAIZ / "mlflow" / "mlflow.db", RAIZ / "mlflow_colab" / "mlflow.db")
CONTRATO_UNICO = RAIZ / "specs" / "010-modelo-unico-tres-salidas" / "contracts" / "registro-unico.yaml"
VERIFICACION = "seguimiento"


def validar_contrato(ruta=CONTRATO):
    from src import seguimiento as codigo

    contrato = yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))
    pares = (
        ("etiquetas_obligatorias", list(codigo.ETIQUETAS_OBLIGATORIAS)),
        ("etiquetas_solo_importadas", list(codigo.ETIQUETAS_SOLO_IMPORTADAS)),
        ("experimentos", sorted(codigo.EXPERIMENTOS.values())),
        ("valores_permitidos", {k: list(v) for k, v in codigo.VALORES_PERMITIDOS.items()}),
    )
    res = []
    for campo, obtenido in pares:
        esperado = contrato.get(campo)
        if campo == "experimentos":
            esperado = sorted(esperado or [])
        if esperado != obtenido:
            res.append(Resultado(VERIFICACION, "falla", ubicacion=f"{Path(ruta).name} > {campo}", regla="contrato = codigo",
                                 esperado=str(esperado), obtenido=str(obtenido),
                                 mensaje="el contrato del registro no coincide con src/seguimiento.py"))
    res += _validar_contrato_unico(ruta)
    return res or [Resultado(VERIFICACION, "ok", ubicacion=Path(ruta).name, mensaje="contrato del registro = codigo")]


def _validar_contrato_unico(ruta_009, ruta=None):
    """Contrato de la spec 010 (etiquetas opcionales): se verifica solo junto al contrato real de la spec 009,
    para que un contrato de prueba de la 009 no dependa de el. Si el archivo no existe, no hay nada que comparar."""
    from src import seguimiento as codigo

    ruta = Path(ruta or CONTRATO_UNICO)
    if Path(ruta_009) != CONTRATO or not ruta.exists():
        return []
    contrato = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    pares = (
        ("etiquetas_opcionales", list(codigo.ETIQUETAS_OPCIONALES)),
        ("experimentos_adicionales", list(codigo.EXPERIMENTOS_ADICIONALES)),
        ("valores_permitidos", {k: list(v) for k, v in codigo.VALORES_PERMITIDOS_OPCIONALES.items()}),
    )
    res = []
    for campo, obtenido in pares:
        if contrato.get(campo) != obtenido:
            res.append(Resultado(VERIFICACION, "falla", ubicacion=f"{ruta.name} > {campo}", regla="contrato = codigo",
                                 esperado=str(contrato.get(campo)), obtenido=str(obtenido),
                                 mensaje="el contrato de la spec 010 no coincide con src/seguimiento.py"))
    return res


def _corridas(db):
    import mlflow

    mlflow.set_tracking_uri("sqlite:///" + str(Path(db).resolve()).replace("\\", "/"))
    from src.seguimiento import EXPERIMENTOS, EXPERIMENTOS_ADICIONALES

    cliente = mlflow.MlflowClient()
    nombres_exp = list(EXPERIMENTOS.values()) + list(EXPERIMENTOS_ADICIONALES)
    experimentos = [e for e in (cliente.get_experiment_by_name(n) for n in nombres_exp) if e]
    if not experimentos:
        return [], {}
    corridas = mlflow.search_runs(experiment_ids=[e.experiment_id for e in experimentos], output_format="list")
    return corridas, {e.experiment_id: e.name for e in experimentos}


def validar_registro(db):
    from src.seguimiento import (ETIQUETAS_HUELLA, ETIQUETAS_OBLIGATORIAS, ETIQUETAS_SOLO_IMPORTADAS, EXPERIMENTOS_ADICIONALES,
                                 PATRONES_IDENTIFICADOR, VALORES_PERMITIDOS, VALORES_PERMITIDOS_OPCIONALES, _FORMA_HUELLA)

    db = Path(db)
    if not db.exists():
        return [Resultado(VERIFICACION, "sin_verificacion", ubicacion=db.name, mensaje="no hay registro para verificar")]
    corridas, nombres = _corridas(db)
    if not corridas:
        return [Resultado(VERIFICACION, "sin_verificacion", ubicacion=db.name,
                          mensaje="el registro no tiene corridas de las Etapas 0, 1 o 2")]
    res = []
    for r in corridas:
        t, m, p = r.data.tags, r.data.metrics, r.data.params
        ubic = f"{nombres.get(r.info.experiment_id, '?')}/{t.get('mlflow.runName', '?')} [{r.info.run_id[:8]}]"
        # las versiones de modelo (vetvision-modelos) no son mediciones: solo se les revisa la privacidad y las etiquetas opcionales
        es_modelo = nombres.get(r.info.experiment_id) in EXPERIMENTOS_ADICIONALES
        for clave, validos in VALORES_PERMITIDOS_OPCIONALES.items():
            if t.get(clave) and t[clave] not in validos:
                res.append(Resultado(VERIFICACION, "falla", ubic, "valores permitidos (opcionales)",
                                     mensaje=f"{clave} fuera de los valores permitidos ({', '.join(validos)})"))
        for clave in ETIQUETAS_HUELLA:
            if t.get(clave) and not _FORMA_HUELLA.match(t[clave]):
                res.append(Resultado(VERIFICACION, "falla", ubic, "huellas", mensaje=f"{clave} no es un hash de 12 caracteres"))
        if es_modelo:
            candidatos = {"nombre de la corrida": t.get("mlflow.runName", ""), **{f"etiqueta {k}": v for k, v in t.items()},
                          **{f"parametro {k}": v for k, v in p.items()}}
            for donde, valor in candidatos.items():
                if any(pat.search(str(valor)) for pat in PATRONES_IDENTIFICADOR):
                    res.append(Resultado(VERIFICACION, "falla", ubic, "sin identificadores de pacientes",
                                         mensaje=f"{donde} tiene forma de identificador de paciente (valor no mostrado)"))
            continue
        faltan = [e for e in ETIQUETAS_OBLIGATORIAS if not t.get(e)]
        if faltan:
            res.append(Resultado(VERIFICACION, "falla", ubic, "etiquetas obligatorias", mensaje="falta la etiqueta: " + ", ".join(faltan)))
        for clave, validos in VALORES_PERMITIDOS.items():
            if t.get(clave) and t[clave] not in validos:
                res.append(Resultado(VERIFICACION, "falla", ubic, "valores permitidos",
                                     mensaje=f"{clave} fuera de los valores permitidos ({', '.join(validos)})"))
        # una importada puede no traer n (el archivo historico no lo decia): no se inventa
        necesita_n = t.get("origen") != "importada"
        if t.get("estado_medicion") == "terminada" and (
                (necesita_n and "n" not in m) or ("auc" not in m and not t.get("motivo_sin_auc"))):
            res.append(Resultado(VERIFICACION, "falla", ubic, "terminada = n y auc",
                                 mensaje="una corrida terminada necesita la metrica n y la AUC (o la etiqueta motivo_sin_auc)"))
        if t.get("origen") == "importada":
            faltan_imp = [e for e in ETIQUETAS_SOLO_IMPORTADAS if not t.get(e)]
            if faltan_imp:
                res.append(Resultado(VERIFICACION, "falla", ubic, "importada",
                                     mensaje="a la corrida importada le falta: " + ", ".join(faltan_imp)))
        candidatos = {"nombre de la corrida": t.get("mlflow.runName", ""), **{f"etiqueta {k}": v for k, v in t.items()},
                      **{f"parametro {k}": v for k, v in p.items()}}
        for donde, valor in candidatos.items():
            if any(pat.search(str(valor)) for pat in PATRONES_IDENTIFICADOR):
                res.append(Resultado(VERIFICACION, "falla", ubic, "sin identificadores de pacientes",
                                     mensaje=f"{donde} tiene forma de identificador de paciente (valor no mostrado)"))
    return res or [Resultado(VERIFICACION, "ok", ubicacion=db.name, mensaje=f"{len(corridas)} corrida(s) verificadas")]


def validar_todo(db=None):
    res = validar_contrato()
    registros = [Path(db)] if db else [r for r in REGISTROS_POR_DEFECTO if r.exists()]
    if not registros:
        return res + [Resultado(VERIFICACION, "sin_verificacion", mensaje="no hay un registro de mediciones local para verificar")]
    for r in registros:
        res += validar_registro(r)
    return res
