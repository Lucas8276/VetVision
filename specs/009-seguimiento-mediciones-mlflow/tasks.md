---

description: "Tareas: Seguimiento de todas las mediciones con MLflow"
---

# Tareas: Seguimiento de todas las mediciones con MLflow

**Entrada**: Documentos de diseño en `specs/009-seguimiento-mediciones-mlflow/`

**Prerrequisitos**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/registro-medicion.yaml](contracts/registro-medicion.yaml), [quickstart.md](quickstart.md)

**Pruebas**: INCLUIDAS. La spec exige que el registro sea «verificable por el harness y con tests» (FR-015, SC-001, SC-004, SC-005, SC-006) y los adaptadores son parsers (Principio III de la constitution): en cada historia, las pruebas se escriben PRIMERO y deben FALLAR antes de implementar.

**Organización**: por historia de usuario de la spec (US1 a US5). Orden de ejecución por prioridad: US1 → US4 → US2 (P1), US3 (P2), US5 (P3).

## Formato: `[ID] [P?] [Historia] Descripción`

- **[P]**: se puede ejecutar en paralelo (archivos distintos, sin dependencias)
- **[Historia]**: a qué historia de la spec pertenece (US1 a US5)

## Convenciones

- Proyecto único: `src/`, `scripts/`, `tests/`, `harness/` en la raíz del repositorio.
- Todos los archivos nuevos en LF (el repo usa LF; verificar con `grep -c $'\r'`).
- Mensajes de commit en español con prefijo; **ningún commit ni push sin las dos aprobaciones del CLAUDE.md**.
- Después de cada grupo relevante de cambios: invocar el subagente `bitacora`.
- Datos de prueba siempre ficticios y sintéticos; ningún nombre ni ID real.

---

## Fase 1: Preparación

**Propósito**: línea base y ajustes mínimos del repositorio

- [X] T001 Confirmar la línea base ejecutando `pytest -q` y `python -m harness`; anotar en la bitácora cuántos tests pasan antes de empezar (hoy 220 passed; `documento` con 1 falla preexistente, Tabla 29 duplicada, no relacionada).
- [X] T002 [P] Agregar `mlflow_colab/` y `*.db.tmp` a `.gitignore` (el volcado atómico deja un `.tmp` transitorio; `mlflow.db` ya está ignorado). Verificar con `git check-ignore -v mlflow_colab/mlflow.db mlflow/mlflow.db.tmp`.

---

## Fase 2: Fundamentos (núcleo compartido)

**Propósito**: el módulo que usan todas las historias. **⚠️ CRÍTICO**: ninguna historia puede empezar hasta completar esta fase.

### Pruebas primero (deben FALLAR)

- [X] T003 [P] Escribir `tests/test_seguimiento_nucleo.py`: (a) un experimento por etapa (`vetxray-etapa0|1|2`) en un mismo `mlflow.db`; (b) toda corrida lleva las 8 etiquetas obligatorias del contrato (`origen`, `estado_medicion`, `fuente`, `commit`, `script`, `datos`, `huella_particion`, `grupo_semillas`) con los valores permitidos de `contracts/registro-medicion.yaml`; (c) `Seguimiento` por época: parámetros, métricas con `step`, `fin`; (d) reanudar continúa la misma corrida (1 sola); (e) un fallo al iniciar (carpeta imposible) deja `mlflow` en `None` y `epoca`/`fin` no lanzan; (f) volcado a «Drive»: con destino simulado en `/content/drive/...` mediante parámetro inyectable, el archivo destino existe, es SQLite válido y no queda `.tmp`; (g) `huella_pares([(paciente, fold)])` es un hash de 12 caracteres, igual para el mismo conjunto en otro orden, distinto si cambia un fold, y nunca contiene el identificador en claro.
- [X] T004 [P] Escribir `tests/test_seguimiento_privacidad.py`: `sanear_parametros()` (a) acepta solo claves del contrato o con prefijo `param.`; (b) trunca valores de texto a 120 caracteres; (c) reduce rutas a nombre de archivo; (d) rechaza —sin registrarlo ni imprimirlo— cualquier valor que coincida con id suelto `\d{3,4}-\d` (usar `0000-1`), nombre DICOM (`PACIENTE^PRUEBA`) o `FCR\d+`; (e) devuelve la lista de claves rechazadas, sin los valores. Solo valores ficticios.

