# Investigación (Fase 0): Seguimiento de todas las mediciones con MLflow

No quedan marcadores `NEEDS CLARIFICATION`. Las decisiones que sí hacían falta:

## D1. Qué se registra: resultados ya calculados, no los bucles de entrenamiento

- **Decisión**: cada script registra al final de `main()` a partir del JSON de resultados que ya escribe (`resultados.json`, `resultados_etapa2.json`, `resultados_variantes.json`, `resultados_unne.json`, y el de `etapa1_comparacion`/`etapa1_colab`). El registro por época de la Etapa 0 se mantiene como está.
- **Justificación**: (a) no se toca la lógica numérica de ninguna medición (FR-004, SC-004); (b) el mismo adaptador sirve para importar mediciones históricas (un solo camino de código, FR-008); (c) las mediciones de las Etapas 1 y 2 son validaciones cruzadas de minutos a horas: su valor está en la métrica final, no en la curva por época.
- **Alternativas**: instrumentar cada bucle de entrenamiento (más invasivo, riesgo de alterar resultados, y no sirve para importar); parsear los logs de texto (frágil).

## D2. Formas reales de los resultados (Principio II)

Observadas en el código de los scripts, no supuestas:

| Script | Archivo | Forma |
|--------|---------|-------|
| `vetxray_etapa1.py` | `resultados.json` | `{brazo: {n, img_auc, img_bal, auc/<corte>: {auc, n}, ic95_auc: [lo, hi], auc_por_fold: [..]}}`, más `ensamble` y `CONTROL_baseline_metadatos`, `CONTROL_barajado_sonda` |
| `vetxray_etapa2.py` | `resultados_etapa2.json` | `{config, hallazgos, n_imagenes, n_pacientes, todas: {hallazgo: {auc, ic95, positivos}}, solo_no_sanas: {...}}` |
| `vetxray_variantes.py` | `resultados_variantes.json` | por variante, AUC por fold y regla de aceptación |
| `vetxray_a_unne.py` | `resultados_unne.json` | `{brazo: metricas_unne}` con AUC por estudio e IC95 por pacientes |
| `etapa1_comparacion.py` | `resultados.json` | `{<metodo>/rep<k>: {est_auc, est_auc_ic95_pacientes, auc_por_pliegue}}` |
| `etapa1_colab.py` | `resultados.json` | `{sonda/<init>/<subconjunto>: {métrica: [media, desvío]}, finetune/<init>/rep<k>: ..., CONTROL_barajado}` |

Las claves de AUC e IC95 **no tienen el mismo nombre en todos** (`img_auc`, `est_auc`, `ic95_auc`, `est_auc_ic95_pacientes`, `auc`/`ic95`). El adaptador de cada script las traduce a los campos del contrato (AUC, IC95 inferior/superior, n, n de pacientes).

## D3. Un adaptador por script, con pruebas primero

- **Decisión**: `src/seguimiento_adaptadores.py` con una función por forma de JSON, que devuelve una lista de *mediciones normalizadas* (nombre, métricas, n, n_pacientes, parámetros propios). Las pruebas se escriben primero con JSON sintéticos que respetan las formas de D2 (Principio III por analogía: son parsers).
- **Justificación**: aísla la parte frágil (el formato) del resto; permite verificar el importador sin Drive.

## D4. Experimentos y registro único

- **Decisión**: experimentos `vetxray-etapa0`, `vetxray-etapa1`, `vetxray-etapa2` en un único `mlflow.db`. El experimento actual `vetvision-etapa0-colab` se renombra a `vetxray-etapa0`: nunca corrió en un Colab real, por lo que no hay corridas que migrar.
- **Justificación**: FR-002. Con un solo archivo, `mlflow ui` compara todo.
- **Alternativas**: un archivo por etapa (más difícil de abrir y de respaldar).

## D5. SQLite local + volcado a Drive, y el almacén por carpeta descartado

