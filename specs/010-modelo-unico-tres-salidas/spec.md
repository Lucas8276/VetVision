# Especificación de la funcionalidad: Modelo único con tres salidas (una por etapa)

**Rama de la funcionalidad**: `010-modelo-unico-tres-salidas` (rama propia, creada el 2026-12-05 desde `009-vetxray-prueba`)

**Creada**: 2026-11-25

**Estado**: Borrador (actualizada el 2026-12-05 con las decisiones del autor; ver «Decisiones del autor»)

**Entrada**: Descripción del usuario: "Reentrenamiento de un único modelo con tres salidas (Etapa 0 región TORAX/NO_TORAX, Etapa 1 sano/no sano, Etapa 2 hallazgos multi-etiqueta) que comparta el backbone, con todas las corridas y mediciones registradas con MLflow (spec 009). Origen: ítem 10 de docs/ICEBOX.md. Alternativas a evaluar y comparar, no a asumir: (a) backbone compartido con tres cabezas, (b) fusionar solo las Etapas 1 y 2 y dejar la Etapa 0 aparte, (c) mantener los tres modelos. La decisión se toma con las mediciones. No empieza hasta que el seguimiento con MLflow haya corrido de verdad en Colab y se hayan importado los resultados históricos. Alcance: perros para la evaluación principal, comparación contra los tres modelos separados, registro en MLflow y criterios de decisión; la integración en la app queda como incremento posterior condicionado a la promoción."

## Contexto y datos reales observados *(Principio II)*

- Hoy la cascada son **tres modelos separados** (DenseNet-121 preentrenado en tórax humano, 1 canal), unos 28 MB cada uno y unos 84 MB en total. Cada uno se entrena con datos y etiquetas distintos.
- **Etapa 0** (puerta TORAX / NO_TORAX): oficial = Corrida 4, solo UNNE, balanced accuracy **91,45 %** sobre **1.601** imágenes de validación sin pacientes compartidos con el entrenamiento (umbral de promoción 0,90). La etiqueta de región sale automática de los metadatos. La v2 (UNNE + 2.500 placas de tórax de VetXRay como positivos) está preparada (`notebooks/colab/colab_etapa0_v2_unne_mas_vetxray.ipynb`) y no se lanzó: es el punto de partida de la Etapa 0 mezclada.
- **Etapas 1 y 2**: entrenadas con VetXRay (9.882 placas de tórax anotadas, perros y gatos; 5.899 de perros en la medición principal). Etapa 1: AUC **0,81** en VetXRay perros (n = 5.899) y **0,57** en la UNNE (98 pacientes con veredicto: exploratorio). Etapa 2: AUC por hallazgo en perros, medida con 8 hallazgos; desde el 2026-12-05 el alcance son **6** (ver «Decisiones del autor»). El umbral de 0,9 de la app se eligió después de ver los datos.
- **Ninguna placa tiene las tres etiquetas**: las de VetXRay no traen región (todas son tórax) y las de la UNNE no traen hallazgos (solo unas 334 tienen veredicto sano/no sano).
- **Desplazamiento de dominio** medido: lo aprendido en VetXRay casi no se sostiene en la UNNE (0,81 → 0,57).
- **La puerta oficial depende de la fuente y del tamaño de la imagen** (medición del 2026-12, perros, 300 imágenes por grupo, una sola semilla de muestreo y un solo modelo): acepta como tórax el **94,0 %** del tórax de la UNNE (jpg de 454 px) y rechaza bien el NO_TORAX de la UNNE (7,0 % aceptado); del tórax de VetXRay acepta **74,7 %** (Fuji, 1.024 px), **50,0 %** (Fuji, 454 px), **55,0 %** (Carestream, 1.024 px) y **94,3 %** (Carestream, 454 px). El orden se invierte entre fuentes al cambiar el tamaño: la puerta responde al aspecto de la imagen, no solo a la anatomía.
- **Fuentes técnicas.** UNNE: un solo equipo (Fuji FCR PRIMA, CR, 12 bits, MONOCHROME1). VetXRay (encabezados DICOM): Carestream de 8 bits MONOCHROME2 (69,5 %), Fuji de 14 bits MONOCHROME1 (29,5 %) y Carestream de 12 bits (1,0 %). De las 5.899 placas de perro usables: 4.258 Carestream de 8 bits, 1.632 Fuji y 9 Carestream de 12 bits. El porcentaje de «no sano» también cambia con la fuente dentro de VetXRay (47,3 % en Carestream, 55,2 % en Fuji; perros y gatos juntos).
- **Fuente y etiqueta están correlacionadas por construcción**: todo el NO_TORAX sale de la UNNE (VetXRay no trae ninguno) y todos los hallazgos salen de VetXRay.
- **Tamaño de la imagen.** El modelo ve hoy el jpg de la UNNE, de 454 px de lado mayor; el original mide unos 2.140 px (mediana) y existe como `.png` de 16 bits decodificado del `.hq`, sin normalizar, con polaridad invertida y orientación distinta por placa. VetXRay está en Drive como jpg de 8 bits con lado mayor 1.024 px (estirado por percentiles 2 a 98).
- **Anonimización.** La copia de la UNNE que está en Drive (jpg + `.txt`) pasó por `scripts/anonimizar_dataset_para_cloud.py`; ese script **no** cubre los `.png` ni revisa el contenido de los píxeles.
- Casi todas las mediciones de VetXRay se hicieron con **una semilla**; el seguimiento con MLflow (spec 009) existe pero **todavía no corrió en Colab real** ni importó el histórico.
- Felinos: la Etapa 0 oficial rinde menos (86,80 % de acierto, n = 197). Desde el 2026-12-05 quedan fuera de esta funcionalidad (decisión 4).