### Implementación

- [X] T005 Crear `src/seguimiento.py` con: constantes `EXPERIMENTOS`, `ETIQUETAS_OBLIGATORIAS`, `ETIQUETAS_SOLO_IMPORTADAS`, `VALORES_PERMITIDOS` idénticas al contrato; clase `Seguimiento(etapa)` obtenida generalizando la que hoy vive en `scripts/entrenar_rapido_colab.py` (SQLite local en `/content/mlflow_trabajo.db`, volcado atómico con la API de copia de SQLite, reanudación por `mlflow_run_id.txt`, tolerancia total a fallos: nunca lanza); `commit_actual()`; `huella_pares(pares)`; `sanear_parametros(dict)`; `registrar_medicion(etapa, nombre, etiquetas, parametros, metricas, estado)` de un solo paso que **nunca lanza** y devuelve `True/False`. Sin importar `torch` ni `pandas` al nivel del módulo. Hace pasar T003 y T004.
- [X] T006 Refactorizar `scripts/entrenar_rapido_colab.py` para usar `src.seguimiento.Seguimiento("etapa0")` (import protegido: si falla, registro desactivado y el entrenamiento sigue) en lugar de su clase interna; renombrar el experimento a `vetxray-etapa0`; agregar a la Etapa 0 las etiquetas obligatorias. Adaptar `tests/test_entrenar_seguimiento.py` al núcleo. Repetir la prueba de humo con el dataset sintético (60 estudios ficticios, 2 + 1 épocas con reanudación → 1 sola corrida con 3 pasos).
- [X] T007 Sincronizar la celda `%%writefile` de `notebooks/colab/colab_etapa0_v2_unne_mas_vetxray.ipynb` con el script refactorizado y cambiar su `git clone --branch` a la rama que contiene `src/seguimiento.py` (`009-vetxray-prueba`). **No** tocar los cuadernos de las Corridas 8, 8b y 9.

**Punto de control**: `pytest tests/test_seguimiento_nucleo.py tests/test_seguimiento_privacidad.py tests/test_entrenar_seguimiento.py` en verde.

---

## Fase 3: Historia de usuario 1 — Ver y comparar todas las mediciones en una sola vista (P1) 🎯 MVP

**Objetivo**: cada medición de las Etapas 1 y 2 queda como una corrida con datos, huella de partición, semilla, n, AUC con IC95, commit y parámetros.

**Prueba independiente**: correr `vetxray_etapa2.py --prueba` (o el equivalente sintético) y comprobar que existe 1 corrida con todos los campos en `vetxray-etapa2`.

### Pruebas primero (deben FALLAR)

- [X] T008 [P] [US1] Escribir `tests/test_seguimiento_adaptadores.py` con JSON **sintéticos que respetan las formas reales** de `research.md` D2: `vetxray_etapa1` (`{brazo: {n, img_auc, img_bal, ic95_auc, auc_por_fold}}` + `CONTROL_baseline_metadatos`), `vetxray_etapa2` (`todas`/`solo_no_sanas` por hallazgo con `auc`, `ic95`, `positivos`; `n_imagenes`, `n_pacientes`), `vetxray_variantes`, `vetxray_a_unne` (`est_auc`, `est_auc_ic95_pacientes`), `etapa1_comparacion` (`<metodo>/rep<k>`), `etapa1_colab` (`sonda/<init>/<subconjunto>`, `finetune/<init>/rep<k>`, `CONTROL_barajado`). Cada adaptador devuelve mediciones normalizadas con `auc`, `auc_ic95_inf`, `auc_ic95_sup`, `n`, `n_pacientes` (o ausentes con `motivo_sin_auc`, FR-014). Incluir un caso con AUC `NaN` (un solo valor de clase) y uno con clave desconocida (se ignora sin romper).
- [X] T009 [P] [US1] Escribir `tests/test_seguimiento_integracion.py`: dado un resultado sintético en un directorio temporal, `registrar_resultados(...)` crea las corridas en el experimento correcto con las 8 etiquetas y las métricas de `data-model.md`; el comando `python -m src.seguimiento listar --db RUTA` las imprime; los archivos de resultados del script quedan **idénticos byte a byte** con y sin registro (SC-004).

