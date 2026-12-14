"""Puerta de region (TORAX / NO_TORAX) de un modelo unico YA entrenado sobre una bateria de imagenes propias y ajenas.

Responde a lo que vio el 2026-12-13 con el modelo promovido: una foto de una flor entro como TORAX (P = 0,73). Para cada
grupo de la bateria cuenta cuantas placas acepta como TORAX con tres cortes (0,5; 0,8 y 0,9) y resume el costo (tórax
real que se pierde) frente al beneficio (lo que no es tórax y se rechaza). No entrena, no registra y no decide nada: es
una medicion exploratoria sobre una bateria de demostracion, no una validacion.

La bateria es una carpeta con `manifiesto.csv` (columnas `ruta`, relativa a la carpeta; `grupo`; `es_torax`, 1 o 0) y las
imagenes .jpg. Se arma con scripts/demo_bateria.py; la salida lleva solo conteos, nunca identificadores.

    python scripts/medir_region_bateria.py --modelo-pt <modelo_44.pt> --bateria <carpeta> --salida <dir> [--base mini]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

CORTES = (0.5, 0.8, 0.9)


def _entrada(ruta):
    """Imagen -> (1, 1, 512, 512) float32 con el procesamiento del modelo unico (`ig1`), igual que app/modelos_ia.py."""
    from src.imagen_comun import leer_jpg454, preparar

    imagen = preparar(leer_jpg454(str(ruta)), "ig1").astype(np.float32)
    return ((2 * (imagen / 255.0) - 1.0) * 1024.0)[None, None, :, :].astype(np.float32)


def p_torax(modelo_pt, rutas, base=None, n_features=None):
    """P(TORAX) de la cabeza `region` de un modelo guardado por entrenar_unico.py (state_dict), placa por placa."""
    import torch

    from src.multitarea import ModeloMultitarea

    estado = torch.load(modelo_pt, map_location="cpu", weights_only=False)
    codigos = {"region": "0", "triaje": "1", "hallazgos": "2"}
    cabezas = "+".join(c for n, c in codigos.items() if f"{n}.weight" in estado)
    if "0" not in cabezas.split("+"):
        raise ValueError("el modelo no tiene la cabeza de region")
    m = ModeloMultitarea(cabezas, base=base, n_features=n_features)
    m.load_state_dict(estado)
    disp = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    m.eval().to(disp)
    salida = []
    with torch.no_grad():
        for ruta in rutas:
            x = torch.from_numpy(_entrada(ruta)).to(disp)
            salida.append(float(torch.softmax(m(x)["region"].float(), dim=1)[0, 1].cpu()))
    return np.array(salida)


def resumir(filas, cortes=CORTES):
    """`filas`: DataFrame con grupo, es_torax y p_torax. Devuelve conteos por grupo y el resumen torax / no torax por corte."""
    resultado = {"cortes": list(cortes), "grupos": {}, "resumen": {}}
    for grupo, sub in filas.groupby("grupo"):
        resultado["grupos"][str(grupo)] = {
            "n": int(len(sub)), "es_torax": bool(int(sub["es_torax"].iloc[0])),
            "acepta": {str(c): int((sub["p_torax"] >= c).sum()) for c in cortes}}
    for nombre, valor in (("torax_real", 1), ("no_torax", 0)):
        sub = filas[filas["es_torax"].astype(int) == valor]
        resultado["resumen"][nombre] = {
            "n": int(len(sub)), "acepta": {str(c): int((sub["p_torax"] >= c).sum()) for c in cortes}}
    return resultado


def _markdown(r):
    lineas = ["| Grupo | n | " + " | ".join(f"acepta con {c}".replace(".", ",") for c in r["cortes"]) + " | es tórax |",
              "|---|---|" + "---|" * len(r["cortes"]) + "---|"]
    for g, d in sorted(r["grupos"].items()):
        lineas.append(f"| {g} | {d['n']} | " + " | ".join(str(d["acepta"][str(c)]) for c in r["cortes"]) +
                      f" | {'sí' if d['es_torax'] else 'no'} |")
    lineas.append("")
    for nombre, d in r["resumen"].items():
        lineas.append(f"- **{nombre}** (n = {d['n']}): " + ", ".join(
            f"con {str(c).replace('.', ',')} acepta {d['acepta'][str(c)]}" for c in r["cortes"]))
    return "\n".join(lineas) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--modelo-pt", required=True)
    ap.add_argument("--bateria", required=True, help="Carpeta con manifiesto.csv (ruta, grupo, es_torax) y las imagenes.")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--base", choices=["densenet", "mini"], default="densenet")
    a = ap.parse_args(argv)
    carpeta, salida = Path(a.bateria), Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    M = pd.read_csv(carpeta / "manifiesto.csv", dtype={"ruta": str, "grupo": str})
    M = M[M["ruta"].map(lambda r: (carpeta / r).exists())].reset_index(drop=True)
    if M.empty:
        print("la bateria no tiene imagenes que coincidan con manifiesto.csv")
        return 1
    base = n = None
    if a.base == "mini":
        from src.multitarea import base_mini

        base, n = base_mini(), 8
    M["p_torax"] = p_torax(a.modelo_pt, [carpeta / r for r in M["ruta"]], base=base, n_features=n)
    r = resumir(M)
    (salida / "region_bateria.json").write_text(json.dumps(r, indent=1, sort_keys=True), encoding="utf-8")
    (salida / "region_bateria.md").write_text(_markdown(r), encoding="utf-8")
    # Por imagen (nombres numericos de la bateria, sin identificadores): permite ver que probabilidad tuvo cada caso, p. ej. la foto de la flor.
    M[["ruta", "grupo", "es_torax", "p_torax"]].to_csv(salida / "region_bateria_por_imagen.csv", index=False)
    print(_markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
