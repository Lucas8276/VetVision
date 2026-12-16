"""Modelo unico con tres salidas dentro de la aplicacion (spec 010, FR-034). Modelo chico y placas sinteticas."""
import sys
from pathlib import Path

import numpy as np
import pytest

from app import modelos_ia
from app.modelos_ia import DEFINICION_UNICO, DEFINICIONES, CabezaUnico, RegistroModelos, SesionUnica, cabezas_del_unico

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ayudas_app import crear_cliente, jpg_sintetico, subir  # noqa: E402


class SesionFalsa:
    """Devuelve logits fijos y cuenta cuantas veces se le pide inferir."""

    ruta, huella = Path("unico.onnx"), "a" * 64

    def __init__(self, region=(0.0, 3.0), triaje=(2.0,), hallazgos=(5.0, -5.0, 5.0, -5.0, 5.0, -5.0)):
        self.salidas = {"region": np.array(region), "triaje": np.array(triaje), "hallazgos": np.array(hallazgos)}
        self.llamadas = 0

    def inferir(self, _ruta):
        self.llamadas += 1
        return self.salidas


def _cabezas(sesion):
    d = DEFINICION_UNICO
    return [CabezaUnico(sesion, c, d[c]["nombre"], d[c]["clases"], d[c].get("hallazgo_por_clase"), d[c].get("umbral", 0.5),
                        d[c].get("informados")) for c in ("region", "triaje", "hallazgos")]


def test_la_definicion_coincide_con_el_entrenamiento_y_no_informa_masa():
    from src.manifiesto import HALLAZGOS, HALLAZGOS_INFORMADOS

    h = DEFINICION_UNICO["hallazgos"]
    assert h["clases"] == list(HALLAZGOS)                         # mismo orden que las salidas del modelo
    assert set(h["informados"]) == set(HALLAZGOS_INFORMADOS) and "mass" not in h["informados"]
    assert set(h["hallazgo_por_clase"]) == set(h["clases"])
    assert DEFINICION_UNICO["region"]["clases"] == DEFINICIONES["etapa0_region"]["clases"]


def test_cada_cabeza_lee_su_salida():
    region, triaje, hallazgos = _cabezas(SesionFalsa())
    r = region.predecir("x.jpg")
    assert r.etiqueta == "TORAX" and r.confianza == pytest.approx(1 / (1 + np.exp(-3.0)))
    t = triaje.predecir("x.jpg")
    assert t.etiqueta == "NO_SANO" and t.confianza == pytest.approx(1 / (1 + np.exp(-2.0)))
    assert (region.papel, triaje.papel, hallazgos.papel) == ("region", "hallazgos", "hallazgos")
    assert region.calibrado is True and triaje.calibrado is False and hallazgos.multietiqueta is True
    # `mass` supera el umbral, pero no se informa.
    assert [c for c, _ in hallazgos.predecir_hallazgos("x.jpg")] == ["cardiomegaly", "bronchial_pattern"]


def test_triaje_sano_cuando_el_logit_es_negativo():
    _, triaje, _ = _cabezas(SesionFalsa(triaje=(-2.0,)))
    t = triaje.predecir("x.jpg")
    assert t.etiqueta == "SANO" and t.confianza == pytest.approx(1 / (1 + np.exp(-2.0)))
    assert set(t.probabilidades) == {"SANO", "NO_SANO"}


def test_sin_el_archivo_la_aplicacion_usa_los_modelos_separados(tmp_path):
    registro = RegistroModelos.desde_definiciones(raiz=tmp_path)
    assert registro.modelos == [] and {x["motivo"] for x in registro.no_disponibles} == {"archivo_no_encontrado"}


