"""Partición por paciente de VetXRay para Etapa 1 (sano / no sano).

Une la planilla de etiquetas, los pliegues de los autores (solo para obtener PatientID) y, si se
tiene, el reporte de conversión (para conocer la fuente técnica de cada imagen). Descarta lo
excluible, define `sano` y reparte los pacientes en folds sin que ninguno quede en dos folds.

Uso:
    python scripts/vetxray_particion.py --hoja File_list_with_tags.xlsx \
        --folds technical_validation_folds.csv --reportes "reporte_parte_*.csv" --salida particion.csv
"""
import argparse
import glob

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

LADO_MINIMO = 256  # una placa de 69 x 5 px no es una radiografía


def agrupar_pacientes(ids: pd.Series) -> pd.Series:
    """Un grupo por paciente. Un valor como '11/760' son dos pacientes en una fila: ambos
    (y todo lo que aparezca junto a ellos) quedan en el mismo grupo para que no haya fuga."""
    padre = {}

    def raiz(x):
        padre.setdefault(x, x)
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    partidos = [[p.strip() for p in str(v).replace(",", "/").split("/") if p.strip()] for v in ids]
    for toks in partidos:
        for otro in toks[1:]:
            padre[raiz(otro)] = raiz(toks[0])
    return pd.Series([raiz(toks[0]) for toks in partidos], index=ids.index)


def construir_tabla(hoja: pd.DataFrame, folds: pd.DataFrame, reporte: pd.DataFrame | None = None):
    """Devuelve (tabla, descartes). `descartes` cuenta cada motivo de exclusión."""
    d = {}
    h = hoja.copy()
    d["filas_hoja"] = len(h)
    h = h.drop_duplicates("FileName", keep="first")
    d["duplicadas_en_hoja"] = d["filas_hoja"] - len(h)

    pac = folds[["FileName", "PatientID"]].drop_duplicates("FileName")
    t = h.merge(pac, on="FileName", how="left")
    d["sin_paciente"] = int(t.PatientID.isna().sum())
    t = t.dropna(subset=["PatientID"])

    if reporte is not None:
        r = reporte.drop_duplicates("FileName")
        t = t.merge(r[["FileName", "ok", "filas", "columnas", "bits", "fotometria"]], on="FileName", how="left")
        d["sin_jpg"] = int((t.ok != 1).sum())
        t = t[t.ok == 1]
        diminutas = (t[["filas", "columnas"]].min(axis=1) < LADO_MINIMO)
        d["imagen_diminuta"] = int(diminutas.sum())
        t = t[~diminutas]
        t["fuente"] = t.bits.astype(int).astype(str) + "b/" + t.fotometria
    else:
        t["fuente"] = "?"

    d["calidad_exclude"] = int((t.Quality == "exclude").sum())
    t = t[t.Quality != "exclude"]

    # TAG == {'exclude'} = placa SIN anotacion de lesiones (no es 'no sano'): sin etiqueta valida para sano / no sano.
    solo_exclude = t.TAG.fillna("").astype(str).str.split("|").apply(lambda xs: {x.strip() for x in xs if x.strip()} == {"exclude"})
    d["sin_anotacion_lesion_tag_exclude"] = int(solo_exclude.sum())
    t = t[~solo_exclude.values]

    etiquetas =t.TAG.fillna("").astype(str).str.split("|").apply(lambda xs: {x.strip() for x in xs if x.strip()})
    ambigua = etiquetas.apply(lambda s: "no_finding" in s and len(s) > 1) | etiquetas.apply(len).eq(0)
    d["etiqueta_ambigua_o_vacia"] = int(ambigua.sum())
    t = t[~ambigua.values].copy()
    t["sano"] = etiquetas[~ambigua].apply(lambda s: s == {"no_finding"}).astype(int).values
    t["PatientID"] = agrupar_pacientes(t.PatientID)
    d["imagenes_finales"] = len(t)
    return t[["FileName", "PatientID", "sano", "specie", "Projection", "fuente", "TAG"]].reset_index(drop=True), d


def particionar(tabla: pd.DataFrame, n_folds: int = 5, semilla: int = 0) -> pd.DataFrame:
    """Asigna `fold` por paciente, estratificando por sano x fuente."""
    t = tabla.copy()
    estrato = t.sano.astype(str) + "|" + t.fuente
    t["fold"] = -1
    sgkf = StratifiedGroupKFold(n_splits=n_folds, shuffle=True, random_state=semilla)
    for k, (_, idx) in enumerate(sgkf.split(t, estrato, groups=t.PatientID)):
        t.iloc[idx, t.columns.get_loc("fold")] = k
    compartidos = t.groupby("PatientID").fold.nunique().gt(1).sum()
    assert compartidos == 0, f"{compartidos} pacientes en mas de un fold"
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoja", required=True)
    ap.add_argument("--folds", required=True)
    ap.add_argument("--reportes", default=None, help="patron glob de reporte_parte_*.csv")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--n-folds", type=int, default=5)
    ap.add_argument("--semilla", type=int, default=0)
    a = ap.parse_args()

    hoja = pd.read_excel(a.hoja) if a.hoja.lower().endswith(".xlsx") else pd.read_csv(a.hoja)
    folds = pd.read_csv(a.folds)
    reporte = None
    if a.reportes:
        reporte = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(a.reportes))], ignore_index=True)
    tabla, descartes = construir_tabla(hoja, folds, reporte)
    tabla = particionar(tabla, a.n_folds, a.semilla)
    tabla.to_csv(a.salida, index=False)

    print("descartes:", descartes)
    print("pacientes:", tabla.PatientID.nunique(), "| imagenes:", len(tabla), "| sano:", round(tabla.sano.mean(), 3))
    print(tabla.groupby("fold").agg(n=("sano", "size"), pacientes=("PatientID", "nunique"), sano=("sano", "mean")).round(3))
    print(tabla.groupby("fuente").agg(n=("sano", "size"), sano=("sano", "mean")).round(3))


if __name__ == "__main__":
    main()
