"""Mapa de calor de una salida de un modelo (spec 010, FR-035): que zona de la placa empujo esa respuesta.

Es un mapa de activacion de clase (CAM). Los modelos de la aplicacion terminan igual: mapa de caracteristicas, promedio
espacial y una capa lineal. Por eso el valor de una salida es exactamente el promedio, sobre la placa, de
`peso de la salida x caracteristica en ese punto` (mas una constante). Ese producto, punto por punto, es el mapa: no es una
aproximacion ni hace falta volver a entrenar. Se calcula con una sola pasada por la red.

Lo que el mapa NO dice: no es una segmentacion de la lesion ni una prueba de que el modelo mire lo correcto. Tiene la
resolucion del ultimo mapa de la red (16 x 16 celdas sobre toda la placa) y solo muestra lo que suma A FAVOR de la salida.

El archivo ONNX no se modifica: en memoria se le agrega una salida mas (el mapa de caracteristicas) y se leen los pesos
de la capa lineal. Si un archivo no tiene esa forma, se informa que no hay mapa disponible para ese modelo.
"""
import threading
from pathlib import Path

import numpy as np

LADO_MAXIMO = 720          # lado mayor de la imagen que se devuelve
OPACIDAD_MAXIMA = 0.6      # opacidad del color donde el mapa vale su maximo


class MapaNoDisponible(Exception):
    pass


_SESIONES = {}
_CANDADO = threading.Lock()


def _abrir(ruta):
    """(sesion con una salida extra, {salida de la capa lineal: (pesos, sesgo)}, nombre del mapa de caracteristicas)."""
    import onnx
    import onnxruntime as ort
    from onnx import numpy_helper

    modelo = onnx.load(str(ruta))
    grafo = modelo.graph
    productor = {salida: nodo for nodo in grafo.node for salida in nodo.output}
    iniciales = {i.name: i for i in grafo.initializer}
    cabezas, mapa = {}, None
    for nodo in grafo.node:
        if nodo.op_type != "Gemm" or len(nodo.input) < 2 or nodo.input[1] not in iniciales:
            continue
        x, origen = nodo.input[0], None
        for _ in range(4):                                  # lineal <- aplanar <- promedio espacial <- mapa
            previo = productor.get(x)
            if previo is None:
                break
            if previo.op_type in ("ReduceMean", "GlobalAveragePool"):
                origen = previo.input[0]
                break
            x = previo.input[0]
        if origen is None or (mapa is not None and origen != mapa):
            continue
        mapa = origen
        sesgo = numpy_helper.to_array(iniciales[nodo.input[2]]) if len(nodo.input) > 2 and nodo.input[2] in iniciales else None
        cabezas[nodo.output[0]] = (numpy_helper.to_array(iniciales[nodo.input[1]]).astype(np.float64), sesgo)
    if not cabezas:
        raise MapaNoDisponible("el archivo del modelo no termina en promedio espacial y capa lineal")
    grafo.output.append(onnx.helper.make_empty_tensor_value_info(mapa))
    sesion = ort.InferenceSession(modelo.SerializeToString(), providers=["CPUExecutionProvider"])
    return sesion, cabezas, mapa


def _sesion(ruta):
    ruta = str(Path(ruta).resolve())
    with _CANDADO:
        if ruta not in _SESIONES:
            _SESIONES[ruta] = _abrir(ruta)
        return _SESIONES[ruta]


def pesos_de_salida(pesos, clases, salida):
    """Vector de pesos cuya combinacion con el mapa de caracteristicas da la salida pedida.

    `region`: evidencia de TORAX frente a NO_TORAX. `triaje`: evidencia de NO_SANO. Otro valor: una clase de `clases`."""
    if salida == "region":
        if pesos.shape[0] != 2:
            raise MapaNoDisponible("la salida de region no tiene dos clases")
        return pesos[1] - pesos[0]
    if salida == "triaje":
        return pesos[0] if pesos.shape[0] == 1 else pesos[1] - pesos[0]
    if salida not in clases or pesos.shape[0] != len(clases):
        raise MapaNoDisponible(f"el modelo no tiene la salida '{salida}'")
    return pesos[list(clases).index(salida)]