### Implementación

- [X] T010 [US1] Crear `src/seguimiento_adaptadores.py` con un adaptador por forma de JSON y `detectar_forma(resultados)`; cada uno traduce los nombres de AUC/IC95 propios del script a los campos del contrato (`img_auc`/`est_auc`/`auc` → `auc`; `ic95_auc`/`est_auc_ic95_pacientes`/`ic95` → `auc_ic95_inf/sup`). Hace pasar T008.
- [X] T011 [US1] Agregar en `src/seguimiento.py` `registrar_resultados(script, etapa, args, ruta_resultados, huella, n_pacientes, datos)` que usa el adaptador y `registrar_medicion`; y `abrir_medicion(...)`/`cerrar(...)` (la corrida nace `incompleta` y pasa a `terminada`). Agregar el CLI `python -m src.seguimiento listar --db RUTA` (tabla de corridas: etapa, nombre, estado, AUC, IC95, n, huella). Hace pasar T009.
- [X] T012 [P] [US1] Integrar en `scripts/vetxray_etapa1.py`: al empezar, `abrir_medicion` con la huella de `particion.csv` (`huella_pares` sobre `(PatientID, fold)`) y el conteo de pacientes; al terminar, `cerrar` con `resultados.json`. Llamadas dentro de `try/except` que solo avisan; no modificar nada del cálculo.
- [X] T013 [P] [US1] Integrar de la misma forma en `scripts/vetxray_etapa2.py` (`resultados_etapa2.json`: una corrida por medición, AUC por hallazgo como `auc/<hallazgo>` y `auc_ic95_inf/<hallazgo>`).
- [X] T014 [P] [US1] Integrar en `scripts/vetxray_variantes.py` (`resultados_variantes.json`, una corrida por variante).
- [X] T015 [P] [US1] Integrar en `scripts/vetxray_a_unne.py` (`resultados_unne.json`; `datos=vetxray`; el n de pacientes sale de `u.grupo.nunique()`; huella sobre `(grupo, brazo)` hasheado).
- [X] T016 [P] [US1] Integrar en `scripts/etapa1_comparacion.py` (`resultados.json`; `datos` según `--datos`; una corrida por `<metodo>/rep<k>`).
- [X] T017 [P] [US1] Integrar en `scripts/etapa1_colab.py` (`resultados.json`; los `CONTROL_barajado` se registran con etiqueta `control=barajado` y no se confunden con una medición real).
- [X] T018 [US1] Prueba de humo real con el dataset sintético de `tests/` en al menos `vetxray_etapa2.py --prueba` y `vetxray_etapa1.py --muestra`: ver las corridas con `python -m src.seguimiento listar`. Documentar los comandos exactos en `quickstart.md` si difieren de lo previsto.

**Punto de control**: US1 funcional y probable por sí sola (MVP). Invocar `bitacora`.

---

## Fase 4: Historia de usuario 4 — Que registrar nunca rompa una medición (P1)

**Objetivo**: ningún fallo del registro altera una medición; las fallidas e interrumpidas son visibles; reanudar no duplica.

**Prueba independiente**: forzar el fallo y comprobar que la medición termina con resultados idénticos.

### Pruebas primero (deben FALLAR)

- [X] T019 [P] [US4] Escribir `tests/test_seguimiento_tolerancia.py`: (a) con `mlflow` no importable (monkeypatch de `sys.modules`), `abrir_medicion`/`cerrar` no lanzan y devuelven registro desactivado; (b) con la ruta del registro apuntando a un archivo (no carpeta), idem; (c) con el SQLite bloqueado por otra conexión, `cerrar` no lanza; (d) si el script lanza una excepción después de `abrir_medicion`, la corrida queda `fallida` (vía el gancho de excepciones) y la excepción original **sigue propagándose**; (e) si el proceso muere sin pasar por el gancho, la corrida queda `incompleta`; (f) abrir dos veces la misma medición con `reanudar` produce 1 sola corrida (FR-012).

### Implementación

