#!/usr/bin/env python3
"""
inspeccionar_metadatos.py
Muestra qué metadatos contiene una imagen: DICOM, JPG, PNG, TIFF, etc., y además
los formatos propios del FCR PRIMA de la UNNE (.ddo binario y .txt de metadata).

Sirve para comparar lo que "ve" la red (el jpg, que casi no trae metadatos; la
región/vista/especie llegan aparte por el .txt) contra un DICOM, que trae todo
junto en un solo archivo.

Uso:
    python scripts/inspeccionar_metadatos.py archivo1 [archivo2 ...]
    python scripts/inspeccionar_metadatos.py FCR1.jpg FCR1.txt FCR1.ddo rx.dcm
    python scripts/inspeccionar_metadatos.py rx.dcm foto.jpg --json salida.json
    python scripts/inspeccionar_metadatos.py rx.dcm --exiftool   (usa exiftool si está instalado)
    python scripts/inspeccionar_metadatos.py rx.dcm --mostrar-sensibles

Por defecto los valores marcados como sensibles (nombre, ID, dueño, institución...)
se reemplazan por "<oculto>", también en el JSON: el repo es público y la salida
suele terminar copiada en algún lado. --mostrar-sensibles los muestra (solo local).

Requisitos:
    pip install pydicom pillow
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

# Permite importar src/ al correr el script directamente desde la raíz del repo.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OCULTO = "<oculto>"

# Tags DICOM con datos personales / identificables (PHI)
DICOM_SENSIBLES = {
    "PatientName", "PatientID", "PatientBirthDate", "PatientSex", "PatientAge",
    "PatientAddress", "PatientTelephoneNumbers", "OtherPatientIDs",
    "ReferringPhysicianName", "PerformingPhysicianName", "OperatorsName",
    "InstitutionName", "InstitutionAddress", "StationName", "AccessionNumber",
    "StudyID", "DeviceSerialNumber", "ResponsiblePerson",
}

# Los mismos campos sensibles, pero por NÚMERO de tag. Se decide por número y no por nombre
# porque el nombre ("keyword") solo se conoce si pydicom está instalado: sin él, el .ddo
# mostraba el nombre y el ID del paciente en claro (los tags quedaban como "Tag_0010_0010").
GRUPOS_SENSIBLES = {0x0010}  # todo el grupo "Paciente"
TAGS_SENSIBLES = {
    (0x0008, 0x0020), (0x0008, 0x0021), (0x0008, 0x0022), (0x0008, 0x0023),  # fechas de estudio/serie/adquisición/contenido
    (0x0008, 0x0050),                    # AccessionNumber
    (0x0008, 0x0080), (0x0008, 0x0081),  # InstitutionName, InstitutionAddress
    (0x0008, 0x0090),                    # ReferringPhysicianName
    (0x0008, 0x1010),                    # StationName
    (0x0008, 0x1040),                    # InstitutionalDepartmentName
    (0x0008, 0x1048), (0x0008, 0x1050),  # PhysiciansOfRecord, PerformingPhysicianName
    (0x0008, 0x1070),                    # OperatorsName
    (0x0018, 0x1000),                    # DeviceSerialNumber
    (0x0020, 0x0010),                    # StudyID
    (0x0040, 0x1001),                    # RequestedProcedureID
}


def tag_sensible(grupo: int, elemento: int) -> bool:
    """True si el tag (grupo, elemento) puede identificar al paciente, al dueño o al lugar."""
    return grupo in GRUPOS_SENSIBLES or (grupo, elemento) in TAGS_SENSIBLES


# Agrupación de tags DICOM por "grupo" (primeros 4 dígitos hex)
DICOM_GRUPOS = {
    0x0002: "Meta-archivo",
    0x0008: "Estudio / Equipo / Institución",
    0x0010: "Paciente",
    0x0018: "Adquisición (parámetros técnicos)",
    0x0020: "Identificadores y posición",
    0x0028: "Imagen (píxeles)",
    0x0032: "Estudio (agenda)",
    0x0040: "Procedimiento",
}

# Tags EXIF sensibles
EXIF_SENSIBLES = {"GPSInfo", "Artist", "Copyright", "BodySerialNumber",
                  "CameraOwnerName", "LensSerialNumber", "HostComputer"}

# Campos sensibles del .txt que genera src/ddo_parser.py::generar_txt_desde_ddo
TXT_SENSIBLES = {"ID del paciente", "Nombre del paciente", "Sexo",
                 "Fecha de exposición", "Institución"}


def recortar(valor, largo=80):
    s = str(valor)
    return s if len(s) <= largo else s[:largo] + "…"


def es_dicom(ruta: Path) -> bool:
    try:
        with open(ruta, "rb") as f:
            f.seek(128)
            return f.read(4) == b"DICM"
    except OSError:
        return False


# ---------------------------------------------------------------- DICOM
def leer_dicom(ruta: Path, forzar=False):
    import pydicom
    ds = pydicom.dcmread(str(ruta), force=forzar)
    resultado = {"formato": "DICOM", "grupos": {}, "sensibles": []}

    def agregar(elem, prefijo=""):
        if elem.tag == 0x7FE00010:  # PixelData: no se imprime
            nombre_grupo = "Imagen (píxeles)"
            valor = f"<{len(elem.value or b'')} bytes de píxeles>"
        else:
            nombre_grupo = DICOM_GRUPOS.get(elem.tag.group,
                                            f"Grupo 0x{elem.tag.group:04X}")
            if elem.VR == "SQ":
                valor = f"<secuencia con {len(elem.value)} ítem(s)>"
            elif isinstance(elem.value, (bytes, bytearray)):
                valor = f"<{len(elem.value)} bytes binarios>"
            else:
                valor = recortar(elem.value)
        clave = elem.keyword or elem.name or str(elem.tag)
        fila = {
            "tag": f"({elem.tag.group:04X},{elem.tag.element:04X})",
            "nombre": prefijo + clave,
            "VR": elem.VR,
            "valor": str(valor),
        }
        resultado["grupos"].setdefault(nombre_grupo, []).append(fila)
        if (elem.keyword in DICOM_SENSIBLES or tag_sensible(elem.tag.group, elem.tag.element)) \
                and str(elem.value).strip():
            resultado["sensibles"].append(fila["nombre"])
        if elem.VR == "SQ":
            for i, item in enumerate(elem.value):
                for sub in item:
                    agregar(sub, prefijo=f"{prefijo}{clave}[{i}].")

    for elem in ds.file_meta if hasattr(ds, "file_meta") else []:
        agregar(elem)
    for elem in ds:
        agregar(elem)

    # Resumen técnico de la imagen
    resultado["resumen"] = {
        "Modalidad": str(ds.get("Modality", "?")),
        "Dimensiones": f"{ds.get('Columns', '?')} x {ds.get('Rows', '?')}",
        "Bits almacenados": str(ds.get("BitsStored", "?")),
        "Interpretación": str(ds.get("PhotometricInterpretation", "?")),
        "Espaciado píxel (mm)": str(ds.get("PixelSpacing", "?")),
        "Fabricante": str(ds.get("Manufacturer", "?")),
    }
    return resultado


# ---------------------------------------------------------------- FCR PRIMA .ddo
def leer_ddo(ruta: Path):
    """El .ddo NO es DICOM válido (sin preámbulo, longitudes de 4 bytes siempre):
    se lee con el parser propio, ver formato_ddo_hq_FCR_PRIMA.md."""
    from src.ddo_parser import parse_ddo_bytes, get_tag

    try:  # nombres legibles de los tags estándar, si pydicom está instalado
        from pydicom.datadict import keyword_for_tag
    except ImportError:
        def keyword_for_tag(_tag):
            return ""

    tags = parse_ddo_bytes(ruta.read_bytes())
    resultado = {"formato": "FCR .ddo (tipo DICOM, no estándar)", "grupos": {},
                 "sensibles": []}
    for (grupo, elem), (vr, raw) in sorted(tags.items()):
        nombre = keyword_for_tag((grupo << 16) | elem) or (
            "Privado Fuji" if grupo % 2 else f"Tag_{grupo:04X}_{elem:04X}")
        if raw is None:
            valor = "<secuencia>"
        elif (grupo, elem) == (0x7FE0, 0x0010) or vr in ("OB", "OW", "UN"):
            valor = f"<{len(raw)} bytes binarios>"
        else:
            valor = recortar(raw.decode("latin-1", errors="replace").strip("\x00 ").strip())
        nombre_grupo = DICOM_GRUPOS.get(grupo, f"Grupo 0x{grupo:04X}")
        resultado["grupos"].setdefault(nombre_grupo, []).append(
            {"tag": f"({grupo:04X},{elem:04X})", "nombre": nombre, "VR": vr,
             "valor": str(valor)})
        # Por número de tag, no por nombre: no depende de que pydicom esté instalado.
        if (tag_sensible(grupo, elem) or nombre in DICOM_SENSIBLES) and str(valor).strip():
            resultado["sensibles"].append(nombre)

    resultado["resumen"] = {
        "Modalidad": get_tag(tags, 0x0008, 0x0060) or "?",
        "Región (equipo)": get_tag(tags, 0x0018, 0x0015) or "?",
        "Menú de exposición": get_tag(tags, 0x0018, 0x1400) or "?",
        "Fabricante": get_tag(tags, 0x0008, 0x0070) or "?",
    }
    return resultado


# ---------------------------------------------------------------- FCR PRIMA .txt
def leer_txt_fcr(ruta: Path):
    """El .txt de metadata que acompaña al jpg. Además de los campos crudos,
    muestra lo que realmente usa el pipeline (src/parser_fcr.py)."""
    from src.parser_fcr import parsear_metadata_fcr

    filas, sensibles = [], []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if ":" not in linea:
            continue
        clave, valor = (p.strip() for p in linea.split(":", 1))
        filas.append({"tag": "-", "nombre": clave, "VR": "-", "valor": recortar(valor)})
        if clave in TXT_SENSIBLES and valor:
            sensibles.append(clave)
    if not filas:
        raise ValueError("no parece un .txt de metadata del FCR (sin líneas 'clave: valor')")

    usado = parsear_metadata_fcr(ruta)
    resultado = {
        "formato": "FCR .txt (metadata aparte)",
        "grupos": {"Campos del .txt": filas},
        "sensibles": sensibles,
        "resumen": {
            "Lo que usa el modelo": "región → etiqueta TORAX/NO_TORAX",
            "Región (normalizada)": str(usado["region"]),
            "Vista": str(usado["vista"]),
            "Especie": str(usado["especie"]),
        },
    }
    return resultado


# ---------------------------------------------------------------- JPG/PNG/TIFF...
def leer_imagen_comun(ruta: Path):
    from PIL import Image, ExifTags

    resultado = {"formato": None, "grupos": {}, "sensibles": []}
    with Image.open(ruta) as img:
        resultado["formato"] = img.format
        bits = {"1": 1, "L": 8, "P": 8, "RGB": 24, "RGBA": 32, "CMYK": 32,
                "I;16": 16, "I": 32, "F": 32}.get(img.mode, "?")
        resultado["resumen"] = {
            "Formato": img.format,
            "Dimensiones": f"{img.width} x {img.height}",
            "Modo de color": img.mode,
            "Bits por píxel": str(bits),
            "DPI": str(img.info.get("dpi", "no indicado")),
        }

        # Info básica del contenedor (PNG text chunks, perfil ICC, etc.)
        basica = []
        for k, v in img.info.items():
            if k == "exif":
                continue
            if isinstance(v, (bytes, bytearray)):
                v = f"<{len(v)} bytes>"
            basica.append({"tag": "-", "nombre": k, "VR": "-", "valor": recortar(v)})
        if basica:
            resultado["grupos"]["Contenedor / info del archivo"] = basica

        exif = img.getexif()
        filas = []
        for tag_id, valor in exif.items():
            nombre = ExifTags.TAGS.get(tag_id, f"Tag_{tag_id}")
            filas.append({"tag": f"0x{tag_id:04X}", "nombre": nombre, "VR": "-",
                          "valor": recortar(valor)})
            if nombre in EXIF_SENSIBLES:
                resultado["sensibles"].append(nombre)
        # Sub-IFDs: datos de cámara (Exif) y GPS
        for ifd_id, etiqueta in ((ExifTags.IFD.Exif, "EXIF cámara"),
                                 (ExifTags.IFD.GPSInfo, "GPS")):
            try:
                sub = exif.get_ifd(ifd_id)
            except Exception:
                sub = {}
            sub_filas = []
            tabla = ExifTags.GPSTAGS if etiqueta == "GPS" else ExifTags.TAGS
            for tag_id, valor in sub.items():
                nombre = tabla.get(tag_id, f"Tag_{tag_id}")
                if isinstance(valor, (bytes, bytearray)):
                    valor = f"<{len(valor)} bytes>"
                sub_filas.append({"tag": f"0x{tag_id:04X}", "nombre": nombre,
                                  "VR": "-", "valor": recortar(valor)})
                if etiqueta == "GPS" or nombre in EXIF_SENSIBLES:
                    resultado["sensibles"].append(f"{etiqueta}.{nombre}")
            if sub_filas:
                resultado["grupos"][etiqueta] = sub_filas
        if filas:
            resultado["grupos"]["EXIF principal"] = filas
    return resultado


# ---------------------------------------------------------------- exiftool (opcional)
def leer_exiftool(ruta: Path):
    if not shutil.which("exiftool"):
        raise RuntimeError("exiftool no está instalado")
    salida = subprocess.run(["exiftool", "-j", "-G1", "-a", str(ruta)],
                            capture_output=True, text=True, check=True).stdout
    datos = json.loads(salida)[0]
    resultado = {"formato": datos.get("File:FileType", "?"), "grupos": {},
                 "sensibles": [], "resumen": {}}
    for clave, valor in datos.items():
        grupo, _, nombre = clave.partition(":")
        if not nombre:
            grupo, nombre = "General", clave
        resultado["grupos"].setdefault(grupo, []).append(
            {"tag": "-", "nombre": nombre, "VR": "-", "valor": recortar(valor)})
    return resultado


# ---------------------------------------------------------------- salida
def inspeccionar(ruta: Path, usar_exiftool=False):
    if usar_exiftool:
        return leer_exiftool(ruta)
    sufijo = ruta.suffix.lower()
    if sufijo == ".ddo":
        return leer_ddo(ruta)
    if sufijo == ".txt":
        return leer_txt_fcr(ruta)
    if es_dicom(ruta):
        return leer_dicom(ruta)
    try:
        return leer_imagen_comun(ruta)
    except Exception:
        # Último intento: DICOM sin preámbulo (archivos viejos)
        return leer_dicom(ruta, forzar=True)


def _es_sensible(r: dict, grupo: str, fila: dict) -> bool:
    return fila["nombre"] in r["sensibles"] or f"{grupo}.{fila['nombre']}" in r["sensibles"]


def ocultar_sensibles(r: dict) -> dict:
    """Reemplaza el valor de cada campo sensible por OCULTO (modifica r)."""
    for grupo, filas in r["grupos"].items():
        for f in filas:
            if _es_sensible(r, grupo, f):
                f["valor"] = OCULTO
    return r


def imprimir(ruta: Path, r: dict):
    total = sum(len(v) for v in r["grupos"].values())
    print("=" * 78)
    print(f"ARCHIVO: {ruta.name}   |   FORMATO: {r['formato']}   |   {total} campos")
    print("=" * 78)
    if r.get("resumen"):
        print("Resumen:")
        for k, v in r["resumen"].items():
            print(f"  {k:<22} {v}")
    for grupo, filas in r["grupos"].items():
        print(f"\n--- {grupo} ({len(filas)}) ---")
        for f in filas:
            marca = " ⚠" if _es_sensible(r, grupo, f) else ""
            print(f"  {f['tag']:<12} {f['nombre'][:38]:<38} {f['VR']:<3} {f['valor']}{marca}")
    if r["sensibles"]:
        print(f"\n⚠ Datos sensibles encontrados ({len(set(r['sensibles']))}): "
              + ", ".join(sorted(set(r["sensibles"]))))
    else:
        print("\n✓ No se encontraron datos personales conocidos.")
    print()


def comparar(resultados):
    print("=" * 78)
    print("COMPARACIÓN")
    print("=" * 78)
    nombres = [n for n, _ in resultados]
    print(f"  {'':<32}" + "".join(f"{n[:20]:<22}" for n in nombres))
    filas = [
        ("Formato", lambda r: r["formato"]),
        ("Campos de metadatos", lambda r: sum(len(v) for v in r["grupos"].values())),
        ("Grupos", lambda r: len(r["grupos"])),
        ("Datos sensibles", lambda r: len(set(r["sensibles"]))),
        ("Dimensiones", lambda r: r.get("resumen", {}).get("Dimensiones", "-")),
    ]
    for etiqueta, fn in filas:
        print(f"  {etiqueta:<32}" + "".join(f"{str(fn(r))[:20]:<22}" for _, r in resultados))
    print()


def main():
    # La consola de Windows (cp1252) no puede imprimir ⚠/✓/…
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Inspecciona metadatos de imágenes.")
    p.add_argument("archivos", nargs="+", type=Path)
    p.add_argument("--json", type=Path, help="Guardar el resultado en un JSON")
    p.add_argument("--exiftool", action="store_true",
                   help="Usar exiftool (lee casi cualquier formato)")
    p.add_argument("--mostrar-sensibles", action="store_true",
                   help="Mostrar los valores sensibles en vez de <oculto> (solo uso local)")
    a = p.parse_args()

    resultados = []
    for ruta in a.archivos:
        if not ruta.exists():
            print(f"No existe: {ruta}", file=sys.stderr)
            continue
        try:
            r = inspeccionar(ruta, a.exiftool)
        except Exception as e:
            print(f"No pude leer {ruta.name}: {e}", file=sys.stderr)
            continue
        if not a.mostrar_sensibles:
            ocultar_sensibles(r)
        imprimir(ruta, r)
        resultados.append((ruta.name, r))

    if len(resultados) > 1:
        comparar(resultados)
    if a.json:
        a.json.write_text(json.dumps(dict(resultados), ensure_ascii=False, indent=2),
                          encoding="utf-8")
        print(f"JSON guardado en {a.json}")


if __name__ == "__main__":
    main()
