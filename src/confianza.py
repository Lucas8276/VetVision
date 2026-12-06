"""Confianza del modelo por fuente con las MISMAS imagenes en dos modelos (specs/010, FR-032, research D12). Sin torch.

La confianza es la probabilidad de la clase predicha (max(p, 1 - p)). Por grupo (UNNE torax, UNNE no torax, VetXRay
Fuji, VetXRay Carestream 8 bits) se informa la mediana y la fraccion por encima de 0,90 y de 0,70; en la UNNE, ademas, el
ECE (con etiqueta). Es INFORMATIVO: no lanza ni bloquea nada. Sirve para ver si el modelo mezclado sigue siendo tan
seguro como la Corrida 4 donde acierta y menos seguro donde no.
"""
import numpy as np

from src.evaluacion_unico import ece, wilson

UMBRALES = (0.90, 0.70)


def grupos_de_confianza(M):
    """Nombre de grupo por fila de un manifiesto: unne_torax / unne_no_torax / vx_fuji / vx_carestream8."""
    g = np.where(M["dataset"] == "unne", np.where(M["y_region"] == 1, "unne_torax", "unne_no_torax"), M["fuente"].astype(str))
    return g.astype(str)


def resumen_por_grupo(p_torax, grupos, y_region=None):
    """{grupo: {n, mediana_confianza, frac_conf_090, frac_conf_070, [ece, aciertos]}} para un modelo."""
    p = np.asarray(p_torax, dtype=float)
    conf = np.maximum(p, 1 - p)
    out = {}
    for g in sorted(set(grupos)):
        m = np.asarray(grupos) == g
        fila = {"n": int(m.sum()), "mediana_confianza": float(np.median(conf[m]))}
        for u in UMBRALES:
            k = int((conf[m] >= u).sum())
            lo, hi = wilson(k, int(m.sum()))
            fila[f"frac_conf_{int(u * 100):03d}"] = k / int(m.sum())
            fila[f"frac_conf_{int(u * 100):03d}_ic95"] = [lo, hi]
        if g.startswith("unne") and y_region is not None:
            y = np.asarray(y_region)[m].astype(int)
            pred = (p[m] >= 0.5).astype(int)
            fila["ece"] = ece(conf[m], (pred == y).astype(int))
            fila["acierto"] = float((pred == y).mean())
        else:
            fila["aceptacion_torax"] = float((p[m] >= 0.5).mean())          # todo VetXRay es torax
        out[g] = fila
    return out


def comparar(M, idx, modelos):
    """`modelos`: {nombre: funcion(idx) -> p_torax}. TODOS reciben exactamente el mismo `idx` (las mismas placas).
    Devuelve {nombre: resumen_por_grupo}. Un modelo que falla se informa con su error; el resto sigue."""
    idx = np.asarray(idx)
    sub = M.iloc[idx]
    grupos, y = grupos_de_confianza(sub), sub["y_region"].to_numpy()
    salida = {}
    for nombre, f in modelos.items():
        try:
            salida[nombre] = resumen_por_grupo(f(idx.copy()), grupos, y)
        except Exception as e:  # noqa: BLE001 - informativo: nunca bloquea
            salida[nombre] = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    return salida
