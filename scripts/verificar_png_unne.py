"""Verificacion LOCAL de los .png de la UNNE antes de subirlos a Drive (specs/010, FR-026, research D16).

No sube nada. Por cada .png comprueba: (1) que su nombre base es un estudio de la copia anonimizada y no tiene forma
de identificador (id suelto o nombre estilo DICOM; `FCR<n>` es el numero de estudio del equipo y esta permitido);
(2) que no hay archivos acompanantes (.txt .ddo .hq .std .dsp .edk .edr) junto a los .png; (3) que ningun .png trae
fragmentos de texto (tEXt iTXt zTXt eXIf) con contenido; (4) que decodifica y es de 16 bits. Genera ademas una hoja de
contactos de 50 miniaturas al azar, SIN nombres, para que una persona revise a ojo si hay texto grabado en los pixeles.

    python scripts/verificar_png_unne.py --png-dir <carpeta local> --anonimizada <copia anonimizada> --hoja salida_png/contactos.png

Sale con codigo 1 si algo falla. Sin salida 0 y sin la revision humana de la hoja, no se sube ningun .png.
Los mensajes nunca incluyen nombres de archivo: solo cantidades.
"""
import argparse
import struct
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.seguimiento import PATRONES_IDENTIFICADOR  # noqa: E402

EXTENSIONES_ACOMPANANTES = (".txt", ".ddo", ".hq", ".std", ".dsp", ".edk", ".edr")
FRAGMENTOS_DE_TEXTO = (b"tEXt", b"iTXt", b"zTXt", b"eXIf")
FIRMA_PNG = b"\x89PNG\r\n\x1a\n"


def fragmentos_con_contenido(ruta):
    """Tipos de fragmento de texto o EXIF con contenido en un .png (lista vacia = limpio). Lector minimo, sin librerias."""
    datos = Path(ruta).read_bytes()
    if not datos.startswith(FIRMA_PNG):
        return None
    pos, hallados = 8, []
    while pos + 8 <= len(datos):
        largo, tipo = struct.unpack(">I4s", datos[pos:pos + 8])
        if tipo in FRAGMENTOS_DE_TEXTO and largo > 0:
            hallados.append(tipo.decode())
        pos += 12 + largo
        if tipo == b"IEND":
            break
    return hallados


def _a_8bits(img):
    bajo, alto = np.percentile(img, [2, 98])
    return np.clip((img.astype(np.float32) - bajo) / max(alto - bajo, 1.0) * 255.0, 0, 255).astype(np.uint8)


def hoja_de_contactos(rutas, destino, n=50, lado=128, columnas=10, semilla=0):
    elegidas = [rutas[i] for i in np.random.default_rng(semilla).permutation(len(rutas))[:n]]
    filas = -(-max(len(elegidas), 1) // columnas)
    hoja = np.zeros((filas * lado, columnas * lado), dtype=np.uint8)
    for k, r in enumerate(elegidas):
        img = cv2.imread(str(r), cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim != 2:
            continue
        mini = cv2.resize(_a_8bits(img), (lado, lado), interpolation=cv2.INTER_AREA)
        hoja[(k // columnas) * lado:(k // columnas + 1) * lado, (k % columnas) * lado:(k % columnas + 1) * lado] = mini
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(destino), hoja)
    return len(elegidas)


def verificar(png_dir, anonimizada, hoja=None):
    """(problemas, resumen). Los problemas son frases con cantidades; nunca llevan nombres de archivo."""
    png_dir, anonimizada = Path(png_dir), Path(anonimizada)
    if not png_dir.is_dir() or not anonimizada.is_dir():
        return ["la carpeta de .png o la de la copia anonimizada no existe"], {}
    pngs = sorted(png_dir.glob("*.png"))
    conocidos = {p.stem for p in anonimizada.glob("*.jpg")} | {p.stem for p in anonimizada.glob("*.txt")}
    problemas = []
    if not pngs:
        problemas.append("no hay ningun .png para verificar")
    fuera = [p for p in pngs if p.stem not in conocidos]
    if fuera:
        problemas.append(f"{len(fuera)} .png no corresponden a un estudio de la copia anonimizada")
    con_forma = [p for p in pngs if any(pat.search(p.stem) for pat in PATRONES_IDENTIFICADOR[:2])]
    if con_forma:
        problemas.append(f"{len(con_forma)} .png tienen un nombre con forma de identificador de paciente")
    acomp = [p for p in png_dir.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONES_ACOMPANANTES]
    if acomp:
        problemas.append(f"{len(acomp)} archivos acompañantes junto a los .png ({', '.join(sorted({p.suffix.lower() for p in acomp}))})")
    con_texto, no_16, ilegibles = 0, 0, 0
    for p in pngs:
        frag = fragmentos_con_contenido(p)
        if frag is None:
            ilegibles += 1
            continue
        con_texto += bool(frag)
        img = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if img is None:
            ilegibles += 1
        elif img.dtype != np.uint16 or img.ndim != 2:
            no_16 += 1
    if con_texto:
        problemas.append(f"{con_texto} .png traen fragmentos de texto o EXIF con contenido")
    if no_16 or ilegibles:
        problemas.append(f"{no_16 + ilegibles} .png no decodifican o no son de 16 bits ({ilegibles} ilegibles)")
    resumen = {"png": len(pngs), "problemas": len(problemas)}
    if hoja is not None and pngs:
        resumen["en_la_hoja"] = hoja_de_contactos(pngs, hoja)
    return problemas, resumen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--png-dir", required=True)
    ap.add_argument("--anonimizada", required=True)
    ap.add_argument("--hoja", default="", help="Donde escribir la hoja de contactos (50 miniaturas, sin nombres).")
    a = ap.parse_args(argv)
    problemas, resumen = verificar(a.png_dir, a.anonimizada, a.hoja or None)
    print(f"{resumen.get('png', 0)} .png revisados")
    for p in problemas:
        print(f"FALLA: {p}")
    if problemas:
        print("NO subir los .png a Drive.")
        return 1
    print("Verificacion automatica en verde. Falta la REVISION HUMANA de la hoja de contactos (texto grabado en los pixeles)"
          + (f": {a.hoja}" if a.hoja else " (genera la hoja con --hoja)."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
