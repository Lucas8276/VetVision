"""Compara las corridas de exploracion (FR-036) con la configuracion promovida, con la misma regla de decision.

Lee los `resultados_<semilla>.json` que deja `entrenar_unico.py`: los de la referencia (`<base>/semilla*/`) y los de cada
prueba (`<exploracion>/<variante>/semilla*/`). Por etapa usa la metrica de promocion (Etapa 0 balanced accuracy, Etapa 1
AUC, Etapa 2 AUC media de los hallazgos informados) y el umbral max(desvio de la referencia; piso del protocolo). No
registra, no promueve y no cambia la tabla de decision: solo dice que pruebas se descartan y cuales merecen 3 semillas.

    python scripts/comparar_exploracion.py --base <unico/a_parcial> --exploracion <unico/exploracion> --salida <exploracion.md>
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.decision import SEMILLAS_MINIMAS, cargar_protocolo  # noqa: E402
from src.manifiesto import HALLAZGOS_INFORMADOS  # noqa: E402

ETAPAS = {0: "Etapa 0 (balanced accuracy)", 1: "Etapa 1 (AUC)", 2: "Etapa 2 (AUC media, 5 hallazgos)"}
DESCARTADA, A_CONFIRMAR, SUPERA = "descartada", "a confirmar con 3 semillas", "supera a la referencia"


def metricas_de(resultado):
    """{0: ba, 1: auc, 2: auc media de los informados} de un resultados_<semilla>.json; None donde falta."""
    m = resultado.get("metricas", {})
    aucs = [m.get("2", {}).get(f"auc/{h}") for h in HALLAZGOS_INFORMADOS]
    return {0: m.get("0", {}).get("val_balanced_acc"), 1: m.get("1", {}).get("auc"),
            2: statistics.fmean(aucs) if aucs and all(a is not None for a in aucs) else None}


def leer_carpeta(carpeta):
    """Lista de resultados (uno por semilla) de una configuracion: `<carpeta>/semilla*/resultados_*.json`."""
    filas = []
    for ruta in sorted(Path(carpeta).glob("semilla*/resultados_*.json")):
        r = json.loads(ruta.read_text(encoding="utf-8"))
        filas.append({"semilla": r.get("semilla"), "metricas": metricas_de(r), "mejor_epoca": r.get("mejor_epoca"),
                      "epocas": r.get("params", {}).get("epocas"), "auc_unne": r.get("metricas", {}).get("1", {}).get("auc_unne_externa")})
    return filas


def _resumen(filas, etapa):
    v = [f["metricas"][etapa] for f in filas if f["metricas"][etapa] is not None]
    return {"n": len(v), "media": statistics.fmean(v) if v else None, "desvio": statistics.stdev(v) if len(v) > 1 else None}


def comparar(base, variantes, piso):
    """`base`: filas de la referencia. `variantes`: {nombre: filas}. Devuelve la referencia y el veredicto de cada prueba."""
    ref = {e: _resumen(base, e) for e in ETAPAS}
    salida = {"referencia": ref, "piso": piso, "variantes": []}
    for nombre, filas in sorted(variantes.items()):
        etapas, mejores, peores, sin_dato = {}, [], [], []
        for e in ETAPAS:
            r, v = ref[e], _resumen(filas, e)
            if r["media"] is None or v["media"] is None:
                etapas[e] = {**v, "diferencia": None, "umbral": None, "clasificacion": "sin dato"}
                sin_dato.append(e)
                continue
            umbral = max(r["desvio"] or 0.0, piso)
            dif = v["media"] - r["media"]
            clase = "mejor" if dif > umbral else "peor" if dif < -umbral else "sin diferencia"
            (mejores if clase == "mejor" else peores if clase == "peor" else []).append(e)
            etapas[e] = {**v, "diferencia": dif, "umbral": umbral, "clasificacion": clase}
        n = min((etapas[e]["n"] for e in ETAPAS), default=0)
        if sin_dato or peores or not mejores:
            veredicto = DESCARTADA
        else:
            veredicto = SUPERA if n >= SEMILLAS_MINIMAS else A_CONFIRMAR
        aucs_unne = [f["auc_unne"] for f in filas if f["auc_unne"] is not None]
        salida["variantes"].append({"nombre": nombre, "semillas": sorted(f["semilla"] for f in filas), "etapas": etapas,
                                    "veredicto": veredicto, "mejor_epoca": [f["mejor_epoca"] for f in filas],
                                    "epocas": next((f["epocas"] for f in filas if f["epocas"]), None),
                                    "auc_unne": statistics.fmean(aucs_unne) if aucs_unne else None})
    return salida


def _n(x, signo=False):
    return "sin dato" if x is None else (("%+.4f" if signo else "%.4f") % x).replace(".", ",")


def tabla_markdown(r):
    ref = r["referencia"]
    L = ["# Exploracion sobre la configuracion promovida (FR-036)", "",
         "Referencia: `a_parcial_igual` (la configuracion del modelo promovido). Una prueba **mejora** una etapa solo si su media supera a la de "
         "la referencia por mas de max(desvio de la referencia; piso = %s); por debajo de ese margen es **sin diferencia**. "
         "Con una sola semilla el resultado es un filtro, no una conclusion: lo que no supera el margen se descarta y lo que lo supera "
         "se repite con 3 semillas." % _n(r["piso"]), "",
         "| Configuracion | Semillas | " + " | ".join(ETAPAS.values()) + " | Triaje en la UNNE (exploratoria) | Mejor epoca | Veredicto |",
         "|---|---|---|---|---|---|---|---|",
         "| referencia | %d | %s | — | — | — |" % (min(ref[e]["n"] for e in ETAPAS),
                                                  " | ".join("%s ± %s" % (_n(ref[e]["media"]), _n(ref[e]["desvio"])) for e in ETAPAS))]
    for v in r["variantes"]:
        celdas = []
        for e in ETAPAS:
            x = v["etapas"][e]
            celdas.append("%s (%s; %s)" % (_n(x["media"]), _n(x["diferencia"], True), x["clasificacion"]))
        epocas = ", ".join("%s/%s" % (m, v["epocas"]) for m in v["mejor_epoca"])
        L.append("| %s | %s | %s | %s | %s | **%s** |" % (v["nombre"], len(v["semillas"]), " | ".join(celdas), _n(v["auc_unne"]), epocas, v["veredicto"]))
    siguen = [v["nombre"] for v in r["variantes"] if v["veredicto"] == A_CONFIRMAR]
    superan = [v["nombre"] for v in r["variantes"] if v["veredicto"] == SUPERA]
    L += ["", "Pruebas a confirmar con 3 semillas: " + (", ".join(siguen) or "ninguna") + ".",
          "Pruebas que superan a la referencia con 3 semillas: " + (", ".join(superan) or "ninguna") + ".", "",
          "Ninguna de estas corridas registra una version ni entra en la tabla de decision. Si una prueba supera a la referencia con 3 "
          "semillas, el paso siguiente es repetirla como corrida del protocolo y pasarla por las compuertas; el modelo oficial no cambia solo."]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", required=True, help="Carpeta de la referencia (contiene semilla42/, semilla43/, ...).")
    ap.add_argument("--exploracion", required=True, help="Carpeta con una subcarpeta por prueba.")
    ap.add_argument("--salida", default="", help="Archivo .md donde dejar la tabla (ademas de mostrarla).")
    ap.add_argument("--siguen", default="", help="Archivo .json donde dejar las pruebas a confirmar con 3 semillas.")
    a = ap.parse_args(argv)
    base = leer_carpeta(a.base)
    if not base:
        print("No hay resultados de la referencia en " + Path(a.base).name, file=sys.stderr)
        return 2
    variantes = {d.name: leer_carpeta(d) for d in sorted(Path(a.exploracion).iterdir()) if d.is_dir()} if Path(a.exploracion).is_dir() else {}
    variantes = {k: v for k, v in variantes.items() if v}
    r = comparar(base, variantes, float(cargar_protocolo()["regla_decision"]["piso_desvio"]))
    texto = tabla_markdown(r)
    print(texto)
    if a.salida:
        Path(a.salida).write_text(texto, encoding="utf-8", newline="\n")
    if a.siguen:
        Path(a.siguen).write_text(json.dumps([v["nombre"] for v in r["variantes"] if v["veredicto"] == A_CONFIRMAR]), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
