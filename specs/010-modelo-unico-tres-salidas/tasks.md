---

description: "Tareas: Modelo único con tres salidas (una por etapa)"
---

# Tareas: Modelo único con tres salidas (una por etapa)

**Entrada**: Documentos de diseño en `specs/010-modelo-unico-tres-salidas/`

**Prerrequisitos**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/registro-unico.yaml](contracts/registro-unico.yaml), [contracts/entrenador-cli.md](contracts/entrenador-cli.md), [quickstart.md](quickstart.md)

**Pruebas**: INCLUIDAS. La spec exige verificación por el harness y con tests (FR-010, FR-015, SC-006, SC-010) y los lectores de manifiestos, de variantes de imagen y de `.png` son parsers (Principio III): en cada fase las pruebas se escriben PRIMERO y deben FALLAR antes de implementar.

**Organización**: por historia de usuario de la spec. El **orden de ejecución sigue las dependencias**, no solo la prioridad: US5 (atajo de fuente) → US6 (Etapa 0 mezclada) → US1 (línea base) → US2 (tres cabezas) → US3 (decisión) → US4 (promoción). Todas menos US4 son P1.

## Formato: `[ID] [P?] [Historia] Descripción`

- **[P]**: se puede ejecutar en paralelo (archivos distintos, sin dependencias)
- **[Historia]**: US1 a US6 de la spec. «H0» a «H7» son los hitos de `plan.md`.
- **(Colab)** marca una tarea que corre Stiven en Colab Pro (no se puede ejecutar desde esta máquina); **(insumo)** marca una tarea que depende de archivos que solo tiene Stiven.

## Convenciones

- Proyecto único: `src/`, `scripts/`, `tests/`, `harness/`, `notebooks/colab/` en la raíz del repositorio.
- Archivos nuevos en LF (verificar con `grep -c $'\r'`; los `.ipynb` y los `.py` que van a Colab también).
- Mensajes de commit en español con prefijo; **ningún commit ni push sin las dos aprobaciones de `CLAUDE.md`**, y sin línea de coautoría de Claude (decisión de Stiven).
- Después de cada grupo relevante de cambios: invocar el subagente `bitacora`.
- Datos de prueba solo ficticios y sintéticos. Los identificadores sintéticos usan el prefijo `SINT` (por ejemplo `SINT0001`); **nunca** formas como `NNN-N`, `APELLIDO^NOMBRE` o `FCR<n>`, que la guardia marca.
- «Cada paso pasa por el harness»: cada fase termina con una tarea de control `python -m harness` en verde (0 fallas).

---

## Fase 1: Preparación (H0)

**Propósito**: línea base del repositorio y precondiciones de la spec (FR-017).

- [X] T001 Confirmar la línea base ejecutando `pytest -q` y `python -m harness`; anotar en la bitácora cuántos tests pasan antes de empezar (referencia del 2026-12-06: 308 passed; harness ok=13, falla=0, pendiente=5, sin_verificacion=22).
- [X] T002 [P] Agregar a `.gitignore` las carpetas `manifiestos/`, `cache_imagenes/`, `salida_prueba/` y `salida_png/`; verificar con `git check-ignore -v manifiestos/x cache_imagenes/x salida_prueba/x salida_png/x`.
- [X] T003 [P] Confirmar con `inspect.signature(mlflow.onnx.log_model)` y el registro de cambios de MLflow desde qué versión existe el parámetro `name=`; subir `mlflow>=` en `requirements.txt` a ese mínimo (propuesta `>=3.0`) y quitar el «(a confirmar)» de la decisión D14 en `specs/010-modelo-unico-tres-salidas/research.md`. CI no instala mlflow: no tocar `requirements-ci.txt`.
- [X] T004 [P] Crear `tests/ayudas_unico.py` con un generador de datos sintéticos: manifiestos ficticios de la UNNE (≈ 200 placas de perro y algunas de gato, ≈ 40 pacientes `SINT0001…`, varias regiones) y de VetXRay (fuentes `vx_fuji`, `vx_carestream8`, `vx_carestream12`; hallazgos; pliegues), con imágenes `uint8` 2D donde cada fuente difiere en tamaño, rango de intensidades y nitidez. Ningún valor con forma de identificador real.
- [ ] T005 (insumo) Importar el histórico de mediciones (T029 de la spec 009): copiar `etapa2/resultados_etapa2.json` (único archivo local) y los `resultados*.json` de las Etapas 0 y 1 que baje Stiven de Drive a una carpeta **fuera del repo**; correr `python scripts/importar_mediciones_mlflow.py <carpeta> --etapa N --db mlflow_colab/mlflow.db --param ...` solo con parámetros que consten en `ENTRENAMIENTOS.md`; anotar en la bitácora qué se importó y qué quedó `desconocido`. Si faltan archivos, dejar la tarea pendiente con el motivo (no inventar). No bloquea a las demás tareas.
- [ ] T006 (Colab) Corrida de humo REAL del seguimiento: crear `notebooks/colab/unico/colab_unico_00_preparar.ipynb` con las celdas de montaje de Drive, clon de la rama `010-modelo-unico-tres-salidas` (`--depth 1`), `pip install` de lo que falta y una corrida corta de `scripts/entrenar_rapido_colab.py --max-muestras 300 --epochs 1`; ejecutarlo; bajar `mlflow.db` de Drive a `mlflow_colab/` y correr `python -m harness seguimiento --db mlflow_colab/mlflow.db`. Criterio: aparece una corrida `humo=si` con las 8 etiquetas obligatorias y el harness da 0 fallas.
- [X] T007 Control: `python -m harness` en verde; invocar `bitacora`.

---

## Fase 2: Fundamentos (H1)

**Propósito**: bloques compartidos por todas las historias. **⚠️ CRÍTICO**: ninguna historia empieza hasta completar esta fase.

### Pruebas primero (deben FALLAR)

