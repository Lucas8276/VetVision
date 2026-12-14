"""Dibuja la Figura 1 del documento (arquitectura real y prevista, de punta a punta) con el estado actual: el modelo unico con tres
salidas conectado a la aplicacion y desplegado como demostracion en AWS. Solo usa matplotlib. Sin datos de pacientes.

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
    y, h = 10.2, 2.3
    caja(ax, 0.4, y, 3.4, h, "Equipo de\nradiografía FCR\nPRIMA (UNNE)\n.ddo / .hq", GRIS, tam=8.6)
    caja(ax, 4.4, y, 3.4, h, "Extracción propia\nsrc/ddo_parser.py\n(.txt + imagen)", AZUL, tam=9)
    flecha(ax, (3.8, y + h / 2), (4.4, y + h / 2))

    # modelo unico con tres salidas
    ax.add_patch(FancyBboxPatch((8.4, 8.5), 13.0, 4.7, boxstyle="round,pad=0.02,rounding_size=0.12", linewidth=2, edgecolor=AZUL,
                                facecolor="#f6f9fd"))
    ax.text(14.9, 12.65, "Modelo único con tres salidas (DenseNet-121, versión 18)", ha="center", va="center", fontsize=9.6,
            fontweight="bold", color="#1b1f24")
    sw, sy, sh = 3.9, 9.0, 2.7
    sx = [8.7, 12.9, 17.1]
    caja(ax, sx[0], sy, sw, sh, "Región\n¿es tórax?\nP(tórax) ≥ 0,8\nvalidada para uso", VERDE, "#eaf6ee", negrita=True, tam=8.8)
    caja(ax, sx[1], sy, sw, sh, "Triaje\nsano / no sano\ndemostración\nAUC 0,81\n(VetXRay)", AMBAR, "#fff7dd", tam=8.8)
    caja(ax, sx[2], sy, sw, sh, "Hallazgos (5)\ndemostración\numbral 0,9\nAUC macro 0,79\n(VetXRay)", AMBAR, "#fff7dd", tam=8.8)
    flecha(ax, (sx[0] + sw, sy + sh / 2), (sx[1], sy + sh / 2))
    flecha(ax, (sx[1] + sw, sy + sh / 2), (sx[2], sy + sh / 2))
    flecha(ax, (7.8, y + h / 2), (8.4, y + h / 2))

    # borrador, decision humana y salida
    bx, bw = 22.2, 4.4
    caja(ax, bx, y, bw, h, "Borrador con\nconfianza y\ndescargo", AZUL, tam=9)
    flecha(ax, (21.4, y + h / 2), (bx, y + h / 2))
    caja(ax, bx, 6.4, bw, 2.3, "Veterinario\nmatriculado:\nvalida, corrige\no descarta", VERDE, "#eaf6ee", negrita=True, tam=9)
    caja(ax, bx, 2.8, bw, 2.3, "Informe cerrado\n+ listado de\nestudios", AZUL, tam=9)
    flecha(ax, (bx + bw / 2, y), (bx + bw / 2, 8.7))
    flecha(ax, (bx + bw / 2, 6.4), (bx + bw / 2, 5.1))

    # rama: no es torax
    caja(ax, 8.7, 5.6, 3.9, 2.1, "Si NO es tórax:\naviso en pantalla\n(nunca bloquea).\nHallazgos a mano.", ROJO, "#fdecea", tam=8.4)
    flecha(ax, (sx[0] + sw / 2, sy), (sx[0] + sw / 2, 7.7), color=ROJO, texto="NO_TORAX", desp=(1.1, -0.45))

    # entrenamiento y registro
    caja(ax, 0.4, 2.8, 14.4, 2.3, "Entrenamiento en Colab (GPU), 60 épocas\nUNNE (placas propias): región\nVetXRay (Zenodo, CC BY 4.0, otro hospital): triaje y hallazgos",
         GRIS, "#f3f4f6", tam=9)
    caja(ax, 15.6, 2.8, 6.0, 2.3, "Registro MLflow y compuertas\nG1 a G10 + aprobación humana\nONNX publicado", GRIS, "#f3f4f6", tam=8.8)
    flecha(ax, (14.8, 3.95), (15.6, 3.95))
    flecha(ax, (18.6, 5.1), (18.6, 8.5), color="#888888", estilo=":")
    ax.text(0.4, 7.4, "Aplicación web (app/): FastAPI +\nONNX Runtime + SQLite. Muestra la\ncomparativa con los modelos separados\ny los mapas de activación por salida.",
            fontsize=8.6, color="#444444", va="center")

    # despliegue
    caja(ax, 0.4, 0.3, 10.6, 1.7, "Despliegue en AWS (EC2, Ohio):\nDocker + Caddy, HTTPS y clave.\nDatos anonimizados.", AZUL, "#ffffff", tam=8.6)
    ax.text(26.8, 0.35, "Trazo continuo: flujo de la aplicación  |  Trazo punteado: publicación del modelo\nVerde: validado para uso  |  Ámbar: demostración técnica",
            ha="right", va="bottom", fontsize=8.6, color="#444444")
    ax.set_title("Arquitectura de punta a punta (estado al 13/12/2026)", fontsize=13, fontweight="bold", loc="left")
    destino = Path(a.salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, bbox_inches="tight", facecolor="white")
    print("figura guardada en", destino)


if __name__ == "__main__":
    main()
