"""Ayudas compartidas por los tests del MVP web (tests/test_app_*.py).

Por que existe: los tests del MVP no pueden usar radiografias reales ni los pesos del modelo
(repositorio publico, y CI no tiene `models/`). Aca se generan imagenes sinteticas con numpy y se
define un modelo falso que devuelve una prediccion fija, para inyectarlo en la aplicacion.
"""
import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.api import crear_app
from app.config import Configuracion
from app.modelos_ia import Prediccion, RegistroModelos

# Nombre de archivo ficticio con forma de dato personal: sirve para comprobar que nunca se guarda.
NOMBRE_ORIGINAL = "PACIENTE^PRUEBA_0000-1.jpg"


def imagen_sintetica(ancho=600, alto=500, semilla=0):
    """Matriz 2D uint8 parecida a una placa (fondo oscuro, formas claras, ruido leve): pasa el control de
    calidad (FR-016), asi los tests de carga no quedan frenados por la confirmacion. Cada semilla da otra imagen."""
    generador = np.random.default_rng(semilla)
    base = np.full((alto, ancho), 25.0, dtype=np.float32)
    cx, cy = int(ancho * (0.4 + 0.2 * generador.random())), int(alto * (0.4 + 0.2 * generador.random()))
    cv2.ellipse(base, (cx, cy), (max(2, ancho // 3), max(2, alto // 3)), 0, 0, 360, 190, -1)
    cv2.ellipse(base, (cx, cy), (max(1, ancho // 5), max(1, alto // 5)), 0, 0, 360, 110, -1)
    base += generador.normal(0, 4, base.shape)
    return np.clip(base, 0, 255).astype(np.uint8)


def jpg_sintetico(ancho=600, alto=500, semilla=0):
    ok, datos = cv2.imencode(".jpg", imagen_sintetica(ancho, alto, semilla))
    assert ok
    return datos.tobytes()


def png_sintetico(ancho=600, alto=500, semilla=0):
    ok, datos = cv2.imencode(".png", imagen_sintetica(ancho, alto, semilla))
    assert ok
    return datos.tobytes()


class ModeloFalso:
    """Reemplaza a un modelo ONNX: misma interfaz (nombre, papel, huella, predecir)."""

    def __init__(self, nombre="puerta_falsa", papel="region", etiqueta="TORAX", confianza=0.95,
                 hallazgo_por_clase=None):
        self.nombre = nombre
        self.papel = papel
        self.huella = "f" * 64
        self.etiqueta = etiqueta
        self.confianza = confianza
        self.hallazgo_por_clase = hallazgo_por_clase or {}
        self.llamadas = 0

    def predecir(self, ruta_imagen):
        self.llamadas += 1
        return Prediccion(
            etiqueta=self.etiqueta,
            confianza=self.confianza,
            probabilidades={self.etiqueta: self.confianza},
        )


class ModeloMultietiquetaFalso:
    """Reemplaza a un modelo de hallazgos multi-etiqueta: devuelve una lista fija de (clase, prob)."""

    multietiqueta = True

    def __init__(self, nombre="etapa2_falsa", propuestos=None, hallazgo_por_clase=None):
        self.nombre = nombre
        self.papel = "hallazgos"
        self.huella = "e" * 64
        self.propuestos = list(propuestos or [])
        self.hallazgo_por_clase = hallazgo_por_clase or {}
        self.llamadas = 0

    def predecir_hallazgos(self, ruta_imagen):
        self.llamadas += 1
        return list(self.propuestos)


def crear_cliente(tmp_path, modelos=None, no_disponibles=None, max_bytes=25 * 1024 * 1024,
                  min_lado_px=256):
    """Aplicacion completa con base temporal y modelos falsos. Devuelve (cliente, configuracion)."""
    configuracion = Configuracion(dir_datos=tmp_path / "app", max_bytes=max_bytes,
                                  min_lado_px=min_lado_px)
    if modelos is None:
        modelos = [ModeloFalso()]
    registro = RegistroModelos(modelos=modelos, no_disponibles=no_disponibles or [])
    return TestClient(crear_app(configuracion, registro)), configuracion


def subir(cliente, contenido=None, especie="canino", nombre=NOMBRE_ORIGINAL, confirmar_calidad=False):
    if contenido is None:
        contenido = jpg_sintetico()
    return cliente.post(
        "/api/estudios",
        files={"imagen": (nombre, contenido, "application/octet-stream")},
        data={"especie": especie, **({"confirmar_calidad": "true"} if confirmar_calidad else {})},
    )
