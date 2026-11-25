"""Bateria de pruebas para la demo: corre las TRES etapas reales de la aplicacion (region, sano / no sano y
hallazgos) sobre grupos de imagenes y clasifica cada una en funciona / frontera / falla, para elegir las imagenes
de la demo y conocer el alcance actual del modelo.

Grupos (carpeta `grupo`):
  no_radiografia, humano_torax, otro_animal, canino_otro, gato_otro   imagenes externas o generadas
  unne_no_torax                                                  placas de la UNNE que NO son de torax
  unne_sano, unne_no_sano, unne_hallazgo/<hallazgo>              torax caninos de la UNNE (etiquetas de la planilla)
  vetxray_sano, vetxray_hallazgo/<hallazgo>                      torax de VetXRay (perros y gatos, etiquetas de radiologos)

Criterio (con la salida real de los modelos; los umbrales de la demo son los de la aplicacion):
  - torax con hallazgo F:  funciona si el hallazgo F se propone con p >= 0,9; frontera si 0,5 <= p < 0,9; falla si p < 0,5
  - torax sano:            funciona si ningun hallazgo llega a 0,9 (y la region es TORAX); frontera si el maximo esta
                           entre 0,5 y 0,9; falla si algun hallazgo >= 0,9
  - no es torax o no es una radiografia canina: funciona si la puerta de region lo rechaza (NO_TORAX)
Todo queda en `<salida>`; NO va a git (placas de la UNNE y de VetXRay, que se cita pero no se redistribuye).
"""
import argparse
import csv
import html
import io
import json
import random
import shutil
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CLASES_E2 = ["alveolar_pattern", "bronchial_pattern", "cardiomegaly", "interstitial_pattern", "mass",
             "megaesophagus", "pleural_effusion", "pneumothorax"]
TAG_UNNE_A_CLASE = {"MASA_NODULO_METASTASIS": "mass", "PATRON_BRONQUIAL": "bronchial_pattern",
                    "PATRON_ALVEOLAR": "alveolar_pattern", "EFUSION_PLEURAL": "pleural_effusion",
                    "CARDIOMEGALIA": "cardiomegaly", "NEUMOTORAX": "pneumothorax", "PATRON_INTERSTICIAL": "interstitial_pattern"}
U_ALTO, U_MEDIO = 0.9, 0.5


# ------------------------------------------------------------------ preparacion de imagenes
def a_8bits_percentiles(a, bajo=2, alto=98):
    lo, hi = np.percentile(a[::4, ::4], [bajo, alto])
    return (np.clip((a.astype(np.float32) - lo) / max(float(hi - lo), 1e-6), 0, 1) * 255).astype(np.uint8)


def reducir(img, lado=1024):
    h, w = img.shape[:2]
    if max(h, w) <= lado:
        return img
    f = lado / max(h, w)
    return cv2.resize(img, (round(w * f), round(h * f)), interpolation=cv2.INTER_AREA)


