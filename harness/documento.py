"""Verificacion del documento de entrega (specs/005-harness-v2, incremento 1).

El contenido del documento es privado y no se versiona; aca vive solo el verificador. Cada regla
informa con `Resultado`: regla, archivo y linea. Nunca se repite el dato detectado (FR-010).

Reglas D-FORMATO: forma del documento (FR-013 a FR-019), segun `formato:` de normativa.yaml.

Dos tipos de hallazgo (FR-011):
- trabajo por hacer -> `pendiente` en modo normal, `falla` en modo entrega;
- defecto -> `falla` siempre.
"""
import re
from pathlib import Path

import yaml

from harness import Resultado
from harness import guardia

RAIZ = Path(__file__).resolve().parent.parent
DIR_POR_DEFECTO = RAIZ / "docs" / "privado" / "documento"
ARCHIVOS_DE_DATOS = ("normativa", "hechos", "fuentes", "estado-sync", "declaracion-uso-ia")

_RE_PENDIENTE = re.compile(r"\[(PENDIENTE|A completar|Completar)\b")
_RE_HECHO = re.compile(r"\{\{hecho:([A-Za-z0-9_]+)\}\}")
_RE_CITA = re.compile(r"\[@([A-Za-z0-9_]+)\]")


def _cargar(directorio, nombre):
    """Contenido de <nombre>.yaml, o None si el archivo no existe."""
    ruta = Path(directorio) / f"{nombre}.yaml"
    if not ruta.exists():
        return None
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _capitulos(directorio):
    """{nombre: [lineas]} de los capitulos Markdown, en orden de nombre."""
    return {p.name: p.read_text(encoding="utf-8", errors="replace").splitlines()
            for p in sorted(Path(directorio).glob("*.md"))}


class _Informe:
    """Acumula resultados y agrega un `ok` por regla sin hallazgos."""

    def __init__(self, entrega):
        self.entrega = entrega
        self.resultados = []
        self._con_hallazgo = set()

    def defecto(self, regla, ubicacion, mensaje):
        self._agregar(regla, "falla", ubicacion, mensaje)

    def por_hacer(self, regla, ubicacion, mensaje):
        self._agregar(regla, "falla" if self.entrega else "pendiente", ubicacion, mensaje)

    def _agregar(self, regla, estado, ubicacion, mensaje):
        self._con_hallazgo.add(regla.split("/")[0])
        self.resultados.append(Resultado("documento", estado, ubicacion, regla=regla, mensaje=mensaje))

    def cerrar(self, reglas):
        for regla in reglas:
            if regla not in self._con_hallazgo:
                self.resultados.append(Resultado("documento", "ok", regla=regla, mensaje="sin hallazgos"))
        return self.resultados


def _estructura(inf, caps, normativa):
    for sec in (normativa or {}).get("secciones_obligatorias", []):
        nombre, minimo = sec["archivo"], int(sec.get("palabras_minimas", 0))
        if nombre not in caps:
            inf.defecto("D-ESTRUCTURA", nombre, "falta una seccion obligatoria")
        elif sum(len(l.split()) for l in caps[nombre]) < minimo:
            inf.por_hacer("D-ESTRUCTURA", nombre, f"seccion con menos de {minimo} palabras: todavia es una plantilla")


def _pendientes(inf, caps):
    for nombre, lineas in caps.items():
        for n, linea in enumerate(lineas, 1):
            for _ in _RE_PENDIENTE.finditer(linea):
                inf.por_hacer("D-PENDIENTE", f"{nombre}:{n}", "marcador pendiente: resolverlo o dejar escrito el motivo")


