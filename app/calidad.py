"""Calidad tecnica de la placa cargada: ¿sirve para una buena interpretacion? (spec 004, FR-016).

Se evalua ANTES de la puerta de region y es un AVISO, nunca un bloqueo (igual que FR-002): el veterinario puede seguir.
Mide cuatro cosas sobre la imagen en gris reducida a 512 px de lado mayor:

  - contraste:   rango entre los percentiles 1 y 99 (0 a 255). Una placa casi uniforme no tiene informacion.
  - nitidez:     varianza del laplaciano. Una placa borrosa casi no tiene bordes. Un valor MUY alto es ruido, no detalle.
  - exposicion:  media del centro (muy oscura) y fraccion de pixeles quemados (muy clara).

LO QUE NO ES: no juzga el posicionamiento, la colimacion, los artefactos ni si la lesion se ve: eso lo decide quien lee
la placa. Es un filtro tecnico de lo evidente. Los cortes se calibraron con la bateria de region (344 imagenes) y con
degradaciones sinteticas de placas reales, NO con placas etiquetadas por un radiologo: `scripts/medir_calidad_bateria.py`
repite la medicion. Si un corte cambia, sube `VERSION_CRITERIOS`.
"""
import cv2
import numpy as np

VERSION_CRITERIOS = "c1"
LADO_MEDICION = 512

# (nivel «no apta», nivel «dudosa»). Menor que el corte = problema, salvo donde dice «mayor».
CORTES = {
    "contraste": (50.0, 100.0),         # rango p99 - p1
    "nitidez": (5.0, 15.0),             # varianza del laplaciano
    "ruido": (4000.0, 1500.0),          # varianza del laplaciano, MAYOR que el corte
    "oscura": (20.0, 30.0),             # media del centro
    "sin_brillo": (40.0, 60.0),         # percentil 95 de toda la imagen: ni las zonas claras llegan a brillar
    "sin_negro": (100.0, 60.0),         # percentil 5, MAYOR que el corte: ni las zonas oscuras llegan a ser negras
    "quemada": (0.25, 0.12),            # fraccion de pixeles >= 250, MAYOR que el corte
}
CENTRO_CLARO_DUDOSA = 230.0            # media del centro, MAYOR que el corte

NIVELES = ("apta", "dudosa", "no_apta")
ETIQUETAS = {"apta": "Apta para interpretar", "dudosa": "Calidad dudosa", "no_apta": "No apta para interpretar"}

_MENSAJES = {
    "contraste": "Contraste muy bajo: la placa se ve casi uniforme y casi no hay información para leer.",
    "nitidez": "La imagen está borrosa: casi no se distinguen bordes.",
    "ruido": "La imagen tiene mucho ruido o grano: puede ocultar detalles finos.",
    "oscura": "La placa está subexpuesta (muy oscura): se pierde el detalle de las zonas claras.",
    "quemada": "La placa está sobreexpuesta (partes quemadas): se pierde el detalle de las zonas oscuras.",
    "clara": "La placa se ve muy clara en el centro: puede estar sobreexpuesta o con la polaridad invertida.",
}
_ACCION = " Si podés, repetí la toma o volvé a exportarla del equipo."


def _reducir(gris):
    alto, ancho = gris.shape[:2]
    f = LADO_MEDICION / max(alto, ancho)
    if f == 1:
        return gris
    return cv2.resize(gris, (max(1, round(ancho * f)), max(1, round(alto * f))),
                      interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)


def medir(gris):
    """Metricas de una imagen en gris uint8 (2D)."""
    g = _reducir(gris)
    p1, p5, p95, p99 = np.percentile(g, [1, 5, 95, 99])
    alto, ancho = g.shape
    centro = g[alto // 4: 3 * alto // 4, ancho // 4: 3 * ancho // 4]
    return {
        "contraste": float(p99 - p1),
        "nitidez": float(cv2.Laplacian(g, cv2.CV_64F).var()),
        "media_centro": float(centro.mean()),
        "p5": float(p5),
        "p95": float(p95),
        "fraccion_quemada": float((g >= 250).mean()),
    }


def evaluar(gris):
    """{nivel, etiqueta, motivos: [{codigo, nivel, mensaje}], metricas, criterios}. `nivel` es el peor de los motivos."""
    m = medir(gris)
    motivos = []

    def agregar(codigo, nivel, clave_mensaje=None):
        motivos.append({"codigo": codigo, "nivel": nivel, "mensaje": _MENSAJES[clave_mensaje or codigo] + _ACCION})

    no_apta, dudosa = CORTES["contraste"]
    if m["contraste"] < no_apta:
        agregar("contraste", "no_apta")
    elif m["contraste"] < dudosa:
        agregar("contraste", "dudosa")
    no_apta, dudosa = CORTES["nitidez"]
    if m["nitidez"] < no_apta:
        agregar("nitidez", "no_apta")
    elif m["nitidez"] < dudosa:
        agregar("nitidez", "dudosa")
    no_apta, dudosa = CORTES["ruido"]
    if m["nitidez"] > no_apta:
        agregar("ruido", "no_apta")
    elif m["nitidez"] > dudosa:
        agregar("ruido", "dudosa")
    no_apta, dudosa = CORTES["oscura"]
    if m["media_centro"] < no_apta:
        agregar("oscura", "no_apta")
    elif m["media_centro"] < dudosa:
        agregar("oscura", "dudosa")
    no_apta, dudosa = CORTES["sin_brillo"]
    if not any(x["codigo"] == "oscura" for x in motivos):
        if m["p95"] < no_apta:
            agregar("oscura", "no_apta")
        elif m["p95"] < dudosa:
            agregar("oscura", "dudosa")
    no_apta, dudosa = CORTES["sin_negro"]
    if m["p5"] > no_apta:
        agregar("quemada", "no_apta")
    elif m["p5"] > dudosa:
        agregar("quemada", "dudosa")
    if m["media_centro"] > CENTRO_CLARO_DUDOSA:
        agregar("clara", "dudosa")
    no_apta, dudosa = CORTES["quemada"]
    if not any(x["codigo"] == "quemada" for x in motivos):
        if m["fraccion_quemada"] > no_apta:
            agregar("quemada", "no_apta")
        elif m["fraccion_quemada"] > dudosa:
            agregar("quemada", "dudosa")

    nivel = "apta"
    if any(x["nivel"] == "no_apta" for x in motivos):
        nivel = "no_apta"
    elif motivos:
        nivel = "dudosa"
    return {"nivel": nivel, "etiqueta": ETIQUETAS[nivel], "motivos": motivos,
            "metricas": {k: round(v, 3) for k, v in m.items()}, "criterios": VERSION_CRITERIOS}


def evaluar_bytes(contenido):
    """Igual que `evaluar`, desde los bytes de un JPG o PNG ya validado. None si no se puede decodificar."""
    gris = cv2.imdecode(np.frombuffer(contenido, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if gris is None:
        return None
    return evaluar(gris)
