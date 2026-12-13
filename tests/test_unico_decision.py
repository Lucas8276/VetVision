"""Regla de decision (spec 010, D13, FR-016): funcion pura `decidir` y generacion de la tabla. Sin MLflow salvo un caso."""
import pytest

from src.decision import cargar_protocolo, decidir, tabla_markdown

PROT = cargar_protocolo()
PISO = PROT["regla_decision"]["piso_desvio"]


def _base(m0=0.92, m1=0.80, m2=0.70, d=0.02):
    mk = lambda m: {"suficiente": True, "media": m, "desvio": d, "corridas": ["rb" + str(m)[:6]], "n_terminadas": 3, "n_fallidas": 0, "huella": "h" * 12}
    return {0: mk(m0), 1: mk(m1), 2: mk(m2)}


def _cand(nombre, m0=0.92, m1=0.80, m2=0.70, tam=10, d=0.02, etapas=(0, 1, 2), alternativa="a", n=3, fallidas=0):
    mk = lambda m: {"media": m, "desvio": d, "n_terminadas": n, "n_fallidas": fallidas, "corridas": ["rc" + nombre[:4]], "semillas": ["42", "43", "44"][:n]}
    vals = {0: m0, 1: m1, 2: m2}
    return {"nombre": nombre, "alternativa": alternativa, "etapas": {e: mk(vals[e]) for e in etapas}, "tamano": tam}


def _datos(*cands, base=None, tam_c=30):
    return {"base": base or _base(), "tamano_c": tam_c, "candidatos": list(cands)}


def _v(r, nombre):
    return next(c for c in r["candidatos"] if c["nombre"] == nombre)


def test_los_umbrales_salen_de_protocolo_yaml():
    assert PISO == 0.005 and PROT["promocion"]["etapa0_balanced_accuracy_minima"] == 0.90


def test_no_peor_y_mejor_usan_el_maximo_entre_desvio_y_piso():
    r = decidir(_datos(_cand("x", m1=0.80 - 0.02, m2=0.70 + 0.03)), PROT)       # justo en el borde de "no peor"; la etapa 2 es "mejor"
    c = _v(r, "x")
    assert c["clasificacion"] == {0: "no_peor", 1: "no_peor", 2: "mejor"} and c["veredicto"] == "adoptar"


def test_una_etapa_peor_descarta_aunque_otra_mejore():
    r = decidir(_datos(_cand("x", m1=0.80 - 0.03, m2=0.70 + 0.10)), PROT)
    c = _v(r, "x")
    assert c["clasificacion"][1] == "peor" and c["veredicto"] == "no_adoptar" and any("etapa 1" in m for m in c["motivos"])
    assert r["elegida"] == "c" and r["veredicto"] == "no_adoptar"


def test_una_compuerta_que_falla_descarta_aunque_ninguna_etapa_sea_peor():
    base = _base(m0=0.895, d=0.02)
    r = decidir(_datos(_cand("x", m0=0.895), base=base), PROT)                  # no es peor que la base, pero no llega a 0,90
    c = _v(r, "x")
    assert c["clasificacion"][0] == "no_peor" and c["veredicto"] == "no_adoptar" and any("0,90" in m or "0.90" in m for m in c["motivos"])


def test_sin_mejora_de_tamano_no_se_adopta():
    r = decidir(_datos(_cand("x", tam=30), tam_c=30), PROT)
    assert _v(r, "x")["veredicto"] == "no_adoptar" and any("tamano" in m for m in _v(r, "x")["motivos"])
    r = decidir(_datos(_cand("x", tam=None), tam_c=30), PROT)
    assert _v(r, "x")["veredicto"] == "no_adoptar"