def _valor_en_fuente(raiz, hecho):
    """None si el valor figura en su archivo fuente; si no, el motivo."""
    fuente = str(hecho.get("fuente") or "").split("#", 1)[0].strip()
    if not fuente or not hecho.get("verificado_en"):
        return "al hecho le falta `fuente` o `verificado_en`"
    ruta = Path(raiz) / fuente
    if not ruta.is_file():
        return "el archivo fuente del hecho no existe en el repositorio"
    texto = ruta.read_text(encoding="utf-8", errors="replace")
    buscado = str(hecho.get("valor_en_fuente") or hecho.get("valor") or "")
    if not buscado or (buscado not in texto and buscado.replace(",", ".") not in texto):
        return "el valor del hecho ya no figura en su archivo fuente: volver a verificarlo"
    return None


def _hechos(inf, caps, datos, raiz):
    if datos is None:
        inf.defecto("D-HECHO", "hechos.yaml", "falta hechos.yaml: sin registro de hechos no se puede respaldar ningun numero")
        return
    hechos = {str(h.get("clave")): h for h in datos.get("hechos", [])}
    for clave, hecho in hechos.items():
        motivo = _valor_en_fuente(raiz, hecho)
        if motivo:
            inf.defecto("D-HECHO", f"hechos.yaml:{clave}", motivo)
    for nombre, lineas in caps.items():
        for n, linea in enumerate(lineas, 1):
            for m in _RE_HECHO.finditer(linea):
                if m.group(1) not in hechos:
                    inf.defecto("D-HECHO", f"{nombre}:{n}", "se usa un hecho que no esta en hechos.yaml")


def _citas(inf, caps, datos, normativa):
    usadas = [(nombre, n, m.group(1)) for nombre, lineas in caps.items()
              for n, linea in enumerate(lineas, 1) for m in _RE_CITA.finditer(linea)]
    if datos is None:
        if usadas:
            inf.defecto("D-CITA", "fuentes.yaml", "falta fuentes.yaml: sin lista de fuentes no se puede citar")
        return
    fuentes = {str(f.get("clave")): f for f in datos.get("fuentes", [])}
    politica = (normativa or {}).get("citas", {})
    minimos = {str(k): int(v) for k, v in (politica.get("anio_minimo_por_tema") or {}).items()}
    for nombre, n, clave in usadas:
        ubic, f = f"{nombre}:{n}", fuentes.get(clave)
        if f is None:
            inf.defecto("D-CITA", ubic, "se cita una fuente que no esta en fuentes.yaml")
            continue
        if f.get("verificada") is not True:
            inf.defecto("D-CITA", ubic, "se cita una fuente sin verificar")
        if politica.get("acceso_libre_obligatorio") and f.get("acceso_libre") is not True:
            inf.defecto("D-CITA", ubic, "se cita una fuente que no es de lectura libre")
        minimo = minimos.get(str(f.get("tema")))
        if minimo and not f.get("clasico") and (not isinstance(f.get("anio"), int) or f["anio"] < minimo):
            inf.defecto("D-CITA", ubic, f"la fuente es anterior a {minimo}, el minimo de su tema")


def _datos_personales(inf, caps):
    ficticios = guardia.cargar_ficticios()
    for nombre, lineas in caps.items():
        for n, linea in enumerate(lineas, 1):
            for regla in guardia.revisar_linea(linea, "", ficticios):
                inf.defecto(f"D-DATOS/{regla}", f"{nombre}:{n}",
                            "dato sensible detectado (valor omitido); quitarlo o reemplazarlo por uno ficticio")


def _limite(inf, caps, normativa):
    descargo = (normativa or {}).get("descargo", {})
    frases = [f.lower() for f in descargo.get("frases", [])]
    for nombre in descargo.get("archivos", []):
        texto = " ".join(caps.get(nombre, [])).lower()
        if nombre in caps and frases and not any(f in texto for f in frases):
            inf.por_hacer("D-LIMITE", nombre, "falta el descargo de que el sistema no reemplaza al veterinario")