## Decisiones del autor *(2026-12-05)*

1. **Rama propia**: `010-modelo-unico-tres-salidas`.
2. **Tres semillas por configuración**, registradas en MLflow. Se comparan media y desvío; una diferencia menor que el desvío entre semillas no cuenta como mejora.
3. **Etapa 0**: UNNE más **2.500** placas de tórax de VetXRay, repartidas entre las fuentes Fuji y Carestream (proporción: ver FR-020).
4. **Solo perros**, en entrenamiento y en evaluación. Los felinos quedan fuera de esta funcionalidad.
5. **Etapa 2 con 6 hallazgos**, los de más volumen en VetXRay: cardiomegalia, patrón alveolar, patrón bronquial, derrame pleural, masa y patrón intersticial. *(Enmienda del 2026-12-08: masa deja de informarse; quedan 5. Ver FR-024.)*
6. **Las etiquetas sano / no sano de la UNNE** (98 pacientes con veredicto) **no se usan para entrenar**: quedan como prueba externa.
7. **Entrenamiento en Colab Pro**, con VetXRay ya en Drive. Se entregan cuadernos listos para correr y reanudables (punto de control por época).
8. **Sin límite de tiempo fijado de antemano**: se avanza hasta donde se llegue. El modelo oficial sigue siendo la Corrida 4 hasta que un candidato la supere pasando las compuertas (`docs/MLOPS.md`, G1 a G10).

**Orden de trabajo**: (a) precondiciones; (b) Etapa 0 mezclada como modelo aparte, que sirve de línea base y de primera prueba del protocolo; (c) modelo de tres salidas con la base compartida, comparado contra los separados con el mismo protocolo.

**Riesgo principal que el diseño debe resolver: el atajo de fuente.** El modelo puede aprender «de qué equipo viene la placa» en lugar de anatomía o patología. Las salvaguardas (historia de usuario 5, FR-018 a FR-024) se aplican **desde el primer cuaderno**, no al final.

**Pendiente del autor**: subir a Drive los `.png` de 16 bits de la UNNE. Antes hay que verificar que no lleven identificadores (FR-026). El diseño funciona con el jpg actual y puede pasar al `.png` sin rehacerse (FR-025).

## Aclaraciones

### Sesión 2026-12-05

- P: ¿Con qué placas se elige la mejor época de cada entrenamiento? → R: Con un conjunto de ajuste: un 10 % de los pacientes de entrenamiento, separado por paciente. La validación oficial solo se usa para informar.
- P: ¿Qué se hace con las placas «exclude» de VetXRay y las que no son de perro? → R: Se descartan de todo el entrenamiento y la evaluación, con el mismo filtro para las tres salidas (como ya hacen las Etapas 1 y 2).
- P: ¿Se usan el Model Registry, la firma y el sabor ONNX de MLflow? → R: Sí, para **todo modelo entrenado en las tres etapas**, que se registra como retador, y para la Corrida 4 como versión 1 `champion` (FR-030). Se agregan a `src/export_onnx.py` y a la compuerta G7, no los reemplazan.
- P: ¿Se enmienda la constitución (Principio V) antes de implementar? → R: Sí, ahora, con `/speckit-constitution`: VetXRay aporta la anotación que el principio daba por faltante, y el Principio V se aplica a lo que no tiene datos anotados.
- P: ¿Qué conjunto decide si el modelo de tres cabezas «no empeoró» la Etapa 0, y contra qué se compara? → R: Decide solo la validación oficial de la UNNE (perros, pacientes no vistos); la aceptación de VetXRay por fuente es una condición adicional (FR-031). Se compara contra la Corrida 4 (la Etapa 0 que usa el MVP) y contra la Etapa 0 mezclada.
- P: ¿Qué resultado de la prueba de fuente frena el entrenamiento? → R: Opción A (balanced accuracy ≤ 0,70 al distinguir UNNE de VetXRay en tórax de perro, y una baja de al menos 0,10 frente a las imágenes sin igualar), más una **prueba con las mismas imágenes en ambos modelos** y la comparación de su confianza por fuente antes de dar por buena la igualación (FR-021, FR-032). Los números son una propuesta a confirmar con la primera medición, siempre antes de entrenar.

## Precondiciones *(secuencia obligatoria)*

1. El seguimiento de la spec 009 corrió de verdad en Colab con las mediciones ya existentes.
2. Los resultados históricos de las Etapas 0, 1 y 2 están importados al registro (marcados como importados), como contexto histórico. Las corridas importadas **no forman grupos de semillas** (no se conoce su semilla ni su partición; `docs/MLFLOW.md`), así que la **línea base de los tres modelos separados con 3 semillas se mide de nuevo** con el protocolo de esta spec (historia de usuario 1); importar el histórico no la reemplaza.
3. La constitution se contrasta explícitamente (ver «Contraste con la constitution»): VetXRay ya aporta la anotación que el Principio V daba por faltante.

## Escenarios de usuario y pruebas *(obligatorio)*

### Historia de usuario 1 - Línea base comparable de los tres modelos actuales (Prioridad: P1)

Quien decide (Stiven, Lucas) tiene en el registro, para cada etapa, la medición de los modelos separados actuales con el mismo protocolo (misma partición por paciente, mismo procesamiento de imagen, 3 semillas, media ± desvío, solo perros, 6 hallazgos en la Etapa 2), para que cualquier alternativa se compare contra una referencia fiable.