- [X] T008 [P] Escribir `tests/test_unico_manifiesto.py`: lectura y validación de los manifiestos según `data-model.md` (columnas `archivo`, `dataset` ∈ {`unne`, `vetxray`}, `fuente` ∈ {`unne`, `vx_fuji`, `vx_carestream8`}, `especie`=`perro`, `grupo` de 16 caracteres, `rol` ∈ {`entrenamiento`, `ajuste`, `validacion`}, `y_region`/`y_triaje`/`y_hallazgo_*` ∈ {0, 1, vacío}, `en_mezcla` ∈ {0, 1}); un `rol` por `grupo`; `en_mezcla=1` solo con `dataset=vetxray`, `rol=entrenamiento` y `y_region=1`; **ninguna** fila de la UNNE con `y_triaje` ni `y_hallazgo_*` (FR-027); máscaras derivadas (cabeza con etiqueta no vacía); `vx_carestream12`, gatos y sin dato de especie se cuentan y se excluyen; placas VetXRay con calidad `exclude` o sin anotación de lesión se descartan (FR-007); la lista `HALLAZGOS` tiene exactamente los 6 de FR-024 (`cardiomegaly`, `alveolar_pattern`, `bronchial_pattern`, `pleural_effusion`, `mass`, `interstitial_pattern`) y una placa con solo otros hallazgos cuenta como no sana (`y_triaje=1`).
- [X] T009 [P] Escribir `tests/test_unico_particion.py`: partición de tres vías con 0 grupos compartidos entre roles en cada dataset (SC-010); UNNE: la validación de perros es un subconjunto exacto de la validación de `particion_por_grupos(..., val_split=0.2, seed=42)` calculada sobre todas las especies, y el ajuste es el 10 % de los pacientes de entrenamiento con semilla fija 7, **independiente de la semilla de entrenamiento**; VetXRay: validación = pliegue 0; huellas de 12 caracteres iguales con otro orden y distintas si cambia un rol; selección de las 2.500: cuota objetivo 1.250 + 1.250, con tope por disponibilidad de Fuji, completando con Carestream 8 bits, respetando la proporción natural de proyecciones dentro de cada fuente, reproducible con la misma semilla; las de 12 bits no entran.
- [X] T010 [P] Escribir `tests/test_unico_imagen_comun.py`: `procesar_comun(img, "ig1")` es determinista, deja el lado mayor en 454 px (si ya mide 454, no reescala), re-estira por percentiles 1 a 99, re-codifica a JPEG calidad 90 y devuelve `uint8` 2D; la versión devuelta es `"ig1"`; el lector `jpg454` coincide con `normalizar_jpg_veterinario` cuando se le aplica CLAHE + 512; una versión desconocida lanza `ValueError`; la ruta de caché incluye `variante_imagen` y `procesamiento`; el lector `png16` lanza `NotImplementedError` hasta la Fase 9.
- [X] T011 [P] Escribir `tests/test_unico_seguimiento_ext.py` (con `importorskip("mlflow")`): las etiquetas opcionales de `contracts/registro-unico.yaml` se aceptan y se validan contra sus valores permitidos (`alternativa`, `cabezas`, `variante_imagen`, `receta`, `ponderacion`, `especie`, `rol`, `promovible`, `arbol_sucio`); un valor inválido lanza `ValueError`; `grupo_semillas` cambia con `variante_imagen`, `procesamiento`, `receta`, `ponderacion`, `cabezas` y `alternativa` y **no** con la semilla; una corrida de la spec 009 sin etiquetas opcionales sigue siendo válida; `huella_ajuste` y `huella_validacion` con forma de identificador se rechazan.
- [X] T012 [P] Escribir `tests/test_unico_perdida.py` (con `pytest.importorskip("torch")`): modelo con `cabezas="0+1+2"` da salidas `region` [B,2], `triaje` [B,1], `hallazgos` [B,6]; una cabeza ausente de `--cabezas` no se crea; pérdida enmascarada: un lote sin ninguna etiqueta para una cabeza da pérdida 0 sin NaN ni error; una placa sin etiqueta de región no genera gradiente en la cabeza de región; total = `Σ w_k · L_k`; `pesos_positivos` (acotado a 10) coincide con la fórmula de `scripts/vetxray_etapa2.py::pesos_positivos`; ponderación `equilibrada` con `w_k ∝ 1/√n_k` normalizada a suma 3.
- [X] T013 [P] Escribir `tests/test_unico_entrenador.py` (con `importorskip("torch")`): con los datos de `tests/ayudas_unico.py`, `scripts/entrenar_unico.py --prueba --cabezas 0+1+2 --epocas 1` termina con código 0; con `--mlflow no` el `resultados_<semilla>.json` es idéntico byte a byte al de `--mlflow si` (excluyendo campos de tiempo); repetir con `--reanudar` no crea corridas nuevas; un punto de control de otra partición o de otra semilla sale con código 2; placas faltantes o grupos compartidos entre roles salen con código 1; **ningún** código del entrenador lee el archivo de etiquetas sano / no sano de la UNNE (prueba estática sobre el código fuente, FR-027).

### Implementación