def _revision_e_ia(inf, normativa, sync, declaracion):
    secciones = (sync or {}).get("secciones", {}) or {}
    declarados = {str(r.get("apartado")) for r in (declaracion or {}).get("registros", []) or []}
    obligatorias = [s["archivo"] for s in (normativa or {}).get("secciones_obligatorias", [])]
    for nombre in sorted(set(obligatorias) | set(secciones)):
        s = secciones.get(nombre) or {}
        if s.get("estado") == "final":
            if not s.get("revisor") or not s.get("fecha"):
                inf.defecto("D-REVISION", nombre, "seccion marcada final sin revisor humano o sin fecha")
        elif nombre in obligatorias:
            inf.por_hacer("D-REVISION", nombre, "seccion todavia sin revision humana registrada")
        if s.get("asistencia_ia") is True and nombre not in declarados:
            inf.defecto("D-IA", nombre, "seccion con asistencia de IA que no figura en declaracion-uso-ia.yaml")


# --- D-FORMATO (specs/005-harness-v2, FR-013 a FR-019): forma del documento, no su contenido. ----------
# Todo lo que se exige sale de `formato:` en normativa.yaml; sin esas claves la regla no hace nada.
_RE_QUITAR = re.compile(r"[*_]")
_RE_FUENTE = re.compile(r"^[*_]*Fuente\s*:", re.IGNORECASE)
_RE_GRUPO_CITA = re.compile(r"\[(@[A-Za-z0-9_]+(?:\s*;\s*@[A-Za-z0-9_]+)*)\]")
_RE_CLAVE_CITA = re.compile(r"@([A-Za-z0-9_]+)")
_RE_CITA_ARMADA_A_MANO = re.compile(r"\(\s*@|(?:^|[\s(;])@[A-Za-z]+\d{4}")
_RE_ENCABEZADO_APARTADO = re.compile(r"^##\s+\**\s*(\d+)\.(\d+)\.\s")
_RE_MARCADOR_ABIERTO = re.compile(r"\[(?:PENDIENTE|A completar|Completar)\b")


def _plano(texto):
    return _RE_QUITAR.sub("", texto).replace("\\", "").strip()


def _leyenda(linea, etiquetas):
    """(etiqueta, numero, sufijo, titulo) si la linea es una leyenda `Tabla N. titulo`, o None."""
    m = re.match(r"^\**\s*([^\W\d_]+)\s+(\d+)(-[A-Za-z0-9]+)?\**\\?\.\s*\**\s*(\S.*)$", linea)
    if m and m.group(1) in etiquetas:
        return m.group(1), int(m.group(2)), m.group(3) or "", m.group(4)
    return None


def _entradas_de_indice(lineas, encabezado, etiqueta):
    """(existe_el_encabezado, numeros de las entradas del indice que lo sigue)."""
    dentro, numeros = False, []
    for linea in lineas:
        plano = _plano(linea)
        if plano.upper() == encabezado.upper():
            dentro = True
            continue
        if dentro and (plano.upper().startswith("ÍNDICE") or linea.startswith("#")):
            break
        if dentro:
            m = re.match(rf"^\[?{etiqueta}\s+(\d+)\b", plano)
            if m:
                numeros.append(int(m.group(1)))
    return dentro, numeros


def _bloques_de_tabla(lineas):
    """[(primera, ultima)] (indices base 0) de cada tabla Markdown, fuera de bloques de codigo."""
    bloques, ini, codigo = [], None, False
    for i, linea in enumerate(lineas + [""]):
        if linea.lstrip().startswith("```"):
            codigo = not codigo
        if not codigo and linea.lstrip().startswith("|"):
            ini = i if ini is None else ini
        elif ini is not None:
            bloques.append((ini, i - 1))
            ini = None
    return bloques


def _vecina_no_vacia(lineas, desde, paso):
    j = desde
    while 0 <= j < len(lineas):
        if lineas[j].strip():
            return j
        j += paso
    return None