def _onnx_chico(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    from src.export_onnx import exportar_onnx_unico
    from src.multitarea import ModeloMultitarea, base_mini

    torch.manual_seed(0)
    modelo = ModeloMultitarea("0+1+2", base=base_mini(), n_features=8).eval()
    ruta = tmp_path / "models" / "vetvision_unico.onnx"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    exportar_onnx_unico(modelo.state_dict(), ruta, "0+1+2", base=base_mini(), n_features=8)
    return modelo, ruta


def test_con_el_archivo_el_modelo_unico_reemplaza_a_los_separados(tmp_path):
    _, ruta = _onnx_chico(tmp_path)
    for nombre in ("etapa0_region.onnx", "etapa1_sano_no_sano.onnx"):       # aunque los separados esten, manda el unico
        (ruta.parent / nombre).write_bytes(b"x")
    registro = RegistroModelos.desde_definiciones(raiz=tmp_path)
    assert [m.nombre for m in registro.modelos] == ["unico_region", "unico_triaje", "unico_hallazgos"]
    assert len({m.huella for m in registro.modelos}) == 1 and len({id(m.sesion) for m in registro.modelos}) == 1
    # Los separados que estan en disco quedan cargados solo para la comparativa; el que falta se informa.
    assert [m.nombre for m in registro.anteriores] == ["etapa0_region", "etapa1_sano_no_sano"]
    assert [x["nombre"] for x in registro.no_disponibles] == ["etapa2_hallazgos"]
    assert {f["nombre"]: f.get("uso") for f in registro.estado() if f["disponible"]}["etapa0_region"] == "comparativa"
    assert (ruta.parent / "etapa0_region.onnx").read_bytes() == b"x"        # los archivos separados no se tocan


def test_la_red_corre_una_vez_por_imagen_y_coincide_con_pytorch(tmp_path, monkeypatch):
    import cv2
    import torch

    modelo, ruta = _onnx_chico(tmp_path)
    imagen = tmp_path / "placa.jpg"
    imagen.write_bytes(jpg_sintetico())
    sesion = SesionUnica(ruta)
    corridas = []
    original = modelos_ia.preparar_entrada_unico
    monkeypatch.setattr(modelos_ia, "preparar_entrada_unico", lambda r: corridas.append(r) or original(r))
    a, b = sesion.inferir(imagen), sesion.inferir(imagen)
    assert a is b and len(corridas) == 1                          # la segunda cabeza lee el resultado guardado
    x = original(imagen)
    assert x.shape == (1, 1, 512, 512) and x.dtype == np.float32
    # La entrada es el procesamiento ig1 del entrenamiento, no el de los modelos separados.
    from src.imagen_comun import preparar

    esperado = preparar(cv2.imread(str(imagen), cv2.IMREAD_GRAYSCALE), "ig1")
    assert np.allclose(x[0, 0], (esperado.astype(np.float32) / 255.0 * 2 - 1) * 1024)
    with torch.no_grad():
        ref = {k: v.numpy()[0] for k, v in modelo(torch.from_numpy(x)).items()}
    for nombre in ("region", "triaje", "hallazgos"):
        assert np.abs(a[nombre] - ref[nombre]).max() <= 1e-3, nombre
    otra = tmp_path / "otra.jpg"
    otra.write_bytes(jpg_sintetico(semilla=1))
    sesion.inferir(otra)
    assert len(corridas) == 2                                     # otra imagen vuelve a correr la red


def test_un_estudio_cargado_usa_las_tres_cabezas(tmp_path):
    _, ruta = _onnx_chico(tmp_path)
    cliente, _ = crear_cliente(tmp_path, modelos=cabezas_del_unico(ruta))
    assert {m["nombre"] for m in cliente.get("/api/salud").json()["modelos"]} == {"unico_region", "unico_triaje", "unico_hallazgos"}
    r = subir(cliente)
    assert r.status_code == 201, r.text
    estudio = r.json()
    usados = [m["nombre"] for m in estudio["modelos"]]
    assert usados[0] == "unico_region" and len({m["huella_sha256"] for m in estudio["modelos"]}) == 1
    if estudio["region"]["es_torax"]:
        assert usados == ["unico_region", "unico_triaje", "unico_hallazgos"]
        assert all(h["tipo"] != "masa_nodulo" for h in estudio["hallazgos"])
    else:
        assert usados == ["unico_region"] and estudio["hallazgos"] == []


# ---------------------------------------------------------------- comparativa y mapa de calor (FR-035)

def _dos_juegos(tmp_path):
    """Modelo unico chico y, con los mismos pesos, sus tres cabezas exportadas como modelos separados."""
    from src.export_onnx import exportar_onnx_por_cabeza
    from src.multitarea import base_mini

    modelo, ruta = _onnx_chico(tmp_path)
    exportar_onnx_por_cabeza(modelo.state_dict(), ruta.parent, "0+1+2", base=base_mini(), n_features=8)
    return modelo, RegistroModelos.desde_definiciones(raiz=tmp_path)


def test_el_mapa_reproduce_exactamente_la_salida_del_modelo(tmp_path):
    from app import mapas

    _, ruta = _onnx_chico(tmp_path)
    imagen = tmp_path / "placa.jpg"
    imagen.write_bytes(jpg_sintetico())
    entrada = modelos_ia.preparar_entrada_unico(imagen)
    logits = SesionUnica(ruta).inferir(imagen)
    _, cabezas, _ = mapas._sesion(ruta)
    clases = DEFINICION_UNICO["hallazgos"]["clases"]
    # El promedio del mapa mas la constante de la capa lineal ES la salida: el mapa no es una aproximacion.
    m = mapas.mapa_de_activacion(ruta, entrada, "region", cabeza="region")
    sesgo = cabezas["region"][1]
    assert m.ndim == 2 and m.mean() + (sesgo[1] - sesgo[0]) == pytest.approx(logits["region"][1] - logits["region"][0], abs=1e-3)
    m = mapas.mapa_de_activacion(ruta, entrada, "triaje", cabeza="triaje")
    assert m.mean() + cabezas["triaje"][1][0] == pytest.approx(logits["triaje"][0], abs=1e-3)
    m = mapas.mapa_de_activacion(ruta, entrada, "pleural_effusion", clases=clases, cabeza="hallazgos")
    assert m.mean() + cabezas["hallazgos"][1][3] == pytest.approx(logits["hallazgos"][3], abs=1e-3)
    with pytest.raises(mapas.MapaNoDisponible):
        mapas.mapa_de_activacion(ruta, entrada, "neumotorax", clases=clases, cabeza="hallazgos")
    png = mapas.superponer(imagen, m)
    assert png[1:4] == b"PNG"


def test_sin_los_dos_juegos_no_hay_comparativa(tmp_path):
    from app import comparativa

    _, ruta = _onnx_chico(tmp_path)
    solo_unico = RegistroModelos(modelos=cabezas_del_unico(ruta))
    assert comparativa.comparar(solo_unico, tmp_path / "no_importa.jpg")["disponible"] is False
    cliente, _ = crear_cliente(tmp_path)                           # solo un modelo falso
    codigo = subir(cliente).json()["codigo"]
    assert cliente.get(f"/api/estudios/{codigo}/comparativa").json()["disponible"] is False
    r = cliente.get(f"/api/estudios/{codigo}/mapa", params={"modelo": "nuevo", "salida": "region"})
    assert r.status_code == 404 and r.json()["codigo"] == "mapa_no_disponible"


def test_la_comparativa_muestra_las_dos_respuestas_sobre_la_misma_placa(tmp_path):
    _, registro = _dos_juegos(tmp_path)
    assert [m.nombre for m in registro.anteriores] == ["etapa0_region", "etapa1_sano_no_sano", "etapa2_hallazgos"]
    from app.api import crear_app
    from app.config import Configuracion
    from fastapi.testclient import TestClient

    cliente = TestClient(crear_app(Configuracion(dir_datos=tmp_path / "app"), registro))
    estudio = subir(cliente).json()
    assert estudio["modelos"][0]["nombre"] == "unico_region"       # el borrador sale del modelo unico
    c = cliente.get(f"/api/estudios/{estudio['codigo']}/comparativa").json()
    assert c["disponible"] is True and [r["id"] for r in c["respuestas"]] == ["nuevo", "anterior"]
    nuevo, anterior = c["respuestas"]
    assert nuevo["referencia"]["region"]["valor"] == pytest.approx(0.9164) and anterior["referencia"]["region"]["n"] == 1385
    assert nuevo["region"]["umbral"] == 0.8 and 0.0 <= nuevo["region"]["p_torax"] <= 1.0
    # Los separados se exportaron del mismo modelo, pero cada juego prepara la placa a su manera: las dos respuestas existen.
    assert anterior["region"]["modelo"] == "etapa0_region" and isinstance(c["coinciden_en_region"], bool)
    for r in c["respuestas"]:
        if r["region"]["etiqueta"] == "TORAX":
            assert r["motivo_sin_hallazgos"] is None and 0.0 <= r["triaje"]["p_no_sano"] <= 1.0
            evaluados = r["hallazgos"]["evaluados"]
            assert evaluados and all(h["clase"] != "mass" and "tipo_etiqueta" in h for h in evaluados)
            assert all(h["propuesto"] == (h["probabilidad"] >= r["hallazgos"]["umbral"]) for h in evaluados)
        else:
            assert r["triaje"] is None and r["hallazgos"] is None and r["motivo_sin_hallazgos"]
    # El estudio no cambia por pedir la comparativa.
    assert cliente.get(f"/api/estudios/{estudio['codigo']}").json()["hallazgos"] == estudio["hallazgos"]
    # (el modelo separado de hallazgos de esta prueba tiene 6 salidas y no las 8 del real: su mapa por hallazgo no aplica)
    for modelo, salidas in (("nuevo", ("region", "triaje", "cardiomegaly")), ("anterior", ("region", "triaje"))):
        for salida in salidas:
            r = cliente.get(f"/api/estudios/{estudio['codigo']}/mapa", params={"modelo": modelo, "salida": salida})
            assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[1:4] == b"PNG", (modelo, salida)
    r = cliente.get(f"/api/estudios/{estudio['codigo']}/mapa", params={"modelo": "nuevo", "salida": "mass_no_existe"})
    assert r.status_code == 404
    assert cliente.get("/api/estudios/EST-NOEXISTE/comparativa").status_code == 404


def test_la_puerta_de_region_exige_08_de_probabilidad_de_torax():
    """Con el corte en 0,8 una probabilidad intermedia (como la de una foto ajena) no se declara TORAX."""
    from app.modelos_ia import UMBRAL_TORAX, decidir_region

    clases = ["NO_TORAX", "TORAX"]
    assert UMBRAL_TORAX == 0.8
    assert decidir_region(clases, [0.27, 0.73])[0] == "NO_TORAX"          # la flor: 0,73 ya no pasa
    assert decidir_region(clases, [0.27, 0.73])[1] == pytest.approx(0.27)  # confianza baja, no una falsa seguridad
    assert decidir_region(clases, [0.20, 0.80]) == ("TORAX", pytest.approx(0.80))
    assert decidir_region(clases, [0.01, 0.99]) == ("TORAX", pytest.approx(0.99))
    assert decidir_region(clases, [0.999, 0.001])[0] == "NO_TORAX"


def test_el_recuadro_encierra_la_zona_mas_activa_y_ignora_el_resto():
    import numpy as np
    from app import mapas

    calor = np.zeros((40, 60), dtype=np.float32)
    calor[10:20, 30:45] = 0.9                       # zona fuerte
    calor[12, 33] = 1.0                             # el maximo cae dentro de ella
    calor[30:35, 5:10] = 0.7                        # otra zona caliente, sin el maximo: no se encierra
    assert mapas.recuadro_de_mayor_activacion(calor) == (30, 10, 44, 19)
    assert mapas.recuadro_de_mayor_activacion(np.zeros((8, 8))) is None


def test_el_mapa_superior_usa_los_modelos_en_uso_y_puede_marcar_la_zona(tmp_path):
    _, registro = _dos_juegos(tmp_path)
    from app.api import crear_app
    from app.config import Configuracion
    from fastapi.testclient import TestClient

    cliente = TestClient(crear_app(Configuracion(dir_datos=tmp_path / "app"), registro))
    salidas = cliente.get("/api/mapas/salidas").json()
    assert [s["salida"] for s in salidas][:2] == ["region", "triaje"] and all(s["titulo"] for s in salidas)
    assert all(s["salida"] != "mass" for s in salidas)             # la masa no se informa
    codigo = subir(cliente).json()["codigo"]
    simple = cliente.get(f"/api/estudios/{codigo}/mapa", params={"modelo": "actual", "salida": "region"})
    marcado = cliente.get(f"/api/estudios/{codigo}/mapa", params={"modelo": "actual", "salida": "region", "marcar": "true"})
    assert simple.status_code == 200 and marcado.status_code == 200 and marcado.content[1:4] == b"PNG"
    assert marcado.content != simple.content                        # el recuadro cambia la imagen