- [X] T014 Crear `src/manifiesto.py` (sin torch): constantes `HALLAZGOS` (los 6 de FR-024), `FUENTES`, `ROLES`; `leer_manifiesto(ruta)`, `validar_manifiesto(df)` con las reglas de T008 y `mascaras(df)`. Hace pasar T008.
- [X] T015 [P] Crear `src/particion_unico.py` (sin torch): `particion_tres_vias_unne`, `particion_tres_vias_vetxray`, `seleccionar_mezcla(manifiesto, n=2500, cuota_fuji=1250, semilla)`, `huellas(manifiesto)` con `huella_pares`; devuelve además los conteos reales por fuente para registrarlos. Hace pasar T009.
- [X] T016 [P] Crear `src/imagen_comun.py` (sin torch, solo cv2 y numpy): `VERSIONES = {"ig1": ...}`, `procesar_comun(img, version)`, lectores `leer_jpg454(ruta)` y `leer_png16` (esqueleto que lanza `NotImplementedError`), `ruta_cache(carpeta, variante, version)`, `construir_cache(rutas, lector, version, workers)` que devuelve un arreglo `uint8` (N, 512, 512) como `scripts/entrenar_rapido_colab.py::construir_cache`. Hace pasar T010.
- [X] T017 Editar `src/seguimiento.py`: constantes `ETIQUETAS_OPCIONALES` y `VALORES_PERMITIDOS_OPCIONALES` idénticas a `contracts/registro-unico.yaml`; agregar a `PARAMETROS_CONOCIDOS` los nombres `receta`, `cabezas`, `ponderacion`, `variante_imagen`, `procesamiento`, `n_vx_fuji`, `n_vx_carestream`, `proporcion_vx_lote`, `pesos_perdida`; `completar_etiquetas` valida las opcionales; `grupo_semillas` incluye las seis etiquetas de T011. No cambia el contrato de la spec 009. Hace pasar T011 y mantiene verdes `tests/test_seguimiento_*.py`.
- [X] T018 Editar `harness/seguimiento.py` y `tests/test_harness_seguimiento.py`: `validar_contrato` carga también `specs/010-modelo-unico-tres-salidas/contracts/registro-unico.yaml` y compara con las constantes del código (falla con `esperado/obtenido`); `validar_registro` comprueba los valores de las etiquetas opcionales y que ninguna lleve forma de identificador (sin imprimir el valor); ignora el experimento `vetvision-modelos` en la verificación de las 8 etiquetas obligatorias pero sí revisa su privacidad.
- [X] T019 [P] Crear `src/multitarea.py` (torch): `ModeloMultitarea(cabezas, unfreeze_layers)` sobre `src/model.py` (base `features` + pooling + capas lineales `region` 2, `triaje` 1, `hallazgos` 6), `perdida_enmascarada(salidas, etiquetas, mascaras, pesos)` según D9 y `pesos_perdida(modo, n_por_cabeza)` (`igual` o `equilibrada`). Hace pasar T012.
- [X] T020 Crear `scripts/preparar_manifiestos.py`: arma `manifiesto_unne.csv` y `manifiesto_vetxray.csv` en `--salida` (carpeta fuera del repo) desde la copia anonimizada de la UNNE (`.txt` + jpg, vía `src/dataset.py`) y desde `particion.csv` de VetXRay; aplica FR-007, `particion_unico` y `seleccionar_mezcla`; imprime solo conteos por fuente, especie y rol, huellas y la cantidad real de Fuji elegida (aviso si no llega a 1.250). Agregar a `tests/test_unico_manifiesto.py` un caso de extremo a extremo con datos sintéticos.
- [X] T021 Crear `scripts/entrenar_unico.py` según `contracts/entrenador-cli.md`: argumentos del contrato más `--n-vx` (cantidad de placas de VetXRay para la cabeza de región; `0` = línea base solo UNNE; por defecto 2.500) y `--sin-vetxray-region`; lectura de manifiestos y caché por variante; muestreo por fuente con `proporcion_vx_lote` (calculada de los conteos reales); bucle con AMP y `channels_last` como `scripts/entrenar_rapido_colab.py`; punto de control por época `reanudar.pt` con huella de partición y semilla; mejor época por el **conjunto de ajuste** según D10; escribe `probs_<semilla>.npz`, `modelo_<semilla>.pt` y `resultados_<semilla>.json`; modo `--prueba`. Hace pasar T013 salvo la parte de MLflow.
- [X] T022 Integrar en `scripts/entrenar_unico.py` el registro: tres instancias de `Seguimiento` (etapas 0, 1 y 2, solo las de las cabezas activas) con las etiquetas de `data-model.md` y `modelo_unico=<hash de 12 caracteres>`; métricas por época y finales de cada etapa; un fallo del registro nunca interrumpe (import protegido, como `scripts/vetxray_etapa2.py`). Hace pasar T013 completo.
- [X] T023 Actualizar `specs/010-modelo-unico-tres-salidas/contracts/entrenador-cli.md` con `--n-vx`, `--sin-vetxray-region` y la salida `mejor_epoca`; confirmar que coincide con el `--help` real.
- [X] T024 Control: `pytest tests/test_unico_*.py tests/test_seguimiento_*.py tests/test_harness_seguimiento.py -q` en verde; `python -m harness` con 0 fallas; `grep -c $'\r'` = 0 en los archivos nuevos; invocar `bitacora`.

**Punto de control**: manifiestos, partición, procesamiento común, pérdida enmascarada, entrenador reanudable y registro funcionan con datos sintéticos.

---

## Fase 3: Historia de usuario 5 — Que el modelo no aprenda la fuente (P1, transversal) 🎯 MVP (H2)

**Objetivo**: igualar las fuentes, medir cuánto se puede adivinar la fuente y fijar de antemano los umbrales y la regla de decisión, **antes de entrenar cualquier candidato**.

**Prueba independiente**: con dos «fuentes» sintéticas que difieren solo en tamaño, rango y nitidez, la sonda las separa antes de igualar y deja de separarlas con `ig1`.

### Pruebas primero (deben FALLAR)

