# Cuadernos de Colab

Los cuadernos clonan la rama del repositorio desde GitHub y llaman a los scripts de `scripts/`, así que **la carpeta en la
que viva cada uno no afecta cómo corre**. Para abrirlos en Colab: GitHub → *Open in Colab*, o subir el `.ipynb`.

| Carpeta | Para qué sirve | Cuadernos |
|---|---|---|
| `unico/` | **Modelo único con tres salidas** (spec 010). Correr en orden: `00` → `01` → `02` → `03` | `colab_unico_00_preparar`, `_01_etapa0_mezclada`, `_02_linea_base`, `_03_tres_cabezas` |
| `etapa0/` | Puerta TORAX / NO_TORAX: Corridas 7 a 9 y la Etapa 0 con VetXRay | `colab_corrida7` a `colab_corrida9`, `colab_etapa0_v2_unne_mas_vetxray` |
| `etapa1/` | Triaje sano / no sano: comparaciones y prueba exploratoria | `colab_etapa1_comparacion_*`, `colab_etapa1_exploratoria` |
| `vetxray/` | Pruebas con el dataset público VetXRay (preparación, Etapas 1 y 2, variantes, VetXRay → UNNE) | `colab_vetxray_*` |

## Reglas

- Las Corridas 7, 8, 8b y 9 (`etapa0/`) están **protegidas**: `scripts/sincronizar_cuadernos.py` no las toca, porque
  conservan el script con el que se corrió cada una (reproducibilidad). La protección es por nombre de archivo, no por carpeta.
- Para sincronizar el script embebido de un cuaderno: `python scripts/sincronizar_cuadernos.py notebooks/colab/<carpeta>/<cuaderno>.ipynb --rama <rama>`.
- Cuaderno nuevo: ponerlo en la carpeta que corresponda y agregarlo a esta tabla.