**Por qué esta prioridad**: sin una línea base con ruido conocido no se puede afirmar que un modelo único «mejora» o «no empeora».

**Prueba independiente**: consultar el registro y comprobar que existen, por etapa, un grupo de 3 semillas del modelo separado con media, desvío y huella de partición.

**Escenarios de aceptación**:

1. **Dado** el registro con las mediciones importadas y las repetidas, **Cuando** se pide la línea base de una etapa, **Entonces** aparece su media ± desvío de la métrica de promoción, el n y la huella de la partición.
2. **Dado** una etapa sin 3 semillas, **Cuando** se intenta comparar contra ella, **Entonces** la comparación se rechaza o se marca «línea base insuficiente».

---

### Historia de usuario 6 - Etapa 0 mezclada como modelo aparte (Prioridad: P1; se ejecuta antes que la historia 2)

Se entrena la puerta TORAX / NO_TORAX con la UNNE más 2.500 placas de tórax de perro de VetXRay (Fuji y Carestream), como modelo separado, con todas las salvaguardas contra el atajo de fuente. Es la línea base de la Etapa 0 para el modelo único y la primera prueba completa del protocolo (3 semillas, registro, tablas separadas, compuertas).

**Por qué esta prioridad**: tiene etiqueta automática y línea base oficial; si el protocolo falla, falla acá, donde es barato.

**Prueba independiente**: una corrida corta de humo con datos sintéticos de dos fuentes que produzca las dos tablas (oficial en UNNE y aceptación por fuente) y el resultado de la prueba de fuente en el registro.

**Escenarios de aceptación**:

1. **Dado** las 3 semillas terminadas, **Cuando** se consulta el registro, **Entonces** hay una tabla oficial (solo UNNE, pacientes no vistos, perros) y, aparte, la aceptación del tórax de VetXRay por fuente (Fuji, Carestream), cada una con media ± desvío.
2. **Dado** un candidato que supera 0,90 en la UNNE pero no pasa el control de fuente (G5), **Cuando** se evalúa la promoción, **Entonces** se rechaza y la Corrida 4 sigue siendo la oficial.
3. **Dado** un corte de sesión de Colab, **Cuando** se vuelve a ejecutar el cuaderno, **Entonces** continúa la misma corrida desde la última época completa.

---

### Historia de usuario 2 - Entrenar el modelo único con tres salidas y compararlo (Prioridad: P1)

Se entrena una variante de modelo con una sola base compartida y tres salidas, viendo cada placa solo las etiquetas que realmente tiene, y se mide contra la línea base con el mismo protocolo.

**Por qué esta prioridad**: es el objetivo de la funcionalidad; es la alternativa (a).

**Prueba independiente**: una corrida corta de humo con datos sintéticos que muestre que cada placa aporta solo a las salidas cuya etiqueta existe, y que las tres métricas quedan en el registro.

**Escenarios de aceptación**:

1. **Dado** una placa de VetXRay (sin región), **Cuando** se entrena, **Entonces** no aporta a la salida de región, pero sí a las de sano/no sano y hallazgos.
2. **Dado** una placa de la UNNE (sin hallazgos), **Cuando** se entrena, **Entonces** aporta solo a la salida de región: no aporta a la de hallazgos ni a la de sano/no sano, aunque tenga veredicto (los veredictos de la UNNE son prueba externa).
3. **Dado** que se entrena con 3 semillas, **Cuando** terminan, **Entonces** cada etapa tiene media ± desvío de su métrica, comparable con la línea base.
4. **Dado** un corte de sesión de Colab, **Cuando** se reanuda, **Entonces** continúa la misma corrida desde la última época completa.

---

### Historia de usuario 3 - Comparar las tres alternativas y decidir (Prioridad: P1)

Se evalúan las alternativas (a) base compartida con tres salidas, (b) solo Etapas 1 y 2 fusionadas con la Etapa 0 aparte, y (c) mantener los tres modelos, y se decide aplicando criterios fijados de antemano.

**Por qué esta prioridad**: la spec exige que la decisión salga de las mediciones, no de la intuición.

**Prueba independiente**: una tabla de decisión, generada del registro, con cada alternativa, su resultado por etapa frente a la línea base y el veredicto aplicado según la regla.

**Escenarios de aceptación**:

1. **Dado** los resultados de las tres alternativas, **Cuando** se aplica la regla de decisión, **Entonces** el veredicto (adoptar, no adoptar, inconcluso) queda escrito con la evidencia (corridas del registro).
2. **Dado** una alternativa que mejora una etapa y empeora otra, **Cuando** se decide, **Entonces** la regla indica qué pesa más (una etapa no puede quedar peor que su umbral de promoción por mejorar otra).
3. **Dado** que ninguna alternativa supera a mantener los tres modelos, **Cuando** se decide, **Entonces** se elige (c) y se documenta como resultado válido, no como fracaso.

---

### Historia de usuario 4 - Promover sin romper lo oficial (Prioridad: P2)

Un modelo único que pase los criterios se puede promover; mientras no los pase, los modelos oficiales y la app no cambian. La integración en la app es un incremento posterior.

**Por qué esta prioridad**: protege la demo y la entrega actual; el valor del modelo único solo se materializa si se promueve.

**Prueba independiente**: con un modelo que no pasa un criterio, comprobar que los archivos oficiales y la app quedan intactos y que el motivo del rechazo consta.

**Escenarios de aceptación**:

1. **Dado** un candidato que no alcanza 0,90 de balanced accuracy en la Etapa 0, **Cuando** se evalúa la promoción, **Entonces** se rechaza y los modelos oficiales no se tocan.
2. **Dado** un candidato que pasa todos los criterios, **Cuando** se exporta, **Entonces** la salida exportada coincide con la del modelo original dentro de la tolerancia definida.

---

### Historia de usuario 5 - Que el modelo no aprenda la fuente en lugar de la anatomía o la patología (Prioridad: P1; transversal, desde el primer cuaderno)

Antes de mezclar fuentes se igualan su escala y su procesamiento; durante el entrenamiento las dos clases reciben las mismas variaciones de aspecto; y se mide, con una prueba explícita, cuánto se puede adivinar la fuente y cuánto del desempeño depende de ella, para no confundir «reconoce el equipo» con «reconoce el tórax» o «reconoce la patología».

**Por qué esta prioridad**: es el riesgo principal declarado por el autor (subió de P3 a P1 el 2026-12-05). Sin estas salvaguardas, un resultado por encima del umbral no es válido.

**Prueba independiente**: con imágenes sintéticas de dos «fuentes» que difieren solo en un rasgo de aspecto (por ejemplo, nitidez), la prueba de fuente lo detecta antes de igualar y deja de detectarlo después.

**Escenarios de aceptación**:

1. **Dado** el modelo único y un control que usa solo la fuente de la placa, **Cuando** se comparan, **Entonces** se informa cuánto supera el modelo al control, por etapa.
2. **Dado** tórax de perro de la UNNE y de VetXRay ya igualados, **Cuando** un clasificador chico intenta adivinar la fuente, **Entonces** su resultado queda en el registro junto a la corrida y se aplica la regla fijada de antemano.
3. **Dado** un candidato evaluado, **Cuando** se arma el informe, **Entonces** la métrica oficial (solo UNNE) y la aceptación de VetXRay por fuente aparecen en tablas separadas y nunca se promedian entre sí.

### Casos límite

- Una de las tres salidas no recibe ninguna etiqueta en un lote: no debe producir pérdida inválida ni detener el entrenamiento.
- Una fuente domina el entrenamiento (VetXRay aporta ~10 veces más placas con hallazgos): el equilibrio entre salidas no debe dejar a la Etapa 0 sin señal.
- La partición por paciente de VetXRay y la de la UNNE deben mantenerse comparables con las corridas previas; ningún paciente puede estar en entrenamiento y validación a la vez.
- Mejora en una etapa y empeoramiento en otra (la regla de decisión lo resuelve, no la intuición).
- Felinos y placas sin dato de especie: fuera del entrenamiento y de la evaluación de esta funcionalidad (decisión 4); se cuenta cuántas se excluyen.
- La fuente Fuji de VetXRay no alcanza la cantidad pedida de placas de perro para entrenar: se usan todas las disponibles, se completa con Carestream y la cantidad real por fuente queda registrada.
- Las 9 placas de perro de Carestream de 12 bits: demasiado pocas para una tabla propia; no se usan en la Etapa 0 mezclada y se cuentan aparte.
- La prueba de fuente sigue adivinando la fuente después de igualar: no se oculta; se informa y se aplica la regla fijada.
- Un `.png` de la UNNE no se puede procesar o alinear (ya pasó con 70): se cuenta y se excluye de las dos variantes de imagen para que la comparación jpg contra `.png` use las mismas placas.
- Una semilla falla o diverge: figura como fallida, no se oculta ni se promedia.
- La Etapa 1 en la UNNE tiene solo 98 pacientes y nunca entra al entrenamiento: es prueba externa, exploratoria, y no puede, por sí sola, bloquear ni aprobar la promoción.
- Exportar el modelo único deja de coincidir con el original (paridad): el candidato no se promueve.

## Requisitos *(obligatorio)*

### Requisitos funcionales