- [X] T025 [P] [US5] Escribir `tests/test_unico_fuente.py`: la sonda E (regresión logística sobre embeddings; se prueba con un extractor falso) y la sonda S (estadísticas de bajo nivel: media, desvío, percentiles, varianza del laplaciano, energía de gradiente, entropía, histograma de 16 casilleros) se evalúan con validación cruzada de 5 pliegues **por paciente** sobre clases balanceadas; antes de igualar separan las fuentes sintéticas (balanced accuracy > 0,9); tras `ig1` la sonda S baja al menos 0,10; el veredicto es `suficiente` solo si la sonda E queda ≤ 0,70 **y** baja ≥ 0,10 respecto de `sin_igualar`; se informan también los pares UNNE-Fuji y UNNE-Carestream; los umbrales se leen de `contracts/protocolo.yaml`.
- [X] T026 [P] [US5] Escribir `tests/test_unico_variaciones.py` (con `importorskip("torch")`): las variaciones de aspecto (desenfoque σ ~ U(0; 1,5) con p = 0,5; gamma log-uniforme en [0,7; 1,4]; reducir y reescalar con factor ~ U(0,5; 1,0) con p = 0,5) se aplican con la misma distribución a toda placa: la fracción alterada no cambia con la fuente ni con la clase (FR-019); con la misma semilla son reproducibles; no cambian la forma ni el rango del lote.
- [X] T027 [P] [US5] Escribir `tests/test_unico_png.py`: `scripts/verificar_png_unne.py` sale con código 1 si hay un `.png` cuyo nombre base no está en la copia anonimizada o tiene forma de identificador según `harness/guardia.py`, si hay archivos acompañantes (`.txt`, `.ddo`, `.hq`, `.std`, `.dsp`, `.edk`, `.edr`), si el `.png` trae fragmentos `tEXt`, `iTXt`, `zTXt` o `eXIf` con contenido, o si no decodifica a 16 bits; con la carpeta limpia sale con 0 y genera una hoja de contactos de 50 miniaturas al azar sin escribir nombres de archivo en la imagen. Todos los `.png` de prueba se crean sintéticos.

### Implementación

- [X] T028 [US5] Crear `specs/010-modelo-unico-tres-salidas/contracts/protocolo.yaml` con los umbrales **propuestos** y marcados como a confirmar: `prueba_fuente: {ba_maxima: 0.70, baja_minima: 0.10, sonda_decisiva: embeddings}`, `regla_decision: {version: v1, piso_desvio: 0.005, ...}` (D13) y los criterios de promoción por etapa (Etapa 0: balanced accuracy ≥ 0,90).
- [X] T029 [P] [US5] Crear `src/fuente.py` (sklearn; el extractor de embeddings se inyecta para poder probarlo sin torch): `sonda_embeddings`, `sonda_estadisticas`, `evaluar_fuente(manifiesto, cache, condicion)` y `veredicto(resultados, protocolo)`. Hace pasar T025.
- [X] T030 [P] [US5] Agregar a `src/multitarea.py` la función `variaciones_aspecto(lote, generador)` con las tres variaciones de T026 y conectarla al bucle de `scripts/entrenar_unico.py` detrás de `--variaciones-aspecto {si,no}` (por defecto `si`). Hace pasar T026.
- [X] T031 [US5] Crear `scripts/medir_fuente.py`: mide la prueba de fuente en las tres condiciones (`sin_igualar`, `ig1`, `ig1+variaciones`) sobre tórax de perro balanceado entre UNNE y VetXRay (proporción Fuji/Carestream de la mezcla), imprime solo balanced accuracy y conteos, y registra una corrida `alternativa=prueba_fuente` en la etapa 0 con `fuente_ba_embeddings` y `fuente_ba_estadisticas`. Prueba de humo con datos sintéticos.
- [X] T032 [P] [US5] Crear `scripts/verificar_png_unne.py` (opciones `--png-dir`, `--anonimizada`, `--hoja`) según la decisión D16. Hace pasar T027.
- [ ] T033 (Colab) [US5] (cuaderno creado y sincronizado: `notebooks/colab/unico/colab_unico_00_preparar.ipynb` ya incluye la corrida de humo de T006, manifiestos, cache y prueba de fuente; FALTA ejecutarlo en Colab, y requiere el push de la rama) Completar `notebooks/colab/unico/colab_unico_00_preparar.ipynb`: celdas que ejecutan `preparar_manifiestos.py`, construyen la caché `jpg454` + `ig1` en Drive y corren `medir_fuente.py` en las tres condiciones; sincronizar scripts con `python scripts/sincronizar_cuadernos.py notebooks/colab/unico/colab_unico_00_preparar.ipynb --rama 010-modelo-unico-tres-salidas`. Ejecutarlo y anotar la balanced accuracy de cada condición.
- [x] T034 [US5] (hecho el 2026-12-06: escalera `ig2a` a `ig2d` en `src/imagen_comun.py`, `--versiones` y `--diagnostico` en `scripts/medir_fuente.py`, sección 4b del cuaderno `00`; **medida en Colab: ninguna versión pasó**, `ig1` 0,981 y la mejor `ig2d+variaciones` 0,925; la fuga está repartida por toda la imagen, ver research D3) Si el veredicto de T033 es `insuficiente` (lo fue para `ig1` el 2026-12-06): crear la versión `ig2` en `src/imagen_comun.py` (ajustando un paso a la vez: percentiles, compresión, tamaño), repetir T033 y registrar cada versión; **no** tocar ni mirar la validación oficial de la UNNE. Si es `suficiente`, anotarlo y seguir.
- [x] T035 [US5] (hecho el 2026-12-06: `protocolo.yaml` en `estado: congelado`, etiqueta `regla_decision=v1:<hash>` en cada corrida vía `src/decision.py::etiqueta_regla_decision`; la prueba de fuente pasa a ser informativa por decisión de Stiven con Lucas informado) Congelar el protocolo: con la versión de procesamiento que pasó, confirmar o ajustar los umbrales de `contracts/protocolo.yaml` con la primera medición, fijar `regla_decision=v1` y registrar el hash del archivo como etiqueta de las corridas siguientes. Después de esta tarea los umbrales no se cambian.
- [ ] T036 (insumo) [US5] Antes de subir los `.png` de la UNNE a Drive: ejecutar `python scripts/verificar_png_unne.py --png-dir <carpeta_local> --anonimizada <carpeta_anonimizada> --hoja salida_png/contactos.png`; debe salir con código 0 y una persona debe revisar la hoja de contactos a ojo (texto grabado en los píxeles). Registrar en la bitácora el resultado y quién revisó. **No subir nada si falla** (SC-011).
- [X] T037 Control: `pytest tests/test_unico_*.py -q` y `python -m harness` en verde; invocar `bitacora`.

**Punto de control**: procesamiento `ig1` (o posterior) validado, umbrales y regla congelados, verificación de `.png` lista.

---