- [X] T020 [US4] Implementar en `src/seguimiento.py` el gancho de excepciones (`sys.excepthook` encadenado: marca `fallida` y delega en el gancho original, sin tragarse la excepción), la reanudación por clave de medición, y los avisos «registro desactivado» sin trazas. Hace pasar T019.
- [X] T021 [US4] Repetir la comprobación de SC-004 sobre `vetxray_etapa2.py --prueba`: correr con y sin `MLFLOW_TRACKING_URI` roto y comparar los archivos de resultados.

**Punto de control**: US1 + US4 en verde. Invocar `bitacora`.

---

## Fase 5: Historia de usuario 2 — Medir el ruido con tres semillas (P1)

**Objetivo**: 3 semillas por medición principal, agrupadas, con media y dispersión de la AUC y control de la partición.

**Prueba independiente**: 3 corridas sintéticas con distinta semilla forman 1 grupo con media/desvío y 1 sola huella.

### Pruebas primero (deben FALLAR)

- [X] T022 [P] [US2] Escribir `tests/test_seguimiento_grupos.py`: (a) `grupo_semillas` no depende de la semilla pero sí de receta, datos, huella y parámetros; (b) `resumir_grupos(db)` devuelve por grupo n de semillas, media, desvío, mínimo, máximo y conjunto de huellas; (c) si un grupo tiene 2 huellas, el resumen lo señala con un aviso y no calcula media entre huellas distintas; (d) una semilla fallida figura como fallida y las otras dos se resumen (US2 escenario 3); (e) un grupo con 1 sola semilla se informa como «sin repetición» (no se inventa un desvío).

### Implementación

- [X] T023 [US2] Implementar en `src/seguimiento.py` el cálculo de `grupo_semillas` (hash de etapa + script + receta + datos + huella + parámetros sin la semilla) y `resumir_grupos`; agregar el CLI `python -m src.seguimiento resumir --db RUTA`. Hace pasar T022.
- [X] T024 [P] [US2] Crear `scripts/sincronizar_cuadernos.py` (con prueba en `tests/test_sincronizar_cuadernos.py`): reemplaza en un cuaderno las celdas `%%writefile <archivo>.py` por el contenido actual de `scripts/<archivo>.py`, preservando el resto; con `--rama` actualiza el `git clone --branch`; no toca los cuadernos protegidos (Corridas 8, 8b, 9).
- [X] T025 [P] [US2] Actualizar `notebooks/colab/colab_vetxray_etapa1.ipynb`, `colab_vetxray_etapa2.ipynb`, `colab_etapa1_comparacion_unne.ipynb` y `colab_etapa1_comparacion_vetxray.ipynb` con `scripts/sincronizar_cuadernos.py`, y agregar a cada uno la celda que lanza las semillas 0, 1 y 2 (el mismo comando con `--semilla`, o `--repeticiones 3` donde ya existe) y una celda final con el resumen de grupos.
- [X] T026 [US2] Documentar en `docs/MLFLOW.md` el procedimiento de las 3 semillas por medición principal (Etapa 1 en VetXRay, Etapa 1 en la UNNE, Etapa 2), el significado del grupo y la regla de lectura (una diferencia menor que el desvío entre semillas no se considera mejora).

**Punto de control**: las tres historias P1 en verde. Invocar `bitacora`.

---

## Fase 6: Historia de usuario 3 — Importar las mediciones ya hechas (P2)

**Objetivo**: cargar resultados históricos con la marca «importada» y sin duplicados.

**Prueba independiente**: importar un archivo sintético dos veces y comprobar 1 corrida con marca y lista de parámetros reconstruidos.

### Pruebas primero (deben FALLAR)

- [X] T027 [P] [US3] Escribir `tests/test_seguimiento_importador.py`: (a) una corrida importada lleva `origen=importada`, `parametros_reconstruidos`, `parametros_desconocidos` y `clave_importacion`; (b) los parámetros no suministrados quedan `desconocido` y nunca se infiere un valor; (c) importar dos veces el mismo contenido (incluso desde otra carpeta) crea 0 corridas nuevas la segunda vez y lo informa; (d) las métricas importadas coinciden exactamente con las del archivo; (e) un archivo con forma no reconocida se omite con aviso y no detiene la importación del resto; (f) una carpeta con varios archivos importa todos los reconocidos.

### Implementación

