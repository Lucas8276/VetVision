"""Tablas de evaluacion del modelo unico (specs/010, FR-022, research D10 y D11). Sin torch.

Cada tabla mide una pregunta distinta y NUNCA se promedian entre si:
  T1  oficial   validacion UNNE (perros, pacientes no vistos): balanced accuracy, AUC con IC95 por pacientes,
                sensibilidad, especificidad y ECE. Es la unica que decide la Etapa 0.
  T2  aceptacion tórax de la validacion de VetXRay, por fuente: fraccion aceptada como TORAX (condicion, FR-031).
  T3  triaje     validacion VetXRay: AUC con IC95 y por fuente.
  T4  hallazgos  validacion VetXRay: AUC por hallazgo con IC95 y macro.
  T5  externa    UNNE con veredicto (98 pacientes): AUC exploratoria; el archivo de etiquetas solo se lee aca.
La mejor epoca se elige con el AJUSTE (`seleccionar_epoca`), nunca con estas tablas.
"""
import math

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score, roc_auc_score

from src.manifiesto import COLUMNAS_HALLAZGO, HALLAZGOS, HALLAZGOS_EXCLUIDOS, HALLAZGOS_INFORMADOS

NAN = float("nan")


def wilson(k, n, z=1.96):
    """Intervalo de Wilson al 95 % para una proporcion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def ic95_auc(y, p, grupos, B=300, seed=0):
    """(AUC, inf, sup) remuestreando PACIENTES. NaN si hay una sola clase."""
    y, p, grupos = np.asarray(y), np.asarray(p), np.asarray(grupos)
    if len(np.unique(y)) < 2:
        return NAN, NAN, NAN
    auc = float(roc_auc_score(y, p))
    indices = pd.Series(np.arange(len(y))).groupby(grupos).apply(lambda s: s.to_numpy()).to_dict()
    claves = list(indices)
    rng = np.random.default_rng(seed)
    muestras = []
    for _ in range(B):
        idx = np.concatenate([indices[claves[i]] for i in rng.integers(0, len(claves), len(claves))])
        if len(np.unique(y[idx])) == 2:
            muestras.append(roc_auc_score(y[idx], p[idx]))
    if not muestras:
        return auc, NAN, NAN
    return auc, float(np.percentile(muestras, 2.5)), float(np.percentile(muestras, 97.5))


def ece(confianza, acierto, bins=10):
    """Error de calibracion esperado: promedio ponderado de |acierto - confianza| por tramo de confianza."""
    confianza, acierto = np.asarray(confianza, dtype=float), np.asarray(acierto, dtype=float)
    if not len(confianza):
        return NAN
    bordes = np.linspace(0.5, 1.0, bins + 1)
    total = 0.0
    for i in range(bins):
        m = (confianza > bordes[i]) & (confianza <= bordes[i + 1]) if i else (confianza >= bordes[i]) & (confianza <= bordes[i + 1])
        if m.any():
            total += m.mean() * abs(acierto[m].mean() - confianza[m].mean())
    return float(total)


def tabla_t1(sub, p):
    """`sub`: filas de la validacion UNNE con `y_region` y `grupo`; `p`: probabilidad de TORAX."""
    y, p = sub["y_region"].to_numpy().astype(int), np.asarray(p)
    pred = (p >= 0.5).astype(int)
    auc, inf, sup = ic95_auc(y, p, sub["grupo"].to_numpy())
    conf = np.where(pred == 1, p, 1 - p)
    return {"n": int(len(y)), "n_pacientes": int(sub["grupo"].nunique()),
            "balanced_accuracy": float(balanced_accuracy_score(y, pred)) if len(np.unique(y)) == 2 else NAN,
            "auc": auc, "auc_ic95_inf": inf, "auc_ic95_sup": sup,
            "sensibilidad": float((pred[y == 1] == 1).mean()) if (y == 1).any() else NAN,
            "especificidad": float((pred[y == 0] == 0).mean()) if (y == 0).any() else NAN,
            "ece": ece(conf, (pred == y).astype(int))}


def tabla_t2(sub, p):
    """`sub`: placas de tórax de la validacion de VetXRay con `fuente`; `p`: probabilidad de TORAX (todas son tórax)."""
    p = np.asarray(p)
    salida = {}
    for fuente in sorted(sub["fuente"].unique()):
        m = (sub["fuente"] == fuente).to_numpy()
        k, n = int((p[m] >= 0.5).sum()), int(m.sum())
        lo, hi = wilson(k, n)
        salida[fuente] = {"n": n, "aceptacion": k / n if n else NAN, "ic95_inf": lo, "ic95_sup": hi}
    return salida


def tabla_t3(sub, p):
    y, p = sub["y_triaje"].to_numpy().astype(int), np.asarray(p)
    auc, inf, sup = ic95_auc(y, p, sub["grupo"].to_numpy())
    por_fuente = {}
    for fuente in sorted(sub["fuente"].unique()):
        m = (sub["fuente"] == fuente).to_numpy()
        a, i, s = ic95_auc(y[m], p[m], sub["grupo"].to_numpy()[m])
        por_fuente[fuente] = {"n": int(m.sum()), "auc": a, "auc_ic95_inf": i, "auc_ic95_sup": s}
    return {"n": int(len(y)), "auc": auc, "auc_ic95_inf": inf, "auc_ic95_sup": sup, "por_fuente": por_fuente}


def tabla_t4(sub, P):
    Y = sub[list(COLUMNAS_HALLAZGO)].to_numpy().astype(int)
    P = np.asarray(P)
    por = {}
    for j, h in enumerate(HALLAZGOS):
        a, i, s = ic95_auc(Y[:, j], P[:, j], sub["grupo"].to_numpy())
        por[h] = {"auc": a, "auc_ic95_inf": i, "auc_ic95_sup": s, "positivos": int(Y[:, j].sum()), "informado": h in HALLAZGOS_INFORMADOS}
    # Protocolo v2: el macro cuenta solo los hallazgos informados (sin `mass`); el AUC de los excluidos queda a la vista, marcado.
    validos = [por[h]["auc"] for h in HALLAZGOS_INFORMADOS if por[h]["auc"] == por[h]["auc"]]
    return {"n": int(len(Y)), "por_hallazgo": por, "auc_macro": float(np.mean(validos)) if validos else NAN,
            "hallazgos_excluidos": list(HALLAZGOS_EXCLUIDOS)}


def leer_etiquetas_externas(ruta):
    """Veredictos sano / no sano de la UNNE (CSV anonimo: stem, grupo, y_nosano). SOLO la evaluacion lo lee (FR-027)."""
    return pd.read_csv(ruta, dtype={"stem": str, "grupo": str})


def tabla_t5(p, y_nosano, grupos):
    auc, inf, sup = ic95_auc(y_nosano, p, grupos)
    return {"n": int(len(y_nosano)), "n_pacientes": int(len(set(grupos))), "auc": auc, "auc_ic95_inf": inf, "auc_ic95_sup": sup,
            "exploratoria": True}


def seleccionar_epoca(historial):
    """Epoca (1-based) con el mejor `puntaje_ajuste`; en un empate, la primera. None si ninguna tiene puntaje valido.
    No recibe nada de la validacion oficial: es lo que garantiza que no decida ella (FR-029)."""
    mejor, mejor_epoca = -math.inf, None
    for h in historial:
        v = h.get("puntaje_ajuste")
        if v is not None and v == v and v > mejor:
            mejor, mejor_epoca = v, h["epoca"]
    return mejor_epoca
