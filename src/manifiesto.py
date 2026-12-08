"""Manifiesto de placas del modelo unico con tres salidas (specs/010-modelo-unico-tres-salidas, data-model.md).

Una fila por placa usable, con la fuente, el paciente (hash), el rol de la particion y las etiquetas de cada cabeza.
Sin torch. Los manifiestos viven fuera del repositorio (Drive o local): nunca llevan un identificador en claro.

Reglas que valida `validar_manifiesto`: un rol por paciente; `en_mezcla` solo para VetXRay de entrenamiento con
region TORAX; ninguna etiqueta de triaje ni de hallazgo en las placas de la UNNE (FR-027: sus veredictos sano / no
sano son prueba externa, nunca entrenamiento).
"""
import numpy as np
import pandas as pd

# FR-024: los seis hallazgos de la Etapa 2.
HALLAZGOS = ("cardiomegaly", "alveolar_pattern", "bronchial_pattern", "pleural_effusion", "mass", "interstitial_pattern")
COLUMNAS_HALLAZGO = tuple(f"y_hallazgo_{h}" for h in HALLAZGOS)
# Enmienda del 2026-12-08 (protocolo v2): `mass` deja de informarse y de contar en el AUC macro de la Etapa 2. La salida del
# modelo y las columnas del manifiesto siguen siendo las 6 de HALLAZGOS (no se reentrena); solo cambia lo que se informa.
HALLAZGOS_EXCLUIDOS = ("mass",)
HALLAZGOS_INFORMADOS = tuple(h for h in HALLAZGOS if h not in HALLAZGOS_EXCLUIDOS)
DATASETS = ("unne", "vetxray")
FUENTES = ("unne", "vx_fuji", "vx_carestream8")
FUENTES_EXCLUIDAS = ("vx_carestream12",)         # se cuentan y se excluyen (9 placas de perro)
ROLES = ("entrenamiento", "ajuste", "validacion")
PROYECCIONES = ("LL", "DV", "VD", "otra")
COLUMNAS = ("archivo", "dataset", "fuente", "especie", "grupo", "rol", "y_region", "y_triaje", *COLUMNAS_HALLAZGO,
            "proyeccion", "en_mezcla")


def hallazgos_desde_tag(tag):
    """Etiquetas de triaje y hallazgos a partir del TAG de la planilla de VetXRay, o None si la placa se descarta.

    Se descarta lo que no tiene anotacion de lesiones (TAG vacio o solo `exclude`) y lo ambiguo (`no_finding`
    junto a otra cosa). `y_triaje` es 1 (no sano) con cualquier hallazgo, aunque no sea uno de los seis."""
    etiquetas = {x.strip() for x in str(tag if tag is not None and tag == tag else "").split("|") if x.strip()}
    if not etiquetas or etiquetas == {"exclude"}:
        return None
    if "no_finding" in etiquetas and len(etiquetas) > 1:
        return None
    etiquetas.discard("exclude")
    sano = etiquetas == {"no_finding"}
    fila = {"y_triaje": 0 if sano else 1}
    for h, col in zip(HALLAZGOS, COLUMNAS_HALLAZGO):
        fila[col] = 0 if sano else int(h in etiquetas)
    return fila


def fuente_vetxray(texto):
    """'14b/...' -> vx_fuji; '8b/...' -> vx_carestream8; '12b/...' -> vx_carestream12; lo demas -> None."""
    bits = str(texto).split("b/", 1)[0].strip()
    return {"14": "vx_fuji", "8": "vx_carestream8", "12": "vx_carestream12"}.get(bits)


def proyeccion_normalizada(valor):
    v = str(valor if valor is not None else "").strip().upper().replace(" ", "")
    if v in ("LL", "RL", "LAT", "LATERAL") or v.endswith("LL"):
        return "LL"
    if v in ("DV", "VD"):
        return v
    return "otra"


