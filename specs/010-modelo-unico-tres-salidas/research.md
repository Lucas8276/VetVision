# Investigación (Fase 0): Modelo único con tres salidas

**Fecha**: 2026-12-06 | **Spec**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Cada decisión sale de leer el código y los datos del repositorio, no de suposiciones. Lo que no se pudo
verificar está marcado **(a confirmar)**. Las cifras de datos vienen de
`docs/privado/analisis_datasets/` (solo conteos).

## D1. Un solo entrenador para las tres alternativas

- **Decisión**: un único `scripts/entrenar_unico.py` con el parámetro `--cabezas` (`0`, `1`, `2`, `1,2` o
  `0,1,2`). La alternativa (c) son tres corridas con una cabeza; la (b), una con `1,2` y otra con `0`; la (a),
  una con `0,1,2`.
- **Justificación**: FR-005 pide el mismo protocolo para todas. Con un solo código de datos, partición,
  procesamiento y evaluación, lo único que cambia entre alternativas es qué cabezas hay. Los scripts
  actuales de las Etapas 1 y 2 usan validación cruzada de 5 pliegues y otra receta: compararlos contra un
  candidato de una sola partición mezclaría dos protocolos.
- **Alternativas**: reutilizar `vetxray_etapa1.py` y `vetxray_etapa2.py` como línea base (descartada: validación
  cruzada, 6 u 8 hallazgos según el script, otro preprocesamiento).
- **Consecuencia**: las líneas base de las Etapas 1 y 2 se **miden de nuevo** con este entrenador. Las cifras
  históricas (AUC 0,81 y 0,57) quedan como contexto importado (spec 009), no como base de comparación.

## D2. Cómo se registra en MLflow un entrenamiento de tres cabezas

- **Decisión**: un entrenamiento conjunto abre **tres corridas**, una por experimento (`vetxray-etapa0`,
  `vetxray-etapa1`, `vetxray-etapa2`), unidas por la etiqueta opcional `modelo_unico=<hash>`. Cada una lleva
  las métricas de su etapa y la pérdida total. Se reutiliza `Seguimiento(etapa)` tal cual, una instancia por
  etapa.
- **Justificación**: `src/seguimiento.py` ata una corrida a un experimento y el contrato de la spec 009
  exige las 8 etiquetas por corrida. Así no se rompe ni el contrato ni el harness; solo se agregan etiquetas
  opcionales (D14).
- **Alternativas**: una sola corrida en un experimento nuevo (rompe `python -m src.seguimiento resumir` y el
  harness, que agrupan por etapa).
- **Costo**: cada volcado a Drive se hace tres veces por época (SQLite de pocos MB; despreciable).

## D3. Procesamiento común entre fuentes (FR-018), versión `ig1`

Estado real de las dos fuentes (medido):

| | UNNE | VetXRay |
|---|---|---|
| Lo que existe en Drive | jpg 8 bits de 454 px (lado mayor) | jpg 8 bits de 1.024 px, calidad 95, estirado por percentiles 2 a 98, invertido si era MONOCHROME1 |
| Origen | equipo Fuji FCR PRIMA, 12 bits | Carestream 8 bits (69,5 %) y Fuji 14 bits (29,5 %) |

- **Decisión**: la función `procesar_comun(imagen_uint8, version)` aplica, a las dos fuentes y en este orden:
  (1) reducir el lado mayor a 454 px con `INTER_AREA` (si ya mide 454, no cambia); (2) re-estirar por
  percentiles 1 a 99 sobre los 8 bits; (3) re-codificar a JPEG calidad 90; y después el procesamiento actual
  (CLAHE 8×8 y 512×512, 1 canal). La versión es el texto `ig1` y se registra en cada corrida y en la caché.
- **Por qué esos pasos**: la medición de la puerta muestra que el tamaño solo no alcanza (Fuji 454 px: 50 %;
  Carestream 454 px: 94 %). Los pasos (2) y (3) igualan el rango de intensidades y la huella de compresión,
  que son lo que más fácil delata la fuente.
- **Es un punto de partida, no una promesa**: la prueba de fuente (D7) decide si `ig1` alcanza. Si no, se
  prueba `ig2` y así; cada versión queda registrada. La iteración ocurre **antes** de entrenar (FR-021).
