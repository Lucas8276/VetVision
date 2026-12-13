"""Mide el triaje (sano / no sano) de un modelo unico YA entrenado sobre las placas de la UNNE con veredicto (tabla T5).

Es la misma medicion exploratoria que `entrenar_unico.py --etiquetas-externas` hace al terminar una corrida, pero sobre un
modelo guardado: sirve para el modelo promovido, que se entreno sin ese archivo. No entrena, no registra y no decide nada.
El archivo de etiquetas es anonimo (stem, grupo, y_nosano) y SOLO se lee aca (FR-027); la salida no lleva identificadores.

    python scripts/medir_triaje_unne.py --manifiestos <carpeta> --modelo-pt <modelo_42.pt> --etiquetas <csv> --salida <dir>
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.evaluacion_unico import leer_etiquetas_externas, tabla_t5  # noqa: E402
from src.imagen_comun import ruta_cache  # noqa: E402
from src.manifiesto import leer_manifiesto  # noqa: E402


def p_no_sano(modelo_pt, X, idx, base=None, n_features=None, lote=32):
    """P(no sano) de la cabeza `triaje` de un modelo guardado por entrenar_unico.py (state_dict), placa por placa."""
    import torch

    from src.multitarea import ModeloMultitarea

    estado = torch.load(modelo_pt, map_location="cpu", weights_only=False)
    codigos = {"region": "0", "triaje": "1", "hallazgos": "2"}
    cabezas = "+".join(c for n, c in codigos.items() if f"{n}.weight" in estado)
    if "1" not in cabezas.split("+"):
        raise ValueError("el modelo no tiene la cabeza de triaje")
    m = ModeloMultitarea(cabezas, base=base, n_features=n_features)
    m.load_state_dict(estado)
    disp = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    m.eval().to(disp)
    salida = []
    with torch.no_grad():
        for i in range(0, len(idx), lote):
            x = torch.from_numpy(np.ascontiguousarray(X[idx[i:i + lote]])).float().div(255.0).mul(2).sub(1).mul(1024).unsqueeze(1)
            salida.append(torch.sigmoid(m(x.to(disp))["triaje"].float()).reshape(-1).cpu().numpy())
    return np.concatenate(salida) if salida else np.zeros(0)


def medir(M, X, etiquetas, modelo_pt, base=None, n_features=None):
    """{"todas": T5, "perros": T5, ...} sobre las placas de la UNNE del manifiesto que tienen veredicto."""
    unne = M[M["dataset"] == "unne"]
    pos = {str(a): i for i, a in zip(unne.index, unne["archivo"])}
    ext = etiquetas[etiquetas["stem"].isin(pos)].reset_index(drop=True)
    resultado = {"n_etiquetas": int(len(etiquetas)), "sin_imagen": int(len(etiquetas) - len(ext)), "exploratoria": True}
    if ext.empty:
        return {**resultado, "error": "ninguna etiqueta coincide con el manifiesto de la UNNE"}
    idx = np.array([pos[s] for s in ext["stem"]])
    p = p_no_sano(modelo_pt, X, idx, base=base, n_features=n_features)
    y, g = ext["y_nosano"].astype(int).to_numpy(), ext["grupo"].astype(str).to_numpy()
    roles = M["rol"].to_numpy()[idx].astype(str)
    resultado["placas_por_rol"] = {str(k): int(v) for k, v in pd.Series(roles).value_counts().items()}
    resultado["todas"] = tabla_t5(p, y, g)
    if "especie" in ext.columns:
        perro = ext["especie"].astype(str).str.upper().isin(["CANINO", "PERRO"]).to_numpy()
        if perro.any():
            resultado["perros"] = tabla_t5(p[perro], y[perro], g[perro])
    if "estado" in ext.columns:                              # confianza del veredicto, tal como viene en el archivo
        for nivel in sorted(set(ext["estado"].astype(str))):
            f = (ext["estado"].astype(str) == nivel).to_numpy()
            resultado[f"veredicto_{nivel.lower()}"] = tabla_t5(p[f], y[f], g[f])
    return resultado


def _limpio(o):
    if isinstance(o, dict):
        return {str(k): _limpio(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_limpio(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if o != o else float(o)
    if isinstance(o, np.integer):
        return int(o)
    return o


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifiestos", required=True)
    ap.add_argument("--modelo-pt", required=True)
    ap.add_argument("--etiquetas", required=True, help="CSV anonimo (stem, grupo, y_nosano) de la UNNE.")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--base", choices=["densenet", "mini"], default="densenet")
    a = ap.parse_args(argv)
    carpeta, salida = Path(a.manifiestos), Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    M = pd.concat([leer_manifiesto(carpeta / "manifiesto_unne.csv"), leer_manifiesto(carpeta / "manifiesto_vetxray.csv")], ignore_index=True)
    X = np.load(ruta_cache(carpeta, "jpg454", "ig1"), mmap_mode="r")
    base = n = None
    if a.base == "mini":
        from src.multitarea import base_mini

        base, n = base_mini(), 8
    r = _limpio(medir(M, X, leer_etiquetas_externas(a.etiquetas), a.modelo_pt, base=base, n_features=n))
    (salida / "triaje_unne.json").write_text(json.dumps(r, indent=1, sort_keys=True), encoding="utf-8")
    print("etiquetas:", r["n_etiquetas"], "| sin imagen en el manifiesto:", r["sin_imagen"], "| por rol:", r.get("placas_por_rol"))
    for k, v in r.items():
        if isinstance(v, dict) and "auc" in v:
            auc = "sin dato" if v["auc"] is None else "%.4f (IC95 %.4f a %.4f)" % (v["auc"], v["auc_ic95_inf"], v["auc_ic95_sup"])
            print(f"{k}: AUC {auc} | n = {v['n']} | pacientes = {v['n_pacientes']}")
    return 0 if "error" not in r else 1


if __name__ == "__main__":
    sys.exit(main())
