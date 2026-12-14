# VetVision AI

Sistema de diagnóstico radiológico veterinario asistido por IA para radiografías de **perros y gatos**,
pensado como una alternativa en español para Latinoamérica a soluciones como SignalPET (EE.UU.).

Es el Proyecto Final de Grado (PFG) de Ingeniería en Sistemas de Información de la Universidad de la
Cuenca del Plata (Corrientes, Argentina), con intención real de viabilidad comercial. Autores: Stiven y
Lucas. **Prototipo académico: no es un dispositivo médico certificado.**

> Este README es la referencia general del proyecto. El detalle de cada entrenamiento (configuración,
> resultados por época, duración, decisiones) está en [ENTRENAMIENTOS.md](ENTRENAMIENTOS.md).

## Resultado en una mirada

**Estado al 2026-12-13.** El modelo vigente es un **modelo único con tres salidas** (región, triaje sano / no
sano y hallazgos) sobre una sola red DenseNet-121: la versión 18 de `vetvision-unico` en el registro de
modelos, promovida el 2026-12-10 con las diez compuertas de promoción aprobadas y la aprobación de una
persona. Media y desvío entre tres semillas (42, 43 y 44), con partición por paciente:

| Salida | Qué mide | Dónde se mide | Resultado |
|---|---|---|---|
| Etapa 0 | Tórax / no tórax (exactitud balanceada) | 1.385 placas de la UNNE | **0,9159 ± 0,0026** |
| Etapa 1 | Sano / no sano (AUC) | Conjunto público VetXRay | 0,8103 ± 0,0046 |
| Etapa 2 | Cinco hallazgos (AUC macro) | Conjunto público VetXRay | 0,7921 ± 0,0050 |

**Lectura honesta:** solo la Etapa 0 está validada sobre los datos del hospital de origen. Las Etapas 1 y 2 se
miden sobre un conjunto público y están conectadas a la aplicación como demostración técnica; el objetivo de
AUC superior a 0,85 en los hallazgos **no se alcanzó**. La tabla de todas las corridas, exportada del registro
de mediciones, está en [docs/resultados/corridas_mlflow.md](docs/resultados/corridas_mlflow.md); el
seguimiento con MLflow, en [docs/MLFLOW.md](docs/MLFLOW.md).

Antes del modelo único, el modelo oficial fue la Etapa 0 sola (Corrida 4: 91,45 % de exactitud balanceada
sobre 1.601 imágenes, con partición por paciente). Sus primeras corridas (la 3 partía por imagen y por eso
su 92,45 % está algo inflado; detalle en [ENTRENAMIENTOS.md](ENTRENAMIENTOS.md)):

| # | Configuración | Épocas | Resultado | Lectura |
|---|---|---|---|---|
| 1 | Backbone congelado (validación rápida) | 3 | 81,22 % accuracy | Validó el pipeline completo por primera vez; destapó 3 bugs reales |
| 2 | Backbone congelado | 15 | 85,17 % exactitud balanceada | Se **estancó** desde la época ~4: el límite era la capacidad del modelo, no las épocas |
| 3 | **Fine-tuning parcial** (`denseblock4` + `norm5`) | 15 | **92,45 %** exactitud balanceada | Siguió mejorando hasta la última época, sin sobreajuste |

## Cómo está pensado el sistema

Es una **cascada**: cada etapa filtra lo que llega a la siguiente.

```mermaid
flowchart LR
    A["Radiografía"] --> B{"Etapa 0<br/>¿Tórax?"}
    B -- "No tórax" --> X["Se descarta del<br/>pipeline torácico"]
    B -- "Tórax" --> C{"Etapa 1<br/>¿Sano / no sano?"}
    C -- "Sano" --> Y["Fin"]
    C -- "No sano" --> D["Etapa 2<br/>¿Qué patología?"]
```

| Etapa | Qué hace | Estado |
|---|---|---|
| **0** | Clasificador binario TÓRAX / NO TÓRAX | **Implementada, entrenada y validada sobre la UNNE** |
| 1 | Triaje sano / no sano | Entrenada con VetXRay; en la UNNE solo hay una medición exploratoria (pocos casos con diagnóstico) |
| 2 | Hallazgos torácicos (cardiomegalia, patrón alveolar, bronquial e intersticial, efusión pleural) | Entrenada con VetXRay; sin validación clínica |

Desde el 2026-12-09 las tres etapas salen de **un solo modelo** (`specs/010-modelo-unico-tres-salidas`); los
tres modelos separados se conservan como alternativa.

