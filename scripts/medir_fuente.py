"""Prueba de fuente (specs/010, research D7): cuanto se puede adivinar de que dataset viene una placa de torax de perro.

Mide dos sondas (embeddings = decide; estadisticas de bajo nivel = informativa) con validacion cruzada por paciente en
tres condiciones: `sin_igualar`, `ig1` e `ig1+variaciones`, sobre torax de perro balanceado entre la UNNE y VetXRay
(VetXRay en la proporcion Fuji / Carestream de la mezcla). Imprime solo balanced accuracy y conteos y escribe
`prueba_fuente.json` en --salida. Los umbrales salen de contracts/protocolo.yaml. Si el veredicto es `insuficiente`,
se ajusta el procesamiento (ig2, ...) ANTES de entrenar y sin mirar la validacion oficial.

    python scripts/medir_fuente.py --manifiestos <carpeta> --unne-dir <jpg UNNE> --vetxray-jpg <jpg VetXRay> --salida <carpeta>
    python scripts/medir_fuente.py --prueba --salida <carpeta>      # humo con datos sinteticos, sin pesos preentrenados
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.fuente import condiciones_de_la_prueba, diagnostico_de_fuga, evaluar_condicion, veredicto  # noqa: E402
from src.imagen_comun import leer_jpg454  # noqa: E402

PROTOCOLO = Path(__file__).resolve().parent.parent / "specs" / "010-modelo-unico-tres-salidas" / "contracts" / "protocolo.yaml"


def variacion_numpy(img512, rng):
    """Variaciones de aspecto (D8) sobre una imagen 512 uint8, con la misma funcion que usa el entrenamiento."""
    import torch

    from src.multitarea import variaciones_aspecto

    x = (torch.from_numpy(img512.astype(np.float32)) / 255.0 * 2 - 1).mul(1024.0)[None, None]
    g = torch.Generator().manual_seed(int(rng.integers(0, 2 ** 31 - 1)))
    y = variaciones_aspecto(x, g)[0, 0]
    return np.clip(((y / 1024.0 + 1) / 2 * 255).round().numpy(), 0, 255).astype(np.uint8)


def extractor_densenet():
    """Embeddings (1024) del DenseNet-121 de TorchXRayVision congelado, como la sonda de scripts/vetxray_etapa1.py."""
    import torch

    from src.multitarea import base_densenet

    features, _ = base_densenet(freeze_backbone=True)
    dispositivo = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    features = features.to(dispositivo).eval()

    def extraer(imagenes, lote=32):
        salida = []
        with torch.no_grad():
            for i in range(0, len(imagenes), lote):
                x = torch.from_numpy(np.stack(imagenes[i:i + lote]).astype(np.float32)).to(dispositivo)
                x = ((2.0 * (x / 255.0) - 1.0) * 1024.0).unsqueeze(1)
                h = torch.relu(features(x)).mean(dim=(2, 3))
                salida.append(h.cpu().numpy())
        return np.concatenate(salida)

    return extraer


def extractor_falso(imagenes):
    """Solo para --prueba: media y gradiente por bloque (no necesita pesos preentrenados)."""
    def uno(im):
        x = im.astype(np.float32)
        g = np.abs(np.diff(x, axis=1, prepend=x[:, :1]))
        return np.r_[x.reshape(4, 128, 4, 128).mean(axis=(1, 3)).ravel(), g.reshape(4, 128, 4, 128).mean(axis=(1, 3)).ravel()]

    return np.stack([uno(im) for im in imagenes])


def items_desde_manifiestos(carpeta, unne_dir, vx_dir, n, semilla):
    """Torax de perro balanceado: n placas de la UNNE y n de VetXRay (Fuji y Carestream segun la proporcion de la mezcla)."""
    import pandas as pd

    unne = pd.read_csv(Path(carpeta) / "manifiesto_unne.csv", dtype={"archivo": str, "grupo": str})
    vx = pd.read_csv(Path(carpeta) / "manifiesto_vetxray.csv", dtype={"archivo": str, "grupo": str})
    unne = unne[unne["y_region"] == 1]
    mezcla = vx[vx["en_mezcla"] == 1]
    frac_fuji = float((mezcla["fuente"] == "vx_fuji").mean()) if len(mezcla) else 0.5
    rng = np.random.default_rng(semilla)
    n_fuji = round(n * frac_fuji)
    elegidas = [(unne, "unne", n, Path(unne_dir)), (vx[vx["fuente"] == "vx_fuji"], "vx_fuji", n_fuji, Path(vx_dir)),
                (vx[vx["fuente"] == "vx_carestream8"], "vx_carestream8", n - n_fuji, Path(vx_dir))]
    items = []
    for tabla, fuente, k, base in elegidas:
        filas = tabla.iloc[rng.permutation(len(tabla))[:k]]
        items += [(fuente, g, leer_jpg454(base / f"{a}.jpg")) for a, g in zip(filas["archivo"], filas["grupo"])]
    return items


def items_sinteticos(n=24):
    from src.sintetico_unico import imagenes_por_fuente

    return [(f, f"{f}{i // 3}", im) for f, lista in imagenes_por_fuente(n_por_fuente=n, seed=0).items() for i, im in enumerate(lista)]


def medir(items, extractor, protocolo, semilla=0, versiones=("ig1",)):
    """Una condicion `sin_igualar` y, por cada version, la condicion sola y `<version>+variaciones`."""
    rng_var = np.random.default_rng(semilla)
    conds = {}
    for version in versiones:
        conds.update(condiciones_de_la_prueba(version, variacion=lambda im, rng: variacion_numpy(im, rng_var)))
    resultados = {c: evaluar_condicion(items, prep, extractor, pliegues=protocolo.get("pliegues", 5), semilla=semilla)
                  for c, prep in conds.items()}
    return resultados, veredicto(resultados, protocolo)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifiestos", default="")
    ap.add_argument("--unne-dir", default="")
    ap.add_argument("--vetxray-jpg", default="")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--n", type=int, default=400, help="Placas de cada dataset (por defecto 400 de la UNNE y 400 de VetXRay).")
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--versiones", default="ig1",
                    help="Versiones del procesamiento comun a medir, separadas por coma (ig1; la escalera ig2a a ig2d de la tarea T034).")
    ap.add_argument("--diagnostico", action="store_true",
                    help="Ademas mide donde esta la fuga: solo geometria, solo periferia y solo centro (informativo; no decide).")
    ap.add_argument("--diagnostico-version", default="ig1", help="Version con la que se prepara la placa para el diagnostico.")
    ap.add_argument("--prueba", action="store_true")
    ap.add_argument("--mlflow", choices=["si", "no"], default="si")
    ap.add_argument("--mlflow-dir", default="")
    a = ap.parse_args(argv)
    protocolo = yaml.safe_load(PROTOCOLO.read_text(encoding="utf-8"))["prueba_fuente"]
    if a.prueba:
        items, extractor = items_sinteticos(), extractor_falso
    else:
        if not (a.manifiestos and a.unne_dir and a.vetxray_jpg):
            print("faltan --manifiestos, --unne-dir y --vetxray-jpg (o usar --prueba)", file=sys.stderr)
            return 1
        items, extractor = items_desde_manifiestos(a.manifiestos, a.unne_dir, a.vetxray_jpg, a.n, a.semilla), extractor_densenet()
    versiones = tuple(v.strip() for v in a.versiones.split(",") if v.strip())
    resultados, veredictos = medir(items, extractor, protocolo, a.semilla, versiones)
    diagnostico = (diagnostico_de_fuga(items, extractor, a.diagnostico_version, protocolo.get("pliegues", 5), a.semilla)
                   if a.diagnostico else None)
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    contenido = {"protocolo": protocolo, "resultados": resultados, "veredicto": veredictos, "versiones": list(versiones)}
    if diagnostico is not None:
        contenido["diagnostico"] = {"version": a.diagnostico_version, **diagnostico}
    (salida / "prueba_fuente.json").write_text(json.dumps(contenido, indent=1, sort_keys=True), encoding="utf-8")
    for c, r in resultados.items():
        print(f"{c:<18} embeddings {r['embeddings']['global']:.3f}   estadisticas {r['estadisticas']['global']:.3f}   n {r['n_por_fuente']}")
    print("veredicto:", veredictos, f"(umbral: <= {protocolo['ba_maxima']} y baja >= {protocolo['baja_minima']})")
    if diagnostico is not None:
        print(f"diagnostico de la fuga (version {a.diagnostico_version}; balanced accuracy de la sonda de embeddings, 0,5 = no se puede adivinar):")
        for zona, r in diagnostico.items():
            print(f"  solo {zona:<10}", {k: round(v, 3) for k, v in r["embeddings"].items()})
    if a.mlflow == "si":
        _registrar(resultados, a, items)
    return 0


def _registrar(resultados, a, items):
    try:
        from src.seguimiento import carpeta_por_defecto, huella_pares, registrar_medicion

        huella = huella_pares([(g, "prueba_fuente") for _, g, _ in items])
        for condicion, r in resultados.items():
            registrar_medicion(
                0, f"prueba_fuente/{condicion}", a.mlflow_dir or carpeta_por_defecto(),
                {"script": "medir_fuente.py", "datos": "vetxray+unne", "huella_particion": huella, "alternativa": "prueba_fuente",
                 "especie": "perro", "procesamiento": condicion.split("+")[0], **({"humo": "si"} if a.prueba else {})},
                {"semilla": a.semilla, "procesamiento": condicion},
                {"n": sum(r["n_por_fuente"].values()), "fuente_ba_embeddings": r["embeddings"]["global"],
                 "fuente_ba_estadisticas": r["estadisticas"]["global"]},
                motivo_sin_auc="prueba de fuente: no mide AUC")
    except Exception as e:  # noqa: BLE001 - registrar nunca interrumpe
        print(f"MLflow: no se registro ({type(e).__name__})", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