def a_manifiesto_final(df):
    """Deja solo las columnas del manifiesto, en orden, con `en_mezcla` completo (0 por defecto).
    Quita las fuentes excluidas (Carestream 12 bits); quien arma el manifiesto las cuenta antes."""
    d = df[~df["fuente"].isin(FUENTES_EXCLUIDAS)].copy() if "fuente" in df else df.copy()
    if "en_mezcla" not in d:
        d["en_mezcla"] = 0
    d["en_mezcla"] = d["en_mezcla"].fillna(0).astype(int)
    for c in COLUMNAS:
        if c not in d:
            d[c] = np.nan
    return d[list(COLUMNAS)].reset_index(drop=True)


def _vacio(serie):
    return serie.isna()


def validar_manifiesto(df):
    """Lanza ValueError con todos los problemas juntos; no devuelve nada si el manifiesto es valido."""
    problemas = []
    faltan = [c for c in COLUMNAS if c not in df.columns]
    if faltan:
        raise ValueError("faltan columnas del manifiesto: " + ", ".join(faltan))
    if df.empty:
        raise ValueError("el manifiesto esta vacio")
    if df["archivo"].duplicated().any():
        problemas.append("hay placas repetidas (columna archivo)")
    for col, validos in (("dataset", DATASETS), ("fuente", FUENTES), ("rol", ROLES), ("proyeccion", PROYECCIONES)):
        malos = sorted(set(df[col].dropna().astype(str)) - set(validos))
        if malos or df[col].isna().any():
            problemas.append(f"{col}: valores fuera de lo permitido ({', '.join(malos) or 'vacio'}); validos: {', '.join(validos)}")
    if (df["especie"] != "perro").any():
        problemas.append("especie: solo se admiten perros (FR-007); gatos y sin dato se cuentan y se excluyen antes")
    if (df["grupo"].astype(str).str.len() != 16).any():
        problemas.append("grupo: debe ser un hash de 16 caracteres")
    roles_por_grupo = df.groupby("grupo")["rol"].nunique()
    if (roles_por_grupo > 1).any():
        problemas.append(f"{int((roles_por_grupo > 1).sum())} paciente(s) con mas de un rol (fuga entre particiones)")
    etiquetas = ("y_region", "y_triaje", *COLUMNAS_HALLAZGO)
    for c in etiquetas:
        malos = df[c].dropna()
        if not malos.isin([0, 1]).all():
            problemas.append(f"{c}: solo 0, 1 o vacio")
    if not df["en_mezcla"].isin([0, 1]).all():
        problemas.append("en_mezcla: solo 0 o 1")
    unne = df["dataset"] == "unne"
    if unne.any() and df.loc[unne, ["y_triaje", *COLUMNAS_HALLAZGO]].notna().any().any():
        problemas.append("las placas de la UNNE no pueden llevar y_triaje ni y_hallazgo_* (FR-027: prueba externa)")
    if (unne & (df["fuente"] != "unne")).any() or ((~unne) & (df["fuente"] == "unne")).any():
        problemas.append("la fuente `unne` corresponde solo al dataset unne")
    mezcla = df["en_mezcla"] == 1
    if mezcla.any():
        malas = mezcla & ~((df["dataset"] == "vetxray") & (df["rol"] == "entrenamiento") & (df["y_region"] == 1))
        if malas.any():
            problemas.append("en_mezcla=1 solo con dataset=vetxray, rol=entrenamiento y y_region=1")
    vx_region = (df["dataset"] == "vetxray") & df["y_region"].notna() & ~mezcla
    if vx_region.any():
        problemas.append("una placa de VetXRay solo lleva y_region si esta en la mezcla de la Etapa 0")
    if problemas:
        raise ValueError("manifiesto invalido: " + "; ".join(problemas))


def leer_manifiesto(ruta):
    df = pd.read_csv(ruta, dtype={"archivo": str, "grupo": str})
    validar_manifiesto(df)
    return df