**Por qué la Etapa 0 es binaria:** todas las patologías de la Etapa 2 son torácicas, así que las demás
regiones (cuello, abdomen, pelvis, extremidades, cráneo) no necesitan clasificarse entre sí: alcanza con
descartarlas. Además es la **única etapa que no depende de anotación clínica**, porque su etiqueta sale
automáticamente de la metadata de cada estudio.

## Datos

- **Origen:** radiografías reales del Hospital de Clínicas de la Facultad de Ciencias Veterinarias
  (F.C.V., UNNE), capturadas con un equipo Fujifilm FCR PRIMA (radiografía computarizada).
- **Volumen usado:** 8.015 imágenes (de 8.158 estudios extraídos; los ~143 restantes no tienen imagen
  decodificada). Reparto de clases: 4.219 NO TÓRAX y 3.796 TÓRAX (52,6 % / 47,4 %, sin desbalance fuerte).
- **Validación:** 80/20 con semilla fija (42). Las Corridas 1 a 3 partían por imagen (6.412 de entrenamiento
  y 1.603 de validación); desde la Corrida 4 la partición es **por paciente**, para que ningún paciente quede
  en los dos lados. Los índices de validación se guardan junto al modelo para reevaluar sobre el mismo conjunto.
- **Conjunto público complementario:** VetXRay (9.882 radiografías torácicas de perros y gatos anotadas,
  CC BY 4.0, DOI 10.5281/zenodo.23762009), usado para las Etapas 1 y 2.
- **Etiquetas de la Etapa 0:** salen del campo "región anatómica" del `.txt` de cada estudio. Un estudio
  con región desconocida se **excluye**, nunca se fuerza a una clase (en el dataset actual: 0 excluidos).

### El problema de extraer los datos (y cómo se resolvió)

El equipo guarda cada radiografía en 8 archivos internos y su visor oficial depende de un componente
obsoleto de Windows. Se hizo **ingeniería inversa** del formato:

- El `.ddo` (metadata) tiene una estructura parecida a DICOM pero **no es DICOM válido**: la longitud de
  cada campo ocupa siempre 4 bytes. Se escribió un parser propio en Python ([src/ddo_parser.py](src/ddo_parser.py)).
- El `.hq` resultó ser **JPEG-Lossless de 16 bits**, de mayor calidad que el jpg que exporta el sistema;
  se decodifica a PNG sin pérdida.
- Por estudio se conserva: `.ddo` original + `.txt` de metadata legible + `.png` de 16 bits + `.jpg`
  procesado. El resto (`.dsp`, `.std`, `.edk`, `.edr`, miniatura) se aparta sin borrarse.

Detalle técnico completo: [formato_ddo_hq_FCR_PRIMA.md](formato_ddo_hq_FCR_PRIMA.md). Script de
extracción: [limpiar_datos_fcr.py](limpiar_datos_fcr.py) (corre primero en modo simulación).

> **El dataset no está en el repositorio** (contiene datos de pacientes). Las imágenes y archivos
> del equipo están en `.gitignore`. La anonimización previa a cualquier subida a la nube se hizo con
> procedimientos manuales; no hay una herramienta automática en el repositorio.

## Modelo y entrenamiento

- **Backbone:** DenseNet-121 preentrenado en radiografías de **tórax humano** (TorchXRayVision). No existe
  un modelo fundacional veterinario: toda la literatura parte de un backbone humano y lo ajusta.
- **Técnica:** *transfer learning* con **fine-tuning parcial**. Se entrena la capa de salida nueva y solo
  el último bloque denso (`denseblock4`) más `norm5`: **2,16 M de los 6,95 M de parámetros**. Las capas
  tempranas (bordes, texturas) quedan congeladas porque son genéricas y con ~6.400 imágenes de
  entrenamiento sería fácil sobreajustar.
- **Learning rate diferenciado:** `1e-4` para la capa nueva y `1e-5` (10 veces menos) para el backbone, para
  no destruir lo que ya sabe.
- **Preprocesamiento:** jpg en escala de grises → **CLAHE** (contraste local) → 512 × 512 → normalización al
  rango ~[-1024, 1024] que espera TorchXRayVision. **1 solo canal**, no RGB.
- **Entrenamiento:** Adam, pérdida CrossEntropy, batch 8, 15 épocas, en **CPU** (~8 h por corrida de 15
  épocas; la GPU de la máquina es AMD y PyTorch solo acelera con CUDA de forma directa).
