"""Importa mediciones historicas (archivos de resultados .json) al registro de MLflow (specs/009, US3).

Cada medicion queda como una corrida marcada `origen=importada`, con la lista de parametros que se reconstruyeron
(los que se dan con --param) y los que quedaron `desconocido`. Importar dos veces lo mismo no duplica.

Uso:
    python scripts/importar_mediciones_mlflow.py <archivo.json|carpeta> --etapa 1 --db mlflow/mlflow.db \
        --param epocas=12 --param batch=16 --datos vetxray --script vetxray_etapa1.py --fuente-nombre "Etapa 1 VetXRay, Drive"

No bajes a esta carpeta nada con identificadores: los resultados .json solo traen metricas agregadas.
Los parametros solo se reconstruyen con lo que conste en ENTRENAMIENTOS.md o las bitacoras; no se adivinan.
"""
import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.seguimiento import importar_archivo, valor_seguro  # noqa: E402


def _param(texto):
    if "=" not in texto:
        raise argparse.ArgumentTypeError(f"usa clave=valor (recibido: {valor_seguro(texto)!r})")
    k, v = texto.split("=", 1)
    return k.strip(), v.strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ruta", help="archivo .json o carpeta con resultados")
    ap.add_argument("--etapa", type=int, choices=(1, 2), required=True)
    ap.add_argument("--db", default="mlflow/mlflow.db", help="archivo mlflow.db del registro (se crea si no existe)")
    ap.add_argument("--param", action="append", type=_param, default=[], help="parametro reconstruido, clave=valor (repetible)")
    ap.add_argument("--datos", default="desconocido", choices=("vetxray", "unne", "vetxray+unne", "desconocido"))
    ap.add_argument("--script", default="desconocido")
    ap.add_argument("--fuente-nombre", default=None, help="texto corto que dice de donde salen estos resultados")
    args = ap.parse_args(argv)
    r = importar_archivo(args.ruta, args.etapa, Path(args.db).resolve().parent, dict(args.param), args.datos, args.script,
                         args.fuente_nombre)
    print(f"{r['nuevas']} nuevas, {r['ya_importadas']} ya importadas, {r['omitidos']} omitidos ({args.db})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
