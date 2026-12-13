"""Sincroniza los cuadernos de Colab con los scripts del repositorio (specs/009, T024).

Los cuadernos escriben los scripts con celdas `%%writefile <archivo>.py` (copia pegada). Cuando el script cambia,
la copia queda vieja. Este comando reemplaza cada celda `%%writefile X.py` por el contenido actual de
`scripts/X.py` (si existe), y con --rama cambia el `--branch` del `git clone`.

Los cuadernos de las Corridas 7, 8, 8b y 9 estan PROTEGIDOS: conservan el script con el que se corrieron, para poder
reproducirlas, y este comando se niega a tocarlos.

Uso:
    python scripts/sincronizar_cuadernos.py notebooks/colab/vetxray/colab_vetxray_etapa1.ipynb [...] [--rama 009-vetxray-prueba]
"""
import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROTEGIDOS = frozenset({
    "colab_corrida7_finetune_completo.ipynb",
    "colab_corrida8_finetune_completo_30ep.ipynb",
    "colab_corrida8b_semilla.ipynb",
    "colab_corrida9_etiquetas_corregidas.ipynb",
})
_WRITEFILE = re.compile(r"^%%writefile\s+(\S+\.py)\s*\n")


def sincronizar(cuaderno, scripts_dir=RAIZ / "scripts", rama=None):
    """Devuelve {"celdas": [scripts actualizados], "rama": bool}. Escribe el cuaderno solo si algo cambio."""
    cuaderno, scripts_dir = Path(cuaderno), Path(scripts_dir)
    if cuaderno.name in PROTEGIDOS:
        sys.exit(f"{cuaderno.name} esta protegido: conserva el script con el que se corrio la corrida (reproducibilidad).")
    crudo = cuaderno.read_text(encoding="utf-8")
    nb = json.loads(crudo)
    actualizadas, cambio_rama = [], False
    for celda in nb["cells"]:
        if celda.get("cell_type") != "code":
            continue
        fuente = "".join(celda["source"])
        m = _WRITEFILE.match(fuente)
        if m and (scripts_dir / m.group(1)).exists():
            nuevo = f"%%writefile {m.group(1)}\n" + (scripts_dir / m.group(1)).read_text(encoding="utf-8")
            if nuevo != fuente:
                celda["source"] = nuevo.splitlines(keepends=True)
            actualizadas.append(m.group(1))
        elif rama and "git clone" in fuente and "--branch" in fuente:
            nuevo = re.sub(r"--branch\s+\S+", f"--branch {rama}", fuente)
            if nuevo != fuente:
                celda["source"] = nuevo.splitlines(keepends=True)
                cambio_rama = True
    salida = json.dumps(nb, ensure_ascii=False, indent=1) + ("\n" if crudo.endswith("\n") else "")
    if salida != crudo:
        cuaderno.write_text(salida, encoding="utf-8", newline="")
    return {"celdas": actualizadas, "rama": cambio_rama}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cuadernos", nargs="+")
    ap.add_argument("--rama", help="rama que deben clonar los cuadernos")
    args = ap.parse_args(argv)
    for c in args.cuadernos:
        r = sincronizar(c, rama=args.rama)
        print(f"{Path(c).name}: scripts {', '.join(r['celdas']) or '-'} | rama {'actualizada' if r['rama'] else 'sin cambio'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
