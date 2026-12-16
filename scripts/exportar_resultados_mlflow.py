"""Exporta el registro de mediciones (mlflow.db) a una tabla de resultados por corrida y un resumen por configuracion.

Lee el archivo SQLite directamente, sin MLflow: el registro se escribio en Colab con otra version de MLflow y el cliente local
rechaza el esquema. Solo LEE. No exporta la etiqueta `mlflow.user` ni rutas de archivos: la salida no lleva identificadores.

Por etapa usa la metrica de la regla de decision (src/decision.py): Etapa 0 exactitud balanceada, Etapa 1 AUC, Etapa 2 AUC
macro de los hallazgos informados. Las corridas de humo (1 epoca, prueba del circuito) se listan aparte y no se promedian.

    python scripts/exportar_resultados_mlflow.py --db <mlflow.db> --salida docs/resultados
"""
import argparse
import csv
import datetime
import sqlite3
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.manifiesto import HALLAZGOS_INFORMADOS  # noqa: E402

ETAPA_DE = {"vetxray-etapa0": 0, "vetxray-etapa1": 1, "vetxray-etapa2": 2}
METRICA = {0: "exactitud balanceada", 1: "AUC", 2: f"AUC macro de {len(HALLAZGOS_INFORMADOS)} hallazgos"}
COLUMNAS = ["fecha", "etapa", "corrida", "alternativa", "cabezas", "receta", "ponderacion", "variante", "candidato", "semilla",
            "epocas", "datos", "n", "metrica", "valor", "auc", "auc_ic95_inf", "auc_ic95_sup", "val_balanced_acc",
            "val_sensibilidad", "val_especificidad", "val_ece", "mejor_epoca", "grupo_semillas", "huella_particion",
            "regla_decision", "commit", "humo"]