def _leyendas_y_fuentes(inf, caps, cfg, archivos, archivo_indices):
    """Numeracion, leyenda y fuente de tablas y figuras. Devuelve {etiqueta: [(numero, archivo, linea, sufijo)]}."""
    tipos = {t["etiqueta"]: t for t in cfg.get("tipos", [])}
    permitir_sufijo = bool(cfg.get("sufijo_permitido", False))
    vistas = {e: [] for e in tipos}
    for nombre in archivos:
        if nombre == archivo_indices or nombre not in caps:
            continue
        lineas, capciones, codigo = caps[nombre], {}, False
        for n, linea in enumerate(lineas):
            if linea.lstrip().startswith("```"):
                codigo = not codigo
            ley = None if codigo else _leyenda(linea, tipos)
            if not ley:
                continue
            et, num, suf, _ = ley
            capciones[n] = et
            vistas[et].append((num, nombre, n + 1, suf))
            if suf and not permitir_sufijo:
                inf.por_hacer("D-FORMATO/numeracion", f"{nombre}:{n + 1}",
                              f"la leyenda de {et} usa un numero con sufijo: renumerar")
            if tipos[et].get("fuente") == "en_leyenda" and not re.search(r"Fuente\s*:", " ".join(lineas[n:n + 3])):
                inf.por_hacer("D-FORMATO/fuente", f"{nombre}:{n + 1}", f"falta la fuente de la {et.lower()}")
        if tipos.get("Tabla", {}).get("fuente") == "aparte":
            for ini, fin in _bloques_de_tabla(lineas):
                ant = _vecina_no_vacia(lineas, ini - 1, -1)
                if capciones.get(ant) != "Tabla":
                    inf.por_hacer("D-FORMATO/leyenda", f"{nombre}:{ini + 1}",
                                  "tabla sin leyenda `Tabla N. titulo` encima")
                sig = _vecina_no_vacia(lineas, fin + 1, 1)
                if sig is None or not _RE_FUENTE.match(lineas[sig].strip()):
                    inf.por_hacer("D-FORMATO/fuente", f"{nombre}:{fin + 1}", "tabla sin linea `Fuente:` debajo")
    for et, lista in vistas.items():
        vistos, previo = {}, 0
        for num, nombre, linea, suf in lista:
            ubic = f"{nombre}:{linea}"
            if (num, suf) in vistos:
                inf.defecto("D-FORMATO/numeracion", ubic, f"{et} {num}{suf} repetida (ya figura en {vistos[(num, suf)]})")
            else:
                vistos[(num, suf)] = ubic
            if suf:
                continue                 # un sufijo ya se informa aparte: no entra en el orden ni en los saltos
            if cfg.get("orden_de_aparicion", True) and previo and num < previo:
                inf.por_hacer("D-FORMATO/numeracion", ubic,
                              f"{et} {num} aparece despues de la {et.lower()} {previo}: fuera de orden")
            previo = num
        enteros = {num for num, suf in vistos if not suf}
        for num in sorted(set(range(1, max(enteros, default=0) + 1)) - enteros):
            inf.defecto("D-FORMATO/numeracion", lista[0][1], f"falta la {et.lower()} {num} en la numeracion")
    return vistas


def _indices(inf, caps, cfg, tipos, vistas):
    """El indice de tablas y el de figuras deben coincidir con las leyendas del cuerpo."""
    archivo = cfg.get("archivo")
    if archivo not in caps:
        return
    for t in tipos:
        et, enc = t["etiqueta"], t.get("indice")
        if not enc:
            continue
        hay, entradas = _entradas_de_indice(caps[archivo], enc, et)
        if not hay:
            inf.defecto("D-FORMATO/indice", archivo, f"falta el encabezado `{enc}`")
            continue
        cuerpo = {num for num, _, _, suf in vistas.get(et, []) if not suf}
        for num in sorted(cuerpo - set(entradas)):
            inf.por_hacer("D-FORMATO/indice", archivo, f"el {enc.lower()} no incluye la {et.lower()} {num} del cuerpo")
        for num in sorted(set(entradas) - cuerpo):
            inf.defecto("D-FORMATO/indice", archivo, f"el {enc.lower()} lista la {et.lower()} {num}, que no existe en el cuerpo")
        for num in sorted({n for n in entradas if entradas.count(n) > 1}):
            inf.defecto("D-FORMATO/indice", archivo, f"el {enc.lower()} repite la {et.lower()} {num}")


