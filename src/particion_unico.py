"""Particion de tres vias por paciente y seleccion de las placas de VetXRay (specs/010, research D5 y D6).

Roles: entrenamiento / ajuste / validacion. La validacion es la oficial (la misma de la Corrida 4 en la UNNE; el
pliegue 0 en VetXRay); el AJUSTE sirve para elegir la mejor epoca, para que la validacion oficial nunca decida nada.
Sin torch. Los identificadores nunca salen en claro: se trabaja con el hash `grupo`.
"""
import numpy as np

from src.particion import particion_por_grupos
from src.seguimiento import huella_pares

SEMILLA_VALIDACION_UNNE = 42       # heredada de la Corrida 4
SEMILLA_AJUSTE = 7                 # fija: no depende de la semilla de entrenamiento
FRACCION_AJUSTE = 0.10
PLIEGUE_VALIDACION_VETXRAY = 0


def _separar_ajuste(df, grupos_entrenamiento, fraccion=FRACCION_AJUSTE, semilla=SEMILLA_AJUSTE):
    """El 10 % de los pacientes de entrenamiento (al menos uno) pasa a ajuste, con una semilla fija."""
    grupos = sorted(set(grupos_entrenamiento))
    if len(grupos) < 2:
        return set()
    n = max(1, int(round(fraccion * len(grupos))))
    elegidos = np.random.default_rng(semilla).permutation(grupos)[:n]
    return set(elegidos.tolist())


def particion_tres_vias_unne(df, fraccion_ajuste=FRACCION_AJUSTE):
    """(perros con rol, informe). `df` trae TODAS las especies: se parte primero como en la Corrida 4
    (`particion_por_grupos`, 0,2, semilla 42) y despues se filtra a perros, asi la validacion de perros es un
    subconjunto exacto de la oficial y ningun paciente de validacion pasa a entrenamiento."""
    d = df.reset_index(drop=True)
    _, idx_val = particion_por_grupos(list(d["y_region"].astype(int)), list(d["grupo"]), val_split=0.2,
                                      seed=SEMILLA_VALIDACION_UNNE)
    val = np.zeros(len(d), dtype=bool)
    val[idx_val] = True
    perro = (d["especie"] == "perro").to_numpy()
    d["rol"] = np.where(val, "validacion", "entrenamiento")
    perros = d[perro].copy()
    ajuste = _separar_ajuste(perros, perros.loc[perros["rol"] == "entrenamiento", "grupo"], fraccion_ajuste)
    perros.loc[perros["grupo"].isin(ajuste), "rol"] = "ajuste"
    informe = {"placas_totales": int(len(d)), "placas_perro": int(perro.sum()), "excluidas_no_perro": int((~perro).sum()),
               **conteos_por_rol(perros)}
    return perros.reset_index(drop=True), informe


def particion_tres_vias_vetxray(df, fraccion_ajuste=FRACCION_AJUSTE):
    """Validacion = pliegue 0 (por paciente, de la planilla); ajuste = 10 % de los pacientes del resto."""
    d = df.copy().reset_index(drop=True)
    en_val = d["fold"] == PLIEGUE_VALIDACION_VETXRAY
    d["rol"] = np.where(en_val, "validacion", "entrenamiento")
    ajuste = _separar_ajuste(d, d.loc[~en_val, "grupo"], fraccion_ajuste)
    d.loc[d["grupo"].isin(ajuste), "rol"] = "ajuste"
    return d


def conteos_por_rol(d):
    return {f"n_{rol}": int((d["rol"] == rol).sum()) for rol in ("entrenamiento", "ajuste", "validacion")} | {
        f"pacientes_{rol}": int(d.loc[d["rol"] == rol, "grupo"].nunique()) for rol in ("entrenamiento", "ajuste", "validacion")}


def grupos_compartidos(d):
    """Cantidad de pacientes presentes en mas de un rol. Debe ser 0 (SC-010)."""
    return int((d.groupby("grupo")["rol"].nunique() > 1).sum())


def _muestra_proporcional(d, k, rng):
    """k placas sin repetir, respetando la proporcion natural de proyecciones de `d`."""
    if k >= len(d):
        return list(d.index)
    cuotas = (d["proyeccion"].value_counts() / len(d) * k)
    base = cuotas.astype(int)
    resto = k - int(base.sum())
    for proy in (cuotas - base).sort_values(ascending=False).index[:resto]:
        base[proy] += 1
    elegidos = []
    for proy, n in base.items():
        pool = d.index[d["proyeccion"] == proy].to_numpy()
        elegidos.extend(rng.choice(pool, size=min(n, len(pool)), replace=False).tolist())
    return elegidos


def seleccionar_mezcla(d, n=2500, cuota_fuji=1250, semilla=0):
    """Marca `en_mezcla` y `y_region=1` en las `n` placas de VetXRay (entrenamiento) que se suman a la Etapa 0.

    Se toman hasta `cuota_fuji` de Fuji (todas si hay menos) y se completa con Carestream 8 bits; las de
    Carestream 12 bits no entran. La cantidad real por fuente queda en `d.attrs['mezcla']`."""
    r = d.copy()
    r["en_mezcla"] = 0
    rng = np.random.default_rng(semilla)
    base = r[(r["dataset"] == "vetxray") & (r["rol"] == "entrenamiento")]
    fuji = base[base["fuente"] == "vx_fuji"]
    cares = base[base["fuente"] == "vx_carestream8"]
    sel_fuji = _muestra_proporcional(fuji, min(cuota_fuji, len(fuji), n), rng)
    sel_cares = _muestra_proporcional(cares, min(n - len(sel_fuji), len(cares)), rng)
    r.loc[sel_fuji + sel_cares, "en_mezcla"] = 1
    r.loc[r["en_mezcla"] == 1, "y_region"] = 1
    r.attrs["mezcla"] = {"n_vx_fuji": len(sel_fuji), "n_vx_carestream": len(sel_cares), "pedidas": int(n),
                         "fuji_disponibles": int(len(fuji)), "carestream8_disponibles": int(len(cares))}
    return r


def huellas(d):
    """Huella (12 caracteres) de cada rol: `huella_pares([(grupo, rol)])`. Hashes; ningun identificador."""
    return {f"huella_{rol}": huella_pares([(g, rol) for g in sorted(d.loc[d["rol"] == rol, "grupo"].unique())])
            for rol in ("entrenamiento", "ajuste", "validacion")}