## Fase 4: Historia de usuario 6 — Etapa 0 mezclada como modelo aparte (P1) (H3)

**Objetivo**: entrenar la puerta con la UNNE más 2.500 placas de VetXRay (3 semillas), con las dos tablas separadas, la confianza por fuente y el registro de versiones como retadoras.

**Prueba independiente**: una corrida de humo con datos sintéticos de dos fuentes produce la tabla oficial (UNNE), la aceptación por fuente y la versión registrada con firma.

### Pruebas primero (deben FALLAR)

- [X] T038 [P] [US6] Escribir `tests/test_unico_evaluacion.py`: T1 (balanced accuracy, AUC con IC95 por remuestreo de pacientes, sensibilidad, especificidad y ECE, solo validación UNNE de perros), T2 (fracción de tórax de VetXRay aceptada como TORAX, por fuente) y T5 (AUC exploratoria sobre el archivo externo de la UNNE) se calculan **en tablas separadas y nunca se promedian entre sí**; el ECE solo se calcula en la UNNE; el archivo de etiquetas externas se lee solo en la evaluación; el selector de la mejor época usa el ajuste y nunca la validación (se comprueba que cambiar la validación no cambia la época elegida).
- [X] T039 [P] [US6] Escribir `tests/test_unico_confianza.py`: dado un manifiesto de evaluación y dos modelos falsos, las **mismas placas** pasan por ambos; por grupo (UNNE tórax, UNNE no tórax, VetXRay Fuji, VetXRay Carestream 8 bits) se informan mediana de la confianza, fracción sobre 0,90 y sobre 0,70; el resultado es informativo (no lanza ni bloquea).
- [X] T040 [P] [US6] Escribir `tests/test_unico_registro_modelos.py` (con `importorskip("mlflow")` y `importorskip("onnx")`): registrar un ONNX sintético crea una versión en `vetvision-modelos` con la firma `float32 [-1,1,512,512]`, la etiqueta `corrida_origen` y `rol=retador`; recargarla da la misma salida (diferencia ≤ 1e-3 y misma decisión); las corridas `fallida`, `incompleta` y de humo **no** se registran; un alias apunta a una sola versión y `challenger` queda en la versión de la semilla con la mediana del grupo; `promover` sin `--aprobado-por` se rechaza y `models/` queda idéntico (hash de los archivos); registrar nunca lanza ante una base inaccesible.

### Implementación

- [X] T041 [US6] Crear `src/evaluacion_unico.py`: las tablas T1, T2 y T5 de D11 y el selector de época por ajuste de D10; integrarlo en `scripts/entrenar_unico.py` (reemplaza las métricas provisorias de T021). Hace pasar T038.
- [X] T042 [P] [US6] Crear `scripts/medir_confianza.py` según D12, reutilizando `wilson` y la lógica de `scripts/medir_puerta_por_fuente.py`; cada modelo se evalúa con su procesamiento. Hace pasar T039.
- [X] T043 [P] [US6] Crear `src/registro_modelos.py`: experimento `vetvision-modelos` con `artifact_location` en la carpeta junto al `mlflow.db`; `registrar(db, modelo, onnx, corrida_origen, etiquetas)` con `mlflow.onnx.log_model` y firma fijada a mano; `alias_mediana(db, grupo)`; `promover(...)` exige `--aprobado-por` y no se llama desde ninguna otra parte; CLI `python -m src.registro_modelos {registrar,listar,promover}`; volcado de la base y de los artefactos a Drive como en `Seguimiento._volcar`. Hace pasar T040.
- [X] T044 [US6] Integrar el registro de versiones al final de `scripts/entrenar_unico.py` (detrás de `--registrar-modelo {si,no}`, por defecto `si`): exporta el ONNX con las salidas nombradas y registra la versión retadora de cada corrida `terminada`; nunca interrumpe.
- [X] T045 [P] [US6] Crear `scripts/evaluar_corrida4.py`: carga `models/etapa0_region_c4_paciente.pt` y sus índices de validación, mide en perros con el procesamiento con el que se entrenó y, aparte, sobre `ig1`; produce T1, T2 y la confianza por fuente; registra **una** corrida puntual (`alternativa=linea_base`, sin semillas: el checkpoint es fijo) y registra `models/etapa0_region.onnx` como versión 1 de `vetvision-etapa0` con alias `champion`. No reentrena ni modifica `models/`.
- [X] T046 (Colab) [US6] Crear `notebooks/colab/unico/colab_unico_01_etapa0_mezclada.ipynb`: celdas de preparación, `evaluar_corrida4.py`, lanzamiento reanudable de `entrenar_unico.py --cabezas 0 --alternativa mezclada --n-vx 2500 --receta completa --semilla {42,43,44}` en segundo plano con seguimiento de progreso y copia periódica a Drive (patrón de `colab_etapa0_v2_unne_mas_vetxray.ipynb`), `medir_confianza.py` y una celda final con `python -m src.seguimiento resumir`. Sincronizar con `scripts/sincronizar_cuadernos.py --rama 010-modelo-unico-tres-salidas`. *(Nota: el cuaderno clona la rama y llama a los scripts del repositorio, no los incrusta con `%%writefile`, así que no necesita esa sincronización; hace falta que la rama esté subida a origin.)*
- [ ] T047 (Colab) [US6] Ejecutar T046: Corrida 4 re-medida y Etapa 0 mezclada con 3 semillas. Bajar `mlflow.db`, correr `python -m src.seguimiento resumir --db mlflow_colab/mlflow.db` y `python -m harness seguimiento --db mlflow_colab/mlflow.db`. Criterio: 3 corridas `terminada` con media ± desvío de la balanced accuracy en T1, T2 por fuente, el resultado de `medir_confianza.py`, versiones retadoras registradas y la Corrida 4 como `champion`.
- [ ] T048 [US6] Anotar los resultados de H3 en `docs/MLFLOW.md` (sección de la spec 010: corridas, qué se midió, qué no) sin cifras sin corrida de origen; invocar `bitacora`.
- [ ] T049 Control: `pytest tests/test_unico_*.py -q` y `python -m harness` en verde.

