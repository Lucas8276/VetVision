"""Aceptación de la puerta de la Etapa 0 (TORAX / NO_TORAX) por fuente técnica de la imagen.

Pregunta que responde: cuando la puerta oficial rechaza tórax de VetXRay, ¿es por la anatomía o por el
equipo y la resolución? Para separarlo mide la fracción de tórax aceptado en:

  * UNNE (jpg de 454 px, lo que ve el modelo hoy);
  * VetXRay con equipo Fuji (el mismo fabricante que la UNNE) y con equipo Carestream;
  * cada fuente de VetXRay a su tamaño habitual (lado mayor 1024, como scripts/demo_bateria.py) y
    reducida a 454 px (como el jpg de la UNNE): si al igualar la resolución la aceptación sube, el
    efecto es de resolución y no de anatomía.

También mide cuántas placas NO torácicas de la UNNE rechaza (especificidad), para tener una referencia.

Solo escribe conteos y proporciones. Los DICOM se convierten a jpg temporales (percentiles 2-98, inversión si
es MONOCHROME1, igual que demo_bateria) en una carpeta que se borra al terminar.

Uso:
    python scripts/medir_puerta_por_fuente.py --unne <CONSERVADOS> --zips <carpeta con RX_*.zip> \
        --hoja File_list_with_tags.xlsx --salida <carpeta> [--n 300] [--semilla 42] [--libs <carpeta>]
"""
import argparse
import io
import json
import math
import random
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

LADO_HABITUAL = 1024   # como demo_bateria.reducir
LADO_UNNE = 454        # lado mayor del jpg de la UNNE


