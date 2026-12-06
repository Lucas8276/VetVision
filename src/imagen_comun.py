"""Procesamiento comun entre fuentes y lectores de variante de imagen (specs/010, research D3 y D4).

Dos capas:
  1. el LECTOR de variante lleva cada placa a un arreglo uint8 2D (`jpg454` hoy; `png16` mas adelante);
  2. `procesar_comun(img, version)` iguala el aspecto de las fuentes (tamano, rango de intensidades y huella de
     compresion) y `preparar` termina con el CLAHE y el 512 x 512 de siempre.
Todo lo posterior (cache, particion, etiquetas, entrenamiento) es identico para cualquier variante.
Sin torch.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

# Versiones del procesamiento comun. `None` (sin igualar) solo se usa como condicion de la prueba de fuente.
VERSIONES = {"ig1": {"lado": 454, "p_bajo": 1.0, "p_alto": 99.0, "calidad_jpeg": 90}}
VARIANTES = ("jpg454", "png16")
LADO_ENTRADA = 512


def procesar_comun(img, version="ig1"):
    """(1) lado mayor a `lado` px con INTER_AREA (si ya mide eso, no cambia); (2) re-estirar por percentiles;
    (3) re-codificar a JPEG. Determinista. Devuelve uint8 2D."""
    if version not in VERSIONES:
        raise ValueError(f"version de procesamiento desconocida: {version!r} (conocidas: {', '.join(VERSIONES)})")
    cfg = VERSIONES[version]
    img = np.asarray(img)
    if img.ndim != 2 or img.dtype != np.uint8:
        raise ValueError("se espera una imagen uint8 2D")
    alto, ancho = img.shape
    lado = max(alto, ancho)
    if lado != cfg["lado"]:
        escala = cfg["lado"] / lado
        nuevo = (max(1, round(ancho * escala)), max(1, round(alto * escala)))
        img = cv2.resize(img, nuevo, interpolation=cv2.INTER_AREA if escala < 1 else cv2.INTER_LINEAR)
    bajo, alto_p = np.percentile(img, [cfg["p_bajo"], cfg["p_alto"]])
    if alto_p > bajo:
        img = np.clip((img.astype(np.float32) - bajo) / (alto_p - bajo) * 255.0, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, cfg["calidad_jpeg"]])
    if not ok:
        raise ValueError("no se pudo recodificar la imagen")
    return cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)


def a_512(img, clahe=True):
    """El procesamiento de siempre (src/preprocessing.py): CLAHE 8x8 y 512 x 512, 1 canal."""
    if clahe:
        img = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(img)
    return cv2.resize(img, (LADO_ENTRADA, LADO_ENTRADA), interpolation=cv2.INTER_AREA)


def preparar(img, version="ig1"):
    """Imagen uint8 2D -> 512 x 512 listo para la cache. `version=None`: sin igualar (solo CLAHE y 512)."""
    return a_512(img if version is None else procesar_comun(img, version))


def leer_jpg454(ruta):
    img = cv2.imread(str(ruta), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"no se pudo leer la imagen: {Path(ruta).name}")
    return img


def leer_png16(ruta, png_dir=None):
    """`ruta`: el jpg de la placa (guia de orientacion); el `.png` de 16 bits tiene el mismo nombre, junto al jpg o en `png_dir`.

    Reutiliza scripts/unne_alta_calidad.py: alinea el png con el jpg guia (rotacion, volteo y polaridad), pasa de 16 a 8
    bits por percentiles y reduce el lado mayor a `lado` de la version comun. Un png ausente o ilegible lanza ValueError."""
    import sys

    raiz_scripts = str(Path(__file__).resolve().parent.parent / "scripts")
    if raiz_scripts not in sys.path:
        sys.path.insert(0, raiz_scripts)
    from unne_alta_calidad import a_8bits_percentiles, alinear_con_guia, reducir_lado_mayor

    jpg = Path(ruta)
    png = (Path(png_dir) if png_dir else jpg.parent) / f"{jpg.stem}.png"
    img = cv2.imread(str(png), cv2.IMREAD_UNCHANGED) if png.exists() else None
    guia = cv2.imread(str(jpg), cv2.IMREAD_GRAYSCALE)
    if img is None or guia is None:
        raise ValueError(f"no se pudo leer el png o el jpg guia de la placa {jpg.stem}")
    if img.ndim == 3:
        img = img[..., 0]
    try:
        alineada, _ = alinear_con_guia(img.astype(np.float32), guia)
    except ValueError as e:
        raise ValueError(f"png no procesable ({jpg.stem}): {e}") from e
    return reducir_lado_mayor(a_8bits_percentiles(alineada), VERSIONES["ig1"]["lado"])


LECTORES = {"jpg454": leer_jpg454, "png16": leer_png16}


def ruta_cache(carpeta, variante, version):
    if variante not in VARIANTES:
        raise ValueError(f"variante de imagen desconocida: {variante!r}")
    return Path(carpeta) / f"cache_{variante}_{version or 'sin_igualar'}.npy"


def construir_cache(rutas, variante="jpg454", version="ig1", workers=8, png_dir=None, es_unne=None):
    """Arreglo uint8 (N, 512, 512) con todas las placas procesadas una sola vez.

    `png16`: solo las placas marcadas en `es_unne` se leen del .png de 16 bits; las demas (VetXRay) siguen con su jpg."""
    lector = LECTORES[variante]
    salida = np.empty((len(rutas), LADO_ENTRADA, LADO_ENTRADA), dtype=np.uint8)

    def una(i):
        if variante == "png16" and es_unne is not None and not es_unne[i]:
            img = leer_jpg454(rutas[i])
        elif variante == "png16":
            img = leer_png16(rutas[i], png_dir)
        else:
            img = lector(rutas[i])
        salida[i] = preparar(img, version)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(una, range(len(rutas))))
    return salida
