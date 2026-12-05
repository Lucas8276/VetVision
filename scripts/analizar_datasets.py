"""Análisis agregado de los datasets del proyecto: UNNE (FCR PRIMA) y VetXRay.

Solo produce conteos y distribuciones: nunca escribe nombres, identificadores ni rutas de
pacientes (el repo es público y los datos no se versionan). Lo que se genera es un informe en
Markdown y un JSON con las mismas cifras.

Uso:
    python scripts/analizar_datasets.py --unne <carpeta CONSERVADOS> \
        --vetxray-hoja File_list_with_tags.xlsx --vetxray-folds technical_validation_folds.csv \
        --salida <carpeta de salida> [--libs <carpeta con openpyxl>]

Cada dataset es opcional: si falta uno, se analiza el otro.

UNNE: se leen los .ddo (metadatos del equipo) y se cruzan con los jpg que hay en la carpeta.
VetXRay: se usa la planilla de etiquetas y los pliegues de los autores (no hacen falta los DICOM;
por eso no se informan bits ni fotometría, que salen del reporte de conversión).
"""
import argparse
import json
import struct
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

# Mismas proyecciones, distinto nombre: VetXRay usa LL/VD/DV; el FCR usa LAT/VD/DV/AP.
PROYECCION_A_VISTA = {"LL": "LAT", "VD": "VD", "DV": "DV"}
ESPECIE_VETXRAY = {"Dog": "CANINO", "Cat": "FELINO"}


# ---------------------------------------------------------------- utilidades de salida
def m(n):
    """Miles con punto (formato es-AR)."""
    return f"{n:,}".replace(",", ".")


def pct(n, total):
    return f"{100 * n / total:.1f}".replace(".", ",") + " %" if total else "-"


def dic(d):
    """Diccionario como texto corrido: 'clave: valor; clave: valor'."""
    if not d:
        return "sin dato"
    return "; ".join(f"{k}: {m(v) if isinstance(v, int) else v}" for k, v in d.items())


def tabla_md(filas, columnas):
    """Tabla Markdown a partir de una lista de listas."""
    out = ["| " + " | ".join(columnas) + " |", "|" + "|".join("---" for _ in columnas) + "|"]
    for f in filas:
        out.append("| " + " | ".join(str(x) for x in f) + " |")
    return "\n".join(out)


def tabla_conteo(contador, total, titulo, orden=None, limite=None):
    items = sorted(contador.items(), key=lambda kv: -kv[1]) if orden is None else [(k, contador.get(k, 0)) for k in orden]
    if limite:
        items = items[:limite]
    return tabla_md([[k, m(v), pct(v, total)] for k, v in items], [titulo, "Imágenes", "%"])


def cruce(filas, clave_fila, clave_col, ordenes=None):
    """Cruce de dos claves sobre una lista de dicts. Devuelve (columnas, filas) para tabla_md."""
    cols = sorted({f[clave_col] for f in filas}, key=str)
    reng = sorted({f[clave_fila] for f in filas}, key=str)
    cnt = Counter((f[clave_fila], f[clave_col]) for f in filas)
    cuerpo = [[r] + [m(cnt.get((r, c), 0)) for c in cols] + [m(sum(cnt.get((r, c), 0) for c in cols))] for r in reng]
    return [clave_fila] + [str(c) for c in cols] + ["Total"], cuerpo


