# Plan de implementación: Seguimiento de todas las mediciones con MLflow

**Rama**: `009-vetxray-prueba` | **Fecha**: 2026-11-25 | **Spec**: [spec.md](spec.md)

**Entrada**: Especificación de la funcionalidad en `specs/009-seguimiento-mediciones-mlflow/spec.md`

## Resumen

Extender el registro que hoy cubre solo el entrenamiento de la Etapa 0 en Colab (`scripts/entrenar_rapido_colab.py`, `docs/MLFLOW.md`) a las mediciones de las Etapas 1 y 2, con un solo módulo compartido y sin tocar la lógica numérica de ninguna medición.

Enfoque (detalle y alternativas en [research.md](research.md)):

1. **Un núcleo compartido** `src/seguimiento.py`: el envoltorio tolerante a fallos que hoy vive dentro del script de Colab (SQLite local volcado a Drive, reanudación, nunca interrumpe), generalizado a las tres etapas, más el saneo de privacidad, el grupo de semillas y el resumen.
2. **Registrar a partir de los resultados**, no de los bucles de entrenamiento: cada script de las Etapas 1 y 2 ya escribe un JSON de resultados; un **adaptador por script** (`src/seguimiento_adaptadores.py`) lo convierte en *mediciones normalizadas*. Los scripts solo agregan, al final de `main()`, una llamada protegida. El mismo adaptador sirve para el **importador** de mediciones históricas: un único camino de código para lo nuevo y lo viejo.
3. **Un registro, tres experimentos** (`vetxray-etapa0`, `vetxray-etapa1`, `vetxray-etapa2`) en un único `mlflow.db`.
4. **Grupo de semillas**: las 3 corridas comparten una etiqueta de grupo y la huella de partición; un resumen (`python -m src.seguimiento resumen`) da media, dispersión y avisa si las huellas de partición difieren.
5. **Harness**: nuevo subcomando `python -m harness seguimiento` que valida el contrato del registro (`contracts/registro-medicion.yaml`) contra el código y, si se pasa un registro, contra sus corridas (campos obligatorios y ausencia de identificadores).

## Contexto técnico

**Lenguaje/Versión**: Python 3.13 (Colab: la versión de su imagen; el código no usa nada específico de 3.13)

**Dependencias principales**: `mlflow>=2.12` (ya declarada en `requirements.txt`; el registro se prueba con 3.16), `numpy`, `pandas` y `scikit-learn` (ya declaradas). No se agrega ninguna dependencia nueva.

**Almacenamiento**: un archivo SQLite (`mlflow.db`) por Drive/máquina. En Colab: trabajo en `/content/mlflow_trabajo.db` y volcado atómico a Drive al terminar cada época o medición (API de copia de SQLite). Sin artefactos en MLflow.

**Pruebas**: pytest (tests nuevos sin torch para el núcleo, los adaptadores y el importador; prueba de humo con datos sintéticos para la integración en un script).

**Plataforma objetivo**: Windows (desarrollo) y Linux (Colab, GPU L4/T4/A100); sin rutas POSIX supuestas.

**Tipo de proyecto**: biblioteca interna + herramientas de línea de comandos (scripts) + verificación en el harness.

**Objetivos de rendimiento**: el registro de una medición completa tarda < 5 s y añade < 1 % al tiempo de una medición (las mediciones duran minutos u horas).

**Restricciones**: el registro nunca interrumpe ni altera una medición (FR-004); ningún identificador de paciente llega al registro (FR-010); los cuadernos de las Corridas 8, 8b y 9 no se tocan; sin servidor remoto.

**Escala/Alcance**: decenas de corridas (3 semillas × recetas × etapas) y varios cientos de métricas por corrida; el SQLite pesa menos de 5 MB.

## Verificación contra la constitution

*PUERTA: debe aprobarse antes de la investigación de la Fase 0. Volver a verificar después del diseño de la Fase 1.*

| Principio | Estado | Observación |
|-----------|--------|-------------|
| I. Spec primero | ✅ | Esta funcionalidad pasa por specify → plan → tasks → implement. |
| II. Specs basados en datos reales | ✅ | La spec y el adaptador se escriben contra las formas reales de los JSON de resultados (observadas en los 6 scripts), no supuestas. El importador se prueba además con archivos reales de Drive cuando estén disponibles. |
| III. Pruebas primero para los parsers | ✅ (aplica por analogía) | Los adaptadores son parsers de JSON: cada uno tiene su prueba escrita antes que el código (ver tasks). |
| IV. Protección de datos de pacientes | ✅ | Solo se registran conteos y huellas; saneo con lista de claves permitidas y rechazo de patrones de ID; la verificación del harness lo comprueba; `mlflow.db` ya está en `.gitignore`. |
| V. Simplicidad / sin etapas especulativas | ✅ con nota | No se construye nada nuevo de modelos; se registran mediciones **ya existentes**. No hay servidor, ni dashboards propios, ni entrenamiento nuevo. |
| Dependencias en `requirements.txt` | ✅ | Ninguna nueva. |
| Windows/PowerShell | ✅ | Rutas con `pathlib`; el volcado a Drive solo se activa si la ruta está en `/content/drive`. |

**Re-verificación tras el diseño (Fase 1)**: sin violaciones. Sin entradas en «Seguimiento de complejidad».

## Estructura del proyecto

### Documentación (esta funcionalidad)

```text
specs/009-seguimiento-mediciones-mlflow/
├── spec.md
├── plan.md              # Este archivo
├── research.md          # Fase 0
├── data-model.md        # Fase 1
├── quickstart.md        # Fase 1
├── contracts/
│   └── registro-medicion.yaml   # campos obligatorios y reglas de privacidad (lo lee el harness)
├── checklists/requirements.md
└── tasks.md             # Fase 2 (/speckit-tasks)
```

### Código fuente (raíz del repositorio)

```text
src/
├── seguimiento.py                # núcleo: Seguimiento (Etapa 0 ya hecho, generalizado), registrar_medicion, saneo, grupos, resumen, CLI
└── seguimiento_adaptadores.py    # JSON de resultados de cada script -> mediciones normalizadas
scripts/
├── importar_mediciones_mlflow.py # importador idempotente de resultados históricos
├── entrenar_rapido_colab.py      # usa src.seguimiento en lugar de su clase interna
└── vetxray_etapa1.py, vetxray_etapa2.py, vetxray_variantes.py, vetxray_a_unne.py,
    etapa1_comparacion.py, etapa1_colab.py   # una llamada protegida al final de main()
harness/
└── seguimiento.py                # `python -m harness seguimiento [--db RUTA]`; __main__.py lo enruta y `todo` lo incluye
tests/
├── test_seguimiento_nucleo.py
├── test_seguimiento_adaptadores.py
├── test_seguimiento_importador.py
├── test_seguimiento_privacidad.py
├── test_harness_seguimiento.py
└── test_entrenar_seguimiento.py  # ya existe; se adapta al núcleo compartido
docs/MLFLOW.md                    # se actualiza (uso, 3 semillas, importador, comparación entre Drives)
notebooks/colab/                  # los cuadernos que adopten el registro clonan la rama que contiene src/seguimiento.py
```

**Decisión de estructura**: proyecto único (Opción 1). El núcleo vive en `src/` (testeable, sin torch) y no en `scripts/` porque lo usan todos los scripts y el harness; los scripts de Colab ya hacen `sys.path.insert(os.getcwd())` e importan de `src/`, y si el módulo no existe en la rama clonada, el import falla de forma segura (registro desactivado, FR-004).

## Seguimiento de complejidad

Sin violaciones de la constitution que justificar.