def mapa_de_activacion(ruta_onnx, entrada, salida, clases=(), cabeza=None):
    """Matriz 2D (alto x ancho del ultimo mapa de la red). `cabeza`: nombre de la salida lineal, si el archivo tiene varias."""
    sesion, cabezas, nombre_mapa = _sesion(ruta_onnx)
    if cabeza is None:
        if len(cabezas) != 1:
            raise MapaNoDisponible("el archivo tiene varias salidas y no se indico cual")
        cabeza = next(iter(cabezas))
    if cabeza not in cabezas:
        raise MapaNoDisponible(f"el archivo no tiene la salida '{cabeza}'")
    caracteristicas = sesion.run([nombre_mapa], {sesion.get_inputs()[0].name: entrada})[0][0].astype(np.float64)
    pesos = pesos_de_salida(cabezas[cabeza][0], clases, salida)
    return np.tensordot(pesos, caracteristicas, axes=([0], [0]))


def recuadro_de_mayor_activacion(calor, corte=0.6):
    """(x0, y0, x1, y1) en pixeles de `calor` (valores 0 a 1) de la zona activa que contiene el maximo, o None.

    Es la caja de la region conectada donde el mapa supera `corte` de su maximo. Es una zona aproximada de donde miro la
    red (celdas de 16 x 16 sobre toda la placa), no la ubicacion exacta de una lesion."""
    import cv2

    if calor.max() <= 0:
        return None
    activa = (calor >= corte).astype(np.uint8)
    _, etiquetas = cv2.connectedComponents(activa)
    pico = np.unravel_index(int(np.argmax(calor)), calor.shape)
    ys, xs = np.where(etiquetas == etiquetas[pico])
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def superponer(ruta_imagen, mapa, marcar=False):
    """PNG (bytes) con la placa en gris y, encima, en color, las zonas que suman a favor de la salida.

    Con `marcar=True` dibuja ademas un recuadro blanco alrededor de la zona de mayor activacion."""
    import cv2

    gris = cv2.imread(str(ruta_imagen), cv2.IMREAD_GRAYSCALE)
    if gris is None:
        raise MapaNoDisponible("no se pudo leer la imagen del estudio")
    alto, ancho = gris.shape
    escala = min(1.0, LADO_MAXIMO / max(alto, ancho))
    if escala < 1.0:
        gris = cv2.resize(gris, (max(1, round(ancho * escala)), max(1, round(alto * escala))), interpolation=cv2.INTER_AREA)
    alto, ancho = gris.shape
    a_favor = np.maximum(np.asarray(mapa, dtype=np.float64), 0.0)
    if a_favor.max() > 0:
        a_favor = a_favor / a_favor.max()
    # La red ve la placa estirada a un cuadrado: su mapa cubre la placa entera, asi que se estira de vuelta a su forma.
    calor = np.clip(cv2.resize(a_favor.astype(np.float32), (ancho, alto), interpolation=cv2.INTER_CUBIC), 0.0, 1.0)
    color = cv2.applyColorMap((calor * 255).astype(np.uint8), cv2.COLORMAP_JET).astype(np.float32)
    base = cv2.cvtColor(gris, cv2.COLOR_GRAY2BGR).astype(np.float32)
    alfa = (calor * OPACIDAD_MAXIMA)[:, :, None]
    mezcla = (base * (1 - alfa) + color * alfa).astype(np.uint8)
    if marcar:
        caja = recuadro_de_mayor_activacion(calor)
        if caja is not None:
            grosor = max(2, round(max(alto, ancho) / 300))
            cv2.rectangle(mezcla, caja[:2], caja[2:], (255, 255, 255), grosor, cv2.LINE_AA)
    ok, datos = cv2.imencode(".png", mezcla)
    if not ok:
        raise MapaNoDisponible("no se pudo generar la imagen del mapa")
    return datos.tobytes()