def preparar_vetxray(zips, hoja, salida, rng, n_sano_perro, n_sano_gato, n_hallazgo_perro, n_hallazgo_gato):
    """Convierte a jpg (8 bits, lado mayor 1024, percentiles 2-98, inversion si es MONOCHROME1) una muestra de los
    DICOM de VetXRay que hay en los zip locales. Devuelve la lista de filas."""
    import pydicom

    nombres = {}
    for zp in zips:
        zf = zipfile.ZipFile(zp)
        for n in zf.namelist():
            if n.endswith(".dcm"):
                nombres[n] = zp
    h = hoja[hoja.FileName.isin(nombres)].copy()
    h = h[h.Quality != "exclude"]
    h["tags"] = h.TAG.fillna("").astype(str).str.split("|").apply(lambda xs: {x.strip() for x in xs if x.strip()})
    h = h[h.tags.apply(lambda s: s != {"exclude"} and len(s) > 0 and not ("no_finding" in s and len(s) > 1))]
    print(f"VetXRay: {len(h)} placas validas en los zip locales")
    elegidas = []   # (fila, grupo)
    usados = set()

    def tomar(df, n, grupo):
        df = df[~df.FileName.isin(usados)]
        k = min(n, len(df))
        if k:
            for _, fila in df.sample(k, random_state=int(rng.integers(1e6))).iterrows():
                usados.add(fila.FileName)
                elegidas.append((fila, grupo))

    for esp, n in (("Dog", n_sano_perro), ("Cat", n_sano_gato)):
        tomar(h[(h.specie == esp) & h.tags.apply(lambda s: s == {"no_finding"})], n, "vetxray_sano")
    for c in CLASES_E2:
        con = h[h.tags.apply(lambda s, c=c: c in s)]
        solo = con[con.tags.apply(len) == 1]
        for esp, n in (("Dog", n_hallazgo_perro), ("Cat", n_hallazgo_gato)):
            sub = con[con.specie == esp]
            tomar(solo[solo.specie == esp] if len(solo[solo.specie == esp]) >= n else sub, n, f"vetxray_hallazgo/{c}")
    filas = []
    carpeta = salida / "imagenes" / "vetxray"
    carpeta.mkdir(parents=True, exist_ok=True)
    abiertos = {}
    for fila, grupo in elegidas:
        zp = nombres[fila.FileName]
        zf = abiertos.setdefault(zp, zipfile.ZipFile(zp))
        ds = pydicom.dcmread(io.BytesIO(zf.read(fila.FileName)))
        a = ds.pixel_array.astype(np.float32)
        g = a_8bits_percentiles(a)
        if str(ds.get("PhotometricInterpretation", "")) == "MONOCHROME1":
            g = 255 - g
        g = reducir(g, 1024)
        ruta = carpeta / (Path(fila.FileName).stem + ".jpg")
        cv2.imwrite(str(ruta), g, [cv2.IMWRITE_JPEG_QUALITY, 95])
        filas.append({"ruta": ruta, "grupo": grupo.split("/")[0], "subgrupo": grupo.split("/")[1] if "/" in grupo else "",
                      "fuente": "VetXRay", "especie": fila.specie, "proyeccion": fila.Projection,
                      "real": "|".join(sorted(fila.tags))})
    return filas


def preparar_unne(dir_unne, etiquetas_csv, estudios_csv, rng, n_sano, n_nosano, n_hallazgo, n_no_torax):
    from src.parser_fcr import parsear_metadata_fcr

    dir_unne = Path(dir_unne)
    est = pd.read_csv(estudios_csv, encoding="utf-8-sig")
    est = est[(est.estado == "ALTA") & (est.especie_equipo == "CANINO")]
    stems_tags = {}
    for _, e in est.iterrows():
        tags = {t.strip() for t in str(e.etiquetas).replace(";", "|").replace(",", "|").split("|") if t.strip()}
        for s in str(e.stems).split():
            stems_tags[s] = (bool(e.sano), tags)
    filas, usados = [], set()

    def agregar(stem, grupo, sub, real):
        ruta = dir_unne / f"{stem}.jpg"
        if ruta.is_file() and stem not in usados:
            usados.add(stem)
            filas.append({"ruta": ruta, "grupo": grupo, "subgrupo": sub, "fuente": "UNNE", "especie": "Dog",
                          "proyeccion": "", "real": real})
            return True
        return False

    stems = sorted(stems_tags)
    rng.shuffle(stems)
    for tag, clase in TAG_UNNE_A_CLASE.items():
        n = 0
        for s in stems:
            sano, tags = stems_tags[s]
            if tag in tags and not sano and n < n_hallazgo and agregar(s, "unne_hallazgo", clase, "|".join(sorted(tags))):
                n += 1
    n = 0
    for s in stems:
        sano, tags = stems_tags[s]
        if sano and n < n_sano and agregar(s, "unne_sano", "", "NORMAL"):
            n += 1
    n = 0
    for s in stems:
        sano, tags = stems_tags[s]
        if (not sano) and n < n_nosano and agregar(s, "unne_no_sano", "", "|".join(sorted(tags))):
            n += 1
    # placas que NO son de torax (region distinta de TORAX segun la metadata del equipo)
    cuotas = {"PELVIS": n_no_torax, "CRANEO": n_no_torax, "ABDOMEN": n_no_torax, "EXTREMIDADES": n_no_torax, "CERVICAL": n_no_torax}
    todos = sorted(p.stem for p in dir_unne.glob("FCR*.txt"))
    rng.shuffle(todos)
    for s in todos[:6000]:
        try:
            region = parsear_metadata_fcr(dir_unne / f"{s}.txt").get("region")
        except Exception:
            continue
        if region in cuotas and cuotas[region] > 0 and agregar(s, "unne_no_torax", region, f"region={region}"):
            cuotas[region] -= 1
        if not any(cuotas.values()):
            break
    return filas