- **Decisión**: se conserva lo ya implementado y probado: trabajo en el disco local de la sesión y volcado atómico (API de copia de SQLite) a Drive después de cada corrida/época.
- **Justificación**: el almacén por carpeta (`mlruns/`) está en modo mantenimiento desde MLflow 3.x y falla sin una variable de opt-out (verificado en la prueba de humo del 2026-11-25); SQLite sobre el sistema de archivos de Drive es poco fiable.
- **Límite conocido** (se mantiene): una sola sesión de Colab por registro a la vez.

## D6. Grupo de semillas y huella de partición

- **Decisión**: cada corrida lleva la etiqueta `grupo_semillas` = hash corto de (etapa + receta + datos + huella de partición + parámetros sin la semilla). Las corridas con la misma etiqueta y distinta semilla forman un grupo. El resumen calcula media y desvío de la AUC por grupo y marca un aviso si dentro de un mismo grupo hay más de una huella de partición (no debería ocurrir) o si dos corridas comparadas por el usuario tienen huellas distintas (la herramienta de resumen las separa por huella).
- **Huella de partición**: hash del conjunto de pares (hash del paciente, fold) ordenado; reutiliza el mismo criterio que `src.particion.huella_particion` (hash corto de 12 caracteres) y **nunca** incluye IDs en claro.
- **Justificación**: FR-005 a FR-007 sin depender de que las 3 semillas se lancen juntas.

## D7. Privacidad (FR-010, SC-005)

- **Decisión**: el saneo es de **lista permitida**: solo se aceptan parámetros con nombre en el contrato (`contracts/registro-medicion.yaml`) o con prefijo `param.`; los valores de texto se limitan a 120 caracteres; las rutas se reducen al nombre de archivo; se rechaza (y se avisa, sin registrar el valor) cualquier valor que coincida con los patrones de identificador de la guardia del harness (`harness/guardia.py`: ID suelto `\d{3,4}-\d`, nombre estilo DICOM `APELLIDO^NOMBRE`, `FCR\d+`). El harness repite la comprobación sobre un registro existente.
- **Justificación**: Principio IV; nombres de columnas como `PatientID` pueden aparecer como *claves*, nunca como valores.

## D8. Importador idempotente

- **Decisión**: `scripts/importar_mediciones_mlflow.py <archivo|carpeta> --etapa N --fuente-nombre ... [--param clave=valor ...]`. Cada corrida importada lleva `origen=importada`, `parametros_reconstruidos=<lista>` y una clave de idempotencia `clave_importacion` = hash de (etapa + nombre + contenido del JSON). Si la clave ya existe en el registro, se omite. Los parámetros no suministrados quedan como `desconocido`.
- **Justificación**: FR-008, FR-009, SC-006. La clave por contenido evita duplicados incluso si el archivo se copia a otra carpeta.

## D9. Cómo se lanzan las 3 semillas

- **Decisión**: no se cambian los scripts para que ejecuten 3 semillas internamente (rompería la reanudación por fold); el procedimiento documentado es lanzar el mismo comando con `--semilla 0/1/2` (o `--repeticiones 3` donde ya existe). Una corrida por semilla; el grupo se arma solo por la etiqueta de D6.
- **Alternativa**: bucle interno de semillas en cada script (más invasivo; descartado).

## D10. Harness

- **Decisión**: nuevo subcomando `python -m harness seguimiento [--db RUTA]`: (1) compara el contrato YAML con las constantes del código; (2) si hay registro (`--db` o el de `mlflow/mlflow.db` / `mlflow_colab/mlflow.db` si existen), comprueba por corrida los campos obligatorios y la ausencia de identificadores. `python -m harness` (todo) ejecuta (1) y avisa `sin_verificacion` en (2) si no hay registro.
- **Justificación**: FR-015; sigue el patrón de `contratos`/`guardia`/`documento` sin crear un cuarto `*.spec.yaml` raíz.

## D11. Colab y ramas

- **Decisión**: los cuadernos que adopten el registro clonan la rama que contiene `src/seguimiento.py` (hoy `009-vetxray-prueba`). Los cuadernos de las Corridas 8, 8b y 9 no se tocan. Si el módulo no está en la rama clonada, el import falla de forma segura y la medición sigue sin registro.
- **Riesgo**: hasta que la rama esté en el remoto, Colab no puede usarla; es un paso explícito de las tareas (con commit y push aprobados aparte).
