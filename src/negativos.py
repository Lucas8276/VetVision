"""Negativos extra para la puerta de region (cuaderno 11): imagenes que NO son un torax, sin necesitar datos nuevos.

El problema que atacan: en el manifiesto toda placa de VetXRay entra a la region como TORAX y todo NO_TORAX es de la UNNE.
La region puede aprender "se parece a VetXRay -> torax" en vez de mirar el contenido. Estos negativos se agregan a cada
lote SOLO para la cabeza de region, con etiqueta NO_TORAX. No tocan el triaje ni los hallazgos (no tienen etiqueta ahi).

Tres fuentes, todas procesadas como las placas reales (misma funcion `preparar`, 512 x 512, 1 canal):
  - sinteticas: manchas, rayas oblicuas, formas, ruido de baja frecuencia y texturas, generadas en el momento;
  - fotos de ejemplo de scikit-image (las que se instalan con el paquete), con recorte, volteo y brillo al azar;
  - una carpeta opcional con imagenes propias (radiografias de otras regiones y de otras fuentes, fotos): `carpeta`.

Para que la bateria de medicion (scripts/medir_region_bateria.py) siga siendo una prueba justa, NINGUNA familia de las 9
no radiografias de esa bateria se usa aca (negra, blanca, ruido uniforme, degradado lineal, tablero, texto, circulo borroso)
ni las dos fotos de scikit-learn (china y flor). Si se agrega una `carpeta`, no debe contener imagenes de la bateria.
"""
from pathlib import Path

import cv2
import numpy as np

EXTENSIONES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
FAMILIAS = ("manchas", "rayas", "formas", "ruido_suave", "textura", "foto")
# Fotos de scikit-image que se intentan cargar (las que no esten disponibles sin red se omiten).
FOTOS_SKIMAGE = ("astronaut", "camera", "coffee", "chelsea", "coins", "moon", "page", "rocket", "horse", "brick", "grass",
                 "gravel", "retina", "clock", "text", "immunohistochemistry", "hubble_deep_field")


def _norm8(a):
    a = a.astype(np.float32)
    lo, hi = float(a.min()), float(a.max())
    if hi - lo < 1e-6:
        return np.full(a.shape, 128, np.uint8)
    return ((a - lo) / (hi - lo) * 255.0).astype(np.uint8)


def _ruido_de_baja_frecuencia(rng, lado, celdas):
    base = rng.random((celdas, celdas)).astype(np.float32)
    return cv2.resize(base, (lado, lado), interpolation=cv2.INTER_CUBIC)


def _manchas(rng, lado):
    y, x = np.mgrid[0:lado, 0:lado].astype(np.float32)
    img = np.full((lado, lado), rng.random() * 0.4, np.float32)
    for _ in range(int(rng.integers(2, 9))):
        cx, cy = rng.random(2) * lado
        sx, sy = rng.uniform(0.04, 0.35, 2) * lado
        img += rng.uniform(-0.8, 1.0) * np.exp(-(((x - cx) / sx) ** 2 + ((y - cy) / sy) ** 2))
    return _norm8(img)


def _rayas(rng, lado):
    y, x = np.mgrid[0:lado, 0:lado].astype(np.float32)
    ang = rng.uniform(0, np.pi)
    frecuencia = rng.uniform(2, 40) / lado
    fase = rng.uniform(0, 2 * np.pi)
    onda = np.sin(2 * np.pi * frecuencia * (x * np.cos(ang) + y * np.sin(ang)) + fase)
    if rng.random() < 0.5:
        onda = np.sign(onda) * np.abs(onda) ** 0.3
    return _norm8(onda + rng.normal(0, rng.uniform(0, 0.3), (lado, lado)))