def _elementos(inf, caps, requisitos):
    """Elementos obligatorios por archivo (portada, resumen, indices, titulos de capitulo, anexos)."""
    for req in requisitos:
        nombre = req["archivo"]
        if nombre not in caps:
            continue                     # la ausencia del archivo ya la informa D-ESTRUCTURA
        texto = "\n".join(caps[nombre])
        for e in req.get("debe_contener", []) or []:
            if not re.search(e["patron"], texto, re.IGNORECASE | re.MULTILINE):
                inf.por_hacer("D-FORMATO/elementos", nombre, f"falta un elemento obligatorio: {e.get('nombre', e['patron'])}")


def _apartados(inf, caps, cfg):
    """Los apartados `## N.M.` de cada capitulo numerado van en secuencia y con el numero del capitulo."""
    for nombre in cfg.get("archivos", []) or []:
        if nombre not in caps:
            continue
        m = re.match(r"(\d+)-", nombre)
        capitulo = int(m.group(1)) if m else None
        esperado = 1
        for n, linea in enumerate(caps[nombre], 1):
            h = _RE_ENCABEZADO_APARTADO.match(linea)
            if not h:
                continue
            cap, ap = int(h.group(1)), int(h.group(2))
            if capitulo is not None and cap != capitulo:
                inf.defecto("D-FORMATO/apartados", f"{nombre}:{n}", f"el apartado {cap}.{ap} no corresponde al capitulo {capitulo}")
            elif ap != esperado:
                inf.defecto("D-FORMATO/apartados", f"{nombre}:{n}",
                            f"el apartado {cap}.{ap} rompe la secuencia (se esperaba {cap}.{esperado})")
            esperado = ap + 1


def _sintaxis(inf, caps, cfg, archivos):
    """Forma de las citas `[@clave]` y marcadores huerfanos (`{{hecho:...}}` o `[PENDIENTE` sin cerrar)."""
    for nombre in archivos:
        lineas = caps.get(nombre, [])
        for n, linea in enumerate(lineas, 1):
            ubic = f"{nombre}:{n}"
            resto = _RE_GRUPO_CITA.sub(" ", linea)
            if cfg.get("citas", True):
                if _RE_CITA_ARMADA_A_MANO.search(resto):
                    inf.defecto("D-FORMATO/citas", ubic, "cita mal armada: usar `[@clave]` o `[@a; @b]`, no `(@a; @b)`")
                if re.search(r"\]\s+\[@", linea):
                    inf.por_hacer("D-FORMATO/citas", ubic, "citas contiguas en corchetes separados: agrupar como `[@a; @b]`")
            if cfg.get("marcadores_huerfanos", True):
                sin_hechos = _RE_HECHO.sub(" ", linea)
                if "{{" in sin_hechos or "}}" in sin_hechos:
                    inf.defecto("D-FORMATO/marcadores", ubic, "marcador `{{hecho:...}}` mal cerrado o con clave invalida")
                if _RE_MARCADOR_ABIERTO.search(linea):
                    desde = linea[_RE_MARCADOR_ABIERTO.search(linea).start():]
                    if "]" not in " ".join([desde] + lineas[n:n + 3]):
                        inf.defecto("D-FORMATO/marcadores", ubic, "marcador pendiente sin cerrar")


