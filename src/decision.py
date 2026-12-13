"""Linea base y regla de decision de la spec 010 (research D13). Solo LEE el registro de MLflow y el protocolo.

`linea_base(db, etapa)`: media, desvio, semillas y huella del grupo `alternativa=linea_base` de una etapa. Si hay menos de 3
semillas terminadas o las huellas de particion difieren, la linea base es INSUFICIENTE y toda comparacion contra ella se
rechaza (`ErrorLineaBase`). Una semilla fallida se informa como fallida: no se promedia ni se oculta. Un grupo de una sola
semilla se informa "sin repeticion": no se inventa un desvio.

CLI: python -m src.decision linea-base --db <mlflow.db>
"""
import argparse
import statistics
import sys
from pathlib import Path

from src.manifiesto import HALLAZGOS_INFORMADOS
from src.seguimiento import EXPERIMENTOS, _leer_corridas

RAIZ = Path(__file__).resolve().parent.parent
PROTOCOLO = RAIZ / "specs" / "010-modelo-unico-tres-salidas" / "contracts" / "protocolo.yaml"
# Etapa 2 (protocolo v2, 2026-12-08): AUC macro de los 5 hallazgos informados, calculado desde las metricas `auc/<hallazgo>` de cada
# corrida. La metrica `auc` que registro el entrenamiento es el macro de los 6 (con `mass`) y ya no se usa para decidir.
AUC_MACRO_INFORMADOS = "auc_macro_informados"
METRICA_POR_ETAPA = {0: "val_balanced_acc", 1: "auc", 2: AUC_MACRO_INFORMADOS}
SEMILLAS_MINIMAS = 3


class ErrorLineaBase(Exception):
    """La linea base no es suficiente (menos de 3 semillas, particiones distintas o ausente) para comparar contra ella."""


def cargar_protocolo(ruta=None):
    import yaml

    return yaml.safe_load(Path(ruta or PROTOCOLO).read_text(encoding="utf-8"))


def etiqueta_regla_decision(ruta=None):
    """`<version>:<12 hex>` (hoy `v2:...`) con el hash del protocolo si esta CONGELADO; `None` si no (no se etiqueta con un archivo que aun puede cambiar).
    El hash no cuenta los CR de fin de linea: el mismo archivo da la misma etiqueta en Windows y en Colab."""
    import hashlib

    ruta = Path(ruta or PROTOCOLO)
    crudo = ruta.read_bytes().replace(bytes([13, 10]), bytes([10]))
    p = cargar_protocolo(ruta)
    if p.get("estado") != "congelado":
        return None
    return f"{p['regla_decision']['version']}:{hashlib.sha256(crudo).hexdigest()[:12]}"


def umbral(desvio, protocolo=None):
    """max(1 desvio; piso) de la regla de decision. Sin desvio (una sola semilla) solo vale el piso."""
    piso = float((protocolo or cargar_protocolo())["regla_decision"]["piso_desvio"])
    return max(desvio or 0.0, piso)


def clasificar(media, base, protocolo=None):
    """'mejor' | 'no_peor' | 'peor' frente a una linea base SUFICIENTE (si no lo es, ErrorLineaBase)."""
    if not base.get("suficiente"):
        raise ErrorLineaBase(base.get("aviso") or "linea base insuficiente")
    u = umbral(base["desvio"], protocolo)
    if media > base["media"] + u:
        return "mejor"
    if media >= base["media"] - u:
        return "no_peor"
    return "peor"


def valor_metrica(corrida, metrica):
    """Valor de `metrica` en una corrida, o None si no lo tiene. El AUC macro informado exige el AUC de CADA hallazgo informado."""
    m = corrida.data.metrics
    if metrica != AUC_MACRO_INFORMADOS:
        return m.get(metrica)
    aucs = [m.get(f"auc/{h}") for h in HALLAZGOS_INFORMADOS]
    if any(a is None or a != a for a in aucs):
        return None
    return statistics.fmean(aucs)