def leer(db):
    """Lista de dicts, una por corrida de medicion terminada (experimentos de las etapas 0, 1 y 2), en orden de inicio."""
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    exp = dict(con.execute("select experiment_id, name from experiments"))
    filas = []
    for run, e, estado, inicio in con.execute("select run_uuid, experiment_id, status, start_time from runs order by start_time"):
        if exp.get(e) not in ETAPA_DE or estado != "FINISHED":
            continue
        t = dict(con.execute("select key, value from tags where run_uuid=?", (run,)))
        p = dict(con.execute("select key, value from params where run_uuid=?", (run,)))
        m = dict(con.execute("select key, value from latest_metrics where run_uuid=?", (run,)))
        if t.get("alternativa") == "prueba_fuente":
            continue  # prueba de fuente (medir_fuente.py): no es una corrida de entrenamiento, se informa aparte
        etapa = ETAPA_DE[exp[e]]
        aucs = [m.get(f"auc/{h}") for h in HALLAZGOS_INFORMADOS]
        valor = {0: m.get("val_balanced_acc"), 1: m.get("auc"),
                 2: statistics.fmean(aucs) if all(a is not None for a in aucs) else None}[etapa]
        filas.append({
            "fecha": datetime.datetime.fromtimestamp(inicio / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "etapa": etapa, "corrida": t.get("mlflow.runName", ""), "alternativa": t.get("alternativa", ""),
            "cabezas": t.get("cabezas", ""), "receta": t.get("receta", ""), "ponderacion": t.get("ponderacion", ""),
            "variante": t.get("variante", ""), "candidato": t.get("candidato", ""), "semilla": p.get("semilla", ""),
            "epocas": p.get("epocas", ""), "datos": t.get("datos", ""), "n": int(m["n"]) if m.get("n") is not None else "",
            "metrica": METRICA[etapa], "valor": valor, "auc": m.get("auc"), "auc_ic95_inf": m.get("auc_ic95_inf"),
            "auc_ic95_sup": m.get("auc_ic95_sup"), "val_balanced_acc": m.get("val_balanced_acc"),
            "val_sensibilidad": m.get("val_sensibilidad"), "val_especificidad": m.get("val_especificidad"),
            "val_ece": m.get("val_ece"), "mejor_epoca": int(m["mejor_epoca"]) if m.get("mejor_epoca") is not None else "",
            "grupo_semillas": t.get("grupo_semillas", ""), "huella_particion": t.get("huella_particion", ""),
            "regla_decision": t.get("regla_decision", ""), "commit": t.get("commit", ""), "humo": t.get("humo", ""),
        })
    versiones = []
    for nombre, version, creada in con.execute("select name, version, creation_time from model_versions order by name, version"):
        t = dict(con.execute("select key, value from model_version_tags where name=? and version=?", (nombre, version)))
        alias = [a for (a,) in con.execute("select alias from registered_model_aliases where name=? and version=?", (nombre, version))]
        versiones.append({"modelo": nombre, "version": version,
                          "creada": datetime.datetime.fromtimestamp(creada / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
                          "corrida_origen": t.get("corrida_origen", ""), "alias": ",".join(alias), "puntaje": t.get("puntaje", ""),
                          "aprobada": "si" if t.get("aprobado_por") else "", "motivo_promocion": t.get("motivo_promocion", "")})
    con.close()
    return filas, versiones


def resumir(filas):
    """Media y desvio (muestral) por grupo de semillas. Las corridas de humo y las que no tienen valor no entran."""
    grupos = {}
    for f in filas:
        if f["humo"] or f["valor"] is None:
            continue
        grupos.setdefault((f["etapa"], f["grupo_semillas"]), []).append(f)
    salida = []
    for (etapa, grupo), fs in grupos.items():
        por_semilla = {f["semilla"]: f for f in fs}  # una corrida repetida con la misma semilla cuenta una vez (la ultima)
        vs = [f["valor"] for f in por_semilla.values()]
        f0 = fs[0]
        salida.append({"etapa": etapa, "corrida": f0["corrida"], "alternativa": f0["alternativa"], "cabezas": f0["cabezas"],
                       "receta": f0["receta"], "ponderacion": f0["ponderacion"], "variante": f0["variante"],
                       "candidato": f0["candidato"], "epocas": f0["epocas"], "datos": f0["datos"],
                       "semillas": ",".join(sorted(s for s in por_semilla if s)) or "-", "metrica": f0["metrica"],
                       "media": statistics.fmean(vs), "desvio": statistics.stdev(vs) if len(vs) >= 2 else None,
                       "primera": min(f["fecha"] for f in fs), "grupo_semillas": grupo, "commit": f0["commit"]})
    return sorted(salida, key=lambda g: (g["etapa"], g["primera"]))


def n4(x):
    return "" if x is None or x == "" else f"{float(x):.4f}".replace(".", ",")


def tabla_md(encabezado, filas):
    lineas = ["| " + " | ".join(encabezado) + " |", "|" + "---|" * len(encabezado)]
    lineas += ["| " + " | ".join(str(c) for c in f) + " |" for f in filas]
    return "\n".join(lineas)


def escribir(filas, versiones, salida, origen):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    with open(salida / "corridas_mlflow.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNAS, lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    resumen = resumir(filas)
    humo = sum(1 for f in filas if f["humo"])
    partes = [
        "# Resultados por corrida, exportados del registro de mediciones",
        "",
        f"Origen: `{origen}`. Generado con `scripts/exportar_resultados_mlflow.py`; no se edita a mano.",
        "",
        f"Corridas de medicion terminadas: {len(filas)} ({humo} de humo, de 1 epoca, que no se promedian). "
        "Metrica por etapa, la de la regla de decision: Etapa 0, exactitud balanceada; Etapa 1, AUC; Etapa 2, AUC macro de los "
        f"hallazgos informados ({', '.join(HALLAZGOS_INFORMADOS)}). Las horas estan en UTC. El desvio es el muestral entre semillas. "
        "La tabla completa, con intervalos de confianza y demas metricas, esta en `corridas_mlflow.csv`.",
        "",
        "## Resumen por configuracion",
        "",
        tabla_md(["Etapa", "Corrida", "Alternativa", "Cabezas", "Receta", "Ponderacion", "Variante / candidato", "Epocas", "Datos",
                  "Semillas", "Metrica", "Media", "Desvio", "Primera corrida (UTC)", "Grupo", "Commit"],
                 [[g["etapa"], g["corrida"], g["alternativa"], g["cabezas"], g["receta"], g["ponderacion"],
                   g["variante"] or g["candidato"] or "-", g["epocas"] or "-", g["datos"], g["semillas"], g["metrica"], n4(g["media"]),
                   n4(g["desvio"]) or "sin repeticion", g["primera"], g["grupo_semillas"], g["commit"]] for g in resumen]),
        "",
        "## Corridas, una por fila",
        "",
        tabla_md(["Fecha (UTC)", "Etapa", "Corrida", "Semilla", "Epocas", "n", "Valor", "AUC", "IC95 inf.", "IC95 sup.", "Grupo",
                  "Commit", "Humo"],
                 [[f["fecha"], f["etapa"], f["corrida"], f["semilla"] or "-", f["epocas"] or "-", f["n"], n4(f["valor"]), n4(f["auc"]),
                   n4(f["auc_ic95_inf"]), n4(f["auc_ic95_sup"]), f["grupo_semillas"], f["commit"], f["humo"]] for f in filas]),
        "",
        "## Versiones en el registro de modelos",
        "",
        tabla_md(["Modelo", "Version", "Creada (UTC)", "Corrida de origen", "Alias", "Puntaje", "Aprobada por una persona", "Motivo"],
                 [[v["modelo"], v["version"], v["creada"], v["corrida_origen"], v["alias"] or "-", v["puntaje"], v["aprobada"] or "-",
                   v["motivo_promocion"] or "-"] for v in versiones]),
        "",
    ]
    with open(salida / "corridas_mlflow.md", "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(partes))
    return resumen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--origen", default=None, help="como nombrar el origen en el informe (por defecto, el nombre del archivo)")
    a = ap.parse_args(argv)
    filas, versiones = leer(a.db)
    resumen = escribir(filas, versiones, a.salida, a.origen or Path(a.db).name)
    print(f"{len(filas)} corridas, {len(resumen)} configuraciones, {len(versiones)} versiones -> {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
