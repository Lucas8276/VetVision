"""Prepara las placas de la UNNE en alta calidad, en el MISMO formato que se uso para VetXRay.

El jpg que genera el equipo es una version reducida (unos 373x454 px) de la placa; el PNG de 16 bits que se
decodifica del .hq mide miles de pixeles por lado, pero viene en bruto: con la polaridad invertida y con una
orientacion distinta en cada placa. Este script:
  1) alinea el PNG tomando el jpg como guia (rotacion/volteo y polaridad elegidos por correlacion);
  2) estira el contraste por percentiles 2 a 98 (como en la conversion de VetXRay), 8 bits;
  3) reduce a lado mayor = 1024 px (INTER_AREA) y guarda un jpg `<stem>.jpg` sin metadatos.
Despues el entrenamiento aplica el mismo `normalizar_jpg_veterinario` (CLAHE + 512) que a VetXRay.

Solo se procesan las placas con etiqueta de Etapa 1 (`etiquetas_etapa1_anonimas.csv`). Los nombres de archivo
son los del equipo (FCRxx), no hay nombres de pacientes ni metadatos. Deja un reporte con la alineacion elegida
y la correlacion, para detectar las placas dudosas.
"""
import argparse
import csv
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

CORR_MINIMA = 0.5   # por debajo la alineacion se considera dudosa y se marca en el reporte


def _transformar(img, k, volteo):
    q = np.rot90(img, k)
    if volteo:
        q = q[:, ::-1]
    return np.ascontiguousarray(q)


def alinear_con_guia(png, guia):
    """Elige entre las 8 rotaciones/volteos la que mejor correlaciona con la imagen guia (jpg reducido).

    Devuelve (imagen_alineada, info). Si el signo de la correlacion es negativo, la polaridad esta invertida
    y se invierte la imagen. Prefiere las orientaciones cuya forma coincide con la de la guia.
    """
    guia = guia.astype(np.float32)
    h, w = guia.shape
    candidatos = []
    for k in range(4):
        for volteo in (False, True):
            q = _transformar(png, k, volteo)
            candidatos.append((k, volteo, q))
    mismas_formas = [c for c in candidatos if abs(c[2].shape[0] / c[2].shape[1] - h / w) <= 0.05]
    pool = mismas_formas or candidatos
    mejor = None
    for k, volteo, q in pool:
        chica = cv2.resize(q.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
        if chica.std() == 0 or guia.std() == 0:
            continue
        c = float(np.corrcoef(chica.ravel(), guia.ravel())[0, 1])
        if mejor is None or abs(c) > abs(mejor[0]):
            mejor = (c, k, volteo, q)
    if mejor is None:
        raise ValueError("no se pudo alinear (imagen sin contraste)")
    c, k, volteo, q = mejor
    invertida = c < 0
    if invertida:
        q = q.max() - q
    info = {"rot90": k, "volteo": bool(volteo), "correlacion": round(c, 4), "invertida": bool(invertida),
            "forma_coincide": bool(mismas_formas)}
    return q, info


def a_8bits_percentiles(img, bajo=2, alto=98):
    """Estira el contraste por percentiles (sobre una muestra, es mas rapido) y pasa a uint8."""
    muestra = img[::4, ::4]
    lo, hi = np.percentile(muestra, [bajo, alto])
    return (np.clip((img.astype(np.float32) - lo) / max(float(hi - lo), 1e-6), 0, 1) * 255).astype(np.uint8)


def reducir_lado_mayor(img, lado=1024):
    h, w = img.shape[:2]
    if max(h, w) <= lado:
        return img
    f = lado / max(h, w)
    return cv2.resize(img, (round(w * f), round(h * f)), interpolation=cv2.INTER_AREA)


def procesar_placa(stem, dir_datos, dir_salida, lado=1024):
    png = cv2.imread(str(Path(dir_datos) / f"{stem}.png"), cv2.IMREAD_UNCHANGED)
    guia = cv2.imread(str(Path(dir_datos) / f"{stem}.jpg"), cv2.IMREAD_GRAYSCALE)
    if png is None or guia is None:
        raise FileNotFoundError(f"falta el png o el jpg de {stem}")
    alineada, info = alinear_con_guia(png.astype(np.float32), guia)
    salida = reducir_lado_mayor(a_8bits_percentiles(alineada), lado)
    ok = cv2.imwrite(str(Path(dir_salida) / f"{stem}.jpg"), salida, [cv2.IMWRITE_JPEG_QUALITY, 95])
    if not ok:
        raise OSError(f"no se pudo escribir {stem}.jpg")
    info.update({"stem": stem, "forma_png": f"{png.shape[1]}x{png.shape[0]}", "forma_salida": f"{salida.shape[1]}x{salida.shape[0]}",
                 "dudosa": abs(info["correlacion"]) < CORR_MINIMA})
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", required=True, help="carpeta con <stem>.png (16 bits) y <stem>.jpg (reducido)")
    ap.add_argument("--csv", required=True, help="etiquetas_etapa1_anonimas.csv (columna stem)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--lado", type=int, default=1024)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    cv2.setNumThreads(1)
    salida = Path(args.out)
    salida.mkdir(parents=True, exist_ok=True)
    stems = []
    with open(args.csv, encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f):
            stems.append(fila["stem"])
    stems = sorted(set(stems))

    def uno(s):
        try:
            return procesar_placa(s, args.datos, salida, args.lado)
        except Exception as ex:  # una placa con problema no corta el resto
            return {"stem": s, "error": str(ex), "dudosa": True}

    with ThreadPoolExecutor(args.workers) as ex:
        filas = list(ex.map(uno, stems))
    # Respaldo: en las placas con error o con alineacion dudosa se usa el jpg original (reducido) para no
    # perder imagenes y mantener el mismo conjunto (mismas placas y estudios); queda marcado en el reporte.
    for x in filas:
        x["respaldo_jpg_original"] = bool(x.get("dudosa") or "error" in x)
        if x["respaldo_jpg_original"]:
            shutil.copyfile(Path(args.datos) / f"{x['stem']}.jpg", salida / f"{x['stem']}.jpg")
    campos = ["stem", "rot90", "volteo", "invertida", "correlacion", "forma_coincide", "forma_png", "forma_salida", "dudosa",
              "respaldo_jpg_original", "error"]
    with open(salida / "reporte_alineacion.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    con_error = [x for x in filas if "error" in x]
    dudosas = [x for x in filas if x.get("dudosa") and "error" not in x]
    print(f"{len(stems)} placas | alta calidad {len(stems) - len(con_error) - len(dudosas)} | "
          f"con error {len(con_error)} | alineacion dudosa (|corr| < {CORR_MINIMA}) {len(dudosas)} | "
          f"con respaldo del jpg original {len(con_error) + len(dudosas)}")
    print("TERMINADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
