"""Compuertas G1 a G10 de la promocion de un modelo (specs/010, FR-012 y FR-013). SOLO INFORMA: no promueve nada.

`python -m harness promocion --corrida ID --db RUTA [--evidencia JSON] [--salida DIR]` lee el registro de MLflow (G1, G2, G3,
G4, G6, G10), completa con un archivo de evidencia medida aparte (G5, G7, G8, G9: control de fuente, paridad ONNX, latencia
y felinos) y escribe `promocion.json`. La evidencia que falta es `sin_verificacion`, nunca `ok`: no hay promovible sin las
compuertas G1 a G9 en verde. Mover el alias `champion` es una orden aparte con aprobacion humana (src/registro_modelos.py).
"""
import json
from pathlib import Path

from harness import Resultado

RAIZ = Path(__file__).resolve().parent.parent
VERIFICACION = "promocion"
COMPUERTAS = (("G1", "Balanced accuracy en la validacion UNNE"), ("G2", "Misma huella de particion que la linea base"),
              ("G3", "Pacientes compartidos entre entrenamiento y validacion"), ("G4", "Frente a la linea base con 3 semillas"),
              ("G5", "Control de fuente"), ("G6", "Registro sin identificadores"), ("G7", "Paridad PyTorch / ONNX"),
              ("G8", "Latencia de punta a punta en CPU"), ("G9", "Felinos reportados aparte"), ("G10", "Calibracion (ECE), informada"))


def _protocolo():
    from src.decision import cargar_protocolo

    return cargar_protocolo()


def evaluar_compuertas(c, protocolo=None):
    """`c`: evidencia (ver tests/test_unico_promocion.py). Devuelve {"compuertas": [...], "promovible": "si"|"no", "motivos": [...]}."""
    p = (protocolo or _protocolo())["promocion"]
    minimo, lat_max, atol = float(p["etapa0_balanced_accuracy_minima"]), float(p["latencia_maxima_s"]), float(p["paridad_onnx_atol"])
    res = {}

    def poner(g, ok, msg, falta=False):
        res[g] = ("sin_verificacion" if falta else "ok" if ok else "falla", msg)

    ba = c.get("balanced_accuracy")
    minimo_txt = f"{minimo:.2f}".replace(".", ",")
    poner("G1", ba is not None and ba >= minimo, "sin evidencia" if ba is None else f"balanced accuracy {ba:.4f} (minimo {minimo_txt})", ba is None)
    h, hb = c.get("huella_particion"), c.get("huella_linea_base")
    poner("G2", h is not None and h == hb, "sin evidencia" if h is None or hb is None else ("igual" if h == hb else "huella distinta de la linea base"), h is None or hb is None)
    n = c.get("pacientes_compartidos")
    poner("G3", n == 0, "sin evidencia" if n is None else f"{n} paciente(s) compartido(s)", n is None)
    cl = c.get("clasificacion_vs_base")
    poner("G4", cl in ("mejor", "no_peor"), "sin evidencia (linea base insuficiente o ausente)" if cl is None else f"frente a la linea base: {cl}", cl is None)
    cf = c.get("control_fuente")
    if cf is None:
        poner("G5", False, "sin evidencia", True)
    else:
        supera, baja = cf["modelo"] > cf["solo_fuente"], bool(cf.get("unne_baja"))
        poner("G5", supera and not baja, f"modelo {cf['modelo']:.4f} frente a solo-fuente {cf['solo_fuente']:.4f}; UNNE {'baja' if baja else 'no baja'}")
    rl = c.get("registro_limpio")
    poner("G6", rl is True, "sin evidencia" if rl is None else ("harness seguimiento en verde" if rl else "el registro tiene fallas"), rl is None)
    pa = c.get("paridad")
    if pa is None:
        poner("G7", False, "sin evidencia", True)
    else:
        poner("G7", pa["max_dif"] <= atol and pa["decision_identica"], f"diferencia maxima {pa['max_dif']:.4f} (tolerancia {atol}); decision identica: {pa['decision_identica']}")
    la = c.get("latencia_s")
    poner("G8", la is not None and la <= lat_max, "sin evidencia" if la is None else f"{la:.2f} s por imagen (maximo {lat_max} s)", la is None)
    fe = c.get("felinos")
    poner("G9", bool(fe and fe.get("informe")), "sin evidencia" if fe is None else ("informe presente, " + f"{fe.get('excluidos')} excluidos") if fe.get("informe") else "falta el informe de felinos", fe is None)
    e = c.get("ece")
    res["G10"] = ("sin_verificacion", "sin evidencia") if e is None else ("ok", f"ECE {e:.2f} (informado; no bloquea)")
    nombres = dict(COMPUERTAS)
    compuertas = [{"id": g, "nombre": nombres[g], "estado": res[g][0], "mensaje": res[g][1]} for g, _ in COMPUERTAS]
    motivos = [f"{x['id']} {x['nombre']}: {x['mensaje']}" for x in compuertas if x["id"] != "G10" and x["estado"] != "ok"]
    return {"compuertas": compuertas, "promovible": "no" if motivos else "si", "motivos": motivos}


