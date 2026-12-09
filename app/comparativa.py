"""Comparativa entre el modelo unico y los modelos separados sobre la MISMA placa (spec 010, FR-035).

No decide nada ni cambia el borrador del estudio: muestra, lado a lado, que respondio cada juego de modelos, con que
probabilidad, contra que umbral y cual es la eficacia medida de cada uno. Se calcula a pedido sobre la imagen guardada.

`REFERENCIAS` son las cifras medidas de cada juego. No salen de la placa que se esta mirando: son el resultado de las
evaluaciones registradas (ver `fuente` en cada una). Donde los conjuntos de evaluacion son distintos se dice, porque esas
cifras no se pueden comparar entre si.
"""
import time

from app import mapas
from app.modelos_ia import CabezaUnico, nivel_de_confianza, preparar_entrada, preparar_entrada_unico

REFERENCIAS = {
    "nuevo": {
        "descripcion": "Una sola red con tres salidas (DenseNet-121, receta parcial, semilla 42). Vigente en el registro desde el 2026-12-09.",
        "region": {"metrica": "balanced accuracy", "valor": 0.9109, "n": 1385, "comparable": True,
                   "sobre": "placas de perro de la UNNE, sin pacientes compartidos con el entrenamiento",
                   "ademas": "Acepta como tórax el 99,6 % y el 100 % de las placas de otros dos equipos (VetXRay, n = 939 y 338)."},
        "triaje": {"metrica": "AUC", "valor": 0.7891, "desvio": 0.0016, "n": 1277, "comparable": False,
                   "sobre": "placas de perro de VetXRay; media de 3 semillas"},
        "hallazgos": {"metrica": "AUC media de los 5 hallazgos", "valor": 0.7725, "desvio": 0.0049, "n": 1277, "comparable": False,
                      "sobre": "placas de perro de VetXRay; media de 3 semillas",
                      "por_clase": {"pleural_effusion": 0.9005, "alveolar_pattern": 0.7707, "interstitial_pattern": 0.7609,
                                    "cardiomegaly": 0.7271, "bronchial_pattern": 0.7033}},
        "fuente": "specs/010-modelo-unico-tres-salidas (cuadernos 03 y 04, registro de MLflow)",
    },
    "anterior": {
        "descripcion": "Tres redes separadas, una por etapa. La de región es la Corrida 4, el modelo oficial hasta el 2026-12-09.",
        "region": {"metrica": "balanced accuracy", "valor": 0.9040, "n": 1385, "comparable": True,
                   "sobre": "las mismas placas de perro de la UNNE que el modelo nuevo",
                   "ademas": "Acepta como tórax el 55,8 % y el 73,7 % de las placas de otros dos equipos (VetXRay, n = 939 y 338)."},
        "triaje": {"metrica": "AUC", "valor": 0.8097, "n": 7547, "comparable": False,
                   "sobre": "imágenes de perros y gatos de VetXRay; otro conjunto de evaluación que el del modelo nuevo"},
        "hallazgos": {"metrica": "AUC media de sus 8 salidas", "valor": 0.7854, "comparable": False,
                      "sobre": "VetXRay; incluye tres salidas que la aplicación ya no propone y otro conjunto de evaluación",
                      "por_clase": {}},
        "fuente": "ENTRENAMIENTOS.md y specs/010-modelo-unico-tres-salidas (cuaderno 04, compuerta G5)",
    },
}
ETIQUETAS = {"nuevo": "Modelo nuevo (único)", "anterior": "Modelos anteriores (separados)"}


def partes(modelos):
    """(region, triaje, hallazgos) de un juego de modelos; cada uno puede faltar."""
    region = next((m for m in modelos if m.papel == "region"), None)
    hallazgos = next((m for m in modelos if getattr(m, "multietiqueta", False)), None)
    triaje = next((m for m in modelos if m.papel == "hallazgos" and not getattr(m, "multietiqueta", False)), None)
    return region, triaje, hallazgos


