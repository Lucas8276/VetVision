"""Reglas D-FORMATO del verificador del documento (specs/005-harness-v2, FR-013 a FR-019).
Documentos 100 % sinteticos: ningun dato real."""
import yaml

from harness import documento

CUERPO = " ".join(["palabra"] * 30)
PORTADA_Y_INDICES = (
    "**INSTITUCION DE PRUEBA**\n\n**RESUMEN**\n\n" + CUERPO + "\n\n**ÍNDICE**\n\n"
    "**ÍNDICE DE TABLAS**\n\n[Tabla 1\\. Primera\t3](#t1)  \n[Tabla 2\\. Segunda\t4](#t2)\n\n"
    "**ÍNDICE DE FIGURAS**\n\nFigura 1. Esquema\n"
)
TABLA = "| a | b |\n| - | - |\n| 1 | 2 |\n"
CAP1 = (f"# **CAPÍTULO I** **UNO**\n\n## **1.1. Uno** {{#a}}\n\n{CUERPO}\n\n**Tabla 1**. Primera\n\n{TABLA}\n"
        "*Fuente: elaboración propia.*\n\n## **1.2. Dos** {#b}\n\n"
        "Figura 1. Esquema. Fuente: elaboración propia.\n")
CAP2 = (f"# **CAPÍTULO II** **DOS**\n\n## **2.1. Uno** {{#a}}\n\n{CUERPO}\n\nTabla 2\\. Segunda\n\n{TABLA}\n"
        "Fuente: elaboración propia.\n")
FORMATO = {
    "leyendas": {"tipos": [{"etiqueta": "Tabla", "indice": "ÍNDICE DE TABLAS", "fuente": "aparte"},
                           {"etiqueta": "Figura", "indice": "ÍNDICE DE FIGURAS", "fuente": "en_leyenda"}]},
    "indices": {"archivo": "00-pre.md"},
    "apartados": {"archivos": ["01-cap.md", "02-cap.md"]},
    "sintaxis": {"citas": True, "marcadores_huerfanos": True},
    "bibliografia": {"archivo": "03-bib.md"},
    "elementos": [
        {"archivo": "00-pre.md", "debe_contener": [{"nombre": "resumen", "patron": r"^\**RESUMEN\**\s*$"}]},
        {"archivo": "01-cap.md", "debe_contener": [{"nombre": "encabezado del capitulo I", "patron": r"^# \**CAPÍTULO I\b"}]},
    ],
}


def _doc(tmp_path, capitulos=None, formato=FORMATO):
    tmp_path.mkdir(parents=True, exist_ok=True)
    d = tmp_path / "doc"
    d.mkdir()
    caps = {"00-pre.md": PORTADA_Y_INDICES, "01-cap.md": CAP1, "02-cap.md": CAP2,
            "03-bib.md": "# **BIBLIOGRAFÍA**\n\nAutor, A. (2025). Titulo. https://doi.org/10.0000/prueba\n"}
    caps.update(capitulos or {})
    for nombre, texto in caps.items():
        (d / nombre).write_text(texto, encoding="utf-8")
    normativa = {"secciones_obligatorias": [{"archivo": n, "palabras_minimas": 1} for n in sorted(caps)]}
    if formato is not None:
        normativa["formato"] = formato
    datos = {"normativa": normativa,
             "fuentes": {"fuentes": [{"clave": "autor2025", "anio": 2025, "tema": 1, "verificada": True,
                                      "acceso_libre": True, "doi": "10.0000/prueba"}]}}
    for nombre, contenido in datos.items():
        (d / f"{nombre}.yaml").write_text(yaml.safe_dump(contenido, allow_unicode=True), encoding="utf-8")
    return d


def _hallazgos(d, regla, estado=None):
    res = documento.validar_documento(d, raiz=d.parent)
    return [r for r in res if r.regla.startswith(regla) and (estado is None or r.estado == estado)]


def test_documento_con_formato_correcto_no_tiene_hallazgos_de_formato(tmp_path):
    d = _doc(tmp_path)
    assert [r.estado for r in _hallazgos(d, "D-FORMATO")] == ["ok"]


def test_sin_seccion_formato_la_regla_no_hace_nada(tmp_path):
    d = _doc(tmp_path, {"01-cap.md": CAP1 + "\n**Tabla 1**. Repetida\n"}, formato=None)
    assert [r.estado for r in _hallazgos(d, "D-FORMATO")] == ["ok"]


def test_tabla_repetida_es_una_falla(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2.replace("Tabla 2\\.", "Tabla 1\\.")})
    fallas = _hallazgos(d, "D-FORMATO/numeracion", "falla")
    assert any("repetida" in r.mensaje and r.ubicacion.startswith("02-cap.md") for r in fallas)


def test_salto_de_numeracion_es_una_falla(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2.replace("Tabla 2\\.", "Tabla 4\\.")})
    assert any("falta la tabla 2" in r.mensaje for r in _hallazgos(d, "D-FORMATO/numeracion", "falla"))


def test_sufijo_y_orden_son_trabajo_pendiente(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2.replace("Tabla 2\\.", "**Tabla 1-bis**.")})
    pendientes = _hallazgos(d, "D-FORMATO/numeracion", "pendiente")
    assert any("sufijo" in r.mensaje for r in pendientes)
    d2 = _doc(tmp_path / "b", {"01-cap.md": CAP1.replace("**Tabla 1**.", "**Tabla 2**.").replace("Tabla 2\\.", "x"),
                               "02-cap.md": CAP2.replace("Tabla 2\\.", "Tabla 1\\.")})
    assert any("fuera de orden" in r.mensaje for r in _hallazgos(d2, "D-FORMATO/numeracion", "pendiente"))


