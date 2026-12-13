# Modelo de datos: Seguimiento de mediciones

Todo vive en un único `mlflow.db`. Las entidades de la spec se representan así.

## Experimento

| Nombre | Contenido |
|--------|-----------|
| `vetxray-etapa0` | Entrenamientos de la puerta de región (TORAX / NO_TORAX), con métricas por época |
| `vetxray-etapa1` | Mediciones de sano / no sano (VetXRay, UNNE, comparaciones, variantes) |
| `vetxray-etapa2` | Mediciones de hallazgos (una corrida por medición completa; las AUC por hallazgo van como métricas) |

## Corrida

**Etiquetas (obligatorias)** — texto corto, sin identificadores:

| Etiqueta | Valores | Significado |
|----------|---------|-------------|
| `origen` | `registrada` \| `importada` | cómo llegó al registro |
| `estado_medicion` | `terminada` \| `fallida` \| `incompleta` | FR-013 |
| `fuente` | `colab` \| `local` | dónde corrió |
| `commit` | hash corto o `desconocido` | versión del código |
| `script` | nombre del script | quién la produjo |
| `datos` | `vetxray` \| `unne` \| `vetxray+unne` | datos usados |
| `huella_particion` | hash de 12 caracteres o `desconocida` | FR-007 |
| `grupo_semillas` | hash de 12 caracteres | FR-005; corridas del mismo grupo difieren solo en la semilla |

**Etiquetas solo de importadas**: `parametros_reconstruidos` (lista separada por comas), `parametros_desconocidos` (lista), `clave_importacion` (hash; idempotencia, FR-009).

**Parámetros** (los del comando, saneados): `semilla`, `epocas`, `batch`, `lr_cabeza`, `brazo`/`metodo`, `n_extra`, etc. Cualquier clave fuera del contrato lleva prefijo `param.`.

**Métricas** (escala 0–1; ausentes si no se pudieron calcular, con `motivo_sin_auc` como etiqueta, FR-014):

| Métrica | Significado |
|---------|-------------|
| `auc` | AUC principal de la medición |
| `auc_ic95_inf`, `auc_ic95_sup` | IC95 por bootstrap de pacientes |
| `n` | imágenes o estudios medidos |
| `n_pacientes` | pacientes distintos (conteo) |
| `bal_acc` | balanced accuracy, si el script la calcula |
| `auc_fold_<k>` | AUC por fold/pliegue, si existe |
| `auc/<hallazgo>` e `auc_ic95_inf/<hallazgo>`… | solo Etapa 2: una por hallazgo |
| otras propias del script | con el nombre original del script, p. ej. `img_bal`, `est_auc` |

La Etapa 0 conserva sus métricas por época (`train_loss`, `val_loss`, `val_acc`, `val_balanced_acc`, …), con `step` = época.

## Grupo de semillas (derivado, no se almacena)

Conjunto de corridas con igual `grupo_semillas`. El resumen calcula: n de semillas, media y desvío de `auc`, mínimo y máximo, y el conjunto de `huella_particion` (debe tener un solo elemento).

## Reglas de validación

1. Toda corrida tiene las etiquetas obligatorias; una `terminada` tiene `auc` (o `motivo_sin_auc`) y `n` (los controles que el script informa sin `n` usan el tamaño del conjunto medido; una **importada** puede no traer `n`: no se inventa).
2. `origen = importada` ⇒ existen `parametros_reconstruidos`, `parametros_desconocidos` y `clave_importacion`.
3. Dos corridas con la misma `clave_importacion` no pueden coexistir (idempotencia).
4. Ningún valor de etiqueta, parámetro o nombre coincide con un patrón de identificador de paciente (ver D7 de `research.md`).
5. Las corridas de un mismo `grupo_semillas` tienen la misma `huella_particion` y distinta `semilla`.

## Transiciones de `estado_medicion`

Al empezar un script se crea una corrida provisoria `incompleta`. Al terminar bien, se registra **una corrida `terminada` por cada medición** del archivo de resultados y la provisoria se retira. Si el script muere sin cerrar, la provisoria queda `incompleta`; si termina con una excepción, queda `fallida` (y la excepción sigue su curso). Repetir el mismo comando reutiliza la corrida de la misma medición, sin duplicar (FR-012).