- **Criterio de promoción:** exactitud **balanceada** ≥ 90 % (no accuracy simple, que puede esconder un mal
  desempeño en la clase minoritaria). Se guarda el checkpoint de la **mejor época**, no el de la última.

### Lecciones aprendidas (bugs reales encontrados al correr todo por primera vez)

1. **Emparejamiento por prefijo:** la búsqueda de imágenes por `glob("FCR1*")` podía asociar la metadata de un
   paciente con la imagen de otro (`FCR1` con `FCR10.jpg`). Corregido con búsqueda por nombre exacto.
2. **Canales:** el backbone espera 1 canal y el código convertía a RGB (3 canales).
3. **Escala de píxeles:** se usaba `[0, 1]` pero TorchXRayVision espera ~`[-1024, 1024]`.

Los tres tienen test de regresión. Más contexto en [ENTRENAMIENTOS.md](ENTRENAMIENTOS.md), Corrida 1.

## Tecnologías

**Usadas en el entrenamiento y la demo:**

| Tecnología | Versión | Para qué |
|---|---|---|
| Python | 3.13 | Lenguaje de todo el proyecto |
| PyTorch | 2.14 | Deep learning: modelo, entrenamiento, optimizador |
| TorchXRayVision | 1.5.4 | DenseNet-121 preentrenado en tórax y su normalización de entrada |
| OpenCV | 5.0 | Lectura de imágenes, CLAHE, redimensionado |
| NumPy | 2.5 | Arrays de imagen |
| scikit-learn | 1.9 | Métricas: exactitud balanceada, accuracy, F1 |
| MLflow | 3.16 | Seguimiento de hiperparámetros y métricas por época |
| Pillow + pylibjpeg | 12.3 / 2.1 | Solo en la extracción: decodificar `.hq` (JPEG-Lossless) y guardar PNG de 16 bits |
| ONNX | 1.22 | Exportación del modelo a formato portable |
| pytest | | 562 tests automáticos |
| spec-kit | | Flujo de desarrollo guiado por especificaciones (ver más abajo) |

**Declaradas en `requirements.txt` pero sin uso todavía** (no atribuirlas en la presentación):
`pandas` y `dvc` (está inicializado pero sin remoto configurado, no versiona nada). `albumentations`
pasó a usarse el 2026-11-18 (`src/dataset.py::construir_augmentacion_entrenamiento`, `--augmentar`
en `src/train.py`) y `onnxruntime` lo usa `app/` (MVP web) desde el commit `db25e43`.

## Cómo correrlo

### Instalación

```bash
python -m venv venv
venv\Scripts\activate          # Windows; en Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
```

En **Windows**, la primera vez que se descarga el modelo base de TorchXRayVision hay que definir
`PYTHONIOENCODING=utf-8` (PowerShell: `$env:PYTHONIOENCODING = "utf-8"`); si no, la descarga se corta por un
carácter de su barra de progreso.

### Tests, entrenamiento y evaluación

```bash
pytest tests                                     # 562 tests
python -m harness                                # contratos + guardia de datos personales + tests

python -m src.train --data-dir <ruta_al_dataset_limpio> --epochs 15 --batch-size 8 --lr 1e-4 \
    --unfreeze-layers denseblock4,norm5          # la configuración de la Corrida 3
python -m src.evaluate --data-dir <ruta_al_dataset_limpio> --model-path models/etapa0_region.pt
python -m src.export_onnx --model-path models/etapa0_region.pt
mlflow ui                                        # gráficos por época en localhost:5000
```

El entrenamiento deja `models/etapa0_region.pt` (mejor época) y `models/etapa0_region_val_indices.json`
(qué imágenes quedaron fuera del entrenamiento). Sin `--unfreeze-layers` el backbone queda 100 % congelado.

### MVP web

Carga una radiografía, corre la puerta de región y el modelo de hallazgos (si existe), y deja
validar, corregir o descartar cada hallazgo hasta cerrar el informe. Un solo comando (con el
entorno activado):

```bash
python -m app
```

Abre `http://127.0.0.1:8000/`. Pasos de uso y detalle en [specs/004-mvp-web/quickstart.md](specs/004-mvp-web/quickstart.md).

> Los modelos (`models/vetvision_unico.onnx`, o los tres separados) **no se versionan** (`models/` está en
> `.gitignore`): ver *Pesos del modelo* más abajo. Si no están, la aplicación arranca
> igual y lo avisa; la carga de estudios responde con un error claro hasta que el archivo esté
> presente. El MVP no necesita el dataset: la base y las imágenes cargadas se guardan en `data/app/`
> (también gitignorado).
>
> La demo anterior de una sola pantalla (`server.py`, `VetVision Demo.dc.html`) quedó reemplazada por
> este MVP y se retiró del repositorio (2026-11-17).

