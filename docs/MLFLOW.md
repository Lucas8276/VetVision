# Seguimiento de mediciones con MLflow (Colab + computadora)

Sirve para comparar una medición con otra (parámetros, curvas por época, AUC con IC95, ruido entre semillas) sin copiar
números a mano. Especificación: `specs/009-seguimiento-mediciones-mlflow/`.

## Cómo funciona

- **Un solo archivo** de registro: `mlflow.db` (SQLite). En Colab queda en Drive:
  `ResultadosdeEntrenamientoVetVision/mlflow/mlflow.db`. Un **experimento por etapa**: `vetxray-etapa0`,
  `vetxray-etapa1`, `vetxray-etapa2`.
- **Núcleo compartido**: `src/seguimiento.py`. Nunca interrumpe una medición: si MLflow falta, está apagado
  (`VETVISION_MLFLOW=no`) o falla (Drive lleno), la medición termina igual y solo avisa.
- **Etapa 0**: `scripts/entrenar_rapido_colab.py` registra por época (`train_loss`, `val_loss`, `val_balanced_acc`,
  `val_balanced_acc_corr`, `aceptacion_extra`, …) y al final `auc`, `n`, `mejor_epoca`.
- **Etapas 1 y 2**: cada script (`vetxray_etapa1`, `vetxray_etapa2`, `vetxray_variantes`, `vetxray_a_unne`,
  `etapa1_comparacion`, `etapa1_colab`) abre una corrida provisoria al empezar y, **al terminar, registra una corrida
  por medición** a partir de su archivo de resultados (con `src/seguimiento_adaptadores.py`). No se toca el cálculo:
  el archivo de resultados queda idéntico con el registro sano, roto o apagado.
- Cada corrida lleva: datos usados, huella de la partición por paciente (hash, nunca IDs), semilla, `n`, `n_pacientes`,
  AUC con IC95 por bootstrap de pacientes, commit, parámetros del comando y estado
  (`terminada` / `fallida` / `incompleta`). Campos exactos: `specs/009-.../contracts/registro-medicion.yaml`.
- En Colab se trabaja en `/content/mlflow_trabajo.db` y se vuelca a Drive (copia atómica de SQLite) al terminar cada
  época o medición: un corte de sesión no pierde lo registrado, y repetir el comando continúa la **misma** corrida.
- Una corrida que muere sin cerrar queda `incompleta`; si el script termina con una excepción, queda `fallida`.
- Las corridas de **prueba de humo** (`--muestra`, `--prueba`) se marcan `humo=si` y no cuentan en los resúmenes.
- **Privacidad**: solo conteos y huellas. Un valor con forma de identificador (`NNN-N`, `APELLIDO^NOMBRE`, `FCR…`)
  se descarta antes de registrarlo, y `python -m harness seguimiento` lo comprueba sobre el registro.

## Medir el ruido: tres semillas

Una diferencia entre dos recetas menor que el desvío entre semillas **no se considera mejora**. Para las mediciones
principales (Etapa 1 en VetXRay, Etapa 1 en la UNNE, Etapa 2):

- Cuadernos `colab_vetxray_etapa1`, `colab_vetxray_etapa2` y `colab_vetxray_a_unne`: ejecutar la corrida normal
  (semilla 0) y luego la celda «Medir el ruido», que repite con las semillas 1 y 2, cada una en su carpeta
  (`<carpeta>_semilla1`, `_semilla2`). `--final` solo se usa con la semilla 0.
- Cuadernos `colab_etapa1_comparacion_*` y `colab_etapa1_exploratoria`: ya traen `--repeticiones 3`; cada repetición
  es una semilla de la misma medición.
- Las corridas que solo difieren en la semilla (misma receta, mismos datos, misma partición) forman un **grupo** solas.
- `python -m src.seguimiento resumir --db mlflow/mlflow.db` da, por medición: semillas terminadas, media, desvío y
  mínimo–máximo de la AUC. Si un grupo mezcla particiones distintas, **no se promedia** y se avisa. Un grupo con una
  sola semilla se informa «sin repetición» (no se inventa un desvío).