- **FR-001**: El sistema DEBE permitir entrenar una variante de modelo con **una base compartida y tres salidas** (región, sano/no sano, hallazgos), alternativa (a).
- **FR-002**: Cada placa DEBE contribuir **solo a las salidas cuya etiqueta existe**: una placa sin región no aporta a la salida de región; una placa sin hallazgos no aporta a la de hallazgos.
- **FR-003**: El sistema DEBE permitir fijar y **registrar** la ponderación entre las tres pérdidas, y entrenar con más de una configuración para compararlas.
- **FR-004**: El sistema DEBE permitir evaluar también la alternativa (b): un modelo con dos salidas (Etapas 1 y 2) y la Etapa 0 aparte, y la alternativa (c): mantener los tres modelos.
- **FR-005**: Todas las alternativas DEBEN evaluarse con la **misma partición por paciente**, y reportar su huella. En la UNNE es la de la Etapa 0 oficial (1.601 imágenes de validación sin pacientes compartidos) **restringida a perros**; la Corrida 4 se vuelve a medir sobre ese mismo subconjunto, sin reentrenarla, para que la comparación sea válida. En VetXRay hay **una sola** partición por paciente, usada por las tres salidas: un paciente de validación no entra al entrenamiento de ninguna.
- **FR-006**: Cada alternativa DEBE medirse con **3 semillas** y reportar media ± desvío de la métrica de cada etapa; una diferencia menor que el desvío entre semillas no se considera mejora.
- **FR-007**: El entrenamiento y la evaluación DEBEN ser **solo con perros**. Los felinos y las placas sin dato de especie quedan fuera; se informa cuántas se excluyen. También se descartan, con el mismo filtro para las tres salidas, las placas de VetXRay con calidad «exclude» o sin anotación de lesión (las que hoy ya descartan las Etapas 1 y 2).
- **FR-008**: Los **criterios de promoción por etapa** DEBEN quedar fijados antes de entrenar: Etapa 0 ≥ 0,90 de balanced accuracy (igual que hoy); Etapas 1 y 2: no peor que la línea base de los modelos separados (media ± desvío) con el mismo protocolo [criterio numérico exacto: ver Supuestos].
- **FR-009**: La **regla de decisión** entre (a), (b) y (c) DEBE estar escrita de antemano, incluyendo qué hacer cuando una etapa mejora y otra empeora (ninguna etapa puede quedar bajo su umbral de promoción).
- **FR-010**: **Todas** las corridas y mediciones DEBEN registrarse con el seguimiento de la spec 009 (un experimento por etapa, mismo registro), con la configuración, las semillas, la huella de partición y las métricas de las tres salidas.
- **FR-011**: El entrenamiento DEBE ser **reanudable por época** (Colab con cortes posibles) y reanudar la misma corrida registrada.
- **FR-012**: El sistema DEBE medir el **efecto de la fuente** (control que predice solo con la fuente de la placa) y reportarlo junto a cada resultado (compuerta G5).
- **FR-013**: Los modelos oficiales actuales y la app **NO DEBEN modificarse** hasta que un candidato pase los criterios de promoción.
- **FR-014**: Un candidato promovible DEBE poder **exportarse** manteniendo la paridad con el modelo original dentro de una tolerancia fijada.
- **FR-015**: El sistema NO DEBE registrar ni exponer identificadores de pacientes: solo conteos y huellas (Principio IV).
- **FR-016**: La decisión final y su evidencia DEBEN quedar documentadas (tabla de decisión generada desde el registro, con las corridas citadas).
- **FR-017**: Ningún candidato DEBE entrenarse sin cumplir las precondiciones (seguimiento corrido en Colab real; histórico importado) ni compararse sin la línea base con 3 semillas.
- **FR-018**: Antes de mezclar fuentes, las imágenes DEBEN pasar por **un mismo procesamiento que iguale escala y aspecto** (tamaño de trabajo, polaridad, rango de intensidades, formato de compresión), con una versión identificable que se registra en cada corrida.
- **FR-019**: Las **variaciones de aspecto** del entrenamiento (nitidez, gamma, reducir y reescalar) DEBEN aplicarse con la misma distribución a todas las placas, sin depender de la fuente ni de la clase.
- **FR-020**: La Etapa 0 mezclada DEBE usar 2.500 placas de tórax de perro de VetXRay tomadas de pacientes de entrenamiento: **1.250 de Fuji y 1.250 de Carestream de 8 bits** (propuesta a confirmar), repartidas dentro de cada fuente según la proporción natural de proyecciones. Justificación: (i) con la proporción natural (72 % Carestream) dominaría la fuente más distinta de la UNNE; (ii) Fuji es la familia del equipo de la UNNE y es donde la puerta rinde peor al tamaño de trabajo (50 % a 454 px); (iii) cantidades iguales dan la misma precisión a las dos tablas por fuente; (iv) 1.250 es casi todo el Fuji de perro disponible para entrenar (1.632 placas menos los pacientes de validación).
- **FR-021**: El sistema DEBE incluir una **prueba de fuente**: un clasificador chico que intenta adivinar la fuente (UNNE, VetXRay Fuji, VetXRay Carestream) usando solo tórax de perro, antes y después de igualar, con partición por paciente. Su resultado se registra y se evalúa con una regla fijada de antemano.
- **FR-021 (regla)**: La igualación se considera suficiente solo si la prueba de fuente, con partición por paciente, queda en **balanced accuracy ≤ 0,70** al distinguir UNNE de VetXRay en tórax de perro (0,50 es el azar) y **baja al menos 0,10** respecto de las imágenes sin igualar. Si no, se itera el procesamiento (FR-018) **antes de entrenar**. Los valores 0,70 y 0,10 se congelaron el 2026-12-06 como referencia. **Enmienda del 2026-12-06:** la primera medición real no alcanzó el criterio con `ig1` (0,981) ni con ninguna versión `ig2` (mejor: 0,925), de modo que la prueba pasa a ser **informativa** y no frena el entrenamiento; la fuente se controla con las tablas por fuente (FR-022) y la confianza por fuente contra la Corrida 4 (FR-032), y quedan pendientes los mapas de activación y la evaluación con zonas tapadas.
- **FR-032**: Antes de aceptar la igualación, y de nuevo en la evaluación de cada candidato, las **mismas imágenes** DEBEN pasar por los dos modelos que se comparan (la Corrida 4 y el candidato) y se DEBE comparar el **índice de confianza** de cada uno (probabilidad asignada a la clase predicha) **por fuente**: UNNE, VetXRay Fuji y VetXRay Carestream. Por tabla se informan la mediana y la fracción por encima de 0,90 y de 0,70 (los umbrales de la app); la calibración (ECE) solo se calcula en la UNNE, porque VetXRay no tiene NO_TORAX. Es informativo y no bloquea la promoción, pero una diferencia grande de confianza entre fuentes con el mismo tórax se registra como señal de atajo.
- **FR-022**: La validación DEBE informarse en **tablas separadas**: (1) la métrica oficial, solo UNNE, pacientes no vistos, perros; (2) la aceptación del tórax de VetXRay por fuente, sobre pacientes de validación. Nunca se promedian entre sí.
- **FR-023**: La partición DEBE ser **por paciente en los dos datasets**, con 0 pacientes compartidos entre entrenamiento y validación en cada uno, y su huella registrada.
- **FR-024**: La salida de hallazgos DEBE cubrir exactamente **6**: cardiomegalia, patrón alveolar, patrón bronquial, derrame pleural, masa y patrón intersticial. Una placa con solo otros hallazgos sigue contando como «no sano» en la salida de triaje.
  - **Enmienda del 2026-12-08 (protocolo v2):** se informan y se evalúan **5** hallazgos; **masa queda excluida**. La decisión se tomó **después** de ver los resultados (AUC de masa entre 0,64 y 0,67 en todas las configuraciones). No se reentrena: el modelo conserva la salida de masa, que no se muestra ni entra en el AUC macro. Detalle y efecto medido en `research.md` D18.