def estadisticas(grupo, metrica):
    """Media, desvio, semillas, huella y avisos de un grupo de corridas de una misma configuracion (semillas distintas)."""
    ok = sorted((r for r in grupo if r.data.tags.get("estado_medicion") == "terminada" and valor_metrica(r, metrica) is not None),
                key=lambda r: r.data.params.get("semilla", ""))
    fallidas = [r for r in grupo if r.data.tags.get("estado_medicion") == "fallida"]
    huellas = sorted({r.data.tags.get("huella_particion", "desconocida") for r in ok})
    valores = [valor_metrica(r, metrica) for r in ok]
    avisos = []
    if fallidas:
        avisos.append(f"{len(fallidas)} semilla(s) fallida(s) (no se promedian): {','.join(r.data.params.get('semilla', '?') for r in fallidas)}")
    suficiente = True
    if len(huellas) > 1:
        suficiente = False
        avisos.append("linea base insuficiente: las semillas tienen particiones distintas (no son comparables)")
    if len(ok) < SEMILLAS_MINIMAS:
        suficiente = False
        avisos.append("sin repeticion: una sola semilla terminada, no se conoce el ruido" if len(ok) == 1
                      else f"linea base insuficiente: {len(ok)} semilla(s) terminada(s) de {SEMILLAS_MINIMAS}")
    media = statistics.fmean(valores) if valores and len(huellas) <= 1 else None
    desvio = statistics.stdev(valores) if len(valores) >= 2 and len(huellas) <= 1 else None
    if not suficiente and not any("insuficiente" in a for a in avisos):
        avisos.append("linea base insuficiente")
    return {"n_terminadas": len(ok), "n_fallidas": len(fallidas), "semillas": [r.data.params.get("semilla", "?") for r in ok],
            "media": media, "desvio": desvio, "huella": huellas[0] if len(huellas) == 1 else None,
            "corridas": [r.info.run_id for r in ok], "suficiente": suficiente, "avisos": avisos}


def linea_base(db, etapa):
    """Resumen de la linea base de una etapa (dict). Nunca lanza por falta de datos: devuelve `suficiente=False` y un aviso."""
    metrica = METRICA_POR_ETAPA[etapa]
    vacio = {"etapa": etapa, "metrica": metrica, "n_terminadas": 0, "n_fallidas": 0, "semillas": [], "media": None, "desvio": None,
             "huella": None, "corridas": [], "suficiente": False, "aviso": "linea base insuficiente: no hay corridas registradas"}
    if not Path(db).exists():
        return vacio
    corridas, cliente = _leer_corridas(db)
    exp = {n: e for n, e in ((n, cliente.get_experiment_by_name(n)) for n in EXPERIMENTOS.values()) if e}
    id_exp = exp.get(EXPERIMENTOS[etapa])
    if id_exp is None:
        return vacio
    rs = [r for r in corridas if r.info.experiment_id == id_exp.experiment_id and r.data.tags.get("alternativa") == "linea_base"
          and r.data.tags.get("humo") != "si"]
    if not rs:
        return vacio
    grupos = {}
    for r in rs:
        grupos.setdefault(r.data.tags.get("grupo_semillas", "sin_grupo"), []).append(r)
    grupo = max(grupos.values(), key=lambda g: (sum(x.data.tags.get("estado_medicion") == "terminada" for x in g), max(x.info.start_time for x in g)))
    est = estadisticas(grupo, metrica)
    avisos = []
    if len(grupos) > 1:
        avisos.append(f"hay {len(grupos)} grupos de linea base; se usa el de mas semillas terminadas")
    avisos += est.pop("avisos")
    return {"etapa": etapa, "metrica": metrica, **est, "aviso": "; ".join(avisos) or None}


def _minimo_etapa0(protocolo):
    return float(protocolo["promocion"]["etapa0_balanced_accuracy_minima"])


def _evaluar_candidato(c, base, tam_c, protocolo):
    motivos, clasificacion, incompleto, firme = [], {}, False, False
    for e, st in sorted(c["etapas"].items()):
        b = base.get(e)
        if not b or not b.get("suficiente"):
            incompleto = True
            motivos.append(f"etapa {e}: falta la linea base suficiente (3 semillas y una sola particion)")
            continue
        if st["n_terminadas"] < SEMILLAS_MINIMAS or st["media"] is None:
            incompleto = True
            extra = f", {st['n_fallidas']} fallida(s) sin reemplazo" if st.get("n_fallidas") else ""
            motivos.append(f"etapa {e}: {st['n_terminadas']} semilla(s) terminada(s) de {SEMILLAS_MINIMAS}{extra}")
            continue
        clasificacion[e] = clasificar(st["media"], b, protocolo)
        if clasificacion[e] == "peor":
            firme = True
            motivos.append(f"etapa {e}: peor que la linea base ({st['media']:.4f} frente a {b['media']:.4f}, umbral {umbral(b['desvio'], protocolo):.4f})")
        if e == 0 and st["media"] < _minimo_etapa0(protocolo):
            firme = True
            motivos.append(f"etapa 0: {st['media']:.4f} no llega al umbral de promocion {_minimo_etapa0(protocolo):.2f}")
    if firme:
        veredicto = "no_adoptar"
    elif incompleto:
        veredicto = "inconcluso"
    elif c.get("tamano") is None or tam_c is None or c["tamano"] >= tam_c:
        veredicto = "no_adoptar"
        motivos.append(f"no mejora el tamano exportado (candidato {c.get('tamano')}, modelos separados {tam_c}); la latencia se mide al promover (G8)")
    else:
        veredicto = "adoptar"
    return {"nombre": c["nombre"], "alternativa": c.get("alternativa"), "clasificacion": clasificacion, "veredicto": veredicto, "motivos": motivos}