## Despliegue

Dos formas de levantar la aplicación web desde una máquina limpia. Ninguna necesita el dataset ni GPU.

**1. Local (la que se usa en la defensa).**

```bash
git clone https://github.com/Lucas8276/VetVision.git && cd VetVision
python -m venv venv && venv\Scripts\activate     # Linux/Mac: source venv/bin/activate
pip install -r requirements-lock.txt              # versiones exactas (requirements.txt = mínimos)
# colocar los pesos en models/ (ver más abajo)
python -m app                                     # http://127.0.0.1:8000/
```

**2. Contenedor en un servidor** (solo inferencia en CPU, con ONNX Runtime): `Dockerfile`,
`requirements-app.txt` y `deploy/` (docker compose, Caddy como proxy con clave, Terraform para una
instancia EC2). Pasos completos, costos medidos y lo que falta antes de usarla con datos reales:
[docs/DESPLIEGUE-AWS.md](docs/DESPLIEGUE-AWS.md).

**Pesos del modelo.** No se versionan (`models/` está en `.gitignore`) y no se publican: se conservan en la
carpeta de Google Drive del equipo. Para correr la aplicación hace falta alguno de estos dos caminos:

- **Obtenerlos:** pedir a los autores el archivo del modelo vigente, `vetvision_unico.onnx` (28.206.964 bytes,
  versión 18 de `vetvision-unico`), y copiarlo en `models/`. Con ese solo archivo la aplicación usa el modelo
  único; si no está, busca los tres modelos separados (`etapa0_region.onnx`, `etapa1_sano_no_sano.onnx` y
  `etapa2_hallazgos.onnx`, con sus `.onnx.data`).
- **Sustituirlos:** entrenar de nuevo con el conjunto público VetXRay (CC BY 4.0, DOI en la sección
  Datos) siguiendo los comandos de *Tests, entrenamiento y evaluación*, y exportar con
  `python -m src.export_onnx`.

Sin pesos la aplicación arranca igual y avisa; la carga de estudios responde con un error claro hasta
que el archivo esté presente. Verificación de una corrida limpia: `GET /api/salud` devuelve 200 y
`python -m harness` termina con código 0.

## Estructura del repositorio

```
├── src/                    # código del modelo
│   ├── ddo_parser.py       #   parser del .ddo binario (formato tipo DICOM, reverse-engineered)
│   ├── parser_fcr.py       #   lee el .txt de metadata y normaliza región/vista/especie
│   ├── preprocessing.py    #   CLAHE + redimensionado a 512x512, 1 canal
│   ├── dataset.py          #   Dataset de PyTorch y etiquetado TORAX / NO_TORAX
│   ├── model.py            #   DenseNet-121 + cabeza nueva, con fine-tuning parcial
│   ├── train.py            #   entrenamiento (MLflow, mejor checkpoint, semilla fija)
│   ├── evaluate.py         #   exactitud balanceada sobre el conjunto de validación fijo
│   └── export_onnx.py      #   exportación a ONNX
├── app/                    # MVP web: API (FastAPI), inferencia con ONNX Runtime, SQLite e interfaz
├── scripts/                # preparación de datos, entrenamiento del modelo único, mediciones y exportaciones
├── limpiar_datos_fcr.py    # extracción y clasificación de los archivos del equipo de rayos X
├── harness/                # verificación automática: contratos, guardia de datos, tests
├── tests/                  # 562 tests automáticos
├── specs/                  # especificaciones (ver más abajo)
├── notebooks/              # exploración del dataset; en colab/, los cuadernos de entrenamiento
├── docs/                   # arquitectura, MLflow, despliegue, memoria del proyecto y resultados exportados
├── deploy/                 # docker compose, Caddy y Terraform (ver docs/DESPLIEGUE-AWS.md)
├── Dockerfile              # imagen de la aplicación (solo inferencia en CPU)
├── ENTRENAMIENTOS.md       # bitácora de cada corrida de entrenamiento
├── formato_ddo_hq_FCR_PRIMA.md   # ingeniería inversa del formato del equipo
└── CLAUDE.md               # guía de trabajo del repositorio para el asistente de código
```

`models/` y `data/` existen solo localmente (ignorados por git).

## Metodología: desarrollo guiado por especificaciones (SDD)

