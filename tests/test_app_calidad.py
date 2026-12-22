"""Control de calidad técnica de la placa (spec 004, FR-016): apta / dudosa / no apta, consultivo."""
import sqlite3

import cv2
import numpy as np
import pytest

from app import calidad
from ayudas_app import ModeloFalso, crear_cliente, subir


def _placa(semilla=0, ancho=600, alto=500):
    """Algo parecido a una placa: fondo oscuro, una forma clara con borde y textura suave."""
    g = np.random.default_rng(semilla)
    base = np.full((alto, ancho), 25, dtype=np.float32)
    cv2.ellipse(base, (ancho // 2, alto // 2), (ancho // 3, alto // 3), 0, 0, 360, 190, -1)
    cv2.ellipse(base, (ancho // 2, alto // 2), (ancho // 5, alto // 5), 0, 0, 360, 110, -1)
    base += g.normal(0, 4, base.shape)
    return np.clip(base, 0, 255).astype(np.uint8)


def _png(gris):
    ok, datos = cv2.imencode(".png", gris)
    assert ok
    return datos.tobytes()


def test_una_placa_normal_es_apta():
    r = calidad.evaluar(_placa())
    assert r["nivel"] == "apta" and r["motivos"] == []
    assert r["criterios"] == calidad.VERSION_CRITERIOS


def test_una_imagen_uniforme_no_es_apta():
    r = calidad.evaluar(np.full((500, 600), 238, dtype=np.uint8))
    assert r["nivel"] == "no_apta"
    assert {m["codigo"] for m in r["motivos"]} >= {"contraste", "nitidez"}


def test_una_placa_muy_borrosa_no_es_apta():
    r = calidad.evaluar(cv2.GaussianBlur(_placa(), (0, 0), 6))
    assert r["nivel"] == "no_apta"
    assert "nitidez" in {m["codigo"] for m in r["motivos"]}


def test_poco_contraste_se_marca():
    g = _placa().astype(np.float32)
    baja = np.clip((g - g.mean()) * 0.15 + g.mean(), 0, 255).astype(np.uint8)
    r = calidad.evaluar(baja)
    assert r["nivel"] != "apta"
    assert "contraste" in {m["codigo"] for m in r["motivos"]}


def test_demasiado_ruido_se_marca():
    ruido = np.clip(_placa().astype(np.float32) + np.random.default_rng(1).normal(0, 30, (500, 600)), 0, 255)
    r = calidad.evaluar(ruido.astype(np.uint8))
    assert "ruido" in {m["codigo"] for m in r["motivos"]}


def test_una_placa_muy_oscura_se_marca():
    r = calidad.evaluar((_placa() * 0.1).astype(np.uint8))
    assert r["nivel"] != "apta"
    assert "oscura" in {m["codigo"] for m in r["motivos"]}


def test_una_placa_quemada_se_marca():
    r = calidad.evaluar(np.clip(_placa().astype(np.int32) + 190, 0, 255).astype(np.uint8))
    assert r["nivel"] != "apta"
    assert "quemada" in {m["codigo"] for m in r["motivos"]}


def test_el_peor_motivo_manda():
    r = calidad.evaluar(np.full((500, 600), 0, dtype=np.uint8))
    assert r["nivel"] == "no_apta"


def test_evaluar_bytes_devuelve_none_si_no_decodifica():
    assert calidad.evaluar_bytes(b"no es una imagen") is None


def test_los_motivos_hablan_en_claro_y_sugieren_repetir():
    r = calidad.evaluar(np.full((500, 600), 238, dtype=np.uint8))
    assert all("repetí la toma" in m["mensaje"] for m in r["motivos"])


# ---------------------------------------------------------------- integración con la API

def _casi_uniforme():
    g = np.full((500, 600), 120, dtype=np.uint8)
    cv2.rectangle(g, (100, 100), (500, 400), 130, -1)  # tamaño válido, pero casi sin información
    return _png(g)


def test_una_imagen_no_apta_pide_confirmacion_y_no_corre_ningun_modelo(tmp_path):
    modelo = ModeloFalso()
    cliente = crear_cliente(tmp_path, modelos=[modelo])[0]
    resp = subir(cliente, _casi_uniforme())
    assert resp.status_code == 409
    cuerpo = resp.json()
    assert cuerpo["codigo"] == "calidad_requiere_confirmacion"
    assert cuerpo["calidad"]["nivel"] == "no_apta" and cuerpo["calidad"]["motivos"]
    assert modelo.llamadas == 0  # ningún modelo corrió
    assert cliente.get("/api/estudios").json()["estudios"] == []  # no se guardó nada


def test_confirmada_por_el_profesional_se_analiza_y_queda_registrado(tmp_path):
    cliente = crear_cliente(tmp_path)[0]
    resp = subir(cliente, _casi_uniforme(), confirmar_calidad=True)
    assert resp.status_code == 201
    cuerpo = resp.json()
    assert cuerpo["calidad"]["nivel"] == "no_apta" and cuerpo["calidad"]["confirmada"] is True
    assert any(a["codigo"] == "calidad_no_apta" and "con tu confirmación" in a["mensaje"] for a in cuerpo["avisos"])
    guardado = cliente.get(f"/api/estudios/{cuerpo['codigo']}").json()
    assert guardado["calidad"]["confirmada"] is True


def test_una_imagen_dudosa_tambien_pide_confirmacion(tmp_path):
    cliente = crear_cliente(tmp_path)[0]
    g = _placa().astype(np.float32)
    dudosa = np.clip((g - g.mean()) * 0.45 + g.mean(), 0, 255).astype(np.uint8)
    assert calidad.evaluar(dudosa)["nivel"] == "dudosa"
    assert subir(cliente, _png(dudosa)).status_code == 409
    assert subir(cliente, _png(dudosa), confirmar_calidad=True).status_code == 201


def test_confirmar_una_imagen_apta_no_marca_confirmacion(tmp_path):
    cuerpo = subir(crear_cliente(tmp_path)[0], _png(_placa()), confirmar_calidad=True).json()
    assert cuerpo["calidad"]["nivel"] == "apta" and "confirmada" not in cuerpo["calidad"]


def test_una_placa_apta_se_carga_sin_pedir_confirmacion_ni_avisos(tmp_path):
    cliente = crear_cliente(tmp_path)[0]
    cuerpo = subir(cliente, _png(_placa())).json()
    assert cuerpo["calidad"]["nivel"] == "apta"
    assert not any(a["codigo"].startswith("calidad_") for a in cuerpo["avisos"])


def test_la_calidad_no_guarda_identificadores(tmp_path):
    cuerpo = subir(crear_cliente(tmp_path)[0], _png(_placa()), nombre="PACIENTE^PRUEBA_0000-1.png").json()
    assert "PACIENTE" not in str(cuerpo["calidad"]) and "0000-1" not in str(cuerpo["calidad"])


def test_una_base_anterior_al_control_se_migra_sin_perder_estudios(tmp_path):
    from app.almacen import Almacen
    ruta = tmp_path / "vieja.db"
    con = sqlite3.connect(ruta)
    con.executescript("""
    CREATE TABLE version_esquema (version INTEGER NOT NULL);
    INSERT INTO version_esquema VALUES (1);
    CREATE TABLE estudio (id INTEGER PRIMARY KEY AUTOINCREMENT, codigo TEXT NOT NULL UNIQUE, especie TEXT NOT NULL,
      formato TEXT NOT NULL, hash_contenido TEXT NOT NULL, duplicado_de TEXT, estado TEXT NOT NULL,
      region_etiqueta TEXT, region_confianza REAL, region_nivel TEXT, modelos_json TEXT NOT NULL,
      tiempo_inferencia_ms REAL NOT NULL, fecha_carga TEXT NOT NULL, fecha_cierre TEXT);
    CREATE TABLE hallazgo (id INTEGER PRIMARY KEY AUTOINCREMENT, estudio_codigo TEXT NOT NULL, origen TEXT NOT NULL,
      modelo TEXT, tipo TEXT NOT NULL, tipo_propuesto TEXT, confianza REAL, nivel TEXT, estado TEXT NOT NULL,
      comentario TEXT, fecha_decision TEXT);
    INSERT INTO estudio (codigo, especie, formato, hash_contenido, estado, region_etiqueta, region_confianza,
      region_nivel, modelos_json, tiempo_inferencia_ms, fecha_carga)
      VALUES ('EST-VIEJO', 'canino', 'jpg', 'h', 'borrador', 'TORAX', 0.9, 'alta', '[]', 1.0, '2026-01-01T00:00:00');
    """)
    con.commit()
    con.close()
    almacen = Almacen(ruta, tmp_path / "imgs")
    estudio = almacen.obtener_estudio("EST-VIEJO")
    assert estudio["calidad"] is None
    nuevo = almacen.crear_estudio("EST-NUEVO", "canino", "png", b"x", 10, 10,
                                  {"etiqueta": "TORAX", "confianza": 0.9, "nivel": "alta"}, [], [],
                                  calidad={"nivel": "apta", "etiqueta": "Apta para interpretar", "motivos": []})
    assert nuevo["calidad"]["nivel"] == "apta"
