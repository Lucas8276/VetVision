"""Carga una carpeta de imagenes de ejemplo en una instancia de la aplicacion (POST /api/estudios).

Pensado para dejar la demo desplegada con casos de ejemplo. No usa dependencias externas.
El usuario y la clave de acceso (basic auth del proxy) se leen de las variables de entorno
VETVISION_USUARIO y VETVISION_CLAVE; si no existen, no se envia autenticacion (sirve para
probar contra una instancia local). La clave nunca se pasa por argumento ni se imprime.

Uso:
    python scripts/cargar_muestra_demo.py https://app.vetvision.com.ar docs/privado/demo/muestra_app
    python scripts/cargar_muestra_demo.py http://127.0.0.1:8000 <carpeta> --especie canino

Cada imagen (.jpg, .jpeg, .png) se sube como un estudio nuevo. Imprime el codigo asignado, la
region que propuso la puerta de region y los hallazgos propuestos, para revisar la muestra.
"""
import argparse
import base64
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

EXTENSIONES = {".jpg", ".jpeg", ".png"}


def _cuerpo_multipart(nombre_archivo, contenido, tipo_mime, especie):
    limite = uuid.uuid4().hex
    partes = [
        f"--{limite}\r\n".encode(),
        f'Content-Disposition: form-data; name="especie"\r\n\r\n{especie}\r\n'.encode(),
        f"--{limite}\r\n".encode(),
        (f'Content-Disposition: form-data; name="imagen"; filename="{nombre_archivo}"\r\n'
         f"Content-Type: {tipo_mime}\r\n\r\n").encode(),
        contenido,
        f"\r\n--{limite}--\r\n".encode(),
    ]
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def _cabecera_auth():
    usuario = os.environ.get("VETVISION_USUARIO")
    clave = os.environ.get("VETVISION_CLAVE")
    if not usuario or not clave:
        return {}
    token = base64.b64encode(f"{usuario}:{clave}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def subir(url_base, ruta, especie):
    tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
    cuerpo, tipo_contenido = _cuerpo_multipart(ruta.name, ruta.read_bytes(), tipo, especie)
    pedido = urllib.request.Request(
        url_base.rstrip("/") + "/api/estudios", data=cuerpo, method="POST",
        headers={"Content-Type": tipo_contenido, **_cabecera_auth()})
    with urllib.request.urlopen(pedido, timeout=120) as respuesta:
        return json.loads(respuesta.read().decode("utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", help="direccion de la aplicacion, por ejemplo https://app.vetvision.com.ar")
    ap.add_argument("carpeta", help="carpeta con las imagenes de ejemplo")
    ap.add_argument("--especie", default="canino", choices=["canino", "felino"])
    args = ap.parse_args(argv)

    imagenes = sorted(p for p in Path(args.carpeta).iterdir() if p.suffix.lower() in EXTENSIONES)
    if not imagenes:
        print(f"No hay imagenes (.jpg/.png) en {args.carpeta}")
        return 1
    fallas = 0
    for ruta in imagenes:
        try:
            estudio = subir(args.url, ruta, args.especie)
        except urllib.error.HTTPError as error:
            fallas += 1
            print(f"FALLA {ruta.name}: HTTP {error.code}")
            if error.code == 401:
                print("  La aplicacion pide usuario y clave: definir VETVISION_USUARIO y VETVISION_CLAVE.")
                return 1
            continue
        except (urllib.error.URLError, OSError) as error:
            fallas += 1
            print(f"FALLA {ruta.name}: {error}")
            continue
        region = estudio.get("region") or {}
        hallazgos = [h.get("tipo") for h in estudio.get("hallazgos", [])]
        print(f"OK {ruta.name} -> {estudio.get('codigo')} | region {region.get('etiqueta') or region} "
              f"| hallazgos {hallazgos or 'ninguno'}")
    print(f"{len(imagenes) - fallas} de {len(imagenes)} cargadas")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