## Ver y comparar en la computadora

1. Bajar `mlflow.db` desde Drive (carpeta `ResultadosdeEntrenamientoVetVision/mlflow/`) a `mlflow_colab/` en la raíz
   del repo (ignorada por git).
2. `python -m src.seguimiento listar --db mlflow_colab/mlflow.db` (tabla de corridas) o `... resumir ...`.
3. Interfaz: `venv\Scripts\python -m mlflow ui --backend-store-uri sqlite:///mlflow_colab/mlflow.db`, abrir
   `http://localhost:5000`, elegir el experimento, marcar corridas y usar **Compare**.
4. Verificar el registro: `python -m harness seguimiento --db mlflow_colab/mlflow.db`.

## Importar mediciones ya hechas

```bash
python scripts/importar_mediciones_mlflow.py <resultados.json|carpeta> --etapa 1 --db mlflow_colab/mlflow.db \
    --param epocas=12 --param batch=16 --datos vetxray --script vetxray_etapa1.py --fuente-nombre "Etapa 1 VetXRay (Drive)"
```

- Cada medición queda como corrida `origen=importada`, con `parametros_reconstruidos` (los de `--param`) y
  `parametros_desconocidos` (el resto: **no se inventan**; se reconstruyen solo desde `ENTRENAMIENTOS.md` o las
  bitácoras). La huella de partición queda `desconocida`.
- Es **idempotente**: la clave de importación sale del contenido de cada medición; importar dos veces, o desde otra
  carpeta, no duplica.
- Las importadas **no forman grupos de semillas** (no se sabe su semilla ni su partición): no entran en medias ni desvíos.
- Bajar solo los `resultados*.json` (métricas agregadas); nunca imágenes ni archivos con identificadores.

## Mantener los cuadernos al día

Los cuadernos escriben los scripts con celdas `%%writefile` (copia pegada). Tras cambiar un script:
`python scripts/sincronizar_cuadernos.py notebooks/colab/<carpeta>/<cuaderno>.ipynb --rama <rama>` reemplaza la copia y la rama del
`git clone`. **Los cuadernos de las Corridas 7, 8, 8b y 9 están protegidos**: conservan el script con el que se corrieron
(reproducibilidad) y el comando se niega a tocarlos; por eso esas corridas no están en MLflow salvo que se importen.

## Modelo único con tres salidas (spec 010)

Estado al 2026-12-06: **código y cuadernos listos y probados con datos sintéticos; ninguna corrida real todavía**
(no hay cifras de resultados en esta sección: cada una se agrega con su corrida de origen).

- **Un entrenamiento, varias corridas.** `scripts/entrenar_unico.py` registra con `src/seguimiento_unico.py` una corrida por
  etapa (`vetxray-etapa0|1|2`) por cada entrenamiento, unidas por la etiqueta `modelo_unico`. El contrato de la spec 009 no
  cambia; las etiquetas nuevas son **opcionales**: `alternativa` (`a`, `b`, `c`, `mezclada`, `linea_base`), `cabezas`,
  `variante_imagen`, `procesamiento`, `receta`, `ponderacion`, `especie`, `huella_ajuste`, `huella_validacion`,
  `regla_decision`, `arbol_sucio`, `rol`, `promovible`. Entran al grupo de semillas: variante de imagen, procesamiento,
  receta, ponderación, cabezas y alternativa (así `jpg454` y `png16` nunca se promedian juntos).
- **Versiones de modelo** (`src/registro_modelos.py`, experimento aparte `vetvision-modelos`, con sus artefactos en una
  carpeta junto al `mlflow.db`). Cada corrida `terminada` y que no sea de humo registra su ONNX como versión
  **retadora** de `vetvision-etapa0|1|2|unico`, con firma `float32 [-1,1,512,512]`. `challenger` marca la semilla con la
  mediana del grupo. Costo medido el 2026-12-06 con el modelo de la Corrida 4: ≈ 29 MB por versión (≈ 0,9 GB para 3
  semillas × unas 10 configuraciones). Nada se promueve solo.