**Punto de control**: primera prueba completa del protocolo; la Etapa 0 mezclada y la Corrida 4 son comparables.

---

## Fase 5: Historia de usuario 1 — Línea base comparable de los modelos separados (P1) (H4)

**Objetivo**: por etapa, un grupo de 3 semillas de los modelos separados con media, desvío y huella de partición, medido con el mismo protocolo.

**Prueba independiente**: consultar el registro y comprobar que existe, por etapa, un grupo `linea_base` con 3 semillas terminadas, media, desvío y huella.

### Pruebas primero (deben FALLAR)

- [X] T050 [P] [US1] Escribir `tests/test_unico_linea_base.py`: `linea_base(db, etapa)` devuelve media, desvío, n de semillas y huella de partición del grupo `alternativa=linea_base`; con menos de 3 semillas terminadas o con huellas de partición distintas devuelve «línea base insuficiente» y una comparación contra ella se rechaza (escenario 2 de la historia 1); una semilla `fallida` figura como fallida y no se promedia ni se oculta; un grupo con una sola semilla se informa «sin repetición» (no se inventa un desvío).

### Implementación

- [X] T051 [US1] Crear `src/decision.py` con `linea_base(db, etapa)` y sus avisos (reutiliza `resumir_grupos` de `src/seguimiento.py`); CLI `python -m src.decision linea-base --db RUTA`. Hace pasar T050.
- [X] T052 [US1] Verificar que `scripts/entrenar_unico.py` produce las líneas base con las mismas rutas de código que las alternativas: Etapa 0 `--cabezas 0 --n-vx 0` (solo UNNE, receta `completa`), Etapa 1 `--cabezas 1` y Etapa 2 `--cabezas 2` (receta `parcial`, 6 hallazgos), todas con `--alternativa linea_base`, la misma partición y `ig1`. Agregar un caso de humo a `tests/test_unico_entrenador.py` para cada una.
- [X] T053 (Colab) [US1] Crear `notebooks/colab/unico/colab_unico_02_linea_base.ipynb` (misma estructura que el de T046) con las tres líneas base × semillas 42, 43 y 44, una carpeta de Drive por semilla y la celda de resumen; sincronizar con `--rama 010-modelo-unico-tres-salidas`.
- [ ] T054 (Colab) [US1] Ejecutar T053. Criterio (SC-001): para cada una de las 3 etapas existe un grupo `linea_base` con 3 semillas terminadas, media ± desvío y huella de partición en el registro; `python -m src.decision linea-base` lo confirma. Si una semilla diverge, se informa como fallida y se repite con otra semilla solo si queda registrada la causa.
- [ ] T055 [US1] Revisar con los desvíos reales el piso de 0,005 de la regla de decisión (D13): si algún desvío es mayor que el piso, anotar el valor observado en `research.md` (D13) **sin cambiar** `contracts/protocolo.yaml` salvo acuerdo explícito de Stiven y Lucas; invocar `bitacora`.
- [X] T056 Control: `python -m harness` en verde.

---

## Fase 6: Historia de usuario 2 — Modelo de tres cabezas y comparación (P1) (H5)

**Objetivo**: entrenar la base compartida con tres salidas y la variante (b), con 3 semillas, y compararlas contra las líneas base con el mismo protocolo.

**Prueba independiente**: una corrida corta de humo muestra que cada placa aporta solo a las salidas cuya etiqueta existe y que las tres métricas quedan en el registro.

### Pruebas primero (deben FALLAR)

- [X] T057 [P] [US2] Escribir `tests/test_unico_tres_salidas.py` (con `importorskip("torch")`) con los escenarios de la historia 2: una placa de VetXRay sin región aporta a triaje y hallazgos pero no a región; una placa de la UNNE aporta **solo** a región, aunque tenga veredicto sano / no sano; tres semillas dan por etapa un grupo con media ± desvío comparable con la línea base; un corte y `--reanudar` continúan la misma corrida; `--cabezas 1+2` (alternativa b) y `--cabezas 0` (Etapa 0 aparte) producen modelos con las cabezas correctas; la ponderación registrada coincide con la usada.
- [X] T058 [P] [US2] Escribir `tests/test_unico_exportacion.py` (con `importorskip("onnx")`): `exportar_onnx_unico` genera un ONNX con las salidas nombradas `region` [B,2], `triaje` [B,1] y `hallazgos` [B,6]; la salida de ONNX Runtime coincide con la de PyTorch con `atol = 1e-3` y la **misma decisión** (clase predicha y umbral 0,5) en el 100 % de las placas de la prueba; un adaptador por cabeza genera los ONNX separados con el formato que la app ya espera (`etapa0_region.onnx`, `etapa1_sano_no_sano.onnx`, `etapa2_hallazgos.onnx`) y la paridad también se cumple en ellos.

### Implementación

- [X] T059 [US2] Ajustar `src/multitarea.py` y `scripts/entrenar_unico.py` hasta hacer pasar T057 (incluye la ponderación `equilibrada` y su registro como parámetro `pesos_perdida`).
- [X] T060 [P] [US2] Editar `src/export_onnx.py`: agregar `exportar_onnx_unico(model_path, output_path, opset=18)` y los adaptadores por cabeza; **no** cambiar las funciones existentes ni los archivos de `models/`. Hace pasar T058.
- [X] T061 (Colab) [US2] Crear `notebooks/colab/unico/colab_unico_03_tres_cabezas.ipynb` con: alternativa (a) `--cabezas 0+1+2` con recetas `completa` y `parcial` × 3 semillas, ponderación `igual`; sobre la mejor receta, ponderación `equilibrada` × 3 semillas; alternativa (b) `--cabezas 1+2` × 3 semillas (la Etapa 0 aparte ya está en H3); `medir_confianza.py` contra la Corrida 4; celda final de resumen. Sincronizar con `--rama 010-modelo-unico-tres-salidas`.
- [ ] T062 (Colab) [US2] Ejecutar T061. Criterio (SC-002): cada alternativa tiene 3 semillas terminadas por etapa o un motivo registrado de por qué no; todas las corridas `terminada` tienen su versión retadora; el tamaño de lo exportado por alternativa queda registrado (SC-008).
- [X] T063 Control: `pytest tests/test_unico_*.py -q` y `python -m harness` en verde; invocar `bitacora`.