- **Primera medición real (2026-12-06, Colab, cuaderno `00`)**: `ig1` y `ig1+variaciones` dieron `insuficiente`.
  Sonda de embeddings (balanced accuracy global): `sin_igualar` 0,995 · `ig1` 0,981 · `ig1+variaciones` 0,963; la baja fue de
  0,014 y 0,032 contra los 0,10 exigidos. UNNE contra Fuji también dio ≈ 0,99 aunque el equipo es de la misma familia: la
  diferencia no es solo de aparato ni de intensidad.
- **`ig2`, escalera acumulativa (tarea T034; un paso por versión, para saber cuál mueve la aguja)**: `ig2a` = `ig1` + recorte
  de bordes (bandas de filas y columnas casi uniformes, desvío < 3, tope del 20 % por lado, más un margen fijo del 4 %);
  `ig2b` = `ig2a` con ecualización de histograma en lugar del estiramiento por percentiles; `ig2c` = `ig2b` + resolución
  efectiva común (lado mayor a 256 px y de vuelta a 454 con interpolación cúbica, que borra el ruido fino del equipo);
  `ig2d` = `ig2c` + recorte cuadrado central (quita la huella del formato de la placa). `ig2c` y `ig2d` **cuestan detalle
  fino**, que puede importar para los hallazgos de textura (patrón intersticial o alveolar): si alguna sola alcanzara el
  umbral, hay que medir ese costo antes de adoptarla. `ig1` no cambia (su caché y su registro siguen válidos).
- **Diagnóstico de la fuga (informativo, no decide)**: `scripts/medir_fuente.py --diagnostico` adivina la fuente usando solo
  la proporción ancho/alto de la placa original, solo la banda del borde (15 % por lado) o solo el centro. Si la geometría o
  la periferia ya adivinan casi todo, la fuga está en el formato, los bordes o las marcas y no en el tejido.
- **Límite del instrumento**: una sonda lineal sobre los embeddings de un DenseNet detecta datasets casi siempre; que el
  umbral de 0,70 sea alcanzable con algún procesamiento es una hipótesis, no un hecho. Si ninguna versión lo logra, el
  criterio se revisa como **decisión documentada** (por ejemplo, pasar la sonda a dato informativo y exigir evidencia directa
  de que el modelo no usa la fuente: tablas por fuente, mapas de activación y prueba con los bordes tapados), nunca moviendo
  el número para aprobar.
- **Evaluación de la Corrida 4**: se evalúa con el procesamiento con el que se entrenó (jpg 454 + CLAHE +
  512), porque es lo que ve en producción. Como dato informativo se mide también sobre `ig1`.
- **Alternativas**: no igualar y solo reducir (lo que ya hace el cuaderno v2; la prueba de fuente lo medirá
  como línea «sin igualar»); aumentar el tamaño de la UNNE (inventa detalle que no existe).

## D4. Variante de imagen enchufable (FR-025): del jpg al `.png` sin rehacer

- **Decisión**: el procesamiento tiene dos capas. El **lector de variante** lleva cada placa a un arreglo
  `uint8` 2D: `jpg454` lee el jpg; `png16` (futuro) alinea el `.png` con el jpg como guía, pasa de 16 a 8 bits
  por percentiles y reduce. Todo lo posterior (`procesar_comun`, caché, partición, etiquetas, entrenamiento)
  es idéntico. La caché `uint8` (N, 512, 512) se guarda por variante y versión en Drive.
- **Justificación**: el código ya tiene la parte difícil del `.png` (`scripts/unne_alta_calidad.py`:
  `alinear_con_guia`, `a_8bits_percentiles`, `reducir_lado_mayor`); se reutiliza cuando llegue.
- **Dos variantes nunca se mezclan en un grupo de semillas**: `variante_imagen` entra en el cálculo de
  `grupo_semillas` (D14).
- **Límite honesto**: en el tamaño de trabajo de 454 px la ganancia del `.png` es cero; el beneficio exigiría
  subir el lado de trabajo (ver `docs/ICEBOX.md`, ítem 2). Esta funcionalidad solo deja la puerta abierta; no
  cambia el tamaño de trabajo.

