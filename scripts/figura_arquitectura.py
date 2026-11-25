"""Dibuja la Figura 1 del documento (arquitectura real y prevista, de punta a punta) con el estado actual: las tres etapas
conectadas a la aplicacion. Solo usa matplotlib. Sin datos de pacientes.

    python scripts/figura_arquitectura.py --salida docs/privado/documento/capturas/figura1_arquitectura.png
"""
import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

VERDE, AMBAR, GRIS, AZUL, ROJO = "#2e9e4f", "#e0a800", "#8a8f98", "#2f6fba", "#c0392b"


def caja(ax, x, y, w, h, texto, color, relleno="#ffffff", estilo="-", tam=9.5, negrita=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", linewidth=2, edgecolor=color,
                                facecolor=relleno, linestyle=estilo))
    ax.text(x + w / 2, y + h / 2, texto, ha="center", va="center", fontsize=tam, color="#1b1f24",
            fontweight="bold" if negrita else "normal", linespacing=1.25)


def flecha(ax, p0, p1, color="#444444", estilo="-", texto=None, desp=(0, 0.12), rad=0.0):
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=14, linewidth=1.8, color=color, linestyle=estilo,
                                 connectionstyle=f"arc3,rad={rad}"))
    if texto:
        ax.text((p0[0] + p1[0]) / 2 + desp[0], (p0[1] + p1[1]) / 2 + desp[1], texto, ha="center", va="bottom", fontsize=8.2,
                color="#444444", style="italic")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", required=True)
    a = ap.parse_args()
    fig, ax = plt.subplots(figsize=(13.5, 7.4), dpi=170)
    ax.set_xlim(0, 27)
    ax.set_ylim(0, 14.6)
    ax.axis("off")

    # fila superior: de la placa al informe
    w, h, y = 3.6, 2.3, 10.2
    xs = [0.4, 4.95, 9.5, 14.05, 18.6, 23.15]
    caja(ax, xs[0], y, w, h, "Equipo de radiografía\nFCR PRIMA (UNNE)\n.ddo / .hq", GRIS, tam=9)
    caja(ax, xs[1], y, w, h, "Extracción propia\nsrc/ddo_parser.py\n(.txt + imagen)", AZUL, tam=9)
    caja(ax, xs[2], y, w, h, "Etapa 0\n¿Es tórax canino?\nvalidada para uso", VERDE, "#eaf6ee", negrita=True, tam=9)
    caja(ax, xs[3], y, w, h, "Etapa 1\nsano / no sano\ndemostración\n(nivel «baja»)", AMBAR, "#fff7dd", tam=8.8)
    caja(ax, xs[4], y, w, h, "Etapa 2\n8 hallazgos\ndemostración\n(umbral 0,9)", AMBAR, "#fff7dd", tam=8.8)
    caja(ax, xs[5], y, w, h, "Borrador con\nconfianza y\ndescargo", AZUL, tam=9)
    for k in range(5):
        flecha(ax, (xs[k] + w, y + h / 2), (xs[k + 1], y + h / 2))

    # decision humana y salida
    caja(ax, xs[5], 6.4, w, 2.3, "Veterinario\nmatriculado:\nvalida, corrige\no descarta", VERDE, "#eaf6ee", negrita=True, tam=9)
    caja(ax, xs[5], 2.8, w, 2.3, "Informe cerrado\n+ listado de\nestudios", AZUL, tam=9)
    flecha(ax, (xs[5] + w / 2, y), (xs[5] + w / 2, 8.7))
    flecha(ax, (xs[5] + w / 2, 6.4), (xs[5] + w / 2, 5.1))

    # rama: no es torax
    caja(ax, 9.5, 6.0, 4.1, 2.7, "Si NO es tórax:\naviso en pantalla\n(nunca bloquea).\nSin hallazgos automáticos;\nse cargan a mano.",
         ROJO, "#fdecea", tam=8.6)
    flecha(ax, (xs[2] + w / 2, y), (xs[2] + w / 2, 8.7), color=ROJO, texto="NO_TORAX", desp=(1.1, -0.1))

    # entrenamiento
    caja(ax, 4.95, 2.8, 4.2, 2.3, "UNNE (placas propias)\nentrena la Etapa 0", GRIS, "#f3f4f6", tam=9)
    caja(ax, 12.2, 2.8, 9.3, 2.3, "VetXRay (Zenodo, CC BY 4.0, otro hospital)\nentrena las Etapas 1 y 2", GRIS, "#f3f4f6", tam=9)
    flecha(ax, (6.6, 5.1), (10.4, y), color="#888888", estilo=":", rad=-0.12)
    flecha(ax, (16.0, 5.1), (xs[3] + w / 2, y), color="#888888", estilo=":", rad=0.05)
    flecha(ax, (19.6, 5.1), (xs[4] + w / 2, y), color="#888888", estilo=":", rad=-0.05)
    ax.text(0.4, 7.5, "Aplicación web (app/):\nFastAPI + ONNX Runtime\n+ SQLite, un solo proceso\n(python -m app)", fontsize=8.8, color="#444444", va="center")

    # prevista
    caja(ax, 0.4, 0.3, 8.8, 1.7, "Nube pública (PREVISTA)\nbloqueada hasta anonimizar los datos de pacientes", GRIS, "#ffffff", "--", tam=8.6)
    ax.text(26.8, 0.35, "Trazo continuo: implementado  |  Trazo punteado: previsto\nVerde: validado para uso  |  Ámbar: demostración técnica",
            ha="right", va="bottom", fontsize=8.6, color="#444444")
    ax.set_title("Arquitectura real y prevista, de punta a punta (estado al 25/11/2026)", fontsize=13, fontweight="bold", loc="left")
    destino = Path(a.salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, bbox_inches="tight", facecolor="white")
    print("figura guardada en", destino)


if __name__ == "__main__":
    main()
