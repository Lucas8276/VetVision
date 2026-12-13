"""Clona el dataset de entrenamiento (jpg + txt) reemplazando el identificador y el nombre
del paciente, para poder subir la copia a un entorno cloud (Colab, AWS, etc.) sin los
identificadores reales. Ver CLAUDE.md / docs/MEMORIA.md: "anonimizar antes de cualquier subida
a la nube" (Ley 25.326, specs/data-contract.spec.yaml).

Que hace, campo por campo del .txt (ver src/parser_fcr.py para el formato real):
- "ID del paciente": se reemplaza por un pseudonimo secuencial (PAC-000001, PAC-000002, ...),
  no por un hash. Un hash de un nombre corto de mascota (ej. "koki") es trivial de revertir
  por fuerza bruta con un diccionario de nombres comunes, asi que hashear NO alcanza como
  anonimizacion real aca.
- Se preserva el sufijo "-N" del ID si lo tiene (visita distinta del mismo animal, ver
  src/particion.py:_SUFIJO_NUMERICO), para que la particion por paciente siga agrupando
  exactamente igual que con el ID real.
- "Nombre del paciente": se elimina (no lo usa ningun parser, no hace falta para entrenar).
- "Fecha de exposición": se recorta al año (se pierde dia y mes; el desglose por anio que ya
  se usa en las evaluaciones no lo necesita mas preciso).
- El resto de las lineas (Sexo, Región anatómica, Nombre del menú de exposición, Modalidad,
  Institución) se copian tal cual: no identifican al paciente por si solas.

Que NO hace (limitaciones a tener en cuenta antes de subir la copia):
- No toca el contenido de los .jpg. Si el equipo de rayos X alguna vez graba texto superpuesto
  en los pixeles de la imagen (no confirmado para este equipo), esta anonimizacion no lo
  detecta ni lo tapa.
- No copia .ddo/.hq/.std/.dsp/.edk/.edr: el pipeline de entrenamiento (src/dataset.py) solo lee
  .txt + .jpg, asi que esos otros formatos ni se procesan ni se suben.
- El mapa pseudonimo -> identificador real se guarda en un archivo LOCAL aparte (nunca dentro
  de la carpeta clonada que se sube a la nube). Ese archivo sigue siendo un dato personal: no
  se sube a ningun lado ni se versiona.

Uso:
    python scripts/anonimizar_dataset_para_cloud.py <origen> <destino> [--mapa RUTA]

Ejemplo:
    python scripts/anonimizar_dataset_para_cloud.py \
        "C:\\Users\\Usuario\\Music\\DatasetVetVision" \
        "C:\\Users\\Usuario\\Music\\DatasetVetVision_anonimizado"
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

_SUFIJO_NUMERICO = re.compile(r"^(.+?)(-\d+)$")
_ANIO = re.compile(r"(19|20)\d{2}")


def _base_y_sufijo(id_paciente):
    valor = re.sub(r"\s+", "", id_paciente).upper()
    m = _SUFIJO_NUMERICO.match(valor)
    if m:
        return m.group(1), m.group(2)
    return valor, ""


def _leer_campos(txt_path):
    campos = {}
    orden = []
    with open(txt_path, encoding="utf-8") as f:
        for linea in f:
            if ":" not in linea:
                continue
            clave, valor = linea.split(":", 1)
            clave = clave.strip()
            campos[clave] = valor.strip()
            orden.append(clave)
    return campos, orden


def anonimizar_dataset(origen: Path, destino: Path, mapa_path: Path):
    origen, destino, mapa_path = Path(origen), Path(destino), Path(mapa_path)
    destino.mkdir(parents=True, exist_ok=True)

    jpgs_por_stem = {p.stem: p for p in origen.glob("*.jpg")}
    mapa_pseudonimos = {}  # base normalizada (en memoria, nunca impresa) -> pseudonimo
    siguiente_pseudonimo = 1

    n_copiados = 0
    n_sin_jpg = 0
    n_sin_id = 0

    for txt_path in sorted(origen.glob("*.txt")):
        jpg_path = jpgs_por_stem.get(txt_path.stem + "_pesado") or jpgs_por_stem.get(txt_path.stem)
        if jpg_path is None:
            n_sin_jpg += 1
            continue

        campos, orden = _leer_campos(txt_path)
        id_paciente = campos.get("ID del paciente")

        if id_paciente:
            base, sufijo = _base_y_sufijo(id_paciente)
            if base not in mapa_pseudonimos:
                # Sin guion antes del numero: src/particion.py le quita a cualquier ID el sufijo
                # final "-N" (lo interpreta como visita distinta del mismo animal). Un pseudonimo
                # con guion ("PAC-000001") quedaria con ese "-000001" recortado y COLAPSARIA a
                # todos los pacientes sin sufijo original en un mismo grupo "PAC" (bug real, visto
                # en la Corrida 6 de Colab: particion de 8010 train / 5 val en vez de ~80/20).
                mapa_pseudonimos[base] = f"PAC{siguiente_pseudonimo:06d}"
                siguiente_pseudonimo += 1
            campos["ID del paciente"] = mapa_pseudonimos[base] + sufijo
        else:
            n_sin_id += 1

        campos.pop("Nombre del paciente", None)

        fecha = campos.get("Fecha de exposición")
        if fecha:
            m = _ANIO.search(fecha)
            campos["Fecha de exposición"] = m.group(0) if m else fecha

        lineas = [f"{clave}:{campos[clave]}" for clave in orden
                  if clave in campos and clave != "Nombre del paciente"]
        (destino / txt_path.name).write_text("\n".join(lineas) + "\n", encoding="utf-8")
        shutil.copy2(jpg_path, destino / jpg_path.name)
        n_copiados += 1

    # El mapa queda FUERA de destino (la carpeta que se sube) y nunca se imprime en pantalla.
    mapa_path.parent.mkdir(parents=True, exist_ok=True)
    with open(mapa_path, "w", encoding="utf-8") as f:
        json.dump({v: k for k, v in mapa_pseudonimos.items()}, f, ensure_ascii=False, indent=1)

    print(f"Estudios copiados y anonimizados: {n_copiados}", flush=True)
    print(f"Pacientes distintos (pseudonimizados): {len(mapa_pseudonimos)}", flush=True)
    print(f".txt sin .jpg correspondiente (no copiados): {n_sin_jpg}", flush=True)
    if n_sin_id:
        print(f".txt sin 'ID del paciente' (copiados sin pseudonimizar ese campo): {n_sin_id}", flush=True)
    print(f"Mapa pseudonimo -> id real (NO subir, NO versionar): {mapa_path}", flush=True)
    print(f"Carpeta lista para subir a la nube: {destino}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("origen", help="Carpeta con el dataset real (jpg + txt)")
    parser.add_argument("destino", help="Carpeta donde se escribe la copia anonimizada")
    parser.add_argument("--mapa", default=None,
                         help="Ruta del mapa pseudonimo->id real (default: al lado de --destino, "
                              "NUNCA dentro del repositorio ni de la carpeta que se sube)")
    args = parser.parse_args()

    destino_path = Path(args.destino)
    mapa_default = destino_path.parent / f"{destino_path.name}_mapa_pseudonimos.json"
    anonimizar_dataset(args.origen, args.destino, Path(args.mapa) if args.mapa else mapa_default)