def reunir_evidencia(db, run_id):
    """G1, G2, G3, G4, G6 y G10 desde el registro de MLflow, para una corrida de Etapa 0 (o la etapa que sea, en G4)."""
    import mlflow

    from harness import seguimiento
    from src.decision import METRICA_POR_ETAPA, clasificar, linea_base
    from src.seguimiento import EXPERIMENTOS

    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    cliente = mlflow.MlflowClient()
    r = cliente.get_run(run_id)
    etapa = next((e for e, n in EXPERIMENTOS.items() if cliente.get_experiment(r.info.experiment_id).name == n), None)
    m, t, p = r.data.metrics, r.data.tags, r.data.params
    ev = {"huella_particion": t.get("huella_particion"), "ece": m.get("val_ece"),
          "pacientes_compartidos": int(float(p["grupos_compartidos"])) if "grupos_compartidos" in p else None}
    if etapa == 0:
        ev["balanced_accuracy"] = m.get("val_balanced_acc")
    if etapa is not None:
        base = linea_base(db, etapa)
        ev["huella_linea_base"] = base.get("huella")
        metrica = METRICA_POR_ETAPA[etapa]
        if base["suficiente"] and metrica in m:
            ev["clasificacion_vs_base"] = clasificar(m[metrica], base)
    fallas = [x for x in seguimiento.validar_todo(db) if x.estado == "falla"]
    ev["registro_limpio"] = not fallas
    return ev


def verificar(db, run_id, evidencia=None, salida=None):
    """(codigo, ruta de promocion.json). codigo: 0 promovible, 1 no promovible. Pone la etiqueta `promovible` si hay corrida."""
    ev = reunir_evidencia(db, run_id) if db and run_id else {}
    if evidencia:
        ev.update(json.loads(Path(evidencia).read_text(encoding="utf-8")))
    r = evaluar_compuertas(ev)
    carpeta = Path(salida) if salida else (Path(db).resolve().parent / "promocion" / str(run_id)[:8] if db and run_id else Path("promocion"))
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "promocion.json"
    ruta.write_text(json.dumps({**r, "corrida": run_id}, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    if db and run_id:
        try:
            import mlflow

            mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
            mlflow.MlflowClient().set_tag(run_id, "promovible", r["promovible"])
        except Exception:  # noqa: BLE001 - la etiqueta es informativa
            pass
    return (0 if r["promovible"] == "si" else 1), ruta


def resultados(db, run_id, evidencia=None, salida=None):
    """Lista de `Resultado` del harness (una por compuerta) y la ruta del informe."""
    codigo, ruta = verificar(db, run_id, evidencia, salida)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    out = [Resultado(VERIFICACION, "ok" if g["estado"] == "ok" else "falla" if g["estado"] == "falla" else "sin_verificacion",
                     ubicacion=g["id"], mensaje=f"{g['nombre']}: {g['mensaje']}") for g in datos["compuertas"]]
    out.append(Resultado(VERIFICACION, "ok" if codigo == 0 else "falla", ubicacion="promovible",
                         mensaje=f"promovible={datos['promovible']} (informe: {ruta}). Esta verificacion no promueve nada."))
    return out
