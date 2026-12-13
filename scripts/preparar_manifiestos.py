"""Arma los manifiestos del modelo unico (specs/010-modelo-unico-tres-salidas, data-model.md) y, si se pide, la cache.

    python scripts/preparar_manifiestos.py --unne-dir <copia anonimizada .txt+jpg> --particion-vetxray particion.csv \
        --vetxray-jpg <carpeta jpg> --salida <carpeta fuera del repo> [--cache]

Escribe `manifiesto_unne.csv`, `manifiesto_vetxray.csv` e `informe_manifiestos.json` (solo conteos y huellas) en --salida.
Con --cache construye ademas `cache_<variante>_<version>.npy` (+ .json) con las placas procesadas, en el orden UNNE y
despues VetXRay. Nada de esto va a git: los manifiestos y la cache viven en Drive o en una carpeta local.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.imagen_comun import VARIANTES, construir_cache, ruta_cache  # noqa: E402
from src.manifiesto import FUENTES_EXCLUIDAS, a_manifiesto_final, construir_crudo_unne, construir_crudo_vetxray, validar_manifiesto  # noqa: E402
from src.particion_unico import (conteos_por_rol, grupos_compartidos, huellas, particion_tres_vias_unne,  # noqa: E402
                                 particion_tres_vias_vetxray, seleccionar_mezcla)


def armar(unne_dir, particion_vetxray, vetxray_jpg=None, n_mezcla=2500, cuota_fuji=1250, semilla=0, png_dir=None):
    """(manifiesto_unne, manifiesto_vetxray, rutas_unne, rutas_vetxray, informe). Funcion pura para poder probarla."""
    crudo_u, desc_u = construir_crudo_unne(unne_dir)
    if png_dir:                      # FR-026: un png no procesable se cuenta y se excluye de AMBAS variantes (mismas placas)
        from src.imagen_comun import leer_png16

        def procesable(ruta):
            try:
                leer_png16(ruta, png_dir)
                return True
            except ValueError:
                return False

        buenas = crudo_u["ruta"].map(procesable)
        desc_u = {**desc_u, "png_no_procesables": int((~buenas).sum())}
        crudo_u = crudo_u[buenas].reset_index(drop=True)
    unne, info_u = particion_tres_vias_unne(crudo_u)
    crudo_v, desc_v = construir_crudo_vetxray(pd.read_csv(particion_vetxray), vetxray_jpg)
    vx = seleccionar_mezcla(particion_tres_vias_vetxray(crudo_v), n=n_mezcla, cuota_fuji=cuota_fuji, semilla=semilla)
    mezcla = dict(vx.attrs.get("mezcla", {}))
    fin_u, fin_v = a_manifiesto_final(unne), a_manifiesto_final(vx)
    validar_manifiesto(fin_u)
    validar_manifiesto(fin_v)
    rutas_u = unne.loc[~unne["fuente"].isin(FUENTES_EXCLUIDAS), "ruta"].tolist()
    rutas_v = vx.loc[~vx["fuente"].isin(FUENTES_EXCLUIDAS), "ruta"].tolist()
    informe = {"unne": {**desc_u, **info_u, "huellas": huellas(fin_u), "grupos_compartidos": grupos_compartidos(fin_u)},
               "vetxray": {**desc_v, **conteos_por_rol(fin_v), "huellas": huellas(fin_v), "grupos_compartidos": grupos_compartidos(fin_v),
                           "por_fuente": {k: int(v) for k, v in fin_v["fuente"].value_counts().items()}},
               "mezcla_etapa0": mezcla}
    if mezcla and mezcla["n_vx_fuji"] < cuota_fuji:
        informe["aviso"] = f"Fuji no alcanza la cuota: {mezcla['n_vx_fuji']} de {cuota_fuji}; se completo con Carestream 8 bits"
    return fin_u, fin_v, rutas_u, rutas_v, informe


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--unne-dir", required=True)
    ap.add_argument("--particion-vetxray", required=True)
    ap.add_argument("--vetxray-jpg", default="")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--n-mezcla", type=int, default=2500)
    ap.add_argument("--cuota-fuji", type=int, default=1250)
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--cache", action="store_true")
    ap.add_argument("--variante-imagen", choices=VARIANTES, default="jpg454")
    ap.add_argument("--png-dir", default="", help="Carpeta con los .png de 16 bits ya verificados (verificar_png_unne.py); excluye las placas sin png usable en AMBAS variantes.")
    ap.add_argument("--procesamiento", default="ig1", help="Version del procesamiento comun ('sin_igualar' para no igualar).")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    u, v, ru, rv, informe = armar(a.unne_dir, a.particion_vetxray, a.vetxray_jpg or None, a.n_mezcla, a.cuota_fuji, a.semilla, a.png_dir or None)
    u.to_csv(salida / "manifiesto_unne.csv", index=False)
    v.to_csv(salida / "manifiesto_vetxray.csv", index=False)
    (salida / "informe_manifiestos.json").write_text(json.dumps(informe, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps(informe, indent=1, sort_keys=True))
    if a.cache:
        import hashlib

        import numpy as np

        if not a.vetxray_jpg:
            print("--cache necesita --vetxray-jpg", file=sys.stderr)
            return 1
        version = None if a.procesamiento == "sin_igualar" else a.procesamiento
        X = construir_cache(ru + rv, a.variante_imagen, version, a.workers, a.png_dir or None, [True] * len(ru) + [False] * len(rv))
        ruta = ruta_cache(salida, a.variante_imagen, version)
        np.save(ruta, X)
        archivos = pd.concat([u, v], ignore_index=True)["archivo"].astype(str)
        ruta.with_suffix(".json").write_text(json.dumps({"n": int(len(archivos)), "huella_archivos": hashlib.sha256(
            "\n".join(archivos).encode("utf-8")).hexdigest()[:12]}), encoding="utf-8")
        print(f"cache: {X.shape}, {X.nbytes / 1e9:.2f} GB -> {ruta.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