def mascaras(df):
    """Mascara por cabeza (True = la placa trae etiqueta de esa cabeza). `hallazgos` exige las seis columnas."""
    return {"region": df["y_region"].notna().to_numpy(),
            "triaje": df["y_triaje"].notna().to_numpy(),
            "hallazgos": df[list(COLUMNAS_HALLAZGO)].notna().all(axis=1).to_numpy()}


# ---------- armado desde los datos de origen (lo usa scripts/preparar_manifiestos.py) ----------
def _hash16(texto):
    import hashlib

    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def construir_crudo_unne(carpeta):
    """(tabla de TODAS las especies sin rol, descartes). `carpeta`: copia anonimizada con `.txt` + `.jpg` por estudio.

    Una placa sin jpg o con region desconocida se descarta y se cuenta. Gatos y sin dato de especie quedan en la
    tabla (la particion los necesita para ser igual a la de la Corrida 4) y se filtran despues."""
    from pathlib import Path

    from src.dataset import region_a_etiqueta_binaria
    from src.parser_fcr import parsear_metadata_fcr
    from src.particion import grupo_paciente

    carpeta = Path(carpeta)
    jpgs = {p.stem: p for p in carpeta.glob("*.jpg")}
    filas, d = [], {"sin_jpg": 0, "region_desconocida": 0}
    for txt in sorted(carpeta.glob("*.txt")):
        meta = parsear_metadata_fcr(txt)
        etiqueta = region_a_etiqueta_binaria(meta["region"])
        if etiqueta is None:
            d["region_desconocida"] += 1
            continue
        jpg = jpgs.get(txt.stem + "_pesado") or jpgs.get(txt.stem)
        if jpg is None:
            d["sin_jpg"] += 1
            continue
        especie = {"CANINO": "perro", "FELINO": "gato"}.get(meta["especie"], "sin_dato")
        grupo = grupo_paciente(meta["id_paciente"]) or _hash16("sin_id:" + txt.stem)
        filas.append({"archivo": txt.stem, "dataset": "unne", "fuente": "unne", "especie": especie, "grupo": grupo,
                      "y_region": 1 if etiqueta == "TORAX" else 0, "proyeccion": proyeccion_normalizada(meta["vista"] or ""),
                      "ruta": str(jpg)})
    return pd.DataFrame(filas), d


def construir_crudo_vetxray(particion, carpeta_jpg=None):
    """(tabla de perros de VetXRay con `fold`, descartes) a partir de `particion.csv` (FileName, PatientID, sano,
    specie, Projection, fuente, TAG, fold). Se descartan: no perros, sin anotacion utilizable, fuente desconocida o
    Carestream 12 bits (se cuentan aparte), y las placas sin jpg si se da la carpeta."""
    from pathlib import Path

    d = {"filas": int(len(particion)), "no_perro": 0, "sin_anotacion": 0, "fuente_desconocida": 0, "carestream12": 0, "sin_jpg": 0}
    filas = []
    for fila in particion.itertuples(index=False):
        if fila.specie != "Dog":
            d["no_perro"] += 1
            continue
        etiquetas = hallazgos_desde_tag(fila.TAG)
        if etiquetas is None:
            d["sin_anotacion"] += 1
            continue
        fuente = fuente_vetxray(fila.fuente)
        if fuente is None:
            d["fuente_desconocida"] += 1
            continue
        if fuente in FUENTES_EXCLUIDAS:
            d["carestream12"] += 1
            continue
        stem = Path(str(fila.FileName)).stem
        ruta = ""
        if carpeta_jpg is not None:
            candidato = Path(carpeta_jpg) / f"{stem}.jpg"
            if not candidato.exists():
                d["sin_jpg"] += 1
                continue
            ruta = str(candidato)
        filas.append({"archivo": stem, "dataset": "vetxray", "fuente": fuente, "especie": "perro",
                      "grupo": _hash16("vx:" + str(fila.PatientID)), "fold": int(fila.fold), "y_region": np.nan,
                      "proyeccion": proyeccion_normalizada(fila.Projection), "ruta": ruta, **etiquetas})
    return pd.DataFrame(filas), d