- **Promover** es una orden aparte: `python -m src.registro_modelos promover` exige `--aprobado-por`, un `promocion.json`
  con `promovible=si` (`python -m harness promocion --corrida ID --db RUTA`, compuertas G1 a G10) y copia ONNX y `.pt`
  en una sola operación (todo o nada). `marcar_champion` solo mueve el alias (documentar lo vigente o volver atrás).
- **Comparar**: `python -m src.decision linea-base --db RUTA` (3 semillas y una sola huella por etapa) y
  `python -m src.decision tabla --db RUTA --salida specs/010-modelo-unico-tres-salidas/decision.md` (tabla con las
  corridas citadas; la regla v1 y el piso de 0,005 vienen de `contracts/protocolo.yaml`, estado `propuesto`).
- **Cuadernos** (`notebooks/colab/unico/colab_unico_00..03`): clonan la rama y llaman a los scripts del repositorio, no los copian
  con `%%writefile`; **la rama debe estar subida a origin** para que Colab la encuentre.
- **Exploración** (`colab_unico_06_exploracion`, FR-036): pruebas para descartar opciones sobre la configuración promovida
  (más épocas, variaciones de imagen, tasa de aprendizaje). Cada corrida lleva `--variante`: no registra versión, no entra en la
  tabla de decisión y se compara con `scripts/comparar_exploracion.py` (una semilla como filtro; tres solo si supera el margen).
  El mismo cuaderno mide el triaje del modelo promovido sobre la UNNE con veredicto (`scripts/medir_triaje_unne.py`, exploratoria).
  Resultado (2026-12-09): con 3 semillas, `e30` y `sin_aspecto` superan a la referencia; la mejor época de `e30` fue la última, así que
  `colab_unico_07_mas_epocas` repite con 60 épocas (`e60`, y opcionalmente `e60_sin_aspecto`) en la misma carpeta de exploración.
- **Candidato con sufijo** (`--candidato e60`, FR-037, `colab_unico_08_promover_e60`): repite una configuración explorada como corrida del
  protocolo, con su grupo de semillas propio, y el cuaderno `08` entrena, decide, mide la evidencia, corre G1 a G10 y promueve con
  aprobación humana (con respaldo verificado de la Corrida 4 y del modelo vigente anterior).
- **Qué no se midió**: nada de lo anterior corrió en Colab real. Falta la corrida de humo del seguimiento, la prueba de fuente,
  la línea base y las alternativas (tareas T006, T033 a T035, T047, T054 y T062 de la spec).

## Límites conocidos

- **Una sola sesión de Colab a la vez por carpeta de Drive.** Cada sesión parte de una copia de `mlflow.db` y la vuelca
  al terminar; dos sesiones simultáneas se pisarían.
- **Cada integrante tiene su Drive**, y por tanto su propio `mlflow.db`. Para compararlos: copiar un archivo junto al otro
  y abrir dos `mlflow ui` con puertos distintos (`--port`), o acordar una carpeta compartida de Drive.
- Colab clona la rama que contiene `src/seguimiento.py` (hoy `009-vetxray-prueba`). Si el módulo no está en la rama
  clonada, el registro se desactiva y la medición sigue.
- El almacenamiento por carpeta (`mlruns/`) está en modo mantenimiento desde MLflow 3.x; por eso se usa SQLite.
- Solo hay seguimiento real si el seguimiento **corrió en Colab**: hasta ahora está probado con datos sintéticos y con
  tests (`tests/test_seguimiento_*.py`); falta la primera corrida real.
- El entrenamiento local (`python -m src.train`) sigue usando el `mlflow.db` / `mlruns` de la raíz, con otro experimento
  (`sadrv-vetvision-etapa0`); el harness solo verifica los experimentos `vetxray-etapa*`.
