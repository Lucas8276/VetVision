"""Comparacion de las corridas de exploracion con la referencia (scripts/comparar_exploracion.py, FR-036)."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import comparar_exploracion as ce  # noqa: E402
from src.manifiesto import HALLAZGOS_INFORMADOS  # noqa: E402


def _escribir(carpeta, semilla, e0, e1, e2, auc_unne=None, epocas=15):
    d = carpeta / f"semilla{semilla}"
    d.mkdir(parents=True)
    m = {"0": {"val_balanced_acc": e0}, "1": {"auc": e1}, "2": {f"auc/{h}": e2 for h in HALLAZGOS_INFORMADOS}}
    m["2"]["auc/mass"] = 0.1                                       # no se informa: no entra en la media
    if auc_unne is not None:
        m["1"]["auc_unne_externa"] = auc_unne
    (d / f"resultados_{semilla}.json").write_text(json.dumps({"semilla": semilla, "mejor_epoca": 9, "params": {"epocas": epocas}, "metricas": m}),
                                                   encoding="utf-8")


def _referencia(tmp_path):
    base = tmp_path / "a_parcial"
    for s, e0 in ((42, 0.910), (43, 0.912), (44, 0.914)):         # desvio 0,002: manda el piso (0,005)
        _escribir(base, s, e0, 0.789, 0.772)
    return base


def test_una_semilla_dentro_del_margen_se_descarta_y_una_que_lo_supera_pide_3_semillas(tmp_path):
    base, expl = _referencia(tmp_path), tmp_path / "exploracion"
    _escribir(expl / "e30", 42, 0.915, 0.790, 0.774, epocas=30)          # +0,003 en la etapa 0: dentro del margen
    _escribir(expl / "geometria", 42, 0.912, 0.800, 0.772, auc_unne=0.61)  # +0,011 en la etapa 1
    _escribir(expl / "sin_aspecto", 42, 0.920, 0.770, 0.772)             # mejora una etapa pero empeora otra
    r = ce.comparar(ce.leer_carpeta(base), {d.name: ce.leer_carpeta(d) for d in expl.iterdir()}, piso=0.005)
    v = {x["nombre"]: x for x in r["variantes"]}
    assert v["e30"]["veredicto"] == ce.DESCARTADA and v["e30"]["etapas"][0]["clasificacion"] == "sin diferencia"
    assert v["geometria"]["veredicto"] == ce.A_CONFIRMAR and v["geometria"]["etapas"][1]["clasificacion"] == "mejor"
    assert v["geometria"]["auc_unne"] == 0.61
    assert v["sin_aspecto"]["veredicto"] == ce.DESCARTADA and v["sin_aspecto"]["etapas"][1]["clasificacion"] == "peor"
    assert abs(r["referencia"][2]["media"] - 0.772) < 1e-9          # la media de la etapa 2 no usa `mass`


def test_con_3_semillas_que_superan_el_margen_el_veredicto_es_supera_y_la_tabla_lo_dice(tmp_path):
    base, expl = _referencia(tmp_path), tmp_path / "exploracion"
    for s in (42, 43, 44):
        _escribir(expl / "geometria", s, 0.912, 0.801, 0.773)
    salida, siguen = tmp_path / "exploracion.md", tmp_path / "siguen.json"
    assert ce.main(["--base", str(base), "--exploracion", str(expl), "--salida", str(salida), "--siguen", str(siguen)]) == 0
    texto = salida.read_text(encoding="utf-8")
    assert "**supera a la referencia**" in texto and "no cambia solo" in texto and chr(13) not in texto
    assert json.loads(siguen.read_text(encoding="utf-8")) == []


def test_sin_referencia_sale_con_codigo_2_y_sin_pruebas_muestra_solo_la_referencia(tmp_path, capsys):
    assert ce.main(["--base", str(tmp_path / "no_existe"), "--exploracion", str(tmp_path / "x")]) == 2
    assert ce.main(["--base", str(_referencia(tmp_path)), "--exploracion", str(tmp_path / "x")]) == 0
    assert "Pruebas a confirmar con 3 semillas: ninguna." in capsys.readouterr().out