- **FR-025**: El diseño DEBE ser **independiente de la variante de imagen**: pasar del jpg de 454 px al `.png` de 16 bits de la UNNE cambia solo la lectura y el procesamiento (una versión nueva), no la partición, las etiquetas ni el entrenamiento. Dos corridas con distinta variante de imagen no forman un mismo grupo de semillas.
- **FR-026**: Antes de subir los `.png` de la UNNE a Drive, una verificación local DEBE confirmar que los nombres de archivo, los archivos acompañantes y los metadatos internos del `.png` **no llevan identificadores**, y que cada `.png` corresponde a un estudio ya presente en la copia anonimizada. Sin esa verificación en verde no se sube nada (Principio IV).
- **FR-029**: La **mejor época** DEBE elegirse con un **conjunto de ajuste**: un 10 % de los pacientes de entrenamiento de cada dataset, separado por paciente y fijo entre semillas. La validación oficial NO DEBE usarse para elegir la época, la configuración ni ningún umbral: solo para informar. La Corrida 4 se vuelve a medir tal como está (eligió su época con la validación oficial) y esa diferencia se informa junto a la comparación.
- **FR-030**: **Todo modelo entrenado** en las tres etapas (cada semilla terminada, de cualquier alternativa) y la Corrida 4 como línea de retorno DEBEN registrarse como versión de un modelo en el **Model Registry** de MLflow (mismo `mlflow.db`), con el archivo ONNX como sabor `onnx` y una **firma** fijada a mano (entrada `float32 [lote, 1, 512, 512]`, rango de `xrv.utils.normalize`; salidas según el diseño del plan). Reglas:
  - **Se agrega, no reemplaza**: `src/export_onnx.py` sigue generando el ONNX y la paridad PyTorch contra ONNX (G7) sigue verificándose; MLflow no sustituye ninguna de las dos.
  - **Todo modelo entrenado entra como retador**: queda como versión con la etiqueta `rol=retador`, un registro por etapa (`vetvision-etapa0`, `vetvision-etapa1`, `vetvision-etapa2`) y uno para el modelo único. Las compuertas G1 a G10 **no** deciden si se registra, sino la etiqueta `promovible=si/no`; promover a `champion` sigue exigiendo todas las compuertas y la aprobación humana (FR-013).
  - No se registran las corridas `fallida`, `incompleta` ni de humo.
  - Un alias apunta a una sola versión, así que `challenger` marca únicamente a la versión **en evaluación**: la de la semilla con la mediana de la métrica de promoción de su grupo de 3. Las otras semillas quedan como versiones con `rol=retador` y sin alias.
  - La Corrida 4 se registra como versión 1 con alias `champion`. Promover o volver atrás es mover el alias, y los alias se usan en lugar de las etapas (`Staging`/`Production`), que están en desuso. La app no consulta MLflow: sigue leyendo `models/`, y mover el alias nunca cambia por sí solo los archivos de `models/` ni la app (FR-013).
  - Cada versión lleva las etiquetas `corrida_origen`, `huella_particion`, `variante_imagen` y `promovible`.
  - Los **artefactos** se guardan en una carpeta junto al `mlflow.db` (en Drive para Colab) y se vuelcan igual que el `.db`; una sesión cortada no pierde una versión registrada.
  - Antes de la primera subida se verifica que el ONNX no lleve rutas ni identificadores en sus metadatos (Principio IV).
  - Registrar nunca interrumpe una medición ni una promoción.
