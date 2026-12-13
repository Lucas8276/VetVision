"""Descarga imagenes EXTERNAS de licencia abierta para la bateria de pruebas de la demo (Wikimedia Commons y un
ejemplo del repositorio de TorchXRayVision). Guarda cada imagen en `<salida>/<categoria>/` y un `manifiesto.csv`
con titulo, url, licencia y autor: hay que citar la fuente si se muestra la imagen.

Categorias: humano_torax (radiografias de torax humano), otro_animal (radiografias de animales que no son
perros ni gatos), canino_otro (radiografias caninas de otras fuentes). Las imagenes que NO son radiografias se
generan en `demo_bateria.py`. No se sube nada a git: la carpeta de salida vive en `docs/privado/`.
"""
import argparse
import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "vetvision-pfg-demo/1.0 (proyecto academico; uso no comercial)"}

CONSULTAS = {
    "humano_torax": ["chest radiograph PA normal", "chest X-ray pneumonia", "chest X-ray cardiomegaly",
                     "chest radiograph pleural effusion", "chest X-ray pneumothorax"],
}
LICENCIAS_OK = ("cc by", "cc0", "public domain", "pd", "cc-by")


def pedir(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def limpio(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def buscar(consulta, limite):
    r = pedir({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrsearch": consulta,
               "gsrlimit": limite * 3, "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": 1024})
    salida = []
    for p in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = limpio(meta.get("LicenseShortName", {}).get("value", ""))
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if not any(k in lic.lower() for k in LICENCIAS_OK):
            continue
        titulo = p["title"].replace("File:", "")
        if re.search(r"\b(logo|icon|diagram|map|chart|drawing|schematic)\b", titulo, flags=re.I):
            continue
        salida.append({"titulo": titulo, "url": ii.get("thumburl") or ii.get("url"), "licencia": lic,
                       "autor": limpio(meta.get("Artist", {}).get("value", ""))[:80],
                       "pagina": ii.get("descriptionurl", "")})
    return salida[:limite]


CATEGORIAS = {   # categoria local -> [(categoria de Commons, maximo)]
    "canino_otro": [("X-rays of dogs", 40)],
    "gato_otro": [("X-rays of cats", 30)],
    "otro_animal": [("X-rays of horses", 3), ("X-rays of birds", 8), ("X-rays of animals", 12)],
}


def por_categoria(nombre, limite):
    """Archivos de una categoria de Commons con su licencia (filtra por licencia abierta y por tipo de imagen)."""
    r = pedir({"action": "query", "format": "json", "generator": "categorymembers", "gcmtitle": "Category:" + nombre,
               "gcmtype": "file", "gcmlimit": 50, "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": 1024})
    salida = []
    for p in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = limpio(meta.get("LicenseShortName", {}).get("value", ""))
        if ii.get("mime") not in ("image/jpeg", "image/png") or not any(k in lic.lower() for k in LICENCIAS_OK):
            continue
        salida.append({"titulo": p["title"].replace("File:", ""), "url": ii.get("thumburl") or ii.get("url"), "licencia": lic,
                       "autor": limpio(meta.get("Artist", {}).get("value", ""))[:80], "pagina": ii.get("descriptionurl", "")})
    return salida[:limite]


def descargar(url, destino):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        destino.write_bytes(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", required=True)
    ap.add_argument("--por-consulta", type=int, default=3)
    ap.add_argument("--modo", choices=["todo", "consultas", "categorias"], default="todo")
    a = ap.parse_args()
    raiz = Path(a.salida)
    filas = []
    # ejemplo de radiografia humana del repositorio de TorchXRayVision (muestra de NIH ChestX-ray14)
    d = raiz / "humano_torax"
    d.mkdir(parents=True, exist_ok=True)
    try:
        descargar("https://raw.githubusercontent.com/mlmed/torchxrayvision/master/tests/00000001_000.png", d / "nih_ejemplo_00000001_000.png")
        filas.append(("humano_torax", "nih_ejemplo_00000001_000.png", "TorchXRayVision tests/00000001_000.png (muestra NIH ChestX-ray14)",
                      "https://github.com/mlmed/torchxrayvision", "dominio publico (NIH)", "NIH"))
    except Exception as e:
        print("no se pudo bajar el ejemplo de TorchXRayVision:", e)
    vistos = set()
    if a.modo in ("todo", "categorias"):
        for cat, lista in CATEGORIAS.items():
            (raiz / cat).mkdir(parents=True, exist_ok=True)
            for nombre_cat, limite in lista:
                try:
                    encontrados = por_categoria(nombre_cat, limite)
                except Exception as e:
                    print("fallo la categoria", nombre_cat, e)
                    continue
                for x in encontrados:
                    if x["url"] in vistos:
                        continue
                    vistos.add(x["url"])
                    nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", x["titulo"])[:90]
                    if not nombre.lower().endswith((".jpg", ".jpeg", ".png")):
                        nombre += ".jpg"
                    for intento in range(3):
                        try:
                            descargar(x["url"], raiz / cat / nombre)
                            filas.append((cat, nombre, x["titulo"], x["pagina"], x["licencia"], x["autor"]))
                            print(f"  {cat}/{nombre}")
                            break
                        except Exception as e:
                            time.sleep(6 * (intento + 1))
                    time.sleep(2.5)
                time.sleep(3)
    for cat, consultas in (CONSULTAS.items() if a.modo in ("todo", "consultas") else []):
        (raiz / cat).mkdir(parents=True, exist_ok=True)
        for c in consultas:
            try:
                encontrados = buscar(c, a.por_consulta)
            except Exception as e:
                print("fallo la busqueda", c, e)
                continue
            for i, x in enumerate(encontrados):
                if x["url"] in vistos:
                    continue
                vistos.add(x["url"])
                nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", x["titulo"])[:90]
                if not nombre.lower().endswith((".jpg", ".jpeg", ".png")):
                    nombre += ".jpg"
                try:
                    descargar(x["url"], raiz / cat / nombre)
                    filas.append((cat, nombre, x["titulo"], x["pagina"], x["licencia"], x["autor"]))
                    print(f"  {cat}/{nombre}")
                except Exception as e:
                    print("  no se pudo bajar", x["titulo"][:50], str(e)[:60])
                time.sleep(0.6)
            time.sleep(0.6)
    previo = raiz / "manifiesto.csv"
    if previo.exists() and a.modo == "categorias":   # conserva las filas de otras categorias ya descargadas
        with open(previo, encoding="utf-8", newline="") as f:
            for fila in list(csv.reader(f))[1:]:
                if fila and fila[0] not in CATEGORIAS and fila[0] != "humano_torax" or (fila and fila[0] == "humano_torax"):
                    filas.insert(0, tuple(fila))
    with open(raiz / "manifiesto.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["categoria", "archivo", "titulo", "pagina", "licencia", "autor"])
        w.writerows(filas)
    print(f"{len(filas)} imagenes descargadas | manifiesto en {raiz / 'manifiesto.csv'}")


if __name__ == "__main__":
    main()