def resumen_numerico(valores):
    """Mínimo, mediana y máximo de una lista ya ordenada (None si está vacía)."""
    return {"min": valores[0], "mediana": valores[len(valores) // 2], "max": valores[-1], "n": len(valores)} if valores else None


# ---------------------------------------------------------------- UNNE
def analizar_unne(carpeta: Path):
    from PIL import Image

    from src.dataset import region_a_etiqueta_binaria
    from src.ddo_parser import get_tag, parse_ddo_bytes
    from src.parser_fcr import (ESPECIES_VALIDAS, REGIONES_VALIDAS, VISTAS_VALIDAS,
                                _normalizar_codigo_region)

    def entero(tags, grupo, elem):
        """Entero sin signo de 16 bits (VR US) de un tag; None si falta."""
        raw = tags.get((grupo, elem), (None, None))[1]
        return struct.unpack("<H", raw[:2])[0] if raw and len(raw) >= 2 else None

    ddos = sorted(carpeta.glob("*.ddo"))
    jpgs = {p.stem for p in carpeta.glob("*.jpg")}
    filas, errores = [], 0
    for ddo in ddos:
        try:
            tags = parse_ddo_bytes(ddo.read_bytes())
        except Exception:
            errores += 1
            continue
        menu = get_tag(tags, 0x0018, 0x1400).upper()
        partes = menu.split()
        region_tag = get_tag(tags, 0x0018, 0x0015).upper()
        region_menu = next((p for p in partes if p in REGIONES_VALIDAS), None)
        if region_tag in REGIONES_VALIDAS:
            region = region_tag
        else:
            region = _normalizar_codigo_region(region_tag) or region_menu or "DESCONOCIDA"
        especie = next((p for p in partes if p in ESPECIES_VALIDAS), None)
        vista = next((p for p in partes if p in VISTAS_VALIDAS), None)
        tiene_jpg = ddo.stem in jpgs
        lado_min = lado_max = None
        if tiene_jpg:
            try:
                with Image.open(ddo.with_suffix(".jpg")) as im:
                    lado_min, lado_max = min(im.size), max(im.size)
            except Exception:
                tiene_jpg = False
        filas_orig, cols_orig = entero(tags, 0x0028, 0x0010), entero(tags, 0x0028, 0x0011)
        filas.append({
            "region": region,
            "region_tag": region_tag or "(vacío)",
            "region_coincide": None if region_menu is None or region_tag not in REGIONES_VALIDAS else region_menu == region_tag,
            "especie": especie or "sin dato",
            "vista": vista or "sin dato",
            "etiqueta": region_a_etiqueta_binaria(region) or "EXCLUIDO",
            "anio": (get_tag(tags, 0x0008, 0x0022) or "????")[:4],
            "modalidad": get_tag(tags, 0x0008, 0x0060) or "(vacío)",
            "equipo": get_tag(tags, 0x0008, 0x1090) or "(vacío)",
            "sexo": get_tag(tags, 0x0010, 0x0040) or "(vacío)",
            "paciente": get_tag(tags, 0x0010, 0x0020),
            "menu": menu or "(vacío)",
            "tiene_jpg": tiene_jpg,
            "lado_min": lado_min,
            "lado_max_jpg": lado_max,
            "lado_max_original": max(filas_orig, cols_orig) if filas_orig and cols_orig else None,
            "bits": entero(tags, 0x0028, 0x0101),
            "fotometria": get_tag(tags, 0x0028, 0x0004) or "(vacío)",
            "pixel_spacing": get_tag(tags, 0x0028, 0x0030) or get_tag(tags, 0x0018, 0x1164) or "(vacío)",
        })

    n = len(filas)
    con_jpg = [f for f in filas if f["tiene_jpg"]]
    por_paciente = Counter(f["paciente"] for f in filas if f["paciente"])
    dist_estudios = Counter(
        "1" if c == 1 else "2" if c == 2 else "3 a 5" if c <= 5 else "6 a 20" if c <= 20 else "más de 20"
        for c in por_paciente.values())
    usables = [f for f in con_jpg if f["etiqueta"] != "EXCLUIDO"]
    lados = [f["lado_min"] for f in con_jpg if f["lado_min"]]
    lados.sort()
    jpg_largo = sorted(f["lado_max_jpg"] for f in con_jpg if f["lado_max_jpg"])
    orig_largo = sorted(f["lado_max_original"] for f in filas if f["lado_max_original"])
    return {
        "carpeta_ddo": len(ddos), "ddo_leidos": n, "ddo_con_error": errores,
        "jpg_en_carpeta": len(jpgs), "estudios_con_jpg": len(con_jpg),
        "estudios_sin_jpg": n - len(con_jpg),
        "jpg_sin_ddo": len(jpgs - {d.stem for d in ddos}),
        "pacientes_distintos": len(por_paciente),
        "estudios_por_paciente": dict(dist_estudios),
        "max_estudios_un_paciente": max(por_paciente.values()) if por_paciente else 0,
        "region": dict(Counter(f["region"] for f in filas)),
        "region_con_jpg": dict(Counter(f["region"] for f in con_jpg)),
        "region_tag_crudo": dict(Counter(f["region_tag"] for f in filas)),
        "region_tag_vs_menu": {
            "coinciden": sum(1 for f in filas if f["region_coincide"] is True),
            "difieren": sum(1 for f in filas if f["region_coincide"] is False),
            "sin_comparar": sum(1 for f in filas if f["region_coincide"] is None)},
        "especie": dict(Counter(f["especie"] for f in filas)),
        "vista": dict(Counter(f["vista"] for f in filas)),
        "etiqueta_binaria": dict(Counter(f["etiqueta"] for f in filas)),
        "etiqueta_binaria_usable_con_jpg": dict(Counter(f["etiqueta"] for f in usables)),
        "anio": dict(sorted(Counter(f["anio"] for f in filas).items())),
        "modalidad": dict(Counter(f["modalidad"] for f in filas)),
        "equipo": dict(Counter(f["equipo"] for f in filas)),
        "sexo": dict(Counter(f["sexo"] for f in filas)),
        "menus_distintos": len({f["menu"] for f in filas}),
        "menus_top": dict(Counter(f["menu"] for f in filas).most_common(15)),
        "lado_min_jpg": {"min": lados[0], "mediana": lados[len(lados) // 2], "max": lados[-1]} if lados else None,
        "lado_mayor_jpg": resumen_numerico(jpg_largo),
        "lado_mayor_imagen_original": resumen_numerico(orig_largo),
        "bits_almacenados": dict(Counter(str(f["bits"]) for f in filas)),
        "fotometria": dict(Counter(f["fotometria"] for f in filas)),
        "pixel_spacing_mm": dict(Counter(f["pixel_spacing"] for f in filas).most_common(6)),
        "_filas": filas,
    }


def informe_unne(u):
    n = u["ddo_leidos"]
    filas = u["_filas"]
    out = ["## UNNE (FCR PRIMA, Hospital de Clínicas FCV-UNNE)\n"]
    out.append(
        f"Se leyeron **{m(n)}** estudios (.ddo) de la copia local. Hay **{m(u['estudios_con_jpg'])}** con imagen jpg "
        f"y **{m(u['estudios_sin_jpg'])}** sin ella; no se pueden usar para entrenar. "
        f"Pacientes distintos (por ID): **{m(u['pacientes_distintos'])}**.")
    out.append(f"\nPacientes según cuántos estudios tienen: {dic(u['estudios_por_paciente'])} "
               f"(máximo {u['max_estudios_un_paciente']} estudios de un mismo ID).")
    out.append("\n### Región anatómica (normalizada)\n")
    out.append(tabla_conteo(u["region"], n, "Región"))
    out.append("\n### Etiqueta de la Etapa 0 (binaria)\n")
    out.append(tabla_conteo(u["etiqueta_binaria"], n, "Etiqueta"))
    out.append("\nSolo con imagen jpg (lo que realmente entra al entrenamiento):\n")
    out.append(tabla_conteo(u["etiqueta_binaria_usable_con_jpg"], sum(u["etiqueta_binaria_usable_con_jpg"].values()), "Etiqueta"))
    out.append("\n### Especie y vista\n")
    out.append(tabla_conteo(u["especie"], n, "Especie"))
    out.append("")
    out.append(tabla_conteo(u["vista"], n, "Vista"))
    cols, cuerpo = cruce(filas, "region", "especie")
    out.append("\nRegión por especie (todos los estudios):\n")
    out.append(tabla_md(cuerpo, cols))
    torax = [f for f in filas if f["region"] == "TORAX"]
    cols, cuerpo = cruce(torax, "vista", "especie")
    out.append("\nTórax: vista por especie:\n")
    out.append(tabla_md(cuerpo, cols))
    out.append("\n### Calidad de los metadatos\n")
    c = u["region_tag_vs_menu"]
    out.append(f"- Código de región del equipo vs. región nombrada en el menú de exposición: coinciden {m(c['coinciden'])}, "
               f"difieren {m(c['difieren'])}, sin poder comparar {m(c['sin_comparar'])} (el menú no nombra la región).")
    out.append(f"- Códigos de región crudos del equipo: {dic(u['region_tag_crudo'])}.")
    out.append(f"- Estudios con especie sin dato: {m(u['especie'].get('sin dato', 0))}; vista sin dato: {m(u['vista'].get('sin dato', 0))}.")
    out.append(f"- Menús de exposición distintos: {u['menus_distintos']}. Los 15 más frecuentes: {dic(u['menus_top'])}.")
    out.append("\n### Tiempo, equipo y modalidad\n")
    out.append(tabla_conteo(u["anio"], n, "Año del estudio", orden=sorted(u["anio"])))
    sin_fecha = u["anio"].get("????", 0)
    out.append(f"\n- Modalidad: {dic(u['modalidad'])}. Modelos de equipo: {dic(u['equipo'])}. Sexo (registro): {dic(u['sexo'])}.")
    out.append(f"- **{m(sin_fecha)} estudios no tienen fecha ni modelo de equipo.** Coincide con la diferencia entre los 8.158 estudios "
               f"y los 8.015 con imagen del relevamiento original (a confirmar: probablemente son registros sin imagen).")
    out.append(f"- **El jpg que ve el modelo es mucho más chico que la imagen original.** Lado mayor del jpg (píxeles): "
               f"{dic(u['lado_mayor_jpg'])}. Lado mayor de la imagen original según el .ddo: {dic(u['lado_mayor_imagen_original'])}.")
    out.append(f"- Bits almacenados: {dic(u['bits_almacenados'])}. Fotometría: {dic(u['fotometria'])}. "
               f"Espaciado de píxel (mm): {dic(u['pixel_spacing_mm'])}.")
    return "\n".join(out)


# ---------------------------------------------------------------- VetXRay
def analizar_vetxray(hoja_ruta, folds_ruta):
    import pandas as pd

    from vetxray_particion import agrupar_pacientes, construir_tabla

    hoja = pd.read_excel(hoja_ruta, engine="openpyxl") if str(hoja_ruta).lower().endswith(".xlsx") else pd.read_csv(hoja_ruta)
    folds = pd.read_csv(folds_ruta)
    n = len(hoja)

    def conteo(serie):
        return {str(k): int(v) for k, v in serie.value_counts(dropna=False).items()}

    etiquetas = hoja.TAG.fillna("").astype(str).str.split("|").apply(lambda xs: [x.strip() for x in xs if x.strip()])
    todos = Counter(t for ts in etiquetas for t in ts)
    pac = folds[["FileName", "PatientID"]].drop_duplicates("FileName")
    pac_ids = agrupar_pacientes(pac.PatientID)
    por_pac = pac_ids.value_counts()
    dist = Counter("1" if c == 1 else "2 a 3" if c <= 3 else "4 a 10" if c <= 10 else "más de 10" for c in por_pac.values)

    tabla, descartes = construir_tabla(hoja, folds, None)
    tabla["especie_fcr"] = tabla.specie.map(ESPECIE_VETXRAY)
    tabla["vista_fcr"] = tabla.Projection.map(PROYECCION_A_VISTA)
    hallazgos_finales = Counter(t for ts in tabla.TAG.fillna("").astype(str).str.split("|") for t in (x.strip() for x in ts) if t and t != "no_finding")
    por_esp_sano = {
        e: {"imagenes": int(len(g)), "sano": int(g.sano.sum()), "no_sano": int((1 - g.sano).sum())}
        for e, g in tabla.groupby("specie")}
    cruce_proy = {f"{e} / {p}": int(c) for (e, p), c in tabla.groupby(["specie", "Projection"]).size().items()}
    return {
        "imagenes": n,
        "pacientes": int(pac_ids.nunique()),
        "imagenes_por_paciente": dict(dist),
        "max_imagenes_un_paciente": int(por_pac.max()),
        "especie": conteo(hoja.specie),
        "proyeccion": conteo(hoja.Projection),
        "calidad": conteo(hoja.Quality),
        "razas_distintas": int(hoja.breed.nunique()),
        "etiquetas_todas": dict(todos.most_common()),
        "cascada_descartes": {k: int(v) for k, v in descartes.items()},
        "finales_por_especie": por_esp_sano,
        "finales_proyeccion_por_especie": cruce_proy,
        "hallazgos_en_finales": dict(hallazgos_finales.most_common()),
        "columnas_pliegues": [c for c in folds.columns if c not in ("FileName", "PatientID")],
        "_tabla_finales": tabla,
    }


def analizar_dicom_zips(carpeta, tabla_finales=None):
    """Lee solo el encabezado de cada DICOM dentro de los zips RX_*.zip (sin descomprimir ni leer píxeles).
    `tabla_finales` (de analizar_vetxray) permite cruzar la fuente técnica con la etiqueta sano / no sano."""
    import zipfile

    import pydicom

    candidatos = sorted(Path(carpeta).glob("RX_*.zip"))
    zips = [z for z in candidatos if zipfile.is_zipfile(z)]   # una descarga incompleta no es un zip: se omite
    omitidos = [z.name for z in candidatos if z not in zips]
    filas, errores = [], 0
    for zp in zips:
        with zipfile.ZipFile(zp) as z:
            for info in z.infolist():
                if not info.filename.lower().endswith(".dcm"):
                    continue
                try:
                    with z.open(info) as f:
                        ds = pydicom.dcmread(f, stop_before_pixels=True)
                    filas_px, cols_px = int(ds.Rows), int(ds.Columns)
                except Exception:
                    errores += 1
                    continue
                bits, foto = int(ds.get("BitsStored", 0) or 0), str(ds.get("PhotometricInterpretation", "(vacío)"))
                esp = ds.get("PixelSpacing") or ds.get("ImagerPixelSpacing")
                filas.append({
                    "archivo": Path(info.filename).name, "zip": zp.name,
                    "fabricante": str(ds.get("Manufacturer", "(vacío)")).strip() or "(vacío)",
                    "modelo": str(ds.get("ManufacturerModelName", "(vacío)")).strip() or "(vacío)",
                    "bits": bits, "fotometria": foto, "fuente": f"{bits}b/{foto}",
                    "lado_mayor": max(filas_px, cols_px), "lado_menor": min(filas_px, cols_px),
                    "spacing": str(list(esp)) if esp is not None else "(vacío)",
                    "sintaxis": str(ds.file_meta.TransferSyntaxUID.name) if hasattr(ds, "file_meta") else "?",
                    "parte_cuerpo": str(ds.get("BodyPartExamined", "(vacío)")) or "(vacío)",
                })
    n = len(filas)
    mayor = sorted(f["lado_mayor"] for f in filas)
    fuentes = Counter((f["fabricante"], f["fuente"]) for f in filas)
    res = {
        "zips_leidos": [z.name for z in zips], "zips_omitidos": omitidos, "dicom_leidos": n, "dicom_con_error": errores,
        "fabricante_y_fuente": {f"{a} / {b}": c for (a, b), c in fuentes.most_common()},
        "modelos": dict(Counter(f["modelo"] for f in filas).most_common(8)),
        "bits_almacenados": dict(Counter(str(f["bits"]) for f in filas)),
        "fotometria": dict(Counter(f["fotometria"] for f in filas)),
        "lado_mayor": resumen_numerico(mayor),
        "pixel_spacing_mm": dict(Counter(f["spacing"] for f in filas).most_common(8)),
        "sintaxis_transferencia": dict(Counter(f["sintaxis"] for f in filas)),
        "parte_cuerpo": dict(Counter(f["parte_cuerpo"] for f in filas)),
        "fabricantes": dict(Counter(f["fabricante"].split(",")[0].strip() for f in filas).most_common()),
        "lado_mayor_por_fuente": {
            f"{k[0]} / {k[1]}": resumen_numerico(sorted(f["lado_mayor"] for f in filas if (f["fabricante"], f["fuente"]) == k))
            for k, _ in fuentes.most_common()},
    }
    if tabla_finales is not None:
        fuente_de = {f["archivo"]: f"{f['fabricante']} / {f['fuente']}" for f in filas}
        t = tabla_finales[tabla_finales.FileName.isin(fuente_de)].copy()
        t["fuente_tecnica"] = t.FileName.map(fuente_de)
        res["finales_con_dicom_local"] = int(len(t))
        res["finales_sin_dicom_local"] = int(len(tabla_finales) - len(t))
        res["fuente_vs_sano"] = {
            k: {"imagenes": int(len(g)), "no_sano": int((1 - g.sano).sum()), "perros": int((g.specie == "Dog").sum()), "gatos": int((g.specie == "Cat").sum())}
            for k, g in t.groupby("fuente_tecnica")}
    res["_filas"] = filas
    return res


def informe_dicom(d):
    n = d["dicom_leidos"]
    out = ["### Fuente técnica de las imágenes (encabezados DICOM)\n"]
    out.append(f"Se leyeron los encabezados de **{m(n)}** DICOM de los zips locales ({', '.join(d['zips_leidos'])}); "
               f"con error: {d['dicom_con_error']}. Faltan los zips que no estén en la carpeta (VetXRay publica 5).")
    out.append("\nFabricante y formato de píxel (bits / fotometría):\n")
    out.append(tabla_conteo(d["fabricante_y_fuente"], n, "Fabricante / bits y fotometría"))
    out.append(f"\n- Modelos de equipo: {dic(d['modelos'])}.")
    out.append(f"- Lado mayor de la imagen (píxeles): {dic(d['lado_mayor'])}.")
    out.append(f"- Lado mayor por fuente: " + "; ".join(f"{k}: {dic(v)}" for k, v in d["lado_mayor_por_fuente"].items()) + ".")
    out.append(f"- Espaciado de píxel (mm): {dic(d['pixel_spacing_mm'])}.")
    out.append(f"- Sintaxis de transferencia: {dic(d['sintaxis_transferencia'])}. Parte del cuerpo registrada: {dic(d['parte_cuerpo'])}.")
    if "fuente_vs_sano" in d:
        out.append(f"\n**La fuente técnica y la etiqueta sano / no sano** (solo las {m(d['finales_con_dicom_local'])} imágenes finales que tienen DICOM local; "
                   f"{m(d['finales_sin_dicom_local'])} más no están en los zips locales):\n")
        out.append(tabla_md([[k, m(x["imagenes"]), m(x["perros"]), m(x["gatos"]), pct(x["no_sano"], x["imagenes"])]
                             for k, x in d["fuente_vs_sano"].items()], ["Fuente técnica", "Imágenes", "Perros", "Gatos", "% no sano"]))
    return "\n".join(out)


def informe_vetxray(v):
    n = v["imagenes"]
    out = ["## VetXRay (Banzato et al., Universidad de Padua; Zenodo, CC BY 4.0)\n"]
    out.append(f"La planilla describe **{m(n)}** imágenes de tórax de **{m(v['pacientes'])}** pacientes (agrupando como un solo "
               f"paciente los IDs que aparecen juntos). Razas distintas: {v['razas_distintas']}. "
               f"Pacientes según cuántas imágenes tienen: {dic(v['imagenes_por_paciente'])} (máximo {v['max_imagenes_un_paciente']}).")
    out.append("\n### Especie, proyección y calidad\n")
    out.append(tabla_conteo(v["especie"], n, "Especie"))
    out.append("")
    out.append(tabla_conteo(v["proyeccion"], n, "Proyección"))
    out.append("")
    out.append(tabla_conteo(v["calidad"], n, "Calidad"))
    out.append("\n### Etiquetas (una imagen puede tener varias)\n")
    out.append(tabla_conteo(v["etiquetas_todas"], n, "Etiqueta"))
    out.append("\n### Qué queda para la Etapa 1 (sano / no sano)\n")
    nombres = {
        "filas_hoja": "Filas de la planilla", "duplicadas_en_hoja": "Se descartan: duplicadas",
        "sin_paciente": "Se descartan: sin paciente en los pliegues", "calidad_exclude": "Se descartan: calidad «exclude»",
        "sin_anotacion_lesion_tag_exclude": "Se descartan: sin anotación de lesión (etiqueta solo «exclude»)",
        "etiqueta_ambigua_o_vacia": "Se descartan: etiqueta ambigua o vacía", "imagenes_finales": "**Imágenes finales**"}
    d = v["cascada_descartes"]
    out.append(tabla_md([[nombres.get(k, k), m(x)] for k, x in d.items()], ["Paso", "Imágenes"]))
    out.append("\nImágenes finales por especie y etiqueta:\n")
    out.append(tabla_md([[e, m(x["imagenes"]), m(x["sano"]), m(x["no_sano"]), pct(x["no_sano"], x["imagenes"])]
                         for e, x in v["finales_por_especie"].items()], ["Especie", "Imágenes", "Sanas", "No sanas", "% no sanas"]))
    out.append(f"\nProyección por especie (finales): {dic(v['finales_proyeccion_por_especie'])}.")
    out.append("\nHallazgos en las imágenes finales:\n")
    out.append(tabla_conteo(v["hallazgos_en_finales"], sum(v["finales_por_especie"][e]["imagenes"] for e in v["finales_por_especie"]), "Hallazgo"))
    return "\n".join(out)


def comparacion(u, v, d=None):
    """Lo que importa para la Etapa 0: cómo se parece el tórax de una fuente al de la otra."""
    torax = [f for f in u["_filas"] if f["region"] == "TORAX"]
    nu, nv = len(torax), v["imagenes"]
    cu_e, cu_v = Counter(f["especie"] for f in torax), Counter(f["vista"] for f in torax)
    fv = v["finales_por_especie"]
    anios = sorted(a for a in u["anio"] if a.isdigit())

    def par(n, total):
        return f"{m(n)} ({pct(n, total)})"

    out = ["## Comparación para la Etapa 0 (puerta TORAX / NO_TORAX)\n"]
    out.append(tabla_md([
        ["Imágenes de tórax", m(nu), f"{m(nv)} ({m(sum(x['imagenes'] for x in fv.values()))} usables para sano / no sano)"],
        ["Imágenes que NO son de tórax", m(u["etiqueta_binaria"].get("NO_TORAX", 0)), "0 (todo el dataset es tórax)"],
        ["Canino", par(cu_e.get("CANINO", 0), nu), par(v["especie"].get("Dog", 0), nv)],
        ["Felino", par(cu_e.get("FELINO", 0), nu), par(v["especie"].get("Cat", 0), nv)],
        ["Vista lateral", par(cu_v.get("LAT", 0), nu), par(v["proyeccion"].get("LL", 0), nv)],
        ["Vista VD", par(cu_v.get("VD", 0), nu), par(v["proyeccion"].get("VD", 0), nv)],
        ["Vista DV", "no se registra por separado", par(v["proyeccion"].get("DV", 0), nv)],
        ["Vista combinada VD/DV", par(cu_v.get("VD/DV", 0), nu), "no existe"],
        ["Vista sin dato", par(cu_v.get("sin dato", 0), nu), "0"],
        ["Años", f"{anios[0]} a {anios[-1]}", "no consta en la planilla"],
        ["Formato original", "FCR PRIMA (jpg de 8 bits + .hq de 16 bits)", "DICOM"],
        ["Lado mayor de la imagen original (px)", dic(u["lado_mayor_imagen_original"]), dic(d["lado_mayor"]) if d else "sin DICOM locales"],
        ["Lado mayor de lo que ve el modelo (px)", f"jpg: {dic(u['lado_mayor_jpg'])}", "DICOM completo (no hay versión reducida)"],
        ["Bits almacenados", dic(u["bits_almacenados"]), dic(d["bits_almacenados"]) if d else "-"],
        ["Fotometría", dic(u["fotometria"]), dic(d["fotometria"]) if d else "-"],
        ["Fabricante", "FUJI (equipo FCR PRIMA)", dic(d["fabricantes"]) if d else "-"],
        ["Hospital / equipo", "uno solo, un equipo", "otro hospital (el equipo se confirma con los DICOM)"],
    ], ["", "UNNE", "VetXRay"]))
    out.append("\nSi se agrega VetXRay solo como tórax, **la fuente queda correlacionada con la clase**: todo el NO_TORAX sale de la UNNE. "
               "Por eso la validación debe ser solo sobre UNNE y hace falta el control de fuente (docs/MLOPS.md, compuerta G5).")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--unne", type=Path, help="carpeta con los .ddo y jpg (CONSERVADOS)")
    ap.add_argument("--vetxray-hoja", type=Path)
    ap.add_argument("--vetxray-folds", type=Path)
    ap.add_argument("--vetxray-zips", type=Path, help="carpeta con RX_*.zip (lee solo los encabezados DICOM)")
    ap.add_argument("--libs", action="append", default=[], help="carpeta con openpyxl o pydicom si no están instalados (se puede repetir)")
    ap.add_argument("--salida", type=Path, required=True)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for lib in a.libs:
        sys.path.insert(0, lib)
    u = v = d = None
    partes = ["# Análisis agregado de los datasets\n",
              "> Solo conteos: sin nombres, identificadores ni rutas. Generado con `scripts/analizar_datasets.py`.\n"]
    if a.unne:
        u = analizar_unne(a.unne)
        partes.append(informe_unne(u))
    if a.vetxray_hoja and a.vetxray_folds:
        v = analizar_vetxray(a.vetxray_hoja, a.vetxray_folds)
        partes.append(informe_vetxray(v))
    if a.vetxray_zips:
        d = analizar_dicom_zips(a.vetxray_zips, v["_tabla_finales"] if v else None)
        partes.append(informe_dicom(d))
    if u and v:
        partes.append(comparacion(u, v, d))

    a.salida.mkdir(parents=True, exist_ok=True)
    (a.salida / "analisis_datasets.md").write_text("\n\n".join(partes) + "\n", encoding="utf-8", newline="\n")
    sin_privados = {"unne": u, "vetxray": v, "vetxray_dicom": d}
    for k, d in sin_privados.items():
        if d:
            d.pop("_filas", None)
            d.pop("_tabla_finales", None)
    (a.salida / "analisis_datasets.json").write_text(
        json.dumps(sin_privados, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8", newline="\n")
    print(f"Informe en {a.salida / 'analisis_datasets.md'}")


if __name__ == "__main__":
    main()