## D5. Partición de tres vías por paciente en cada dataset (FR-023, FR-029)

- **UNNE**: se parte con `particion_por_grupos(..., val_split=0.2, seed=42)` sobre **todas** las placas
  (idéntico a la Corrida 4) y **después** se filtra a perros. Así la validación de perros es un subconjunto
  exacto de las 1.601 imágenes oficiales y ningún paciente de la validación de la Corrida 4 pasa a entrenamiento.
  Del entrenamiento de perros se aparta el 10 % de los pacientes como **ajuste**, con una semilla fija
  (7) que no depende de la semilla de entrenamiento.
- **VetXRay**: validación = pliegue 0 de `particion.csv` (por paciente, estratificado por sano × fuente);
  ajuste = 10 % de los pacientes del resto, semilla fija. Un único pliegue de validación, usado por las tres
  salidas.
- **Huellas**: `huella_pares([(grupo_paciente, rol)])` sobre `rol ∈ {entrenamiento, ajuste, validacion}`; son
  hashes. Se agregan `huella_validacion` y `huella_ajuste` como etiquetas.
- **Verificación**: 0 grupos compartidos entre roles, comprobado en el código y en un test (SC-010).
- **Aviso heredado**: el ID de la UNNE puede repetirse por animal; la partición agrupa por ID, no por
  identidad real (`docs/MEMORIA.md`). Se informa como limitación, no se corrige.

## D6. Las 2.500 placas de VetXRay (FR-020)

- **Cuentas**: perros usables en VetXRay: 5.899 (1.632 Fuji, 4.258 Carestream 8 bits, 9 Carestream 12 bits).
  Con validación del 20 % y ajuste del 10 % del resto, quedan **≈ 1.175 Fuji** y **≈ 3.060 Carestream 8 bits**
  para entrenar (estimación; el valor exacto sale del manifiesto).
- **Decisión**: cuota objetivo 1.250 + 1.250; como Fuji no llega, se toman **todas las Fuji disponibles
  (≈ 1.175)** y se completa hasta 2.500 con Carestream 8 bits (≈ 1.325). La cantidad real por fuente se
  registra como parámetro. Dentro de cada fuente se respeta la proporción natural de proyecciones (LL, DV, VD).
  Las 9 placas de Carestream 12 bits no se usan (se cuentan).
- **El mismo conjunto de 2.500 sirve para la cabeza de región del modelo de tres cabezas.** Las demás placas
  de VetXRay aportan solo a triaje y hallazgos (máscara en la cabeza de región). Así la cabeza de región ve
  la misma mezcla de fuentes que la Etapa 0 mezclada y la comparación del FR-031 es limpia.
- **Alternativas**: proporción natural (72 % Carestream: domina la fuente más lejana de la UNNE); todo
  VetXRay como TORAX (4.400 placas, deja la región casi en «VetXRay = tórax»).

## D7. Prueba de fuente (FR-021)

- **Decisión**: dos sondas, ambas con regresión logística y validación cruzada de 5 pliegues **por paciente**
  sobre tórax de perro balanceado entre UNNE y VetXRay (en la proporción Fuji/Carestream de D6):
  - **Sonda E** (la que decide): sobre los embeddings del DenseNet-121 congelado (1.024 valores), igual que la
    sonda existente de `vetxray_etapa1.py`.
  - **Sonda S** (informativa): sobre estadísticas de bajo nivel (media, desvío, percentiles, varianza del
    laplaciano, energía de gradiente, entropía, histograma de 16 casilleros). Atrapa pistas que el backbone
    de tórax humano puede no codificar.
- **Se mide en tres condiciones**: sin igualar, `ig1` y `ig1` + variaciones de aspecto. Se informan también
  los pares UNNE-Fuji y UNNE-Carestream por separado.
- **Criterio que frena** (propuesto, a confirmar con la primera medición y congelado antes de entrenar):
  Sonda E con balanced accuracy ≤ 0,70 y baja de al menos 0,10 respecto de «sin igualar».