def wilson(k, n, z=1.96):
    """Intervalo de Wilson al 95 % para una proporción."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def fuente_tecnica(ds):
    """'Carestream' o 'Fuji' (por fabricante) más bits/fotometría."""
    fab = str(ds.get("Manufacturer", "")).upper()
    grupo = "Fuji" if "FUJI" in fab else "Carestream" if "CARESTREAM" in fab else "Otra"
    return grupo, f"{int(ds.get('BitsStored', 0) or 0)}b/{ds.get('PhotometricInterpretation', '?')}"


def dicom_a_jpg(ds, lado, destino):
    import cv2
    import numpy as np

    from demo_bateria import a_8bits_percentiles, reducir

    g = a_8bits_percentiles(ds.pixel_array.astype(np.float32))
    if str(ds.get("PhotometricInterpretation", "")) == "MONOCHROME1":
        g = 255 - g
    g = reducir(g, lado)
    cv2.imwrite(str(destino), g, [cv2.IMWRITE_JPEG_QUALITY, 95])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--unne", type=Path, required=True)
    ap.add_argument("--zips", type=Path, required=True)
    ap.add_argument("--hoja", type=Path, required=True)
    ap.add_argument("--salida", type=Path, required=True)
    ap.add_argument("--modelo", type=Path, default=RAIZ / "models" / "etapa0_region.onnx")
    ap.add_argument("--n", type=int, default=300, help="imágenes por grupo")
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--especie", default="CANINO", choices=["CANINO", "FELINO"])
    ap.add_argument("--libs", action="append", default=[])
    a = ap.parse_args()
    for lib in a.libs:
        sys.path.insert(0, lib)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    import pandas as pd
    import pydicom

    from app.modelos_ia import ModeloOnnx
    from src.ddo_parser import get_tag, parse_ddo_bytes

    rng = random.Random(a.semilla)
    modelo = ModeloOnnx("etapa0_region", "region", a.modelo, ["NO_TORAX", "TORAX"])
    esp_vx = {"CANINO": "Dog", "FELINO": "Cat"}[a.especie]

    # --- UNNE: tórax y no tórax de la especie pedida, con jpg
    unne = {"TORAX": [], "NO_TORAX": []}
    for ddo in sorted(a.unne.glob("*.ddo")):
        jpg = ddo.with_suffix(".jpg")
        if not jpg.exists():
            continue
        t = parse_ddo_bytes(ddo.read_bytes())
        menu = get_tag(t, 0x0018, 0x1400).upper().split()
        if a.especie not in menu:
            continue
        reg = get_tag(t, 0x0018, 0x0015).upper()
        unne["TORAX" if reg == "CHEST" else "NO_TORAX"].append(jpg)
    unne = {k: rng.sample(v, min(a.n, len(v))) for k, v in unne.items()}

    # --- VetXRay: DICOM locales de la especie, sin calidad "exclude", agrupados por fuente técnica
    hoja = pd.read_excel(a.hoja, engine="openpyxl")
    hoja = hoja[(hoja.specie == esp_vx) & (hoja.Quality != "exclude")]
    permitidos = set(hoja.FileName)
    por_fuente = {"Fuji": [], "Carestream": []}
    omitidos = []
    for zp in sorted(a.zips.glob("RX_*.zip")):
        if not zipfile.is_zipfile(zp):   # descarga incompleta o dañada: se omite y se avisa
            omitidos.append(zp.name)
            print(f"AVISO: se omite {zp.name} (no es un zip completo todavía)", flush=True)
            continue
        with zipfile.ZipFile(zp) as z:
            for info in z.infolist():
                nombre = Path(info.filename).name
                if nombre not in permitidos:
                    continue
                with z.open(info) as f:
                    ds = pydicom.dcmread(f, stop_before_pixels=True)
                g, _ = fuente_tecnica(ds)
                if g in por_fuente and int(ds.Rows) >= 256 and int(ds.Columns) >= 256:
                    por_fuente[g].append((zp, info.filename))
    disponibles = {k: len(v) for k, v in por_fuente.items()}
    muestras = {k: rng.sample(v, min(a.n, len(v))) for k, v in por_fuente.items()}

    tmp = Path(tempfile.mkdtemp(prefix="puerta_fuente_"))
    resultados, t0 = {}, time.time()

    def medir(nombre, rutas, esperado):
        acept = 0
        for r in rutas:
            p = modelo.predecir(r)
            acept += int(p.etiqueta == "TORAX")
        n = len(rutas)
        lo, hi = wilson(acept, n)
        resultados[nombre] = {"n": n, "aceptadas_como_torax": acept, "proporcion": round(acept / n, 4) if n else None,
                              "ic95": [round(lo, 4), round(hi, 4)], "esperado": esperado}
        print(f"{nombre}: {acept}/{n} = {100 * acept / max(n, 1):.1f} % como TORAX  (IC95 {100 * lo:.1f}-{100 * hi:.1f})", flush=True)

    try:
        medir(f"UNNE tórax (jpg {LADO_UNNE} px)", unne["TORAX"], "TORAX")
        medir(f"UNNE NO tórax (jpg {LADO_UNNE} px)", unne["NO_TORAX"], "NO_TORAX")
        abiertos = {}
        for grupo, items in muestras.items():
            for lado, etiqueta in ((LADO_HABITUAL, f"{LADO_HABITUAL} px"), (LADO_UNNE, f"{LADO_UNNE} px")):
                rutas = []
                for i, (zp, nombre) in enumerate(items):
                    zf = abiertos.setdefault(zp, zipfile.ZipFile(zp))
                    ds = pydicom.dcmread(io.BytesIO(zf.read(nombre)))
                    destino = tmp / f"{grupo}_{lado}_{i}.jpg"
                    dicom_a_jpg(ds, lado, destino)
                    rutas.append(destino)
                medir(f"VetXRay {grupo} tórax ({etiqueta})", rutas, "TORAX")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    a.salida.mkdir(parents=True, exist_ok=True)
    meta = {"modelo": a.modelo.name, "especie": a.especie, "n_por_grupo": a.n, "semilla": a.semilla,
            "dicom_disponibles_por_fuente": disponibles, "zips_omitidos": omitidos, "segundos": round(time.time() - t0)}
    (a.salida / "puerta_por_fuente.json").write_text(
        json.dumps({"meta": meta, "resultados": resultados}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    filas = ["| Grupo | Imágenes | Aceptadas como TORAX | % | IC95 |", "|---|---|---|---|---|"]
    for nombre, r in resultados.items():
        filas.append(f"| {nombre} | {r['n']} | {r['aceptadas_como_torax']} | {100 * r['proporcion']:.1f} % | "
                     f"{100 * r['ic95'][0]:.1f} a {100 * r['ic95'][1]:.1f} % |".replace(".", ","))
    texto = (f"# Aceptación de la puerta de la Etapa 0 por fuente técnica\n\n"
             f"Modelo: `{a.modelo.name}` · especie: {a.especie} · {a.n} imágenes por grupo (azar con semilla {a.semilla}) · "
             f"DICOM locales disponibles por fuente: {disponibles}.\n\n" + "\n".join(filas) + "\n\n"
             "En los grupos de tórax lo esperado es 100 % aceptadas; en «UNNE NO tórax», 0 %. "
             "Solo conteos: sin nombres, identificadores ni rutas.\n")
    (a.salida / "puerta_por_fuente.md").write_text(texto, encoding="utf-8", newline="\n")
    print(f"Informe en {a.salida / 'puerta_por_fuente.md'}")


if __name__ == "__main__":
    main()