Se usa [spec-kit](https://github.com/github/spec-kit): cada feature pasa por
**constitution → specify → plan → tasks → implement**, y los documentos quedan en `specs/NNN-nombre/`.
Las reglas del proyecto están en `.specify/memory/constitution.md` (cinco principios: spec primero, specs
basados en datos reales, test-first para parsers, protección de datos de pacientes y simplicidad).

| Feature | Qué cubre | Estado |
|---|---|---|
| `001-fcr-metadata-extraction` | Parser del `.ddo` y del `.txt`, decodificación del `.hq` | Implementada |
| `002-etapa0-torax-clasificador` | Clasificador binario de Etapa 0 | Implementada y entrenada |
| `003-harness-verificacion-automatica` | CI, validación automática de specs contra el código, guardia de datos personales | Implementada (`python -m harness`, CI `verificar`) |
| `004-mvp-web` | Aplicación web: carga, validación de hallazgos y consulta de estudios | Implementada (`python -m app`) |
| `005-harness-v2` | Ampliación del harness | Implementada |
| `007-evaluacion-modelo` | Protocolo de evaluación y partición por paciente | Implementada en parte (el informe completo queda pendiente) |
| `008-etiquetas-diagnosticos` | Cruce de los diagnósticos transcriptos con el dataset | Implementada |
| `009-seguimiento-mediciones-mlflow` | Registro de mediciones con MLflow | Implementada |
| `010-modelo-unico-tres-salidas` | Modelo único, tabla de decisión y compuertas de promoción | Implementada; modelo promovido el 2026-12-10 |

Además hay tres contratos en `specs/*.spec.yaml` (tensores del modelo, etiquetas, datos). El harness
(`python -m harness contratos`) compara parte de sus campos contra el código en cada cambio y en CI; los
campos que todavía no tienen verificador se informan como `sin_verificacion`. Ya hubo desvíos reales
entre contrato y código, y por eso existe ese control.

## Limitaciones conocidas

- **Errores en imágenes con más de tórax:** el modelo falla más cuando, además del tórax, se ven las patas
  u otras zonas, porque cada estudio tiene una sola etiqueta de región. En una muestra de 120 imágenes de
  validación acertó 112 (93 %).
- **Solo la Etapa 0 está validada sobre los datos de la UNNE.** Las Etapas 1 y 2 se entrenaron y midieron con
  el conjunto público VetXRay; sus probabilidades no están calibradas para el hospital de origen y no hay
  validación clínica.
- Solo perros: los felinos quedaron fuera del alcance evaluado.
- La anonimización de datos de pacientes se hizo con procedimientos manuales; no hay una herramienta
  automática en el repositorio.
- El despliegue en AWS es de demostración, sin datos de pacientes (ver [docs/DESPLIEGUE-AWS.md](docs/DESPLIEGUE-AWS.md)).

## Próximos pasos

1. Validar las Etapas 1 y 2 sobre placas de la UNNE con diagnóstico (hoy hay pocos casos) y con una
   revisión clínica.
2. Calibrar las probabilidades de triaje y de hallazgos para el hospital de origen.
3. Ampliar el harness: verificadores para los campos de contrato que hoy quedan `sin_verificacion`.
4. Automatizar la anonimización y configurar el versionado del dataset (DVC).
5. Incorporar felinos cuando haya datos suficientes.

## Guía para armar la presentación

**Mensajes que el proyecto sostiene con evidencia:**

- Se resolvió un problema real de acceso a datos (formato propietario sin software disponible) por
  ingeniería inversa.
- Una cascada de etapas, donde la primera no necesita anotación clínica y ya funciona con 91,45 % de
  exactitud balanceada sobre pacientes que el modelo no vio (Corrida 4), y un modelo único que hoy da las
  tres salidas.
- La mejora de 85 % a 92 % vino de una decisión de ingeniería medida (fine-tuning parcial), no de "entrenar
  más": la Corrida 2 demostró que más épocas no ayudaban.
- Rigor: semilla fija, conjunto de validación reproducible, métrica que no se infla con el desbalance,
  tests de regresión de cada bug encontrado.

**Qué decir con honestidad:** el modelo falla en imágenes con anatomía mezclada; solo la primera etapa
está validada sobre los datos propios; el objetivo de AUC superior a 0,85 en los hallazgos no se alcanzó; la
anotación clínica es el cuello de botella hacia el diagnóstico real; es un prototipo académico, no un
producto médico.

**Material de apoyo:** gráficos por época con `mlflow ui`; tablas de las tres corridas en
[ENTRENAMIENTOS.md](ENTRENAMIENTOS.md); la demo funcionando con imágenes del conjunto de validación.