def _bibliografia(inf, caps, cfg, archivos, fuentes):
    """Toda fuente citada en el cuerpo debe figurar (por DOI o URL) en el archivo de bibliografia."""
    nombre = cfg.get("archivo")
    if nombre not in caps or fuentes is None:
        return
    texto = " ".join(caps[nombre]).lower()
    por_clave = {str(f.get("clave")): f for f in fuentes.get("fuentes", [])}
    vistas = {}
    for arch in archivos:
        if arch == nombre:
            continue
        for linea in caps.get(arch, []):
            for g in _RE_GRUPO_CITA.finditer(linea):
                for clave in _RE_CLAVE_CITA.findall(g.group(1)):
                    vistas.setdefault(clave, arch)
    for clave, donde in sorted(vistas.items()):
        f = por_clave.get(clave)
        if f is None:
            continue                     # D-CITA ya lo informa
        pistas = [str(f[c]).lower().rstrip("/") for c in ("doi", "url") if f.get(c)]
        if pistas and not any(p in texto for p in pistas):
            inf.defecto("D-FORMATO/bibliografia", donde, f"la fuente citada `{clave}` no figura en {nombre}")


def _formato(inf, caps, normativa, fuentes):
    cfg = (normativa or {}).get("formato")
    if not isinstance(cfg, dict):
        return
    archivos = cfg.get("archivos") or [s["archivo"] for s in (normativa or {}).get("secciones_obligatorias", [])]
    indices = cfg.get("indices") or {}
    leyendas = cfg.get("leyendas")
    if leyendas:
        vistas = _leyendas_y_fuentes(inf, caps, leyendas, archivos, indices.get("archivo"))
        if indices:
            _indices(inf, caps, indices, leyendas.get("tipos", []), vistas)
    if cfg.get("elementos"):
        _elementos(inf, caps, cfg["elementos"])
    if cfg.get("apartados"):
        _apartados(inf, caps, cfg["apartados"])
    if cfg.get("sintaxis"):
        _sintaxis(inf, caps, cfg["sintaxis"], archivos)
    if cfg.get("bibliografia"):
        _bibliografia(inf, caps, cfg["bibliografia"], archivos, fuentes)


REGLAS = ("D-ESTRUCTURA", "D-PENDIENTE", "D-HECHO", "D-CITA", "D-DATOS", "D-LIMITE", "D-REVISION", "D-IA", "D-FORMATO")


def validar_documento(directorio=DIR_POR_DEFECTO, raiz=RAIZ, entrega=False, por_defecto=False):
    """Lista de `Resultado` del documento. `por_defecto=True`: si el directorio no existe no es un
    error (en CI no hay documento privado); si se pidio un directorio explicito, si lo es."""
    directorio = Path(directorio)
    if not directorio.is_dir():
        if por_defecto:
            return [Resultado("documento", "sin_verificacion",
                              mensaje="no existe el directorio privado del documento; nada que verificar")]
        raise FileNotFoundError(f"no existe el directorio del documento: {directorio}")
    d = {n: _cargar(directorio, n) for n in ARCHIVOS_DE_DATOS}
    caps = _capitulos(directorio)
    inf = _Informe(entrega)
    _estructura(inf, caps, d["normativa"])
    _pendientes(inf, caps)
    _hechos(inf, caps, d["hechos"], raiz)
    _citas(inf, caps, d["fuentes"], d["normativa"])
    _datos_personales(inf, caps)
    _limite(inf, caps, d["normativa"])
    _revision_e_ia(inf, d["normativa"], d["estado-sync"], d["declaracion-uso-ia"])
    _formato(inf, caps, d["normativa"], d["fuentes"])
    return inf.cerrar(REGLAS)


def resumen_documento(directorio=DIR_POR_DEFECTO, raiz=RAIZ):
    """Una sola linea para `python -m harness` (todo): informa sin bloquear el trabajo en el codigo."""
    res = validar_documento(directorio, raiz=raiz, por_defecto=True)
    if len(res) == 1 and res[0].estado == "sin_verificacion":
        return res
    nf = sum(r.estado == "falla" for r in res)
    np_ = sum(r.estado == "pendiente" for r in res)
    if nf == 0 and np_ == 0:
        return [Resultado("documento", "ok", mensaje="documento sin hallazgos")]
    return [Resultado("documento", "pendiente",
                      mensaje=f"{nf} falla{'' if nf == 1 else 's'}, {np_} pendiente{'' if np_ == 1 else 's'}; "
                              f"detalle: python -m harness documento")]