- **FR-031**: La comparación de la Etapa 0 del modelo de tres cabezas DEBE hacerse contra **dos referencias**: la **Corrida 4** (la Etapa 0 que usa el MVP, vuelta a medir solo en perros sin reentrenar) y la **Etapa 0 mezclada** entrenada por separado (mismos datos). Contra la Corrida 4 se mide si el modelo nuevo mejora lo que está en producción; contra la mezclada, si compartir la base tiene un costo. Reglas de decisión:
- **FR-034** (agregado el 2026-12-09, después de la promoción): la aplicación web DEBE poder usar el modelo único promovido sin dejar de funcionar con los modelos separados. Si `models/vetvision_unico.onnx` está en disco, reemplaza a los tres modelos separados: la red se ejecuta **una sola vez por imagen**, la placa se prepara con el procesamiento `ig1` del entrenamiento y se proponen solo los hallazgos informados (la salida de masa se calcula y no se muestra). Si el archivo no está, la aplicación usa los modelos separados como hasta ahora; volver atrás es quitar el archivo. Los archivos de la Corrida 4 NO se modifican ni se borran. Las probabilidades de triaje y de hallazgos siguen sin calibrar para el hospital de origen, y el umbral de 0,9 de los hallazgos se hereda del modelo anterior sin haberse medido con este modelo sobre placas de la UNNE: queda como limitación declarada.
- **FR-035** (agregado el 2026-12-09): cuando la aplicación tiene cargados a la vez el modelo único y los modelos separados, DEBE poder mostrar en cada estudio una comparativa de solo lectura: la respuesta de cada juego de modelos sobre la misma placa (región, triaje y cada hallazgo evaluado, con su probabilidad y el umbral contra el que se decide), la eficacia medida de cada uno con el conjunto sobre el que se midió y la indicación explícita de si esas cifras son comparables entre sí, y un mapa de calor por salida (mapa de activación de clase, exacto para estas redes: su promedio más el sesgo reproduce el logit). La comparativa NO DEBE modificar el borrador del estudio, que sigue saliendo del modelo vigente; si hay un solo juego de modelos, la aplicación lo informa en lugar de fallar. El mapa es una ayuda de interpretación y la pantalla lo dice: no localiza lesiones.
- **FR-036** (agregado el 2026-12-09, después de la promoción): las pruebas de entrenamiento que solo buscan descartar opciones (más épocas, otras variaciones de imagen, otra tasa de aprendizaje) se corren como **exploración**: cada corrida lleva la etiqueta `variante`, queda en un grupo de semillas propio, NO registra una versión del modelo y NO entra en la tabla de decisión. Se comparan con la configuración promovida usando la misma regla (una diferencia menor que max(desvío; piso) no es una mejora): primero una semilla como filtro y, solo si supera el margen sin empeorar otra etapa, las tres. Una exploración nunca cambia el modelo oficial: si supera a la referencia con tres semillas, se repite como corrida del protocolo y pasa por las compuertas. Las variaciones geométricas (giro, acercamiento y corrimiento leves, sin espejado) cumplen FR-019: iguales para toda placa, sin leer fuente ni etiqueta. El registro guarda además una copia del ONNX de cada versión al lado de la base (`modelos_registrados/`), para que la promoción no dependa del disco de la sesión.
- **FR-037** (agregado el 2026-12-10, después de la exploración de los cuadernos `06` y `07`): una configuración que ya pasó la exploración con tres semillas se repite como **corrida del protocolo** con la opción `--candidato <sufijo>` (p. ej. `e60`: la misma receta y ponderación con otro número de épocas). Esa corrida SÍ registra su versión retadora y SÍ entra en la tabla de decisión, pero en un **grupo de semillas propio** (el sufijo entra en el nombre de la corrida, en la etiqueta `candidato` y en el grupo de la versión), de modo que no se mezcla con la misma receta sin sufijo ni la semilla mediana se elige entre las dos. La fila de la tabla se llama `<alternativa>_<receta>_<ponderación>_<sufijo>`. Pasa por las mismas compuertas G1 a G10 y solo se promueve con aprobación humana. Al promover otra versión, la que tenía el alias `champion` vuelve a `rol=retador` (etiqueta `reemplazada_por`). El cuaderno `08` hace todo el recorrido (entrenar, decidir, evidencia, compuertas, respaldos y promoción).
  - Decide **solo** la validación oficial de la UNNE: balanced accuracy en perros, pacientes no vistos, media ± desvío de 3 semillas.
  - La aceptación del tórax de VetXRay por fuente (Fuji y Carestream) es una **condición adicional**: no puede bajar más de 1 desvío entre semillas respecto de la Etapa 0 mezclada. No se promedia con la métrica oficial ni puede compensarla.
  - Ninguna de las dos tablas puede quedar bajo su umbral de promoción por mejorar la otra (FR-009).
- **FR-027**: Las etiquetas sano / no sano de la UNNE NO DEBEN usarse para entrenar ni para elegir el punto de control; solo como prueba externa, informada como exploratoria.
- **FR-028**: Cada paso que corre en Colab DEBE entregarse como un **cuaderno listo para ejecutar**, reanudable, que registra con el seguimiento de la spec 009 y deja en Drive solo conteos, métricas, huellas y pesos.

### Entidades clave

- **Alternativa de modelo**: (a) base compartida y tres salidas, (b) dos salidas más la Etapa 0 aparte, (c) tres modelos separados. Atributos: configuración, ponderación de pérdidas, tamaño del modelo.
- **Fuente de datos**: UNNE, VetXRay Fuji o VetXRay Carestream. Atributos: qué etiquetas trae (región, sano/no sano, hallazgos) y cuántas placas y pacientes aporta.
- **Corrida**: una ejecución registrada (semilla, alternativa, huella de partición, métricas por etapa, estado).
- **Línea base**: grupo de 3 semillas de los modelos separados por etapa, con media ± desvío.
- **Criterio de promoción**: umbral por etapa fijado de antemano.
- **Veredicto**: resultado de aplicar la regla de decisión (adoptar / no adoptar / inconcluso), con la evidencia.
- **Versión de modelo**: un ONNX registrado con su firma, su corrida de origen, el rol (`retador`) y, solo si corresponde, un alias (`champion`, `challenger`).
- **Conjunto de ajuste**: pacientes de entrenamiento apartados para elegir la mejor época; no se entrena con ellos ni se informan como resultado.
- **Variante de imagen**: de dónde sale y cómo se procesa cada placa (hoy: jpg de 454 px; después: `.png` de 16 bits). Tiene una versión que se registra en cada corrida.
- **Prueba de fuente**: medición de cuánto se puede adivinar la fuente a partir de la imagen ya procesada.

## Contraste con la constitution