- **Decisión del 2026-12-06 (T035)**: con la primera medición real (ig1 0,981; mejor ig2 0,925) el criterio no se alcanza
  y el procesamiento no lo puede lograr (la fuga está repartida por toda la imagen, ver D3). La prueba pasa a ser
  **informativa**, el protocolo se congela y se entrena con `ig1`. Cada corrida lleva la etiqueta `regla_decision`
  con el hash del protocolo. Stiven informó que Lucas vio los resultados; no hay acta en el repositorio.
- **Límite**: una sonda lineal chica no prueba que el modelo no use la fuente; solo detecta el atajo fácil.
  Por eso existen además las tablas separadas (FR-022) y la confianza por fuente (FR-032).

## D8. Variaciones de aspecto iguales para las dos clases (FR-019)

- **Decisión**: se aplican en la GPU, sobre el lote ya normalizado, con la misma distribución para toda placa
  sin mirar la fuente ni la etiqueta: nitidez (desenfoque gaussiano con σ ~ U(0; 1,5) con p = 0,5), gamma
  (log-uniforme en [0,7; 1,4]) y reducir y reescalar (factor ~ U(0,5; 1,0) con p = 0,5, `INTER_AREA` hacia abajo y
  bilineal hacia arriba). Un test verifica que la fracción de placas alteradas no cambia con fuente ni clase.
- **Por qué no las de `vetxray_variantes.aumentar`**: rotación, escala y brillo empeoraron (AUC 0,7853 contra
  0,8097, aunque iba mezclada con otros cambios); acá interesa degradar el *aspecto*, no la geometría.
- **Magnitudes**: valores iniciales razonables; la prueba de fuente (D7) dice si ayudan a bajar la señal de
  fuente. No se afinan con la validación oficial.

## D9. Arquitectura de tres cabezas y pérdidas enmascaradas (FR-001, FR-002, FR-003)

- **Decisión**: una base DenseNet-121 (`self.features`, como `src/model.py`) con pooling global y tres capas
  lineales de 1.024 entradas: **región** (2 logits, entropía cruzada, como hoy), **triaje** (1 logit, BCE:
  P(no sano)) y **hallazgos** (6 logits, BCE con `pos_weight` por hallazgo acotado a 10, como
  `vetxray_etapa2.py`). Una cabeza ausente de `--cabezas` no se crea.
- **Pérdida enmascarada**: cada placa trae una máscara de tres valores (¿tiene etiqueta de esta cabeza?). La
  pérdida de la cabeza *k* es la media sobre las placas del lote con máscara; si ninguna tiene, vale 0 sin NaN
  (caso límite de la spec). Total: `Σ w_k · L_k`.
- **Quién aporta a qué**: UNNE → solo región; VetXRay → triaje y hallazgos; las 2.500 de D6 → además región
  (etiqueta TORAX). Las etiquetas sano / no sano de la UNNE no se cargan nunca en el entrenamiento (FR-027):
  van a un archivo de prueba externa que el entrenador solo lee en la evaluación.
- **Equilibrio**: muestreo por fuente con proporción de VetXRay por lote como parámetro (por defecto la de la
  Etapa 0 mezclada, ≈ 0,31). Ponderaciones a comparar, registradas: `igual` (1, 1, 1) y `equilibrada`
  (`w_k ∝ 1/√n_k`, normalizada a suma 3).
- **Salidas exportadas**: tres tensores con nombre (`region` [B,2], `triaje` [B,1], `hallazgos` [B,6]).
  La app **no** cambia (fuera de alcance); un adaptador de exportación por cabeza produce los ONNX
  separados con el formato que la app ya espera si el candidato se promueve.

## D10. Receta, reanudación y elección de la mejor época

- **Receta**: dos recetas comparables, registradas como parámetro `receta`: `completa` (todo el backbone
  descongelado, LR de cabeza 1e-4, factor del backbone 0,1; la de la Etapa 0 desde la Corrida 7) y `parcial`
  (`denseblock4` + `norm5`, LR de cabeza 1e-3; la de las Etapas 1 y 2). La línea base (c) usa para cada etapa
  la receta con la que existe historia (`completa` en la Etapa 0, `parcial` en las 1 y 2). El modelo de tres
  cabezas se prueba con las dos. La ponderación se explora solo sobre la mejor receta.
- **Épocas**: 15 para la Etapa 0 (como hoy); 12 para las demás. Sin medición de tiempo propia para tres
  cabezas **(a confirmar)**: la Etapa 0 mezclada tardaba «30 a 40 minutos» según su cuaderno.
