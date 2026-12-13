"""Arma `GUIA_DEMO.md` a partir de `resultados_por_imagen.csv` (salida de demo_bateria.py): alcance por grupo y un
conjunto concreto de imagenes recomendadas para la demo (lo que funciona, los casos frontera y las fallas honestas).
La salida queda en docs/privado/demo/ (no va a git)."""
import argparse
import shutil
from pathlib import Path

import pandas as pd

CLASES = ["alveolar_pattern", "bronchial_pattern", "cardiomegaly", "interstitial_pattern", "mass", "megaesophagus",
          "pleural_effusion", "pneumothorax"]


def rel(base, ruta):
    try:
        return str(Path(ruta).resolve().relative_to(base.resolve())).replace("\\", "/")
    except ValueError:
        return str(ruta).replace("\\", "/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", default="docs/privado/demo")
    a = ap.parse_args()
    base = Path(a.demo)
    d = pd.read_csv(base / "resultados_por_imagen.csv")
    d["e2max"] = d[[f"e2_{c}" for c in CLASES]].max(axis=1)
    d["top"] = d[[f"e2_{c}" for c in CLASES]].idxmax(axis=1).str.replace("e2_", "")

    def elegir(df, n, orden, asc=False):
        return df.sort_values(orden, ascending=asc).head(n)

    destino = base / "IMAGENES_DEMO"
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    contador = [0]

    def fila(f, que, etiqueta=""):
        """Copia la imagen a IMAGENES_DEMO con un numero y una etiqueta, y devuelve la fila de la tabla."""
        contador[0] += 1
        nombre = f"{contador[0]:02d}_{etiqueta}_{Path(f.ruta).name}"
        shutil.copyfile(f.ruta, destino / nombre)
        sub = f" / {f.subgrupo}" if isinstance(f.subgrupo, str) and f.subgrupo else ""
        return (f"| `IMAGENES_DEMO/{nombre}` | {f.grupo}{sub} | {f.region} {f.region_conf:.2f} | {f.e1_p_nosano:.2f} | "
                f"{f.top} {f.e2max:.2f} | {que} |")

    L = ["# Guía de la demo: qué imágenes usar y qué esperar", "",
         "Generada con la batería de pruebas (`scripts/demo_bateria.py`) sobre los tres modelos reales de la aplicación. "
         "Las cifras son sobre muestras chicas (entre 3 y 30 imágenes por grupo): sirven para elegir imágenes y conocer el "
         "alcance, no como medición. Criterio: *funciona* = hallazgo propuesto con p ≥ 0,9 (o rechazo correcto de lo que no es "
         "tórax canino); *frontera* = p entre 0,5 y 0,9; *falla* = el resto.", "",
         "## 1. Alcance actual por grupo", "", "| Grupo | n | Funciona | Frontera | Falla | Lectura |", "|---|---|---|---|---|---|"]
    lecturas = {
        "no_radiografia": "las 9 imágenes que no son radiografías se rechazan en la puerta de región",
        "humano_torax": "la mayoría se rechaza; algunas se aceptan como tórax (la puerta no sabe de especies)",
        "otro_animal": "casi todo se rechaza",
        "canino_otro": "las regiones que no son tórax se rechazan; el tórax externo (pocas imágenes) también se rechazó",
        "gato_otro": "similar al canino: depende de la fuente de la imagen",
        "unne_no_torax": "cráneo, cervical, extremidades y pelvis se rechazan; el abdomen suele incluir tórax y se acepta",
        "unne_sano": "la mayoría cae en frontera: la Etapa 2 propone hallazgos débiles en placas sanas",
        "unne_no_sano": "casi todas en frontera: hay señal débil",
        "unne_hallazgo": "derrame pleural y neumotórax son los que mejor salen; masa no se detecta",
        "vetxray_sano": "sin falsos positivos fuertes; las fallas son de la puerta de región (rechaza tórax de otro hospital)",
        "vetxray_hallazgo": "derrame pleural funciona; los demás hallazgos quedan en frontera con este umbral",
    }
    for g, x in d.groupby("grupo"):
        L.append(f"| {g} | {len(x)} | {100*(x.veredicto=='funciona').mean():.0f} % | {100*(x.veredicto=='frontera').mean():.0f} % | "
                 f"{100*(x.veredicto=='falla').mean():.0f} % | {lecturas.get(g, '')} |")
    v = d[d.fuente == "VetXRay"]
    u = d[d.grupo.isin(["unne_sano", "unne_no_sano", "unne_hallazgo"])]
    L += ["", f"- **Puerta de región:** acepta como tórax el {100*(u.region=='TORAX').mean():.0f} % del tórax de la UNNE, pero solo el "
              f"{100*(v.region=='TORAX').mean():.0f} % del tórax de VetXRay (la puerta se entrenó solo con la UNNE). En la aplicación "
              "una placa rechazada igual se procesa: muestra un aviso y no bloquea.",
          "- **Etapa 1 (sano / no sano):** siempre se muestra con nivel «baja»; su probabilidad no informa en la UNNE.",
          "- **Etapa 2 (hallazgos):** umbral 0,9 (conservador). Con ese umbral el único hallazgo que se detecta de forma fiable es el "
          "derrame pleural; masa, intersticial y megaesófago casi no llegan a 0,9.", ""]

    L += ["## 2. Imágenes recomendadas para la demo", "",
          "Las imágenes están copiadas y numeradas en `IMAGENES_DEMO/` (rutas relativas a `docs/privado/demo/`); se suben como "
          "archivo jpg. **Si la puerta de región rechaza una imagen, la app ya no propone hallazgos automáticos** (solo avisa y deja "
          "cargarlos a mano), así que la columna «Hallazgo máximo» de las filas rechazadas es solo informativa.", "",
          "| Imagen | Grupo | Región (conf.) | Etapa 1 p(no sano) | Hallazgo máximo | Qué mostrar |", "|---|---|---|---|---|---|"]
    ok_torax = d[d.region == "TORAX"]
    bloques = [
        ("**Rechazo correcto** (no es una radiografía)", d[(d.grupo == "no_radiografia") & (d.veredicto == "funciona") & (d.subgrupo == "foto_china")], 1, "e1_p_nosano", True),
        ("**Rechazo correcto** (cráneo de la UNNE)", d[(d.grupo == "unne_no_torax") & (d.subgrupo == "CRANEO") & (d.veredicto == "funciona")], 1, "region_conf", False),
        ("**Funciona**: tórax sano sin hallazgos (UNNE)", ok_torax[(ok_torax.grupo == "unne_sano") & (ok_torax.veredicto == "funciona")], 2, "e2max", True),
        ("**Funciona**: tórax no sano con hallazgo (UNNE)", ok_torax[(ok_torax.grupo == "unne_no_sano") & (ok_torax.veredicto == "funciona")], 2, "e2max", False),
        ("**Funciona**: derrame pleural (UNNE)", ok_torax[(ok_torax.grupo == "unne_hallazgo") & (ok_torax.subgrupo == "pleural_effusion") & (ok_torax.veredicto == "funciona")], 2, "e2_pleural_effusion", False),
        ("**Funciona**: derrame pleural (VetXRay)", ok_torax[(ok_torax.grupo == "vetxray_hallazgo") & (ok_torax.subgrupo == "pleural_effusion") & (ok_torax.veredicto == "funciona")], 2, "e2_pleural_effusion", False),
        ("**Funciona**: neumotórax (VetXRay)", ok_torax[(ok_torax.grupo == "vetxray_hallazgo") & (ok_torax.subgrupo == "pneumothorax") & (ok_torax.veredicto == "funciona")], 1, "e2_pneumothorax", False),
        ("**Funciona**: tórax sano (VetXRay)", ok_torax[(ok_torax.grupo == "vetxray_sano") & (ok_torax.veredicto == "funciona")], 2, "e2max", True),
        ("**Frontera**: placa sana con hallazgo débil (UNNE)", ok_torax[(ok_torax.grupo == "unne_sano") & (ok_torax.veredicto == "frontera")], 2, "e2max", False),
        ("**Frontera**: hallazgo entre 0,5 y 0,9 (VetXRay)", ok_torax[(ok_torax.grupo == "vetxray_hallazgo") & (ok_torax.veredicto == "frontera")], 2, "e2max", False),
        ("**Falla honesta**: placa sana con hallazgo fuerte (UNNE)", d[(d.grupo == "unne_sano") & (d.veredicto == "falla") & (d.region == "TORAX")], 1, "e2max", False),
        ("**Falla honesta**: radiografía humana aceptada como tórax", d[(d.grupo == "humano_torax") & (d.veredicto == "falla")], 1, "region_conf", False),
        ("**Falla honesta**: tórax de VetXRay rechazado por la puerta de región", d[(d.grupo.isin(["vetxray_sano", "vetxray_hallazgo"])) & (d.region == "NO_TORAX")], 1, "region_conf", False),
    ]
    etiquetas = ["rechazo_no_radiografia", "rechazo_craneo_unne", "ok_sano_unne", "ok_no_sano_unne", "ok_derrame_unne",
                 "ok_derrame_vetxray", "ok_neumotorax_vetxray", "ok_sano_vetxray", "frontera_sana_unne", "frontera_vetxray",
                 "falla_sana_con_hallazgo", "falla_humano_aceptado", "falla_region_vetxray"]
    for (titulo, df, n, col, asc), etiqueta in zip(bloques, etiquetas):
        L.append(f"| {titulo} | | | | | |")
        for _, f in elegir(df, n, col, asc).iterrows():
            L.append(fila(f, f.motivo, etiqueta))
    L += ["", "## 3. Carpetas", "",
          "- `IMAGENES_DEMO/`: las imágenes recomendadas, numeradas por orden de la tabla de la sección 2.",
          "- `seleccion/funciona|frontera|falla/<grupo>/`: imágenes elegidas por veredicto (hasta 6, 4 y 4 por grupo).",
          "- `informe.html`: todas las imágenes con miniatura, región, Etapa 1 y veredicto (ábrelo en el navegador).",
          "- `resultados_por_imagen.csv` y `resumen_por_grupo.csv`: las cifras completas.",
          "- `externas/manifiesto.csv`: fuente y licencia de cada imagen externa (hay que citarla si se muestra).",
          "- `imagenes/`: las imágenes generadas y las de VetXRay convertidas a jpg.", "",
          "## 4. Qué decir en la demo", "",
          "- La puerta de región filtra lo que no es tórax canino de nuestro hospital y avisa.",
          "- La Etapa 1 y la Etapa 2 son propuestas que valida el veterinario; la probabilidad no es un porcentaje de acierto.",
          "- Funcionan mejor con hallazgos grandes (derrame pleural, neumotórax) y peor con los sutiles (masa, intersticial).",
          "- No están validadas en nuestro hospital: sobre placas de la UNNE están cerca del azar. Es una demostración técnica.",
          "- Imágenes de VetXRay: Banzato T., Burti S., Zotti A., Wodzinski M. (2026), Zenodo, DOI 10.5281/zenodo.23762009 (CC BY 4.0)."]
    (base / "GUIA_DEMO.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("GUIA_DEMO.md escrita")


if __name__ == "__main__":
    main()