def test_tabla_sin_fuente_ni_leyenda_es_pendiente(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2.replace("Fuente: elaboración propia.\n", "")})
    assert [r.ubicacion.split(":")[0] for r in _hallazgos(d, "D-FORMATO/fuente", "pendiente")] == ["02-cap.md"]
    d2 = _doc(tmp_path / "b", {"02-cap.md": CAP2 + f"\n{TABLA}\nFuente: x\n"})
    assert len(_hallazgos(d2, "D-FORMATO/leyenda", "pendiente")) == 1


def test_figura_sin_fuente_es_pendiente(tmp_path):
    d = _doc(tmp_path, {"01-cap.md": CAP1.replace(" Fuente: elaboración propia.\n", "\n")})
    assert len(_hallazgos(d, "D-FORMATO/fuente", "pendiente")) == 1


def test_indice_desactualizado_es_pendiente_e_indice_con_fantasmas_es_falla(tmp_path):
    d = _doc(tmp_path, {"00-pre.md": PORTADA_Y_INDICES.replace("[Tabla 2\\. Segunda\t4](#t2)", "")})
    assert any("tabla 2" in r.mensaje for r in _hallazgos(d, "D-FORMATO/indice", "pendiente"))
    d2 = _doc(tmp_path / "b", {"00-pre.md": PORTADA_Y_INDICES + "Figura 7. Fantasma\n"})
    assert any("figura 7" in r.mensaje for r in _hallazgos(d2, "D-FORMATO/indice", "falla"))
    d3 = _doc(tmp_path / "c", {"00-pre.md": PORTADA_Y_INDICES.replace("**ÍNDICE DE FIGURAS**", "")})
    assert any("falta el encabezado" in r.mensaje for r in _hallazgos(d3, "D-FORMATO/indice", "falla"))


def test_elementos_obligatorios_faltantes_son_pendientes(tmp_path):
    d = _doc(tmp_path, {"00-pre.md": PORTADA_Y_INDICES.replace("**RESUMEN**", ""),
                        "01-cap.md": CAP1.replace("# **CAPÍTULO I**", "# **UNO**")})
    assert sorted(r.ubicacion for r in _hallazgos(d, "D-FORMATO/elementos", "pendiente")) == ["00-pre.md", "01-cap.md"]


def test_apartado_fuera_de_secuencia_o_de_otro_capitulo_es_falla(tmp_path):
    d = _doc(tmp_path, {"01-cap.md": CAP1.replace("1.2. Dos", "1.4. Dos")})
    assert len(_hallazgos(d, "D-FORMATO/apartados", "falla")) == 1
    d2 = _doc(tmp_path / "b", {"02-cap.md": CAP2.replace("2.1. Uno", "3.1. Uno")})
    assert len(_hallazgos(d2, "D-FORMATO/apartados", "falla")) == 1


def test_cita_armada_a_mano_falla_y_citas_contiguas_quedan_pendientes(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2 + "\nSegun varios (@autor2025; @otro2024) se sabe.\n"})
    assert len(_hallazgos(d, "D-FORMATO/citas", "falla")) == 1
    d2 = _doc(tmp_path / "b", {"02-cap.md": CAP2 + "\nVarios [@autor2025] [@autor2025] lo dicen.\n"})
    assert len(_hallazgos(d2, "D-FORMATO/citas", "pendiente")) == 1
    d3 = _doc(tmp_path / "c", {"02-cap.md": CAP2 + "\nVarios [@autor2025; @autor2025] lo dicen. Escribir a ceo@ejemplo.test.\n"})
    assert _hallazgos(d3, "D-FORMATO/citas") == []


def test_marcadores_huerfanos_fallan(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2 + "\nValor {{hecho:clave_sin_cerrar y mas texto.\n"})
    assert len(_hallazgos(d, "D-FORMATO/marcadores", "falla")) == 1
    d2 = _doc(tmp_path / "b", {"02-cap.md": CAP2 + "\n[PENDIENTE: motivo sin cerrar\n\nOtro parrafo.\n\nY otro.\n\nY otro mas.\n"})
    assert len(_hallazgos(d2, "D-FORMATO/marcadores", "falla")) == 1
    d3 = _doc(tmp_path / "c", {"02-cap.md": CAP2 + "\n[PENDIENTE: motivo en dos\nlineas]\n"})
    assert _hallazgos(d3, "D-FORMATO/marcadores") == []


def test_fuente_citada_ausente_de_la_bibliografia_falla(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2 + "\nDicho [@autor2025].\n",
                        "03-bib.md": "# **BIBLIOGRAFÍA**\n\nOtra obra distinta.\n"})
    assert len(_hallazgos(d, "D-FORMATO/bibliografia", "falla")) == 1
    d2 = _doc(tmp_path / "b", {"02-cap.md": CAP2 + "\nDicho [@autor2025].\n"})
    assert _hallazgos(d2, "D-FORMATO/bibliografia") == []


def test_mensajes_de_formato_no_repiten_el_texto_del_documento(tmp_path):
    d = _doc(tmp_path, {"02-cap.md": CAP2 + "\nSegun (@secretoabc2025) se sabe.\n"})
    assert all("secretoabc" not in r.formatear() for r in _hallazgos(d, "D-FORMATO"))
