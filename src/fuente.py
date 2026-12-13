"""Prueba de fuente (specs/010-modelo-unico-tres-salidas, research D7): cuanto se puede adivinar de que fuente viene
una placa. Si una sonda lineal adivina la fuente, el modelo puede estar aprendiendo la fuente en vez de la region.

Dos sondas, ambas regresion logistica con validacion cruzada de 5 pliegues POR PACIENTE sobre clases balanceadas:
  * E (decide): sobre los embeddings del DenseNet congelado. El extractor se inyecta (asi se prueba sin torch).
  * S (informativa): sobre estadisticas de bajo nivel (media, desvio, percentiles, varianza del laplaciano, energia
    de gradiente, entropia, histograma de 16 casilleros).
Una sonda lineal chica NO prueba que el modelo no use la fuente: solo detecta el atajo facil.
Los resultados llevan solo conteos y balanced accuracy; nunca nombres de placas ni de pacientes.
"""
import cv2
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler

from src.imagen_comun import preparar

CONDICIONES = ("sin_igualar", "ig1", "ig1+variaciones")
PARES = {"unne_vs_vx_fuji": "vx_fuji", "unne_vs_vx_carestream8": "vx_carestream8"}


def estadisticas_bajo_nivel(img):
    """Vector de rasgos de bajo nivel de una imagen uint8 2D (la sonda S)."""
    x = np.asarray(img, dtype=np.float32)
    percentiles = np.percentile(x, [1, 5, 25, 50, 75, 95, 99])
    lap = cv2.Laplacian(x, cv2.CV_32F)
    gx, gy = np.gradient(x)
    hist = np.histogram(x, bins=16, range=(0, 255))[0].astype(np.float64)
    hist /= max(hist.sum(), 1.0)
    entropia = -float((hist[hist > 0] * np.log2(hist[hist > 0])).sum())
    return np.array([x.mean(), x.std(), *percentiles, lap.var(), float((gx ** 2 + gy ** 2).mean()), entropia, *hist], dtype=np.float64)


def sonda_balanced_accuracy(X, y, grupos, pliegues=5, semilla=0):
    """Balanced accuracy de una regresion logistica con validacion cruzada por grupo (paciente)."""
    X, y = np.asarray(X, dtype=np.float64), np.asarray(y)
    if len(np.unique(y)) < 2:
        return float("nan")
    pliegues = max(2, min(pliegues, len(set(grupos))))
    pred = np.zeros(len(y), dtype=int)
    cv = StratifiedGroupKFold(n_splits=pliegues, shuffle=True, random_state=semilla)
    for tr, te in cv.split(X, y, groups=grupos):
        if len(np.unique(y[tr])) < 2:
            pred[te] = int(y[tr][0])
            continue
        esc = StandardScaler().fit(X[tr])
        clf = LogisticRegression(max_iter=2000, class_weight="balanced").fit(esc.transform(X[tr]), y[tr])
        pred[te] = clf.predict(esc.transform(X[te]))
    return float(balanced_accuracy_score(y, pred))


def _por_sonda(F, fuentes, grupos, pliegues, semilla):
    fuentes, grupos = np.asarray(fuentes), np.asarray(grupos)
    y = (fuentes == "unne").astype(int)
    r = {"global": sonda_balanced_accuracy(F, y, grupos, pliegues, semilla)}
    for nombre, otra in PARES.items():
        m = np.isin(fuentes, ["unne", otra])
        r[nombre] = sonda_balanced_accuracy(F[m], y[m], grupos[m], pliegues, semilla) if (fuentes == otra).any() else float("nan")
    return r


def evaluar_condicion(items, preparar_img, extractor, pliegues=5, semilla=0):
    """`items`: lista de (fuente, grupo_paciente, imagen cruda uint8 2D); `preparar_img(img)` -> imagen 512 uint8 (la
    condicion); `extractor(lista_de_imagenes)` -> embeddings (N, d). La balanced accuracy compensa clases desiguales."""
    fuentes = [f for f, _, _ in items]
    grupos = [g for _, g, _ in items]
    imagenes = [preparar_img(im) for _, _, im in items]
    E = np.asarray(extractor(imagenes), dtype=np.float64)
    S = np.stack([estadisticas_bajo_nivel(im) for im in imagenes])
    return {"embeddings": _por_sonda(E, fuentes, grupos, pliegues, semilla),
            "estadisticas": _por_sonda(S, fuentes, grupos, pliegues, semilla),
            "n_por_fuente": {f: int(fuentes.count(f)) for f in sorted(set(fuentes))}, "n_pacientes": len(set(grupos))}


def enmascarar(img512, zona, frac=0.15):
    """Deja ver solo una zona de la placa de 512 x 512 y tapa el resto con su gris medio.
    `centro`: tapa una banda de `frac` en cada lado. `periferia`: tapa el centro y deja solo esa banda."""
    out = img512.copy()
    m = int(round(img512.shape[0] * frac))
    gris = int(img512.mean())
    if zona == "centro":
        out[:m, :] = gris
        out[-m:, :] = gris
        out[:, :m] = gris
        out[:, -m:] = gris
    elif zona == "periferia":
        out[m:-m, m:-m] = gris
    else:
        raise ValueError(f"zona desconocida: {zona!r}")
    return out


def diagnostico_de_fuga(items, extractor, version="ig1", pliegues=5, semilla=0):
    """Donde esta la fuga: que tan bien se adivina la fuente usando SOLO una parte de la informacion (informativo; no decide).

      * geometria: solo la proporcion ancho/alto de la placa original (no mira un solo pixel);
      * periferia: embeddings viendo solo la banda del borde;  * centro: embeddings sin esa banda.
    Si la periferia o la geometria ya adivinan casi todo, la fuga esta en bordes, marcas o formato y no en el tejido.
    Devuelve solo balanced accuracy (global y por par), nunca nombres."""
    fuentes = [f for f, _, _ in items]
    grupos = [g for _, g, _ in items]
    ratios = np.array([[im.shape[1] / im.shape[0]] for _, _, im in items], dtype=np.float64)
    salida = {"geometria": {"embeddings": _por_sonda(ratios, fuentes, grupos, pliegues, semilla)}}
    for zona in ("periferia", "centro"):
        salida[zona] = evaluar_condicion(items, lambda im, z=zona: enmascarar(preparar(im, version), z), extractor, pliegues, semilla)
    return salida


def condiciones_de_la_prueba(version="ig1", variacion=None):
    """{condicion: funcion imagen cruda -> 512}. `variacion(img, rng)` aplica las variaciones de aspecto (D8)."""
    rng = np.random.default_rng(0)
    c = {"sin_igualar": lambda im: preparar(im, None), version: lambda im: preparar(im, version)}
    if variacion is not None:
        c[f"{version}+variaciones"] = lambda im: variacion(preparar(im, version), rng)
    return c


def veredicto(resultados, protocolo):
    """{condicion: 'suficiente' | 'insuficiente'} frente a `sin_igualar`, con los umbrales del protocolo.

    Suficiente: la sonda decisiva queda en o por debajo de `ba_maxima` Y baja al menos `baja_minima` respecto de
    `sin_igualar`."""
    sonda = protocolo.get("sonda_decisiva", "embeddings")
    base = resultados["sin_igualar"][sonda]["global"]
    salida = {}
    for condicion, r in resultados.items():
        if condicion == "sin_igualar":
            continue
        ba = r[sonda]["global"]
        salida[condicion] = "suficiente" if (ba <= protocolo["ba_maxima"] + 1e-12 and base - ba >= protocolo["baja_minima"] - 1e-12) else "insuficiente"
    return salida