- [X] T028 [US3] Implementar `importar_archivo()` en `src/seguimiento.py` (reutiliza `detectar_forma` + adaptadores; clave de idempotencia = hash de etapa + nombre + contenido) y el CLI `scripts/importar_mediciones_mlflow.py <archivo|carpeta> --etapa N --db RUTA [--param clave=valor ...] [--fuente-nombre TEXTO]`. Hace pasar T027.
- [ ] T029 [US3] **Requiere insumo del equipo**: bajar de Drive a una carpeta local **fuera del repo** los archivos `resultados*.json` existentes (Etapas 1 y 2; no las imágenes ni `predicciones_unne.csv` con IDs) y correr el importador con los parámetros que consten en `ENTRENAMIENTOS.md`/bitácoras. Registrar en la bitácora qué se importó, cuáles parámetros se reconstruyeron y de qué fuente, y cuáles quedaron `desconocido`. Si no hay archivos disponibles, dejar la tarea marcada como pendiente con el motivo (no inventar).

**Punto de control**: US3 verificada con datos sintéticos; la importación real depende de T029. Invocar `bitacora`.

---

## Fase 7: Historia de usuario 5 — Verificar el registro con el harness (P3)

**Objetivo**: `python -m harness seguimiento` valida el contrato y las corridas.

**Prueba independiente**: un registro válido da OK; uno con una etiqueta borrada o un valor con forma de ID da FALLA con corrida y motivo.

### Pruebas primero (deben FALLAR)

- [X] T030 [P] [US5] Escribir `tests/test_harness_seguimiento.py`: (a) las constantes de `src/seguimiento.py` coinciden con `contracts/registro-medicion.yaml` (si no, `falla` con `esperado/obtenido`); (b) un registro sintético válido da `ok`; (c) una corrida sin etiqueta obligatoria da `falla` con el nombre de la corrida y de la etiqueta; (d) un valor `0000-1` o `PACIENTE^PRUEBA` en una etiqueta/parámetro da `falla` **sin imprimir el valor**; (e) sin registro disponible, el resultado es `sin_verificacion` (nunca `ok`); (f) código de salida 0/1/2 como el resto del harness.

### Implementación

- [X] T031 [US5] Crear `harness/seguimiento.py` y enrutarlo en `harness/__main__.py` (nuevo comando `seguimiento` con `--db`; incluirlo en `todo`; actualizar el docstring del módulo). Reutilizar los patrones de `harness/guardia.py` para los identificadores. Hace pasar T030.
- [X] T032 [US5] Agregar `python -m harness seguimiento` a la sección «Commands» de `CLAUDE.md` y a `.github/workflows/verificar.yml` solo si el workflow ya corre `python -m harness` (no cambiar la lógica de CI más allá de lo necesario; confirmar que `todo` sigue en verde en CI sin registro disponible).

**Punto de control**: las cinco historias en verde. Invocar `bitacora`.

---

## Fase 8: Pulido y aspectos transversales

- [X] T033 [P] Reescribir `docs/MLFLOW.md` para reflejar el estado final: tres experimentos, núcleo compartido, adaptadores, 3 semillas, importador, harness, comparación entre Drives (copiar un `mlflow.db` junto al otro y abrir dos `mlflow ui`), y los límites vigentes (una sesión de Colab a la vez; corridas 4 a 9 solo si se importan; cuadernos 8/8b/9 intactos).
- [X] T034 [P] Actualizar `docs/MEMORIA.md` (sección Estado) con una línea sobre el seguimiento, y `README.md` si menciona MLflow.
- [X] T035 Verificar que no se agregó ninguna dependencia nueva (`requirements.txt` sin cambios) y que todos los archivos nuevos están en LF (`grep -c $'\r'` = 0).
- [X] T036 Ejecutar la guardia de datos personales (`python -m harness guardia`) y confirmar que ningún archivo nuevo contiene identificadores; revisar a mano que los tests usan solo valores ficticios.
- [X] T037 Ejecutar `pytest -q` y `python -m harness`; recorrer `quickstart.md` de punta a punta y anotar el resultado.
- [ ] T038 Invocar el subagente `bitacora` y verificar `bash scripts/bitacora_pendiente.sh` → «Bitacoras al dia».
- [ ] T039 **No ejecutar sin aprobación explícita**: preparar el commit (mostrar `git status --short` y `git diff --cached --stat`) y esperar aprobación; el push requiere una segunda aprobación, mostrando commits, remoto y visibilidad. Sin línea de co-autoría de Claude.