def juegos(registro):
    """{"nuevo": [...], "anterior": [...]} si la aplicacion tiene los dos juegos cargados; si no, {}."""
    anteriores = list(getattr(registro, "anteriores", None) or [])
    if not anteriores or not any(isinstance(m, CabezaUnico) for m in registro.modelos):
        return {}
    return {"nuevo": list(registro.modelos), "anterior": anteriores}


def _respuesta(identificador, modelos, ruta_imagen):
    region, triaje, hallazgos = partes(modelos)
    inicio = time.perf_counter()
    fila = {"id": identificador, "etiqueta": ETIQUETAS[identificador], "referencia": REFERENCIAS[identificador],
            "region": None, "triaje": None, "hallazgos": None, "motivo_sin_hallazgos": None}
    if region is None:
        fila["motivo_sin_hallazgos"] = "Este juego no tiene un modelo de región cargado."
    else:
        p = region.predecir(ruta_imagen)
        fila["region"] = {"modelo": region.nombre, "etiqueta": p.etiqueta, "confianza": p.confianza,
                          "nivel": nivel_de_confianza(p.confianza), "p_torax": p.probabilidades.get("TORAX"), "umbral": 0.5}
        if p.etiqueta != "TORAX":
            fila["motivo_sin_hallazgos"] = "Su puerta de región no la tomó como tórax: no evalúa triaje ni hallazgos."
    if fila["motivo_sin_hallazgos"] is None:
        if triaje is not None:
            pt = triaje.predecir(ruta_imagen)
            fila["triaje"] = {"modelo": triaje.nombre, "etiqueta": pt.etiqueta, "p_no_sano": pt.probabilidades.get("NO_SANO"),
                              "umbral": 0.5, "calibrado": bool(getattr(triaje, "calibrado", False))}
        if hallazgos is not None:
            todas = (hallazgos.probabilidades_hallazgos(ruta_imagen) if hasattr(hallazgos, "probabilidades_hallazgos")
                     else hallazgos.predecir_hallazgos(ruta_imagen))
            umbral = float(getattr(hallazgos, "umbral", 0.5))
            mapa = getattr(hallazgos, "hallazgo_por_clase", {}) or {}
            fila["hallazgos"] = {"modelo": hallazgos.nombre, "umbral": umbral, "evaluados": [
                {"clase": c, "tipo": mapa.get(c, c), "probabilidad": float(q), "propuesto": bool(q >= umbral),
                 "auc": REFERENCIAS[identificador]["hallazgos"]["por_clase"].get(c)} for c, q in todas]}
    fila["tiempo_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
    return fila


def comparar(registro, ruta_imagen):
    """Respuesta de los dos juegos sobre una placa. `disponible=False` si la aplicacion tiene un solo juego."""
    j = juegos(registro)
    if not j:
        return {"disponible": False,
                "motivo": "La comparativa necesita el modelo único y los modelos separados cargados a la vez.", "respuestas": []}
    respuestas = [_respuesta(i, j[i], ruta_imagen) for i in ("nuevo", "anterior")]
    etiquetas = [r["region"]["etiqueta"] for r in respuestas if r["region"]]
    return {"disponible": True, "respuestas": respuestas,
            "coinciden_en_region": len(etiquetas) == 2 and etiquetas[0] == etiquetas[1]}


def mapa_png(registro, identificador, salida, ruta_imagen):
    """PNG del mapa de calor de una salida (`region`, `triaje` o el nombre de un hallazgo) de un juego de modelos."""
    j = juegos(registro)
    if identificador not in j:
        raise mapas.MapaNoDisponible("ese juego de modelos no está cargado")
    region, triaje, hallazgos = partes(j[identificador])
    modelo = {"region": region, "triaje": triaje}.get(salida, hallazgos)
    if modelo is None or not getattr(modelo, "ruta", None):
        raise mapas.MapaNoDisponible("no hay un modelo para esa salida")
    unico = isinstance(modelo, CabezaUnico)
    entrada = (preparar_entrada_unico if unico else preparar_entrada)(ruta_imagen)
    mapa = mapas.mapa_de_activacion(modelo.ruta, entrada, salida, clases=modelo.clases, cabeza=modelo.cabeza if unico else None)
    return mapas.superponer(ruta_imagen, mapa)