---

## Fase 7: Historia de usuario 3 — Comparar y decidir (P1) (H5)

**Objetivo**: tabla de decisión generada del registro, con la regla fijada de antemano y las corridas citadas.

**Prueba independiente**: una tabla con cada alternativa, su resultado por etapa frente a la línea base y el veredicto, con el 100 % de las cifras rastreable a una corrida.

### Pruebas primero (deben FALLAR)

- [X] T064 [P] [US3] Escribir `tests/test_unico_decision.py`: «no peor» = media ≥ línea base − máx(1 desvío; piso 0,005) y «mejor» = media > línea base + máx(1 desvío; piso 0,005), con los valores leídos de `contracts/protocolo.yaml`; veredicto `adoptar` solo si ninguna etapa queda «peor», todas las compuertas pasan y el tamaño o la latencia mejoran; `no adoptar` si una etapa queda «peor» o falla una compuerta; `inconcluso` si falta la línea base de 3 semillas o hay una semilla fallida sin reemplazo; una alternativa que mejora una etapa y empeora otra se descarta si alguna queda bajo su umbral de promoción; si (a) y (b) son adoptables gana la de menor tamaño que no esté «peor» que la otra; si ninguna supera a (c) se elige (c) y consta como resultado válido; cada cifra de la tabla incluye el id de su corrida.

### Implementación

- [X] T065 [US3] Ampliar `src/decision.py` con `tabla_decision(db, protocolo)` y el CLI `python -m src.decision tabla --db RUTA --salida specs/010-modelo-unico-tres-salidas/decision.md` (genera Markdown con las corridas citadas; sin identificadores). Hace pasar T064.
- [ ] T066 [US3] Generar la tabla con el registro real (`mlflow_colab/mlflow.db` bajado de Drive), revisarla con Stiven y Lucas y registrar el veredicto (FR-016); si el resultado es (c), anotarlo como resultado válido en la spec y en `docs/MLOPS.md`. Invocar `bitacora`.
- [X] T067 Control: `python -m harness` en verde.

---

## Fase 8: Historia de usuario 4 — Promover sin romper lo oficial (P2) (H6)

**Objetivo**: compuertas G1 a G10 y una promoción solo por orden humana; mientras no pasen, `models/` y la app quedan idénticos.

**Prueba independiente**: con un candidato que no pasa un criterio, los archivos oficiales y la app quedan intactos y consta el motivo del rechazo.

### Pruebas primero (deben FALLAR)

- [X] T068 [P] [US4] Escribir `tests/test_unico_promocion.py`: `evaluar_compuertas(corrida)` aplica G1 (balanced accuracy ≥ 0,90 en la validación UNNE), G2 (misma huella de partición que la línea base), G3 (0 pacientes compartidos), G4 (frente a la línea base), G5 (control de fuente: el modelo lo supera y la UNNE no baja), G6 (registro sin identificadores), G7 (paridad ONNX con `atol = 1e-3`), G8 (latencia de punta a punta ≤ 2 s en CPU), G9 (felinos: informe presente como «fuera de alcance» y conteo de excluidos) y G10 (ECE informado, no bloquea); un candidato con 0,89 en G1 se rechaza con el motivo y escribe `promocion.json` con `promovible=no`; el hash de `models/` y de `app/` no cambia en ningún caso salvo `promover` con aprobación.

### Implementación

- [X] T069 [US4] Crear `harness/promocion.py` y enrutarlo en `harness/__main__.py` (`python -m harness promocion --corrida ID --db RUTA`): lee el registro, aplica G1 a G10, escribe `promocion.json` junto a la corrida, pone la etiqueta `promovible=si|no` y sale con 0 / 1 / 2 como el resto del harness. **Solo informa; no promueve.** No se incluye en `python -m harness` (todo) porque necesita una corrida concreta. Hace pasar T068.
- [X] T070 [US4] Completar `promover` en `src/registro_modelos.py`: con `--aprobado-por NOMBRE` y `promovible=si`, copia el ONNX y el `.pt` a `models/` y mueve el alias `champion` en una sola operación que registra el motivo; sin aprobación, o con `promovible=no`, se niega sin tocar nada. Volver atrás es mover el alias a la versión anterior. La app no cambia (FR-013).
- [ ] T071 [US4] (solo si algún candidato pasa) Generar la tarjeta del modelo en `docs/modelos/<modelo>-<version>.md` desde el registro (uso previsto, datos y huellas, métricas con IC95 desagregadas por fuente, calibración, limitaciones, compuertas pasadas, corridas de origen; sin identificadores) con un script nuevo `scripts/tarjeta_modelo.py` y su test.
- [X] T072 Control: `pytest tests/test_unico_*.py -q` y `python -m harness` en verde; invocar `bitacora`.

---

## Fase 9: Variante `png16` (FR-025, H7)

**Objetivo**: pasar del jpg de 454 px al `.png` de 16 bits cambiando solo el lector de imagen. **No empieza** sin T036 en verde y sin que los `.png` verificados estén en Drive.

**Prueba independiente**: con `png16` el entrenador usa la misma partición, las mismas etiquetas y el mismo código; el grupo de semillas es distinto del de `jpg454`.

