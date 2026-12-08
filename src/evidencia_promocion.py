"""Evidencia medida para las compuertas G5, G7, G8 y G9 de la promocion (specs/010, FR-012 a FR-014). Sin torch.

`harness/promocion.py` lee del registro las compuertas G1 a G4, G6 y G10; estas cuatro necesitan una medicion aparte, que
`scripts/medir_evidencia_promocion.py` escribe en `evidencia.json` con las funciones de este modulo. Nada de esto promueve.

Definiciones (fijadas el 2026-12-08, antes de medir ningun candidato; `docs/MLOPS.md` solo las enunciaba):
- G5, control de fuente: sobre TODA la validacion de la Etapa 0 (UNNE y VetXRay), `solo_fuente` es la balanced accuracy del
  mejor clasificador que solo mira de que fuente viene la placa (predice la clase mayoritaria de cada fuente, calculada
  sobre esas mismas placas: es la cota mas favorable al control). El modelo tiene que superarla. Ademas, dentro de la
  UNNE el modelo no puede quedar por debajo del modelo oficial (Corrida 4, mismas placas) en mas del margen de la regla
  de decision (`regla_decision.piso_desvio`).
- G7, paridad: diferencia maxima entre las salidas de PyTorch y las del ONNX, y la misma decision en todas las placas
  (clase de mayor valor en `region`; signo del logit, es decir umbral 0,5, en `triaje` y `hallazgos`).
- G8, latencia: percentil 95 del tiempo de punta a punta en CPU (leer el jpg, procesarlo e inferir), por imagen.
- G9, felinos: quedan fuera del alcance (FR-007); se informa cuantas placas se excluyeron por no ser de perro.
"""
import numpy as np


def balanced_accuracy(y, pred):
    y, pred = np.asarray(y).astype(int), np.asarray(pred).astype(int)
    partes = [float((pred[y == c] == c).mean()) for c in (0, 1) if (y == c).any()]
    return float(np.mean(partes))


def control_fuente(y, p_modelo, fuente, p_referencia_unne, margen):
    """Evidencia de G5. `y`, `p_modelo` y `fuente` cubren toda la validacion; `p_referencia_unne` son las probabilidades
    del modelo oficial para las filas con `fuente == "unne"`, en el mismo orden."""
    y, p, fuente = np.asarray(y).astype(int), np.asarray(p_modelo, dtype=float), np.asarray(fuente).astype(str)
    pred = (p >= 0.5).astype(int)
    solo = np.zeros_like(y)
    for f in sorted(set(fuente)):
        m = fuente == f
        solo[m] = int(y[m].mean() >= 0.5)
    u = fuente == "unne"
    ref = (np.asarray(p_referencia_unne, dtype=float) >= 0.5).astype(int)
    if len(ref) != int(u.sum()):
        raise ValueError("la referencia no tiene una probabilidad por placa de la UNNE")
    unne_modelo, unne_ref = balanced_accuracy(y[u], pred[u]), balanced_accuracy(y[u], ref)
    return {"modelo": balanced_accuracy(y, pred), "solo_fuente": balanced_accuracy(y, solo),
            "unne_modelo": unne_modelo, "unne_referencia": unne_ref, "margen": float(margen),
            "unne_baja": bool(unne_modelo < unne_ref - float(margen)),
            "n": int(len(y)), "n_por_fuente": {f: int((fuente == f).sum()) for f in sorted(set(fuente))}}


def paridad(salidas_pytorch, salidas_onnx):
    """Evidencia de G7. Los dos argumentos son {nombre de salida: matriz [N, k]} con las mismas placas y el mismo orden."""
    if set(salidas_pytorch) != set(salidas_onnx):
        raise ValueError("las salidas de PyTorch y del ONNX no tienen los mismos nombres")
    por_salida, identica = {}, True
    for nombre in sorted(salidas_pytorch):
        a, b = np.asarray(salidas_pytorch[nombre], dtype=np.float64), np.asarray(salidas_onnx[nombre], dtype=np.float64)
        if a.shape != b.shape:
            raise ValueError(f"la salida {nombre} tiene formas distintas: {a.shape} y {b.shape}")
        por_salida[nombre] = float(np.abs(a - b).max())
        if nombre == "region":
            identica &= bool((a.argmax(1) == b.argmax(1)).all())
        else:
            identica &= bool(((a > 0) == (b > 0)).all())
    n = int(len(next(iter(salidas_pytorch.values()))))
    return {"max_dif": max(por_salida.values()), "decision_identica": identica, "por_salida": por_salida, "n": n}


def latencia(tiempos_s):
    """Evidencia de G8: (percentil 95, detalle) de los tiempos por imagen."""
    t = np.asarray(tiempos_s, dtype=float)
    return float(np.percentile(t, 95)), {"mediana_s": float(np.median(t)), "p95_s": float(np.percentile(t, 95)),
                                         "maximo_s": float(t.max()), "n": int(len(t))}


def felinos(informe_manifiestos):
    """Evidencia de G9 a partir de `informe_manifiestos.json` (scripts/preparar_manifiestos.py): solo conteos."""
    unne = informe_manifiestos.get("unne", {}).get("excluidas_no_perro")
    vetxray = informe_manifiestos.get("vetxray", {}).get("no_perro")
    if unne is None:
        return {"informe": False, "excluidos": None}
    return {"informe": True, "excluidos": int(unne), "alcance": "fuera de alcance (spec 010, FR-007): no se entrena ni se evalua con felinos",
            "excluidos_unne_no_perro": int(unne), "excluidos_vetxray_no_perro": None if vetxray is None else int(vetxray)}