- **Reanudación**: punto de control por época con la huella de partición y la semilla (como
  `entrenar_rapido_colab.py`); si no coinciden, no reanuda. El volcado a Drive es atómico.
- **Mejor época** (FR-029): se elige con el **conjunto de ajuste**. Región: promedio de la balanced accuracy en
  el ajuste de la UNNE y la aceptación en el ajuste de VetXRay (el criterio que ya usa el cuaderno v2, pero
  sobre el ajuste). Triaje y hallazgos: AUC y AUC macro en el ajuste de VetXRay. Con varias cabezas, el
  promedio de las métricas de las cabezas activas.
- **Semillas**: 42, 43 y 44 para el entrenamiento; la partición no cambia.

## D11. Tablas de evaluación (FR-022)

| Tabla | Datos | Métrica | Decide |
|---|---|---|---|
| T1 oficial | validación UNNE (perros, pacientes no vistos) | balanced accuracy, AUC con IC95 por pacientes, sensibilidad, especificidad, ECE | sí |
| T2 aceptación | tórax de la validación de VetXRay, por fuente (Fuji, Carestream 8 bits) | fracción aceptada como TORAX | condición (FR-031) |
| T3 triaje | validación VetXRay (perros) y, aparte, por fuente | AUC con IC95 | sí (Etapa 1) |
| T4 hallazgos | validación VetXRay (perros), 6 hallazgos | AUC por hallazgo y macro | sí (Etapa 2) |
| T5 externa | UNNE con veredicto (98 pacientes) | AUC | no (exploratoria) |

T1 y T2 nunca se promedian. Las etiquetas de T5 salen del archivo de etiquetas anonimizadas que ya existe en
Drive (`etiquetas_etapa1_anonimas.csv`, usado por `unne_alta_calidad.py`). Las probabilidades por placa se
guardan en un `.npz` en Drive (no en el registro) para recalcular sin reentrenar.

## D12. Confianza por fuente con las mismas imágenes (FR-032)

- **Decisión**: `scripts/medir_confianza.py` toma un manifiesto de evaluación y dos modelos, y pasa **las mismas
  imágenes** por ambos (cada modelo con su procesamiento, D3). Por grupo (UNNE tórax, UNNE no tórax, VetXRay Fuji,
  VetXRay Carestream) informa mediana de la confianza (probabilidad de la clase predicha), fracción sobre 0,90 y
  sobre 0,70, y, solo en la UNNE, el ECE. Reutiliza `wilson` y la lógica de `scripts/medir_puerta_por_fuente.py`.
- **Para la medición de la puerta con otras semillas** (propuesta anterior): se reemplaza por usar **todas** las
  placas de perro disponibles por grupo, sin muestreo.

## D13. Regla de decisión numérica (FR-008, FR-009; supuesto de la spec)

- **«No peor»**: media del candidato ≥ media de la línea base − máx(1 desvío; piso). **«Mejor»**: media >
  media de la línea base + máx(1 desvío; piso). Con 3 semillas el desvío muestral es muy ruidoso, por eso hay
  un piso de **0,005** (AUC o balanced accuracy). **Propuesta mía, a confirmar con los desvíos reales de la
  línea base.**
- **Veredicto por alternativa** frente a (c): *adoptar* si ninguna etapa queda «peor», todas las compuertas
  pasan y el tamaño o la latencia mejoran (SC-008: ≈ 84 MB para tres redes); *no adoptar* si alguna etapa
  queda «peor» o falla una compuerta; *inconcluso* si falta línea base de 3 semillas o hay una semilla fallida
  sin reemplazo. Si (a) y (b) son adoptables, gana la de menor tamaño que no esté «peor» que la otra.
  Una etapa por debajo de su umbral de promoción descarta la alternativa aunque otra mejore.
- **Se congela antes de entrenar el primer candidato** (hito H2) y queda en el registro como etiqueta
  `regla_decision=v1`.

## D14. Registro: etiquetas nuevas, grupo de semillas y modelos (FR-010, FR-030)