def test_inconcluso_si_falta_la_linea_base_o_hay_semillas_incompletas():
    base = _base()
    base[1]["suficiente"] = False
    assert decidir(_datos(_cand("x"), base=base), PROT)["veredicto"] == "inconcluso"
    r = decidir(_datos(_cand("y", n=2, fallidas=1)), PROT)
    assert _v(r, "y")["veredicto"] == "inconcluso" and r["veredicto"] == "inconcluso"


def test_si_ninguna_supera_a_c_se_elige_c_y_es_un_resultado_valido():
    r = decidir(_datos(_cand("x", m1=0.7), _cand("y", tam=40)), PROT)
    assert r["elegida"] == "c" and r["veredicto"] == "no_adoptar" and r["motivo_global"]


def test_entre_dos_adoptables_gana_la_de_menor_tamano_si_no_es_peor_que_la_otra():
    r = decidir(_datos(_cand("grande", tam=20), _cand("chica", tam=10, alternativa="b", etapas=(1, 2))), PROT)
    assert r["elegida"] == "chica" and r["veredicto"] == "adoptar"
    r = decidir(_datos(_cand("grande", m1=0.90, tam=20), _cand("chica", m1=0.80, tam=10, alternativa="b", etapas=(1, 2))), PROT)
    assert r["elegida"] == "grande"                                              # la chica queda peor en la etapa 1 que la grande


def test_una_alternativa_sin_etapa_0_se_compara_solo_en_las_etapas_que_cubre():
    r = decidir(_datos(_cand("b", etapas=(1, 2), alternativa="b", tam=10)), PROT)
    assert set(_v(r, "b")["clasificacion"]) == {1, 2} and _v(r, "b")["veredicto"] == "adoptar"


def test_cada_cifra_de_la_tabla_cita_su_corrida():
    r = decidir(_datos(_cand("x")), PROT)
    md = tabla_markdown(r, _datos(_cand("x")))
    assert "rcx" in md and "rb0.92" in md
    assert "| x |" in md and "adoptar" in md
    assert "SINT" not in md


def test_de_punta_a_punta_con_el_registro_real(tmp_path, capsys):
    """Tres semillas de la alternativa (a) y de la linea base de la Etapa 0 con una base diminuta: el registro alimenta la tabla."""
    pytest.importorskip("mlflow")
    pytest.importorskip("onnx")
    import argparse
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import entrenar_unico as eu
    from src.decision import main, recolectar

    carpeta = tmp_path / "man"
    eu.escribir_cache_de_prueba(carpeta, argparse.Namespace(variante_imagen="jpg454", procesamiento="ig1"))
    comun = ["--manifiestos", str(carpeta), "--mlflow", "si", "--mlflow-dir", str(tmp_path / "mlf"), "--base", "mini", "--epocas", "1", "--batch", "8"]
    for s in (42, 43, 44):
        assert eu.main([*comun, "--cabezas", "0+1+2", "--alternativa", "a", "--receta", "parcial", "--semilla", str(s),
                        "--carpeta-resultados", str(tmp_path / f"a{s}")]) == 0
        assert eu.main([*comun, "--cabezas", "0", "--alternativa", "linea_base", "--n-vx", "0", "--receta", "completa", "--semilla", str(s),
                        "--carpeta-resultados", str(tmp_path / f"c{s}")]) == 0
    db = tmp_path / "mlf" / "mlflow.db"
    datos = recolectar(db)
    assert datos["base"][0]["n_terminadas"] == 3 and not datos["base"][1]["suficiente"]
    cand = datos["candidatos"][0]
    assert cand["nombre"] == "a_parcial_igual" and all(cand["etapas"][e]["n_terminadas"] == 3 for e in (0, 1, 2))
    assert isinstance(cand["tamano"], int) and cand["tamano"] > 0
    salida = tmp_path / "decision.md"
    codigo = main(["tabla", "--db", str(db), "--salida", str(salida)])
    texto = salida.read_text(encoding="utf-8")
    # con un modelo diminuto la etapa 0 no llega a 0,90 (fallo firme) y faltan las lineas base de las etapas 1 y 2
    assert "a_parcial_igual" in texto and "no_adoptar" in texto and "falta la linea base suficiente" in texto
    assert chr(13) not in texto
    assert codigo == 0