- [X] T073 [P] [US6] Escribir `tests/test_unico_png16.py`: `leer_png16` alinea el `.png` con el jpg guía, pasa de 16 a 8 bits por percentiles y reduce, reutilizando `alinear_con_guia`, `a_8bits_percentiles` y `reducir_lado_mayor` de `scripts/unne_alta_calidad.py`; un `.png` no procesable se cuenta y se **excluye también de la variante `jpg454`** para comparar las mismas placas; `variante_imagen=png16` cambia el `grupo_semillas`; ni la partición ni las etiquetas ni la huella de validación cambian.
- [X] T074 [US6] Implementar `leer_png16` en `src/imagen_comun.py` y el argumento `--variante-imagen png16` en `scripts/entrenar_unico.py` (sin cambiar nada más del entrenamiento). Hace pasar T073 y confirma SC-012.
- [ ] T075 (Colab, insumo) [US6] Repetir H3 con `png16` (UNNE) en un cuaderno derivado `notebooks/colab/unico/colab_unico_01_etapa0_mezclada.ipynb` (parámetro `VARIANTE`); comparar contra `jpg454` **sin mezclarlos** en un mismo grupo; registrar el resultado. Invocar `bitacora`.
- [X] T076 Control: `python -m harness` en verde.

---

## Fase 10: Pulido y aspectos transversales

- [X] T077 [P] Actualizar `docs/MLFLOW.md` (experimento `vetvision-modelos`, etiquetas opcionales, registro de versiones, tamaño por versión y costo en Drive, límites vigentes) y `docs/MLOPS.md` (fases 2, 3, 4 y 5: marcar lo hecho, con la corrida de origen de cada cifra).
- [X] T078 [P] Actualizar `CLAUDE.md` (sección Commands: `entrenar_unico`, `preparar_manifiestos`, `medir_fuente`, `medir_confianza`, `src.decision`, `src.registro_modelos`, `harness promocion`, `verificar_png_unne`) y la sección Estado de `docs/MEMORIA.md` con una línea sobre la funcionalidad y el modelo oficial vigente.
- [X] T079 [P] Actualizar `specs/010-modelo-unico-tres-salidas/checklists/requirements.md` (notas finales: la constitución ya fue enmendada a 1.1.0; las precondiciones ya no bloquean el inicio).
- [X] T080 Verificar que `requirements.txt` solo cambió el mínimo de `mlflow` (T003) y que todos los archivos nuevos están en LF (`grep -c $'\r'` = 0).
- [X] T081 Ejecutar la guardia (`python -m harness guardia`) y confirmar que ningún archivo nuevo contiene identificadores; revisar a mano que los tests usan solo valores ficticios con prefijo `SINT`.
- [X] T082 Ejecutar `pytest -q` y `python -m harness` completos y recorrer `specs/010-modelo-unico-tres-salidas/quickstart.md` de punta a punta; anotar el resultado.
- [X] T083 Invocar el subagente `bitacora` y verificar `bash scripts/bitacora_pendiente.sh` → «Bitacoras al dia».
- [ ] T084 **No ejecutar sin aprobación explícita**: preparar cada commit mostrando `git status --short` y `git diff --cached --stat` y esperar aprobación; el push requiere una segunda aprobación distinta, mostrando commits, remoto y visibilidad. Sin línea de coautoría de Claude (decisión de Stiven).

---

## Dependencias y orden de ejecución

### Entre fases

- Fase 1 → Fase 2 (bloquea todo) → Fase 3 (US5) → Fase 4 (US6) → Fase 5 (US1) → Fase 6 (US2) → Fase 7 (US3) → Fase 8 (US4) → Fase 10. La Fase 9 depende de T036 y de la Fase 4.
- **US5 va primero** porque fija el procesamiento y los umbrales: ninguna corrida de las fases 4 a 6 puede empezar antes de T035.
- US6 usa el registro de versiones (T043) que también sirve a US4; US3 necesita corridas de US1 y US2; US4 necesita al menos un candidato registrado.
- T005 (histórico) y T036 (`.png`) dependen de archivos de Stiven y avanzan en paralelo con el resto; T005 no bloquea a las demás tareas.

### Dentro de cada fase

Pruebas (deben fallar) → módulos → scripts → cuaderno → corrida en Colab → control con el harness.

### Paralelismo

- Fase 1: T002, T003 y T004 en paralelo.
- Fase 2: T008 a T013 (pruebas) en paralelo; luego T014, T015, T016 y T019 en paralelo (archivos distintos); T017 y T018 en secuencia entre sí.
- Fase 3: T025, T026 y T027 en paralelo; T029, T030 y T032 en paralelo.
- Fase 4: T038, T039 y T040 en paralelo; T042, T043 y T045 en paralelo con T041.
- Fases 5 y 6: los cuadernos de T053 y T061 se pueden preparar mientras corre T047, porque usan el mismo entrenador.

```text
# Ejemplo de la Fase 2 (pruebas en paralelo):
Task: "tests/test_unico_manifiesto.py"      (T008)
Task: "tests/test_unico_particion.py"       (T009)
Task: "tests/test_unico_imagen_comun.py"    (T010)
Task: "tests/test_unico_seguimiento_ext.py" (T011)
Task: "tests/test_unico_perdida.py"         (T012)
Task: "tests/test_unico_entrenador.py"      (T013)
```

## Estrategia de implementación

1. **MVP**: Fases 1, 2 y 3 (hasta T035). Entrega un resultado utilizable aunque nada más llegue a hacerse: la prueba de fuente medida, el procesamiento validado y el protocolo congelado.
2. Agregar US6 (Etapa 0 mezclada): primera prueba completa del protocolo y primera línea base.
3. Agregar US1 (líneas base de las Etapas 1 y 2) y recién entonces US2 (tres cabezas).
4. US3 produce el veredicto; US4 solo se completa si hay candidato que lo merezca. «Ninguna alternativa supera a mantener los tres modelos» es un resultado válido, no un fracaso.
5. Cada fase termina con el harness en verde, la bitácora al día y, antes de cualquier commit o push, las aprobaciones del `CLAUDE.md`.

## Notas

- El modelo oficial sigue siendo la Corrida 4 hasta que un candidato pase todas las compuertas **y** Stiven apruebe la promoción.
- Sin plazo fijo (decisión 8): cada hito deja un resultado utilizable.
- Los cuadernos de las Corridas 7, 8, 8b y 9 y los scripts de la spec 009 no se tocan.