- **Etiquetas opcionales nuevas** (el contrato obligatorio de la spec 009 no cambia): `alternativa` (a, b, c,
  mezclada, linea_base), `cabezas`, `variante_imagen`, `procesamiento`, `receta`, `ponderacion`, `especie`,
  `modelo_unico`, `huella_ajuste`, `huella_validacion`, `arbol_sucio`, `regla_decision`, `rol`, `promovible`.
  `variante_imagen`, `procesamiento`, `receta`, `ponderacion` y `cabezas` entran al cálculo de `grupo_semillas`.
- **Parámetros nuevos** (van por `sanear_parametros`, con prefijo `param.` los que no estén en la lista):
  cantidades por fuente (`n_vx_fuji`, `n_vx_carestream`), proporción de VetXRay por lote, pesos de pérdida,
  `epocas`. Nunca rutas con nombres de pacientes.
- **Modelos**: `src/registro_modelos.py` registra cada ONNX entrenado como versión de un modelo registrado
  (`vetvision-etapa0`, `-etapa1`, `-etapa2`, `-unico`) con `mlflow.onnx.log_model`, firma fijada a mano y la
  corrida de origen como etiqueta. Las versiones viven en un **experimento aparte** `vetvision-modelos` con
  `artifact_location` en la carpeta de Drive, junto al `mlflow.db`; no se tocan los tres experimentos de la
  spec 009 ni su contrato.
- **Verificado el 2026-12-06 en este equipo** (MLflow 3.16.0, un `.db` temporal): registrar
  `models/etapa0_region.onnx` con firma `float32 [-1,1,512,512]` → versión 1, alias `challenger`, etiqueta
  `rol=retador`, recarga por `models:/<nombre>@challenger` y **diferencia máxima 0,0** contra el original en
  ONNX Runtime. Los pesos del original viven en un `.onnx.data` aparte; MLflow los incorpora al artefacto.
  **Costo: ≈ 29 MB por versión** (el original ocupa ≈ 9 MB en `models/`; la diferencia no se investigó).
  Con 3 semillas × unas 10 configuraciones, **≈ 0,9 GB** en Drive: aceptable pero hay que decirlo.
- **Alias**: un alias apunta a una sola versión. `challenger` marca la versión de la semilla con la mediana de
  su grupo; las otras quedan con `rol=retador` sin alias (FR-030). La Corrida 4 se registra como versión 1 de
  `vetvision-etapa0` con alias `champion`.
- **Versión mínima**: el código usa la API de 3.x (`log_model(name=...)`). Se fija `mlflow>=3.0` en
  `requirements.txt` en el mismo cambio (2026-12-06: `name=` existe en `mlflow.onnx.log_model` de 3.16.0, la única versión probada; que
  3.0 sea el mínimo se toma de la API de 3.x y **no se probó** con 3.0). CI sigue sin instalar MLflow: los tests nuevos usan `pytest.importorskip("mlflow")`.
- **Promover** (mover `champion`, copiar a `models/`) es una orden aparte con aprobación humana, nunca
  automática (FR-013).

## D15. Paridad de la exportación (FR-014, G7)

- **Decisión**: la tolerancia es `atol = 1e-3` sobre las salidas (el valor que ya usan `tests/test_app_api.py`)
  y, además, **la misma decisión** (clase predicha y umbral de 0,5) en el 100 % de las placas de la prueba.
  La verificación recorre las 3 salidas del modelo único.
- **Sobre `dynamic_axes`**: la exportación actual emite una advertencia de PyTorch (`dynamo=True`); se
  mantiene el comportamiento, que ya pasa la paridad, y se migra a `dynamic_shapes` solo si la advertencia
  pasa a ser un error.

## D16. Verificación de los `.png` de la UNNE antes de subirlos (FR-026)