# ---------- protocolo congelado (tarea T035) ----------
def test_el_protocolo_esta_congelado_y_la_prueba_de_fuente_es_informativa():
    assert PROT["estado"] == "congelado" and PROT["congelado_el"] == "2026-12-06"
    assert PROT["prueba_fuente"]["uso"] == "informativo" and PROT["procesamiento"] == "ig1"
    assert PROT["version"] == 2 and PROT["regla_decision"]["version"] == "v2" and PROT["regla_decision"]["piso_desvio"] == 0.005


def test_la_etiqueta_de_la_regla_lleva_el_hash_y_no_cambia_con_los_fines_de_linea(tmp_path):
    from src.decision import PROTOCOLO, etiqueta_regla_decision

    et = etiqueta_regla_decision()
    assert et.startswith("v2:") and len(et) == 15
    crlf = tmp_path / "p.yaml"
    crlf.write_bytes(PROTOCOLO.read_bytes().replace(bytes([13, 10]), bytes([10])).replace(bytes([10]), bytes([13, 10])))
    assert etiqueta_regla_decision(crlf) == et
    cambiado = tmp_path / "q.yaml"
    cambiado.write_bytes(PROTOCOLO.read_bytes().replace(b"piso_desvio: 0.005", b"piso_desvio: 0.010"))
    assert etiqueta_regla_decision(cambiado) != et


def test_un_protocolo_sin_congelar_no_etiqueta(tmp_path):
    from src.decision import PROTOCOLO, etiqueta_regla_decision

    abierto = tmp_path / "a.yaml"
    abierto.write_bytes(PROTOCOLO.read_bytes().replace(b"estado: congelado", b"estado: propuesto"))
    assert etiqueta_regla_decision(abierto) is None


# ---------- enmienda v2 (2026-12-08): la Etapa 2 se decide con 5 hallazgos, sin `mass` ----------
def _corrida(metricas, semilla="42"):
    from types import SimpleNamespace as NS

    return NS(data=NS(metrics=metricas, params={"semilla": semilla}, tags={"estado_medicion": "terminada", "huella_particion": "h"}),
              info=NS(run_id="r" + semilla))


def test_la_etapa_2_promedia_los_cinco_hallazgos_informados_y_no_usa_mass():
    from src.decision import AUC_MACRO_INFORMADOS, METRICA_POR_ETAPA, estadisticas, valor_metrica
    from src.manifiesto import HALLAZGOS, HALLAZGOS_INFORMADOS

    assert METRICA_POR_ETAPA[2] == AUC_MACRO_INFORMADOS and "mass" not in HALLAZGOS_INFORMADOS and len(HALLAZGOS_INFORMADOS) == 5
    assert list(PROT["etapa2"]["hallazgos_informados"]) == list(HALLAZGOS_INFORMADOS) and PROT["etapa2"]["hallazgos_excluidos"] == ["mass"]
    m = {f"auc/{h}": 0.80 for h in HALLAZGOS}
    m["auc/mass"], m["auc"] = 0.50, 0.75                      # `auc` es el macro viejo de 6: no se usa
    assert valor_metrica(_corrida(m), AUC_MACRO_INFORMADOS) == pytest.approx(0.80)
    sin = {k: v for k, v in m.items() if k != "auc/pleural_effusion"}
    assert valor_metrica(_corrida(sin), AUC_MACRO_INFORMADOS) is None     # falta un hallazgo informado: la corrida no cuenta
    est = estadisticas([_corrida(m, s) for s in ("42", "43", "44")], AUC_MACRO_INFORMADOS)
    assert est["n_terminadas"] == 3 and est["media"] == pytest.approx(0.80) and est["suficiente"]
