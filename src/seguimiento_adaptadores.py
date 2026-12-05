"""Adaptadores: archivos de resultados de las Etapas 1 y 2 -> mediciones normalizadas (specs/009, research D2/D3).

Los scripts escriben JSON con formas parecidas pero con nombres de clave distintos (`img_auc`, `est_auc`,
`ic95_auc`, `est_auc_ic95_pacientes`...). Cada medición normalizada es un diccionario:

    nombre, auc, auc_desvio, auc_ic95_inf, auc_ic95_sup, n, n_pacientes, metricas{}, extra_params{},
    motivo_sin_auc, control

Sin torch ni pandas. Una clave desconocida se ignora; un valor ilegible nunca lanza.
"""
import math
import re

_CLAVES_AUC = ("est_auc", "img_auc", "auc")          # por orden: la AUC por estudio manda sobre la de imagen
_CLAVES_IC95 = ("ic95_auc", "est_auc_ic95_pacientes", "est_auc_ic95_bootstrap_pacientes", "ic95")
_CLAVES_N = ("n", "n_estudios", "n_imagenes")
_CLAVES_AUC_POR_FOLD = ("auc_por_fold", "auc_por_pliegue")
_USADAS = set(_CLAVES_AUC[:2]) | set(_CLAVES_IC95) | set(_CLAVES_N) | set(_CLAVES_AUC_POR_FOLD)


def _numero(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return None if (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)


def _media_desvio(v):
    """Un valor suelto, o [media, desvío] cuando el script resume varias repeticiones."""
    n = _numero(v)
    if n is not None:
        return n, None
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
        return _numero(v[0]), _numero(v[1])
    return None, None


def _intervalo(entrada):
    for clave in _CLAVES_IC95:
        v = entrada.get(clave)
        if isinstance(v, (list, tuple)) and len(v) == 2:
            lo, hi = _numero(v[0]), _numero(v[1])
            if lo is not None and hi is not None:
                return lo, hi
    return None, None


def _tiene_auc(entrada):
    return isinstance(entrada, dict) and any(c in entrada for c in _CLAVES_AUC)


def detectar_forma(resultados):
    """'etapa2' | 'generico' | None (no hay nada que registrar)."""
    if not isinstance(resultados, dict):
        return None
    if isinstance(resultados.get("todas"), dict) and isinstance(resultados.get("solo_no_sanas"), dict):
        return "etapa2"
    return "generico" if any(_tiene_auc(v) for v in resultados.values()) else None


def _de_entrada(nombre, e):
    auc = auc_desvio = None
    clave_auc = next((c for c in _CLAVES_AUC if c in e), None)
    if clave_auc:
        auc, auc_desvio = _media_desvio(e[clave_auc])
    inf, sup = _intervalo(e)
    n = None
    for c in _CLAVES_N:
        if c in e:
            valor, _ = _media_desvio(e[c])
            if valor is not None:
                n = int(valor)
                break
    metricas = {}
    for clave, valor in e.items():
        if clave in _USADAS or clave == clave_auc:
            continue
        if isinstance(valor, dict) and _numero(valor.get("auc")) is not None:
            metricas[clave] = _numero(valor["auc"])                      # p. ej. auc/fuente=X: {"auc", "n"}
            continue
        medio, _ = _media_desvio(valor)
        if medio is not None:
            metricas[clave] = medio
    for clave in _CLAVES_AUC_POR_FOLD:
        for k, v in enumerate(e.get(clave) or []):
            if _numero(v) is not None:
                metricas[f"auc_fold_{k}"] = _numero(v)
    if "img_auc" in e and clave_auc != "img_auc":
        medio, _ = _media_desvio(e["img_auc"])
        if medio is not None:
            metricas["img_auc"] = medio
    # `<metodo>/rep<k>`: la repeticion k es la semilla k de la misma medicion (se agrupan solas)
    extra_params = {}
    rep = re.match(r"^(.*)/rep(\d+)$", str(nombre))
    if rep:
        nombre, extra_params["semilla"] = rep.group(1), int(rep.group(2))
    return {"nombre": nombre, "auc": auc, "auc_desvio": auc_desvio, "auc_ic95_inf": inf, "auc_ic95_sup": sup,
            "n": n, "n_pacientes": None, "metricas": metricas, "extra_params": extra_params,
            "motivo_sin_auc": None if auc is not None else "AUC no calculable (una sola clase o muy pocas muestras)",
            "control": "CONTROL" in str(nombre)}


def _etapa2(r):
    metricas, hallazgos = {}, [h for h in (r.get("hallazgos") or []) if isinstance(h, str)]
    for h in hallazgos or list((r.get("todas") or {})):
        t, s = (r.get("todas") or {}).get(h) or {}, (r.get("solo_no_sanas") or {}).get(h) or {}
        for clave, valor in (("auc", t.get("auc")), ("positivos", t.get("positivos")), ("auc_solo_no_sanas", s.get("auc"))):
            if _numero(valor) is not None:
                metricas[f"{clave}/{h}"] = _numero(valor)
        ic = t.get("ic95")
        if isinstance(ic, (list, tuple)) and len(ic) == 2 and None not in ic:
            metricas[f"auc_ic95_inf/{h}"], metricas[f"auc_ic95_sup/{h}"] = _numero(ic[0]), _numero(ic[1])
    for clave in ("macro_todas", "macro_solo_no_sanas"):
        if _numero(r.get(clave)) is not None:
            metricas[clave] = _numero(r[clave])
    auc = _numero(r.get("macro_todas"))
    n = _numero(r.get("n_imagenes"))
    p = _numero(r.get("n_pacientes"))
    return [{"nombre": "etapa2", "auc": auc, "auc_desvio": None, "auc_ic95_inf": None, "auc_ic95_sup": None,
             "n": int(n) if n is not None else None, "n_pacientes": int(p) if p is not None else None,
             "metricas": metricas, "extra_params": {"n_hallazgos": len(hallazgos or (r.get("todas") or {}))},
             "motivo_sin_auc": None if auc is not None else "sin AUC macro", "control": False}]


def adaptar(resultados, forma=None):
    """Lista de mediciones normalizadas (vacía si la forma no se reconoce)."""
    forma = forma or detectar_forma(resultados)
    if forma == "etapa2":
        return _etapa2(resultados)
    if forma == "generico":
        # `.../RESUMEN` es un derivado (media de las repeticiones ya registradas): no se registra como medicion aparte
        return [_de_entrada(k, v) for k, v in resultados.items() if _tiene_auc(v) and not str(k).endswith("/RESUMEN")]
    return []