`scripts/verificar_png_unne.py` (local; no sube nada) comprueba, por cada `.png`: (1) que su nombre base
corresponde a un estudio de la copia anonimizada y no coincide con los patrones de identificador de la guardia
(el nombre `FCR<n>` es el número de estudio del equipo, ya presente en los jpg de Drive); (2) que no hay archivos
acompañantes (`.txt`, `.ddo`, `.hq`, `.std`, `.dsp`, `.edk`, `.edr`); (3) que el `.png` no trae fragmentos de
texto (`tEXt`, `iTXt`, `zTXt`, `eXIf`) con contenido; (4) que decodifica y es de 16 bits. Genera además una
**hoja de contactos** de 50 miniaturas al azar para una **revisión humana** de texto grabado en los píxeles
(`docs/MEMORIA.md` no confirma que el equipo nunca lo haga). Sale con código 1 si algo falla. Sin esa salida en
verde no se sube ningún `.png`. **Lo que no se puede automatizar** es la revisión visual: queda a cargo de una
persona y se registra.

## D17. Precondiciones: lo que se puede y no se puede hacer desde acá

- El push de la 009 ya está hecho (`origin/009-vetxray-prueba` = `7b82f72`). **Falta** confirmar que
  `src/seguimiento.py` está en esa rama (lo está: es parte del commit) y correr el seguimiento de verdad en
  Colab.
- **T029 (importar el histórico)** necesita los `resultados*.json` de Drive, que hay que bajar a una carpeta
  fuera del repo. Hasta que los traigas, la tarea queda pendiente (no se inventan datos).
- Las nuevas ramas de Colab: los cuadernos clonan la rama `010-modelo-unico-tres-salidas`, que debe estar en el
  remoto (otra aprobación de push).

## D18. Enmienda del 2026-12-08: la Etapa 2 queda con 5 hallazgos, sin masa (FR-024, protocolo v2)

**Decisión**: masa (`mass`) deja de informarse y de contar en el AUC macro de la Etapa 2. Quedan cardiomegalia, patrón alveolar, patrón
bronquial, derrame pleural y patrón intersticial. La decidió Stiven el 2026-12-08; falta el acuerdo de Lucas.

**Cuándo se tomó**: después de ver los resultados de los cuadernos 02 y 03, no antes. Es un cambio al protocolo congelado y se declara
como tal: el protocolo pasa a la versión 2 y la etiqueta `regla_decision` de las corridas nuevas empieza con `v2:`. Las corridas ya
registradas conservan `v1:de22d8574553`.

**Motivo**: el AUC de masa quedó entre 0,64 y 0,67 en todas las configuraciones (línea base incluida), el más bajo de los seis y con
el intervalo más ancho. No sirve para informarlo a quien usa el sistema.

**Cómo se aplica (sin reentrenar)**: `src/manifiesto.py` separa `HALLAZGOS` (las 6 salidas del modelo y columnas del manifiesto, sin
cambios) de `HALLAZGOS_INFORMADOS` (5). `src/decision.py` decide la Etapa 2 con la media de las métricas `auc/<hallazgo>` de los 5
informados, que ya estaban registradas por corrida; la métrica `auc` de esas corridas es el macro de 6 y ya no se usa para decidir.
`src/evaluacion_unico.py::tabla_t4` calcula el macro con los 5 y deja el AUC de masa a la vista, marcado como no informado.

**Límite conocido**: en las corridas ya hechas la mejor época se eligió con el macro de 6 hallazgos. No se rehace.

**Efecto medido** (AUC macro de la Etapa 2, media ± desvío entre 3 semillas, validación de VetXRay; recalculado el 2026-12-08 desde el
`mlflow.db`):

| Configuración | Con 6 hallazgos | Con 5 (sin masa) | Frente a la línea base (5) |
|---|---|---|---|
| Línea base (modelo separado) | 0,7544 ± 0,0048 | 0,7713 ± 0,0045 | — |
| A, tres salidas, parcial, igual | 0,7548 ± 0,0030 | 0,7725 ± 0,0049 | no peor |
| A, tres salidas, completa, igual | 0,7396 ± 0,0120 | 0,7586 ± 0,0113 | peor |
| A, tres salidas, completa, equilibrada | 0,7450 ± 0,0110 | 0,7646 ± 0,0101 | peor |
| B, dos salidas, parcial, igual | 0,7565 ± 0,0021 | 0,7747 ± 0,0015 | no peor |

Todas suben cerca de 1,7 puntos porque se saca el hallazgo más flojo; la clasificación de cada alternativa frente a la línea base es la
misma que con 6.

**Alternativa descartada**: reentrenar con 5 salidas (6 a 8 horas de Colab) para un cambio que no altera la decisión.