def _peor_que(c, o):
    """True si `c` queda 'peor' que `o` en alguna etapa que ambos cubren (usa el desvio de `o`)."""
    for e, st in c["etapas"].items():
        if e in o["etapas"] and clasificar(st["media"], {"suficiente": True, "media": o["etapas"][e]["media"],
                                                         "desvio": o["etapas"][e]["desvio"]}) == "peor":
            return True
    return False


def decidir(datos, protocolo=None):
    """Aplica la regla fijada de antemano (D13) a los candidatos. `datos`: {"base": {etapa: linea_base}, "tamano_c": bytes|None,
    "candidatos": [{nombre, alternativa, etapas: {etapa: estadisticas}, tamano}]}. Devuelve veredicto, elegida y motivos."""
    protocolo = protocolo or cargar_protocolo()
    evaluados = [_evaluar_candidato(c, datos["base"], datos.get("tamano_c"), protocolo) for c in datos["candidatos"]]
    por_nombre = {c["nombre"]: c for c in datos["candidatos"]}
    adoptables = [e for e in evaluados if e["veredicto"] == "adoptar"]
    if adoptables:
        orden = sorted(adoptables, key=lambda e: por_nombre[e["nombre"]]["tamano"])
        ganadora = next((e for e in orden if not any(_peor_que(por_nombre[e["nombre"]], por_nombre[o["nombre"]])
                                                     for o in adoptables if o is not e)), orden[0])
        return {"candidatos": evaluados, "elegida": ganadora["nombre"], "veredicto": "adoptar",
                "motivo_global": f"{ganadora['nombre']}: ninguna etapa peor, compuertas pasadas y menor tamano entre las adoptables"}
    if any(e["veredicto"] == "inconcluso" for e in evaluados):
        return {"candidatos": evaluados, "elegida": None, "veredicto": "inconcluso",
                "motivo_global": "faltan semillas o la linea base de 3 semillas: no se puede decidir todavia"}
    return {"candidatos": evaluados, "elegida": "c", "veredicto": "no_adoptar",
            "motivo_global": "ninguna alternativa supera a (c): se mantienen los modelos separados (resultado valido, no un fracaso)"}


def _celda(st):
    if not st or st.get("media") is None:
        return "-"
    d = "" if st.get("desvio") is None else f" ± {st['desvio']:.4f}"
    ids = ",".join(i[:8] for i in st.get("corridas", []))
    return f"{st['media']:.4f}{d} (n={st['n_terminadas']}; {ids})"


def tabla_markdown(resultado, datos):
    """Tabla de decision en Markdown: cada cifra cita las corridas (ids) de las que sale. Sin identificadores de pacientes."""
    L = ["# Tabla de decision (spec 010)", "", "Regla fijada de antemano (`contracts/protocolo.yaml`, D13): una diferencia menor que "
         "max(desvio; piso) no cuenta como mejora ni como empeoramiento. Cada cifra es media ± desvio entre semillas (n; ids de corrida).", "",
         "## Linea base (modelos separados, alternativa c)", "", "| Etapa | Metrica | Media ± desvio |", "|---|---|---|"]
    for e, b in sorted(datos["base"].items()):
        L.append(f"| {e} | {METRICA_POR_ETAPA[e]} | {_celda(b)} |")
    L += ["", "## Candidatos", "", "| Candidato | Etapa 0 | Etapa 1 | Etapa 2 | Frente a la base | Tamano (bytes) | Veredicto |", "|---|---|---|---|---|---|---|"]
    por = {c["nombre"]: c for c in datos["candidatos"]}
    for e in resultado["candidatos"]:
        c = por[e["nombre"]]
        cl = ", ".join(f"E{k}: {v}" for k, v in sorted(e["clasificacion"].items())) or "-"
        L.append(f"| {e['nombre']} | {_celda(c['etapas'].get(0))} | {_celda(c['etapas'].get(1))} | {_celda(c['etapas'].get(2))} | {cl} | "
                 f"{c.get('tamano') if c.get('tamano') is not None else '-'} | {e['veredicto']} |")
    L += ["", "## Motivos", ""]
    for e in resultado["candidatos"]:
        for m in e["motivos"] or ["sin observaciones"]:
            L.append(f"- **{e['nombre']}**: {m}")
    L += ["", f"## Veredicto: **{resultado['veredicto']}** (elegida: {resultado['elegida'] or 'ninguna todavia'})", "", resultado["motivo_global"], ""]
    return "\n".join(L)