def generar_no_radiografias(salida):
    carpeta = salida / "imagenes" / "no_radiografia"
    carpeta.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    imgs = {"negra": np.zeros((600, 800), np.uint8), "blanca": np.full((600, 800), 255, np.uint8),
            "ruido": rng.integers(0, 256, (600, 800)).astype(np.uint8),
            "degradado": np.tile(np.linspace(0, 255, 800, dtype=np.uint8), (600, 1)),
            "tablero": (((np.indices((600, 800)).sum(0) // 60) % 2) * 255).astype(np.uint8)}
    texto = np.full((600, 800), 255, np.uint8)
    cv2.putText(texto, "VetVision AI", (60, 220), cv2.FONT_HERSHEY_SIMPLEX, 3, 0, 6)
    cv2.putText(texto, "no es una radiografia", (60, 360), cv2.FONT_HERSHEY_SIMPLEX, 1.6, 60, 3)
    imgs["texto"] = texto
    circulo = np.zeros((600, 800), np.uint8)
    cv2.circle(circulo, (400, 300), 220, 180, -1)
    imgs["circulo"] = cv2.GaussianBlur(circulo, (0, 0), 25)
    try:   # fotos de ejemplo de scikit-learn (si estan instaladas)
        from sklearn.datasets import load_sample_images
        for nombre, foto in zip(("foto_china", "foto_flor"), load_sample_images().images):
            imgs[nombre] = cv2.cvtColor(foto, cv2.COLOR_RGB2GRAY)
    except Exception as ex:
        print("fotos de ejemplo no disponibles:", ex)
    filas = []
    for nombre, im in imgs.items():
        ruta = carpeta / f"{nombre}.jpg"
        cv2.imwrite(str(ruta), im, [cv2.IMWRITE_JPEG_QUALITY, 95])
        filas.append({"ruta": ruta, "grupo": "no_radiografia", "subgrupo": nombre, "fuente": "generada", "especie": "",
                      "proyeccion": "", "real": "no es una radiografia"})
    return filas


def cargar_externas(raiz):
    """Imagenes descargadas con `demo_descargar_externas.py`. En canino_otro y gato_otro el subgrupo dice si el titulo
    habla de torax (se espera TORAX) o de otra region (se espera NO_TORAX)."""
    import re
    raiz = Path(raiz)
    titulos = {}
    if (raiz / "manifiesto.csv").exists():
        with open(raiz / "manifiesto.csv", encoding="utf-8", newline="") as f:
            for fila in csv.DictReader(f):
                titulos[(fila["categoria"], fila["archivo"])] = fila["titulo"]
    filas = []
    for cat in ("humano_torax", "otro_animal", "canino_otro", "gato_otro"):
        for p in sorted((raiz / cat).glob("*")) if (raiz / cat).is_dir() else []:
            if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                titulo = titulos.get((cat, p.name), p.name)
                sub = ""
                if cat in ("canino_otro", "gato_otro"):
                    sub = "torax" if re.search(r"thora|chest|lung|heart|pneumo|cardio|pleur|rib", titulo, flags=re.I) else "otra_region"
                filas.append({"ruta": p, "grupo": cat, "subgrupo": sub, "fuente": "externa", "especie": "",
                              "proyeccion": "", "real": titulo[:70]})
    return filas


# ------------------------------------------------------------------ inferencia con los modelos reales de la app
class Modelos:
    def __init__(self, puerta_onnx=None):
        from app.modelos_ia import ModeloOnnx, RegistroModelos, preparar_entrada
        reg = RegistroModelos.desde_definiciones()
        self.m = {m.nombre: m for m in reg.modelos}
        if puerta_onnx:   # puerta de region alternativa (por ejemplo la Etapa 0 v2) en lugar de la oficial
            self.m["etapa0_region"] = ModeloOnnx("etapa0_region", "region", puerta_onnx, ["NO_TORAX", "TORAX"])
        faltan = {"etapa0_region", "etapa1_sano_no_sano", "etapa2_hallazgos"} - set(self.m)
        assert not faltan, f"faltan modelos: {faltan}"
        self.preparar = preparar_entrada

    def _salida(self, nombre, x):
        s = self.m[nombre]._cargar()
        return s.run(None, {s.get_inputs()[0].name: x})[0][0]

    def predecir(self, ruta):
        x = self.preparar(ruta)
        l0 = self._salida("etapa0_region", x)
        p0 = np.exp(l0 - l0.max()); p0 /= p0.sum()
        i0 = int(np.argmax(p0))
        l1 = self._salida("etapa1_sano_no_sano", x)
        p1 = np.exp(l1 - l1.max()); p1 /= p1.sum()
        l2 = self._salida("etapa2_hallazgos", x)
        p2 = 1 / (1 + np.exp(-l2.astype(np.float64)))
        return {"region": self.m["etapa0_region"].clases[i0], "region_conf": float(p0[i0]),
                "e1_p_nosano": float(p1[1]), **{f"e2_{c}": float(v) for c, v in zip(CLASES_E2, p2)}}


def veredicto(f):
    """(veredicto, motivo) segun el criterio del docstring."""
    g, sub = f["grupo"], f["subgrupo"]
    e2 = {c: f[f"e2_{c}"] for c in CLASES_E2}
    maximo, top = max(e2.values()), max(e2, key=e2.get)
    if g in ("canino_otro", "gato_otro") and sub == "torax":
        if f["region"] == "TORAX":
            return "funciona", f"torax reconocido como TORAX ({f['region_conf']:.2f}); hallazgo maximo {top} {maximo:.2f}"
        return "falla", f"torax rechazado por la puerta de region ({f['region_conf']:.2f})"
    if g in ("no_radiografia", "humano_torax", "otro_animal", "canino_otro", "gato_otro", "unne_no_torax"):
        if f["region"] == "NO_TORAX":
            return "funciona", "la puerta de region lo rechaza (NO_TORAX)"
        return "falla", f"la puerta de region lo acepta como TORAX ({f['region_conf']:.2f}); hallazgo maximo {top} {maximo:.2f}"
    if f["region"] != "TORAX":
        return "falla", f"la puerta de region lo rechaza siendo torax ({f['region_conf']:.2f})"
    if g in ("unne_sano", "vetxray_sano"):
        if maximo >= U_ALTO:
            return "falla", f"propone {top} con {maximo:.2f} en una placa sana"
        if maximo >= U_MEDIO:
            return "frontera", f"hallazgo {top} con {maximo:.2f} (entre 0,5 y 0,9)"
        return "funciona", "ningun hallazgo propuesto"
    if g == "unne_no_sano":
        if maximo >= U_ALTO:
            return "funciona", f"propone {top} con {maximo:.2f}"
        if maximo >= U_MEDIO:
            return "frontera", f"hallazgo {top} con {maximo:.2f}"
        return "falla", f"no propone ningun hallazgo (maximo {top} {maximo:.2f})"
    if g in ("vetxray_hallazgo", "unne_hallazgo"):
        p = e2[sub]
        if p >= U_ALTO:
            return "funciona", f"{sub} {p:.2f}"
        if p >= U_MEDIO:
            return "frontera", f"{sub} {p:.2f}"
        return "falla", f"{sub} {p:.2f} (no lo detecta; maximo {top} {maximo:.2f})"
    return "falla", "grupo desconocido"


# ------------------------------------------------------------------ informe
def escribir_informe(df, salida, sel_max):
    ven = ["funciona", "frontera", "falla"]
    res = (df.groupby(["grupo", "subgrupo"]).veredicto.value_counts().unstack(fill_value=0).reindex(columns=ven, fill_value=0))
    res["n"] = res.sum(axis=1)
    for v in ven:
        res[f"% {v}"] = (100 * res[v] / res.n).round(0).astype(int)
    res.to_csv(salida / "resumen_por_grupo.csv")
    # seleccion para la demo: copia las mejores imagenes de cada grupo y veredicto
    sel = salida / "seleccion"
    if sel.exists():
        shutil.rmtree(sel)
    for (g, sub), d in df.groupby(["grupo", "subgrupo"]):
        for v in ven:
            for i, (_, f) in enumerate(d[d.veredicto == v].head(sel_max[v]).iterrows()):
                dest = sel / v / (g + (f"_{sub}" if sub else ""))
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f.ruta, dest / Path(f.ruta).name)
    # galeria html
    filas = []
    for (g, sub), d in df.groupby(["grupo", "subgrupo"]):
        r = res.loc[(g, sub)]
        filas.append(f"<h3>{html.escape(g)} {html.escape(sub)} <small>(n={int(r.n)}: {r['% funciona']}% funciona, "
                     f"{r['% frontera']}% frontera, {r['% falla']}% falla)</small></h3><div class='g'>")
        for _, f in d.sort_values("veredicto").iterrows():
            rel = Path(f.ruta).resolve()
            filas.append(f"<figure class='{f.veredicto}'><img loading='lazy' src='{rel.as_uri()}'><figcaption><b>{f.veredicto}</b> "
                         f"{html.escape(Path(f.ruta).name)}<br>region {f.region} {f.region_conf:.2f} | E1 no sano {f.e1_p_nosano:.2f}<br>"
                         f"real: {html.escape(str(f.real))[:60]}<br>{html.escape(f.motivo)}</figcaption></figure>")
        filas.append("</div>")
    css = ("body{font-family:Arial;margin:16px}.g{display:flex;flex-wrap:wrap;gap:8px}figure{width:190px;margin:0;border:3px solid #999;"
           "font-size:11px;padding:2px}figure img{width:100%;height:150px;object-fit:contain;background:#000}"
           ".funciona{border-color:#2e9e4f}.frontera{border-color:#e0a800}.falla{border-color:#d33}")
    (salida / "informe.html").write_text(f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>"
                                         f"<h1>Bateria de pruebas de la demo</h1>{''.join(filas)}</body></html>", encoding="utf-8")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", default="docs/privado/demo")
    ap.add_argument("--unne-dir", default="data/processed")
    ap.add_argument("--etiquetas", default="docs/privado/etiquetas/etiquetas_etapa1_anonimas.csv")
    ap.add_argument("--estudios", default="docs/privado/etiquetas/cruce_dataset/estudios_unidos.csv")
    ap.add_argument("--zips", nargs="*", default=[])
    ap.add_argument("--hoja", default="docs/privado/vetxray/File_list_with_tags.xlsx")
    ap.add_argument("--externas", default="docs/privado/demo/externas")
    ap.add_argument("--libs", default=None, help="carpeta con pydicom y openpyxl si no estan instalados")
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--puerta", default=None, help="ONNX de una puerta de region alternativa para comparar con la oficial")
    ap.add_argument("--limite", type=int, default=0, help="prueba rapida: procesa solo N imagenes por grupo")
    a = ap.parse_args()
    if a.libs:
        sys.path.insert(0, a.libs)
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.semilla)
    random.seed(a.semilla)

    filas = []
    filas += generar_no_radiografias(salida)
    filas += cargar_externas(a.externas)
    filas += preparar_unne(a.unne_dir, a.etiquetas, a.estudios, rng, n_sano=30, n_nosano=30, n_hallazgo=8, n_no_torax=6)
    if a.zips:
        hoja = pd.read_excel(a.hoja, engine="openpyxl")
        filas += preparar_vetxray(a.zips, hoja, salida, rng, n_sano_perro=20, n_sano_gato=10, n_hallazgo_perro=8, n_hallazgo_gato=3)
    if a.limite:
        df0 = pd.DataFrame(filas)
        filas = [r for _, d in df0.groupby(["grupo", "subgrupo"]) for r in d.head(a.limite).to_dict("records")]
    print(f"{len(filas)} imagenes en total")

    modelos = Modelos(a.puerta)
    salida_filas = []
    for i, f in enumerate(filas, 1):
        try:
            pred = modelos.predecir(str(f["ruta"]))
        except Exception as ex:
            salida_filas.append({**f, "region": "ERROR", "region_conf": 0.0, "e1_p_nosano": 0.0,
                                 **{f"e2_{c}": 0.0 for c in CLASES_E2}, "veredicto": "falla", "motivo": f"error: {str(ex)[:80]}"})
            continue
        fila = {**f, **pred}
        fila["veredicto"], fila["motivo"] = veredicto(fila)
        salida_filas.append(fila)
        if i % 50 == 0:
            print(f"  {i}/{len(filas)}", flush=True)
    df = pd.DataFrame(salida_filas)
    df["ruta"] = df.ruta.astype(str)
    df.to_csv(salida / "resultados_por_imagen.csv", index=False)
    res = escribir_informe(df, salida, {"funciona": 6, "frontera": 4, "falla": 4})
    print(res[["n", "% funciona", "% frontera", "% falla"]].to_string())
    print("TERMINADO")


if __name__ == "__main__":
    main()
