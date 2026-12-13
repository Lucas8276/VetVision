"""Compuertas G1 a G10 de la promocion (spec 010, FR-012/FR-013). Solo informan: nunca promueven ni tocan models/ ni app/."""
import hashlib
import json
from pathlib import Path

import pytest

from harness.promocion import COMPUERTAS, evaluar_compuertas

RAIZ = Path(__file__).resolve().parent.parent


def _ok(**cambios):
    c = {"balanced_accuracy": 0.93, "huella_particion": "h" * 12, "huella_linea_base": "h" * 12, "pacientes_compartidos": 0,
         "clasificacion_vs_base": "no_peor", "control_fuente": {"modelo": 0.93, "solo_fuente": 0.60, "unne_baja": False},
         "registro_limpio": True, "paridad": {"max_dif": 0.0004, "decision_identica": True}, "latencia_s": 0.4,
         "felinos": {"informe": True, "excluidos": 12}, "ece": 0.04}
    c.update(cambios)
    return c


def _estados(r):
    return {g["id"]: g["estado"] for g in r["compuertas"]}


def _hash_dir(*carpetas):
    h = hashlib.sha256()
    for carpeta in carpetas:
        for p in sorted((RAIZ / carpeta).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                h.update(str(p.relative_to(RAIZ)).encode() + str(p.stat().st_size).encode() + str(p.stat().st_mtime_ns).encode())
    return h.hexdigest()


def test_las_diez_compuertas_existen():
    assert [c[0] for c in COMPUERTAS] == [f"G{i}" for i in range(1, 11)]


def test_un_candidato_que_cumple_todo_es_promovible():
    r = evaluar_compuertas(_ok())
    assert r["promovible"] == "si" and set(_estados(r).values()) == {"ok"} and not r["motivos"]


def test_089_en_g1_se_rechaza_con_el_motivo():
    r = evaluar_compuertas(_ok(balanced_accuracy=0.89))
    assert r["promovible"] == "no" and _estados(r)["G1"] == "falla" and any("G1" in m and "0,90" in m for m in r["motivos"])


@pytest.mark.parametrize("cambio,gate", [
    ({"huella_linea_base": "z" * 12}, "G2"), ({"pacientes_compartidos": 3}, "G3"), ({"clasificacion_vs_base": "peor"}, "G4"),
    ({"control_fuente": {"modelo": 0.93, "solo_fuente": 0.95, "unne_baja": False}}, "G5"),
    ({"control_fuente": {"modelo": 0.93, "solo_fuente": 0.60, "unne_baja": True}}, "G5"), ({"registro_limpio": False}, "G6"),
    ({"paridad": {"max_dif": 0.01, "decision_identica": True}}, "G7"), ({"paridad": {"max_dif": 0.0, "decision_identica": False}}, "G7"),
    ({"latencia_s": 2.5}, "G8"), ({"felinos": {"informe": False, "excluidos": None}}, "G9")])
def test_cada_compuerta_rechaza_su_caso(cambio, gate):
    r = evaluar_compuertas(_ok(**cambio))
    assert _estados(r)[gate] == "falla" and r["promovible"] == "no" and any(gate in m for m in r["motivos"])


def test_el_modelo_que_pasa_el_umbral_pero_no_el_control_de_fuente_se_rechaza():
    r = evaluar_compuertas(_ok(balanced_accuracy=0.95, control_fuente={"modelo": 0.95, "solo_fuente": 0.97, "unne_baja": False}))
    assert _estados(r)["G1"] == "ok" and _estados(r)["G5"] == "falla" and r["promovible"] == "no"


def test_la_evidencia_que_falta_no_se_da_por_aprobada():
    r = evaluar_compuertas(_ok(latencia_s=None, paridad=None))
    assert _estados(r)["G7"] == "sin_verificacion" and _estados(r)["G8"] == "sin_verificacion" and r["promovible"] == "no"


def test_la_calibracion_se_informa_y_no_bloquea():
    r = evaluar_compuertas(_ok(ece=0.30))
    assert r["promovible"] == "si" and _estados(r)["G10"] == "ok" and "0.30" in next(g for g in r["compuertas"] if g["id"] == "G10")["mensaje"]
    r = evaluar_compuertas(_ok(ece=None))
    assert r["promovible"] == "si" and _estados(r)["G10"] == "sin_verificacion"


def test_verificar_escribe_promocion_json_y_no_toca_models_ni_app(tmp_path):
    pytest.importorskip("mlflow")
    from harness.promocion import verificar

    antes = _hash_dir("models", "app")
    ev = tmp_path / "evidencia.json"
    ev.write_text(json.dumps(_ok(balanced_accuracy=0.89)), encoding="utf-8")
    codigo, ruta = verificar(None, None, evidencia=ev, salida=tmp_path / "salida")
    assert codigo == 1 and ruta.name == "promocion.json"
    salida = json.loads(ruta.read_text(encoding="utf-8"))
    assert salida["promovible"] == "no" and any("G1" in m for m in salida["motivos"])
    assert _hash_dir("models", "app") == antes


def test_el_modulo_no_importa_ni_llama_a_promover():
    texto = (RAIZ / "harness" / "promocion.py").read_text(encoding="utf-8")
    assert "promover" not in texto.replace("promovible", "")


def test_el_comando_del_harness_sale_con_1_si_no_es_promovible_y_con_0_si_lo_es(tmp_path):
    from harness.__main__ import main

    mal, bien = tmp_path / "mal.json", tmp_path / "bien.json"
    mal.write_text(json.dumps(_ok(balanced_accuracy=0.89)), encoding="utf-8")
    bien.write_text(json.dumps(_ok()), encoding="utf-8")
    assert main(["promocion", "--evidencia", str(mal), "--salida", str(tmp_path / "s1")]) == 1
    assert main(["promocion", "--evidencia", str(bien), "--salida", str(tmp_path / "s2")]) == 0