def _tamanos(db):
    """{(modelo, alternativa, receta, ponderacion, candidato): tamano mediano en bytes} de las versiones registradas (candidato "" si no lleva)."""
    import statistics as st

    from src.registro_modelos import MODELOS, _cliente

    try:
        cliente, _ = _cliente(db)
        acum = {}
        for m in MODELOS:
            for v in cliente.search_model_versions(f"name = '{m}'"):
                t = v.tags
                if t.get("tamano_onnx_bytes", "").isdigit():
                    acum.setdefault((m, t.get("alternativa"), t.get("receta"), t.get("ponderacion"), t.get("candidato", "")), []).append(int(t["tamano_onnx_bytes"]))
        return {k: int(st.median(v)) for k, v in acum.items()}
    except Exception:  # noqa: BLE001 - sin registro de versiones no hay tamanos: la decision lo trata como "no mejora"
        return {}


def recolectar(db):
    """Arma los `datos` de `decidir` desde el registro (corridas de las alternativas a y b, linea base y tamanos)."""
    base = {e: linea_base(db, e) for e in (0, 1, 2)}
    tam = _tamanos(db)
    tam_c = None
    partes = [next((v for k, v in tam.items() if k[0] == f"vetvision-etapa{e}" and k[1] == "linea_base"), None) for e in (0, 1, 2)]
    if all(p is not None for p in partes):
        tam_c = sum(partes)
    candidatos = {}
    if Path(db).exists():
        corridas, cliente = _leer_corridas(db)
        nombres = {e.experiment_id: n for n, e in ((n, cliente.get_experiment_by_name(n)) for n in EXPERIMENTOS.values()) if e}
        etapa_de = {v: k for k, v in EXPERIMENTOS.items()}
        for r in corridas:
            t = r.data.tags
            if t.get("humo") == "si" or t.get("variante") or t.get("alternativa") not in ("a", "b"):   # exploracion: fuera (FR-036)
                continue
            clave = (t["alternativa"], t.get("receta", "?"), t.get("ponderacion", "?"), t.get("candidato", ""))
            etapa = etapa_de[nombres[r.info.experiment_id]]
            candidatos.setdefault(clave, {}).setdefault(etapa, []).append(r)
    lista = []
    for (alt, receta, pond, cand), por_etapa in sorted(candidatos.items()):
        lista.append({"nombre": f"{alt}_{receta}_{pond}" + (f"_{cand}" if cand else ""), "alternativa": alt,
                      "etapas": {e: estadisticas(rs, METRICA_POR_ETAPA[e]) for e, rs in sorted(por_etapa.items())},
                      "tamano": tam.get(("vetvision-unico", alt, receta, pond, cand))})
    return {"base": base, "tamano_c": tam_c, "candidatos": lista}


def imprimir_linea_base(db, salida=print):
    todo = [linea_base(db, e) for e in (0, 1, 2)]
    for b in todo:
        est = "SUFICIENTE" if b["suficiente"] else "INSUFICIENTE"
        media = "-" if b["media"] is None else f"{b['media']:.4f}"
        desvio = "-" if b["desvio"] is None else f"{b['desvio']:.4f}"
        salida(f"Etapa {b['etapa']} ({b['metrica']}): {est}  semillas={b['n_terminadas']}  media={media}  desvio={desvio}  huella={b['huella'] or '-'}"
               + (f"  [{b['aviso']}]" if b["aviso"] else ""))
    return todo


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m src.decision", description="Linea base y decision (spec 010)")
    sub = ap.add_subparsers(dest="comando", required=True)
    lb = sub.add_parser("linea-base")
    lb.add_argument("--db", required=True)
    tb = sub.add_parser("tabla")
    tb.add_argument("--db", required=True)
    tb.add_argument("--salida", default="")
    a = ap.parse_args(argv)
    if a.comando == "tabla":
        datos = recolectar(a.db)
        resultado = decidir(datos)
        texto = tabla_markdown(resultado, datos)
        if a.salida:
            Path(a.salida).write_text(texto, encoding="utf-8", newline="\n")
        print(texto)
        return {"adoptar": 0, "no_adoptar": 0, "inconcluso": 1}[resultado["veredicto"]]
    todo = imprimir_linea_base(a.db)
    return 0 if all(b["suficiente"] for b in todo) else 1


if __name__ == "__main__":
    sys.exit(main())
