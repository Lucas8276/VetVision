"""Figura comparativa de las corridas registradas en MLflow (apartado 9.2 del documento).

Lee `docs/resultados/corridas_mlflow.csv` (lo genera `scripts/exportar_resultados_mlflow.py`) y dibuja,
para cada etapa, la media de las tres semillas de las configuraciones que marcan el camino hasta el
modelo vigente, con su desvio muestral. No calcula nada nuevo: agrupa las corridas ya medidas.

    python scripts/graficar_corridas_mlflow.py --salida docs/resultados/comparacion_corridas.png
"""

from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

CSV_POR_DEFECTO = Path("docs/resultados/corridas_mlflow.csv")
SALIDA_POR_DEFECTO = Path("docs/resultados/comparacion_corridas.png")

# Configuraciones que se muestran, de la mas simple al modelo vigente. Cada una se identifica por los
# campos del CSV. "tipo" decide el color: linea_base, protocolo, exploracion o vigente.
CONFIGURACIONES = [
    ("Línea base\n(un modelo por etapa)", "linea_base", {"alternativa": "linea_base"}),
    ("Modelo único, receta completa,\n15 épocas", "protocolo",
     {"alternativa": "a", "receta": "completa", "ponderacion": "igual", "variante": "", "candidato": ""}),
    ("Modelo único, receta parcial,\n15 épocas", "protocolo",
     {"alternativa": "a", "receta": "parcial", "ponderacion": "igual", "variante": "", "candidato": "",
      "epocas": "15"}),
    ("Receta parcial, 30 épocas\n(exploración)", "exploracion", {"variante": "e30"}),
    ("Receta parcial, 60 épocas\n(exploración)", "exploracion", {"variante": "e60"}),
    ("Receta parcial, 60 épocas\n(protocolo, vigente)", "vigente", {"candidato": "e60"}),
]
COLORES = {"linea_base": "#6b7280", "protocolo": "#2563eb", "exploracion": "#93c5fd", "vigente": "#d97706"}
ETAPAS = [
    ("0", "Etapa 0 — tórax / no tórax\n(exactitud balanceada)"),
    ("1", "Etapa 1 — sano / no sano\n(AUC)"),
    ("2", "Etapa 2 — hallazgos\n(AUC macro de 5)"),
]


def _coma(valor: float, decimales: int = 4) -> str:
    return f"{valor:.{decimales}f}".replace(".", ",")


def _coincide(fila: dict, filtro: dict) -> bool:
    return all(fila[campo] == valor for campo, valor in filtro.items())


def resumir(filas: list[dict], etapa: str, filtro: dict) -> tuple[float, float, int]:
    """Media, desvio muestral y cantidad de semillas del unico grupo de semillas que cumple el filtro."""
    grupos = defaultdict(list)
    for fila in filas:
        if fila["etapa"] == etapa and _coincide(fila, filtro):
            grupos[fila["grupo_semillas"]].append(float(fila["valor"]))
    grupos = {g: v for g, v in grupos.items() if len(v) >= 3}
    if len(grupos) != 1:
        raise SystemExit(f"Etapa {etapa}, filtro {filtro}: se esperaba un grupo de semillas y hay {len(grupos)}")
    valores = next(iter(grupos.values()))
    return statistics.mean(valores), statistics.stdev(valores), len(valores)


def corrida4_remedida(filas: list[dict]) -> float | None:
    valores = [float(f["valor"]) for f in filas if f["etapa"] == "0" and f["corrida"] == "corrida4_remedida"]
    return statistics.mean(valores) if valores else None


def graficar(csv_ruta: Path, salida: Path) -> None:
    with open(csv_ruta, encoding="utf-8", newline="") as f:
        filas = [fila for fila in csv.DictReader(f) if fila["humo"] != "si"]

    figura, ejes = plt.subplots(1, 3, figsize=(13, 5.2), sharey=True)
    figura.subplots_adjust(wspace=0.12)
    y = list(range(len(CONFIGURACIONES)))[::-1]
    for eje, (etapa, titulo) in zip(ejes, ETAPAS, strict=True):
        extremos = []
        for posicion, (_, tipo, filtro) in zip(y, CONFIGURACIONES, strict=True):
            media, desvio, _ = resumir(filas, etapa, filtro)
            extremos += [media - desvio, media + desvio]
            eje.errorbar(media, posicion, xerr=desvio, fmt="o", color=COLORES[tipo], ecolor=COLORES[tipo],
                         elinewidth=2, capsize=4, markersize=8 if tipo == "vigente" else 6)
            eje.annotate(f"{_coma(media)} ± {_coma(desvio)}", (media, posicion), textcoords="offset points",
                         xytext=(0, 10), ha="center", fontsize=8,
                         fontweight="bold" if tipo == "vigente" else "normal")
        if etapa == "0":
            referencia = corrida4_remedida(filas)
            if referencia is not None:
                extremos.append(referencia)
                eje.axvline(referencia, color="#9ca3af", linestyle=":", linewidth=1.2)
                eje.text(referencia, y[0] + 0.62, "Corrida 4 re-medida\n(una medición)", fontsize=7,
                         color="#6b7280", ha="center", va="bottom")
        minimo, maximo = min(extremos), max(extremos)
        margen = (maximo - minimo) * 0.12
        eje.set_xlim(minimo - margen, maximo + margen)
        eje.set_title(titulo, fontsize=10)
        eje.xaxis.set_major_locator(MaxNLocator(4))
        eje.xaxis.set_major_formatter(lambda valor, _: _coma(valor, 3))
        eje.grid(axis="x", color="#e5e7eb", linewidth=0.8)
        eje.set_axisbelow(True)
        for lado in ("top", "right", "left"):
            eje.spines[lado].set_visible(False)
        eje.tick_params(axis="y", length=0)
        eje.set_ylim(-0.6, len(CONFIGURACIONES) - 0.1)
    ejes[0].set_yticks(y, [nombre for nombre, _, _ in CONFIGURACIONES], fontsize=8.5)
    figura.text(0.5, 0.01,
                "Media de 3 semillas (42, 43 y 44) y desvío muestral. Naranja: modelo vigente; azul claro: "
                "exploraciones, que no entran en la tabla de decisión.",
                ha="center", fontsize=8, color="#374151")
    figura.tight_layout(rect=(0, 0.04, 1, 1))
    salida.parent.mkdir(parents=True, exist_ok=True)
    figura.savefig(salida, dpi=200)
    plt.close(figura)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", type=Path, default=CSV_POR_DEFECTO)
    parser.add_argument("--salida", type=Path, default=SALIDA_POR_DEFECTO)
    args = parser.parse_args()
    graficar(args.csv, args.salida)
    print(f"Figura escrita en {args.salida}")


if __name__ == "__main__":
    main()