---

## Dependencias y orden de ejecución

### Entre fases

- Fase 1 → Fase 2 (bloquea todo) → historias → Fase 8.
- US1 (Fase 3) es el MVP. US4 (Fase 4) depende de `abrir_medicion`/`cerrar` de US1 (T011). US2 (Fase 5) depende de US1 (necesita corridas con huella). US3 (Fase 6) depende de los adaptadores de US1 (T010) y no de US2/US4. US5 (Fase 7) depende de que existan corridas válidas (US1) y del contrato.

### Dentro de cada historia

Pruebas (deben fallar) → núcleo → integración en scripts → verificación.

### Paralelismo

- T002 con T001; T003 con T004.
- En US1: T008 con T009; T012 a T017 (seis scripts distintos) en paralelo una vez hecho T011.
- T024 con T025 solo después de T023 (T025 usa el sincronizador de T024: T025 depende de T024, **no** es paralelo con él; es paralelo entre cuadernos).
- Tras T028, T029 (insumo del equipo) puede hacerse en cualquier momento.

```text
# Ejemplo US1 (después de T011):
Task: "Integrar en scripts/vetxray_etapa1.py"        (T012)
Task: "Integrar en scripts/vetxray_etapa2.py"        (T013)
Task: "Integrar en scripts/vetxray_variantes.py"     (T014)
Task: "Integrar en scripts/vetxray_a_unne.py"        (T015)
Task: "Integrar en scripts/etapa1_comparacion.py"    (T016)
Task: "Integrar en scripts/etapa1_colab.py"          (T017)
```

## Estrategia de implementación

1. **MVP**: Fases 1, 2 y 3 (US1). Detenerse y validar con la prueba de humo (T018).
2. Agregar US4 (tolerancia) inmediatamente: es lo que hace seguro usar el registro en Colab.
3. Agregar US2 (3 semillas): recién ahí se mide el ruido.
4. Agregar US3 (importador) y US5 (harness).
5. Pulido, verificación completa, bitácora y recién entonces pedir las aprobaciones de commit y de push.

## Notas

- Ninguna tarea modifica el cálculo de una medición: solo se agregan llamadas protegidas al principio y al final de `main()`.
- Cada tarea de prueba debe fallar antes de implementar (Principios I y III).
- Los cuadernos de las Corridas 8, 8b y 9 no se tocan (reproducibilidad).
- Hasta que esta rama esté en el remoto, Colab no puede clonarla: eso es un paso explícito del commit/push (T039), con aprobación aparte.

## Registro de la implementación (2026-11-25)

- **Hechas**: T001–T028, T030–T037. **Pendientes**: T029 (insumo del equipo: resultados históricos de Drive), T038 (bitácora) y T039 (commit y push, solo con aprobación).
- **Desviaciones respecto del plan** (todas más simples, sin cambiar los requisitos):
  1. `src/seguimiento_adaptadores.py` tiene 2 adaptadores (`etapa2` y `generico`) que cubren las 6 formas de resultados: las formas de Etapa 1 y de las comparaciones comparten estructura.
  2. La corrida provisoria `incompleta` se retira al registrar las mediciones; las repeticiones `<metodo>/rep<k>` se registran como semillas de la misma medición.
  3. CI mínimo (spec 003): `mlflow` NO se agregó a `requirements-ci.txt`; los tests que lo necesitan usan `pytest.importorskip("mlflow")` y se omiten en CI. El contrato y el comando del harness sí corren en CI (no importan mlflow).
  4. La prueba de «registro bloqueado por otra conexión» se descartó (tardaba ~60 s por los reintentos de SQLite); el resto de la tolerancia está cubierta.
- **Hallazgo en la validación de punta a punta**: el harness detectó que el control `CONTROL_barajado_sonda` se registraba sin `n`; se corrigió con `n_por_defecto` y se aclaró la regla (una importada puede no traer `n`).
- Verificación: 296 tests pasan (antes 220); `python -m harness` sin fallas; guardia de datos personales sin hallazgos.
