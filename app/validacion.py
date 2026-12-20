"""Validacion de la radiografia cargada, por CONTENIDO, no por extension (spec 004, FR-001).

La extension del archivo no se usa para nada: se detecta el formato real por la firma de bytes y
se decodifica de verdad con OpenCV. Cada caso de entrada invalida tiene un codigo estable y un
mensaje que dice que hacer (SC-003), nunca solo "fallo".
"""
import cv2
import numpy as np

from app.errores import ErrorApp

_FIRMAS = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
)

# Una radiografia es en escala de grises: aunque el archivo traiga tres canales, son iguales. Se mide la
# diferencia media entre el canal mas alto y el mas bajo de cada pixel (0 a 255). En la bateria de region
# (344 imagenes, 2026-12-19) las 238 placas de torax reales dan 0,01 como maximo y las imagenes con color
# dan 11 o mas. El corte deja margen para el ruido de color de un JPG y para una marca chica de color.
UMBRAL_COLOR = 8.0
_LADO_MUESTRA_COLOR = 256


class ErrorValidacion(ErrorApp):
    pass


class Imagen:
    """Resultado de una validacion exitosa: formato real y dimensiones."""

    __slots__ = ("formato", "ancho", "alto")

    def __init__(self, formato, ancho, alto):
        self.formato = formato
        self.ancho = ancho
        self.alto = alto


def _detectar_formato(contenido):
    for firma, formato in _FIRMAS:
        if contenido[: len(firma)] == firma:
            return formato
    return None


def medir_color(decodificada):
    """Diferencia media entre canales (0 = gris puro). Una imagen de un solo canal da 0."""
    if decodificada.ndim != 3 or decodificada.shape[2] < 3:
        return 0.0
    alto, ancho = decodificada.shape[:2]
    paso = max(1, min(alto, ancho) // _LADO_MUESTRA_COLOR)
    canales = decodificada[::paso, ::paso, :3].astype(np.int16)
    return float((canales.max(axis=2) - canales.min(axis=2)).mean())


def validar_imagen(contenido, max_bytes, min_lado_px):
    if not contenido:
        raise ErrorValidacion(
            "archivo_vacio", "El archivo está vacío. Elegí una radiografía en formato JPG o PNG.")
    if len(contenido) > max_bytes:
        raise ErrorValidacion(
            "archivo_muy_grande",
            f"El archivo supera el tamaño máximo permitido ({max_bytes / (1024 * 1024):.0f} MB). "
            "Reducí el tamaño de la imagen e intentá cargarla de nuevo.")
    formato = _detectar_formato(contenido)
    if formato is None:
        raise ErrorValidacion(
            "tipo_no_soportado",
            "El archivo no tiene un formato de imagen admitido. Cargá una radiografía en JPG o PNG.")
    decodificada = cv2.imdecode(np.frombuffer(contenido, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if decodificada is None:
        raise ErrorValidacion(
            "imagen_corrupta",
            "El archivo parece una imagen pero no se pudo leer su contenido: puede estar dañado o "
            "incompleto. Volvé a exportarlo desde el equipo de origen y cargalo de nuevo.")
    if decodificada.dtype != np.uint8:
        raise ErrorValidacion(
            "profundidad_no_soportada",
            "La imagen tiene una profundidad de color no admitida (se espera 8 bits por canal). "
            "Exportala en 8 bits e intentá de nuevo.")
    alto, ancho = decodificada.shape[:2]
    if min(ancho, alto) < min_lado_px:
        raise ErrorValidacion(
            "imagen_muy_chica",
            f"La imagen es demasiado chica ({ancho}x{alto} px): el lado menor debe tener al menos "
            f"{min_lado_px} px. Cargá una radiografía de mayor resolución.")
    if medir_color(decodificada) > UMBRAL_COLOR:
        raise ErrorValidacion(
            "imagen_con_color",
            "La imagen tiene color y una radiografía es en escala de grises: parece una foto u otro tipo "
            "de imagen. Cargá la radiografía exportada desde el equipo, en escala de grises.")
    return Imagen(formato, ancho, alto)
