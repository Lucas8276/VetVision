"""Mide la evidencia de las compuertas G5, G7, G8 y G9 de un candidato de tres cabezas (spec 010). No promueve nada.

Escribe `evidencia.json`, que despues lee `python -m harness promocion --corrida ID --db RUTA --evidencia evidencia.json`.
Las definiciones estan en `src/evidencia_promocion.py`. La paridad y la latencia se miden SIEMPRE en CPU.

Uso: python scripts/medir_evidencia_promocion.py --manifiestos <carpeta> --modelo-pt <modelo_42.pt> --modelo-onnx <modelo_42.onnx>
         --unne-dir <jpgs UNNE> --vetxray-jpg <jpgs VetXRay> --salida <carpeta>
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from evaluar_corrida4 import MODELO_C4, _limpio, cargar_modelo_c4, imagenes_propias, p_torax  # noqa: E402
from medir_confianza import p_unico  # noqa: E402
from src import evidencia_promocion as ev  # noqa: E402
from src.decision import cargar_protocolo  # noqa: E402
from src.imagen_comun import leer_jpg454, preparar, ruta_cache  # noqa: E402
from src.manifiesto import leer_manifiesto  # noqa: E402


def a_tensor(imagenes):
    """uint8 [N, 512, 512] -> float32 [N, 1, 512, 512] con la normalizacion del entrenamiento."""
    return ((np.asarray(imagenes, dtype=np.float32) / 255.0 * 2 - 1) * 1024)[:, None, :, :]


def salidas_pytorch(modelo_pt, x, lote=16, base=None, n_features=None):
    import torch

    from src.multitarea import ModeloMultitarea

    estado = torch.load(modelo_pt, map_location="cpu", weights_only=False)
    codigos = {"region": "0", "triaje": "1", "hallazgos": "2"}
    m = ModeloMultitarea("+".join(c for n, c in codigos.items() if f"{n}.weight" in estado), base=base, n_features=n_features)
    m.load_state_dict(estado)
    m.eval()
    partes = {n: [] for n in m.activas}
    with torch.no_grad():
        for i in range(0, len(x), lote):
            s = m(torch.from_numpy(x[i:i + lote]))
            for n in m.activas:
                partes[n].append(s[n].numpy())
    return {n: np.concatenate(v) for n, v in partes.items()}


def sesion_cpu(modelo_onnx):
    import onnxruntime as ort

    return ort.InferenceSession(str(modelo_onnx), providers=["CPUExecutionProvider"])


def salidas_onnx(sesion, x, lote=16):
    nombres = [s.name for s in sesion.get_outputs()]
    partes = {n: [] for n in nombres}
    for i in range(0, len(x), lote):
        for n, v in zip(nombres, sesion.run(None, {sesion.get_inputs()[0].name: x[i:i + lote]})):
            partes[n].append(v)
    return {n: np.concatenate(v) for n, v in partes.items()}


def tiempos_punta_a_punta(sesion, rutas):
    """Segundos por imagen: leer el jpg, procesarlo (ig1, CLAHE, 512) e inferir en CPU. La primera no se cuenta (calentamiento)."""
    entrada, tiempos = sesion.get_inputs()[0].name, []
    for k, ruta in enumerate(rutas):
        t0 = time.perf_counter()
        sesion.run(None, {entrada: a_tensor(preparar(leer_jpg454(ruta), "ig1")[None])})
        if k:
            tiempos.append(time.perf_counter() - t0)
    return tiempos


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifiestos", required=True)
    ap.add_argument("--modelo-pt", required=True)
    ap.add_argument("--modelo-onnx", required=True)
    ap.add_argument("--modelo-c4", default=str(RAIZ / MODELO_C4))
    ap.add_argument("--unne-dir", required=True)
    ap.add_argument("--vetxray-jpg", default="")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--n-paridad", type=int, default=200)
    ap.add_argument("--n-latencia", type=int, default=50)
    ap.add_argument("--semilla", type=int, default=0)
    a = ap.parse_args(argv)
    carpeta, salida = Path(a.manifiestos), Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    M = pd.concat([leer_manifiesto(carpeta / "manifiesto_unne.csv"), leer_manifiesto(carpeta / "manifiesto_vetxray.csv")], ignore_index=True)
    X = np.load(ruta_cache(carpeta, "jpg454", "ig1"), mmap_mode="r")
    idx = np.flatnonzero((M["rol"] == "validacion").to_numpy())
    sub = M.iloc[idx]
    es_unne = (sub["dataset"] == "unne").to_numpy()
    usar = np.where(es_unne, sub["y_region"].notna().to_numpy(), True)      # en la UNNE, solo placas con region conocida
    idx, sub, es_unne = idx[usar], sub[usar], es_unne[usar]
    y = np.where(es_unne, sub["y_region"].fillna(1).to_numpy(), 1).astype(int)          # toda placa de VetXRay es de torax
    fuente = np.where(es_unne, "unne", "vetxray")
    rng = np.random.default_rng(a.semilla)

    print(f"G5: control de fuente sobre {len(idx)} placas de validacion...", flush=True)
    p_modelo = p_unico(a.modelo_pt, X, idx)
    idx_unne = idx[es_unne]
    p_c4 = p_torax(cargar_modelo_c4(a.modelo_c4), imagenes_propias(M, idx_unne, a.unne_dir, a.vetxray_jpg or None))
    margen = float(cargar_protocolo()["regla_decision"]["piso_desvio"])
    evidencia = {"control_fuente": ev.control_fuente(y, p_modelo, fuente, p_c4, margen)}

    print(f"G7: paridad PyTorch / ONNX en CPU sobre {min(a.n_paridad, len(idx))} placas...", flush=True)
    elegidas = np.sort(rng.choice(idx, size=min(a.n_paridad, len(idx)), replace=False))
    x = a_tensor(X[elegidas])
    sesion = sesion_cpu(a.modelo_onnx)
    evidencia["paridad"] = ev.paridad(salidas_pytorch(a.modelo_pt, x), salidas_onnx(sesion, x))

    n_lat = min(a.n_latencia + 1, len(idx_unne))
    print(f"G8: latencia de punta a punta en CPU sobre {n_lat - 1} placas de la UNNE...", flush=True)
    filas = M.iloc[np.sort(rng.choice(idx_unne, size=n_lat, replace=False))]
    evidencia["latencia_s"], evidencia["latencia_detalle"] = ev.latencia(
        tiempos_punta_a_punta(sesion, [Path(a.unne_dir) / f"{f}.jpg" for f in filas["archivo"]]))

    ruta_informe = carpeta / "informe_manifiestos.json"
    evidencia["felinos"] = ev.felinos(json.loads(ruta_informe.read_text(encoding="utf-8")) if ruta_informe.exists() else {})
    evidencia["evidencia_de"] = {"modelo_pt": Path(a.modelo_pt).name, "modelo_onnx": Path(a.modelo_onnx).name, "semilla_muestra": a.semilla}

    destino = salida / "evidencia.json"
    destino.write_text(json.dumps(_limpio(evidencia), indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(json.dumps(_limpio(evidencia), indent=1, sort_keys=True, ensure_ascii=False))
    print("evidencia escrita en", destino)
    return 0


if __name__ == "__main__":
    sys.exit(main())