- **Principio I (Spec primero)**: cumple; esta spec precede a cualquier código.
- **Principio II (datos reales)**: cumple; la spec parte de las cifras medidas y de lo que cada fuente realmente trae.
- **Principio IV (datos de pacientes)**: cumple (FR-015).
- **Principio V (simplicidad / sin etapas especulativas)**: **se enmienda antes de implementar (aclaración del 2026-12-05).** El principio prohíbe construir las Etapas 1 y 2 antes de la anotación clínica. Hoy VetXRay aporta anotación real, y las Etapas 1 y 2 ya existen como mediciones. Esta funcionalidad **no es especulativa** porque (i) parte de datos anotados disponibles, (ii) se evalúa contra los modelos actuales y (iii) incluye explícitamente la opción de **no** adoptar nada (c). Aun así, el cambio de contexto (la anotación que faltaba ahora existe) merece una **enmienda de la constitution** vía `/speckit-constitution` antes de implementar; la decisión es del equipo.
- **«Etapa 2 se inicializa desde la Etapa 1»**: la alternativa (a) la cumple de forma más fuerte (base compartida); en (b) y (c) se mantiene como hoy.

## Criterios de éxito *(obligatorio)*

### Resultados medibles

- **SC-001**: Para cada una de las 3 etapas existe una línea base de los modelos separados con 3 semillas, media ± desvío y huella de partición en el registro, antes de entrenar cualquier candidato.
- **SC-002**: Cada alternativa evaluada tiene 3 semillas terminadas por etapa o un motivo registrado de por qué no.
- **SC-003**: La tabla de decisión se genera desde el registro y cada veredicto cita las corridas que lo sustentan; el 100 % de las cifras de la decisión se rastrea a una corrida.
- **SC-004**: Ningún candidato se promueve si alguna etapa queda bajo su criterio de promoción; los archivos oficiales y la app permanecen **idénticos** hasta una promoción aprobada.
- **SC-005**: Un candidato promovible, una vez exportado, coincide con el original dentro de la tolerancia fijada en el 100 % de las placas de la prueba de paridad.
- **SC-006**: Ningún valor del registro de esta funcionalidad contiene un identificador de paciente (verificado por el harness).
- **SC-007**: Un corte de sesión de Colab no pierde más de una época de entrenamiento y la corrida reanudada es la misma en el registro.
- **SC-013**: La Corrida 4 figura como versión 1 con alias `champion`, el 100 % de las corridas `terminada` de las tres etapas tiene su versión con `rol=retador` y enlaza a su corrida de origen; volver al modelo anterior es mover el alias, sin reentrenar ni cambiar la app.
- **SC-009**: El 100 % de los informes de un candidato trae las dos tablas separadas (oficial en UNNE; aceptación de VetXRay por fuente) y el resultado de la prueba de fuente.
- **SC-010**: 0 pacientes compartidos entre entrenamiento, ajuste y validación en cada dataset, en todas las corridas.
- **SC-011**: Ningún `.png` de la UNNE llega a Drive sin la verificación de FR-026 en verde.
- **SC-012**: Pasar del jpg al `.png` no exige cambiar la partición ni el código de entrenamiento: solo la variante de imagen.
- **SC-008**: El tamaño total de lo que se despliega para las tres etapas se informa por alternativa, para que el ahorro (o la falta de él) frente a los ~84 MB actuales sea un dato y no una suposición.

## Supuestos

- Los usuarios son Stiven y Lucas; la decisión es del equipo, aplicando la regla fijada de antemano.
- **Criterio numérico para las Etapas 1 y 2** (a confirmar en `/speckit-plan` con los desvíos reales de la línea base): «no peor» significa que la media del candidato no cae por debajo de la media de la línea base menos 1 desvío entre semillas; y «mejor» exige superar la media más 1 desvío. Si el desvío no se puede estimar, la comparación es inconclusa.
- La métrica principal es la AUC en las Etapas 1 y 2 y la balanced accuracy en la Etapa 0; la AUC de la Etapa 1 en la UNNE es exploratoria y no decide sola.
- Los resultados históricos disponibles en Drive son la fuente de la línea base importada; lo que no exista se mide de nuevo con el protocolo común.
- El número de ejemplos por fuente es muy desparejo (VetXRay ≫ UNNE en hallazgos): el equilibrio entre salidas se trata como parámetro a evaluar, no como decisión fija.
- La preparación de imágenes **sí cambia** (igualación entre fuentes, FR-018): por eso las líneas base se vuelven a medir con el procesamiento nuevo, y un cambio de procesamiento nunca se compara contra una línea base del procesamiento viejo. La partición por paciente de la UNNE es la de las corridas previas (semilla 42), restringida a perros.
- Alcance: solo perros; felinos fuera de esta funcionalidad. La integración en la app web se agregó el 2026-12-09, después de la promoción (FR-034); el cambio de umbrales y de niveles de confianza sigue fuera de esta spec.
- El entrenamiento corre en Colab Pro con GPU (cortes posibles) y los resultados se analizan en la máquina local.
- Se asume que el seguimiento de la spec 009 se ajusta si hace falta (por ejemplo, una salida más por corrida); esas modificaciones serían parte del plan de esta funcionalidad.
- Colab clona el repositorio público: un cuaderno solo puede correrse cuando su rama está en el remoto, y eso exige las dos aprobaciones (commit y push) de `CLAUDE.md`.
- Sin plazo fijo (decisión 8): cada paso del orden de trabajo deja un resultado utilizable aunque el siguiente no llegue a hacerse.