def _formas(rng, lado):
    img = np.full((lado, lado), int(rng.integers(0, 256)), np.uint8)
    for _ in range(int(rng.integers(3, 14))):
        color = int(rng.integers(0, 256))
        tipo = int(rng.integers(0, 3))
        p = rng.integers(0, lado, 2)
        q = rng.integers(0, lado, 2)
        if tipo == 0:
            cv2.rectangle(img, tuple(int(v) for v in p), tuple(int(v) for v in q), color, -1)
        elif tipo == 1:
            cv2.ellipse(img, tuple(int(v) for v in p), (int(rng.integers(8, lado // 3)), int(rng.integers(8, lado // 3))),
                        float(rng.uniform(0, 180)), 0, 360, color, -1)
        else:
            cv2.line(img, tuple(int(v) for v in p), tuple(int(v) for v in q), color, int(rng.integers(2, 20)))
    return cv2.GaussianBlur(img, (0, 0), float(rng.uniform(0, 6)))


def _ruido_suave(rng, lado):
    img = _ruido_de_baja_frecuencia(rng, lado, int(rng.integers(3, 17)))
    img = img + 0.4 * _ruido_de_baja_frecuencia(rng, lado, int(rng.integers(17, 64)))
    img = np.clip(img, 0.0, None)
    return _norm8(img ** float(rng.uniform(0.6, 1.8)))


def _textura(rng, lado):
    img = rng.normal(0, 1, (lado, lado)).astype(np.float32)
    img = cv2.GaussianBlur(img, (0, 0), float(rng.uniform(1.0, 12.0)))
    return _norm8(img)


def generar_sintetico(rng, lado=512):
    """Una imagen uint8 (lado, lado) de una familia sintetica al azar."""
    familia = ("manchas", "rayas", "formas", "ruido_suave", "textura")[int(rng.integers(0, 5))]
    img = {"manchas": _manchas, "rayas": _rayas, "formas": _formas, "ruido_suave": _ruido_suave, "textura": _textura}[familia](rng, lado)
    if rng.random() < 0.3:
        img = 255 - img
    return img


def _a_gris_uint8(a):
    a = np.asarray(a)
    era_uint8 = a.dtype == np.uint8
    if a.ndim == 3:
        a = a[..., :3].mean(axis=2)
    return a.astype(np.uint8) if era_uint8 else _norm8(a)


def cargar_fotos_skimage():
    """Lista de arrays uint8 2D con las fotos de scikit-image disponibles sin descargar nada. Vacia si no hay scikit-image."""
    try:
        from skimage import data
    except Exception:
        return []
    fotos = []
    for nombre in FOTOS_SKIMAGE:
        try:
            a = getattr(data, nombre)()
            if np.ndim(a) in (2, 3) and min(np.shape(a)[:2]) >= 32:
                fotos.append(_a_gris_uint8(a))
        except Exception:
            continue
    return fotos


def cargar_carpeta(carpeta, version="ig1"):
    """Imagenes de `carpeta` (recursivo) ya procesadas como las placas reales. Devuelve (lista de uint8 512x512, n omitidas)."""
    from src.imagen_comun import leer_jpg454, preparar

    salida, omitidas = [], 0
    for ruta in sorted(Path(carpeta).rglob("*")):
        if ruta.suffix.lower() not in EXTENSIONES or not ruta.is_file():
            continue
        try:
            salida.append(preparar(leer_jpg454(ruta), version))
        except Exception:
            omitidas += 1
    return salida, omitidas


def _foto_al_azar(rng, foto, lado):
    """Recorte aleatorio, volteo, brillo y contraste de una foto; devuelve (lado, lado) uint8 ya con CLAHE como las placas."""
    h, w = foto.shape
    escala = rng.uniform(0.35, 1.0)
    ch, cw = max(16, int(h * escala)), max(16, int(w * escala))
    y0, x0 = int(rng.integers(0, h - ch + 1)), int(rng.integers(0, w - cw + 1))
    r = foto[y0:y0 + ch, x0:x0 + cw]
    if rng.random() < 0.5:
        r = r[:, ::-1]
    if rng.random() < 0.15:
        r = 255 - r
    r = cv2.resize(np.ascontiguousarray(r), (lado, lado), interpolation=cv2.INTER_AREA)
    r = np.clip((r.astype(np.float32) - 128) * rng.uniform(0.6, 1.4) + 128 + rng.uniform(-40, 40), 0, 255).astype(np.uint8)
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(r)


class FuenteNegativos:
    """`muestrear(n, rng)` devuelve n imagenes uint8 (n, lado, lado): mezcla de sinteticas, fotos y (si hay) la carpeta."""

    def __init__(self, lado=512, carpeta=None, version="ig1"):
        self.lado = lado
        self.fotos = cargar_fotos_skimage()
        self.propias, self.omitidas = ([], 0)
        if carpeta:
            self.propias, self.omitidas = cargar_carpeta(carpeta, version)
        # pesos por tipo: si hay imagenes propias pesan mas, porque son las mas parecidas a un uso real
        tipos = ["sintetico"] + (["foto"] if self.fotos else []) + (["propia"] if self.propias else [])
        pesos = {"sintetico": 0.4, "foto": 0.3, "propia": 0.5}
        p = np.array([pesos[t] for t in tipos], dtype=np.float64)
        self.tipos, self.p = tipos, p / p.sum()

    def resumen(self):
        return {"sinteticas": True, "fotos_skimage": len(self.fotos), "propias": len(self.propias), "propias_omitidas": self.omitidas}

    def una(self, rng):
        tipo = self.tipos[int(rng.choice(len(self.tipos), p=self.p))]
        if tipo == "sintetico":
            return generar_sintetico(rng, self.lado)
        if tipo == "foto":
            return _foto_al_azar(rng, self.fotos[int(rng.integers(0, len(self.fotos)))], self.lado)
        base = self.propias[int(rng.integers(0, len(self.propias)))]
        if rng.random() < 0.5:
            base = base[:, ::-1]
        return np.ascontiguousarray(base)

    def muestrear(self, n, rng):
        return np.stack([self.una(rng) for _ in range(n)])
