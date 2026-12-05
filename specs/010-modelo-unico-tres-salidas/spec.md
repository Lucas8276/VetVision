# Especificación de la funcionalidad: Modelo único con tres salidas (una por etapa)

**Rama de la funcionalidad**: `009-vetxray-prueba` (todavía sin rama propia: esta funcionalidad **no empieza** hasta cumplir la precondición de secuencia; ver «Precondiciones»)

**Creada**: 2026-11-25

**Estado**: Borrador

**Entrada**: Descripción del usuario: "Reentrenamiento de un único modelo con tres salidas (Etapa 0 región TORAX/NO_TORAX, Etapa 1 sano/no sano, Etapa 2 hallazgos multi-etiqueta) que comparta el backbone, con todas las corridas y mediciones registradas con MLflow (spec 009). Origen: ítem 10 de docs/ICEBOX.md. Alternativas a evaluar y comparar, no a asumir: (a) backbone compartido con tres cabezas, (b) fusionar solo las Etapas 1 y 2 y dejar la Etapa 0 aparte, (c) mantener los tres modelos. La decisión se toma con las mediciones. No empieza hasta que el seguimiento con MLflow haya corrido de verdad en Colab y se hayan importado los resultados históricos. Alcance: perros para la evaluación principal, comparación contra los tres modelos separados, registro en MLflow y criterios de decisión; la integración en la app queda como incremento posterior condicionado a la promoción."

## Contexto y datos reales observados *(Principio II)*

- Hoy la cascada son **tres modelos separados** (DenseNet-121 preentrenado en tórax humano, 1 canal), unos 28 MB cada uno y unos 84 MB en total. Cada uno se entrena con datos y etiquetas distintos.
- **Etapa 0** (puerta TORAX / NO_TORAX): oficial = Corrida 4, solo UNNE, balanced accuracy **91,45 %** sobre **1.601** imágenes de validación sin pacientes compartidos con el entrenamiento (umbral de promoción 0,90). La etiqueta de región sale automática de los metadatos. La v2 (UNNE + 2.500 placas de tórax de VetXRay como positivos) está preparada y no se lanzó.
- **Etapas 1 y 2**: entrenadas con VetXRay (9.882 placas de tórax anotadas, perros y gatos; 5.899 de perros en la medición principal). Etapa 1: AUC **0,81** en VetXRay perros (n = 5.899) y **0,57** en la UNNE (98 pacientes con veredicto: exploratorio). Etapa 2: AUC por hallazgo en perros, 8 hallazgos; el umbral de 0,9 de la app se eligió después de ver los datos.
- **Ninguna placa tiene las tres etiquetas**: las de VetXRay no traen región (todas son tórax) y las de la UNNE no traen hallazgos (solo unas 334 tienen veredicto sano/no sano).
- **Desplazamiento de dominio** medido: lo aprendido en VetXRay casi no se sostiene en la UNNE (0,81 → 0,57); la puerta oficial acepta ~95 % del tórax UNNE pero solo ~62 % del de VetXRay.
- Casi todas las mediciones de VetXRay se hicieron con **una semilla**; el seguimiento con MLflow (spec 009) existe pero **todavía no corrió en Colab real** ni importó el histórico.
- Felinos: la Etapa 0 oficial rinde menos (86,80 % de acierto, n = 197): se reportan aparte.

## Precondiciones *(secuencia obligatoria)*

1. El seguimiento de la spec 009 corrió de verdad en Colab con las mediciones ya existentes.
2. Los resultados históricos de las Etapas 0, 1 y 2 están importados al registro (marcados como importados), de modo que la **línea base de los tres modelos separados** esté en el registro con 3 semillas.
3. La constitution se contrasta explícitamente (ver «Contraste con la constitution»): VetXRay ya aporta la anotación que el Principio V daba por faltante.

## Escenarios de usuario y pruebas *(obligatorio)*

### Historia de usuario 1 - Línea base comparable de los tres modelos actuales (Prioridad: P1)

Quien decide (Stiven, Lucas) tiene en el registro, para cada etapa, la medición de los modelos separados actuales con el mismo protocolo (misma partición por paciente, 3 semillas, media ± desvío, solo perros), para que cualquier alternativa se compare contra una referencia fiable.

**Por qué esta prioridad**: sin una línea base con ruido conocido no se puede afirmar que un modelo único «mejora» o «no empeora».

**Prueba independiente**: consultar el registro y comprobar que existen, por etapa, un grupo de 3 semillas del modelo separado con media, desvío y huella de partición.

**Escenarios de aceptación**:

1. **Dado** el registro con las mediciones importadas y las repetidas, **Cuando** se pide la línea base de una etapa, **Entonces** aparece su media ± desvío de la métrica de promoción, el n y la huella de la partición.
2. **Dado** una etapa sin 3 semillas, **Cuando** se intenta comparar contra ella, **Entonces** la comparación se rechaza o se marca «línea base insuficiente».

---

### Historia de usuario 2 - Entrenar el modelo único con tres salidas y compararlo (Prioridad: P1)

Se entrena una variante de modelo con una sola base compartida y tres salidas, viendo cada placa solo las etiquetas que realmente tiene, y se mide contra la línea base con el mismo protocolo.

**Por qué esta prioridad**: es el objetivo de la funcionalidad; es la alternativa (a).

**Prueba independiente**: una corrida corta de humo con datos sintéticos que muestre que cada placa aporta solo a las salidas cuya etiqueta existe, y que las tres métricas quedan en el registro.

**Escenarios de aceptación**:

1. **Dado** una placa de VetXRay (sin región), **Cuando** se entrena, **Entonces** no aporta a la salida de región, pero sí a las de sano/no sano y hallazgos.
2. **Dado** una placa de la UNNE (sin hallazgos), **Cuando** se entrena, **Entonces** aporta a la salida de región (y a la de sano/no sano solo si tiene veredicto), pero no a la de hallazgos.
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

### Historia de usuario 5 - Aprender del dominio: efecto del hospital (Prioridad: P3)

Se mide cuánto del desempeño del modelo único depende de la fuente (VetXRay vs UNNE), para no confundir «reconoce el hospital» con «reconoce la patología».

**Por qué esta prioridad**: es una salvaguarda; la comparación principal vale sin ella, pero sin ella no se detecta un atajo.

**Prueba independiente**: la medición con un control que prediga solo con la fuente, comparado con el modelo.

**Escenarios de aceptación**:

1. **Dado** el modelo único y un control que usa solo la fuente de la placa, **Cuando** se comparan, **Entonces** se informa cuánto supera el modelo al control, por etapa.

### Casos límite

- Una de las tres salidas no recibe ninguna etiqueta en un lote: no debe producir pérdida inválida ni detener el entrenamiento.
- Una fuente domina el entrenamiento (VetXRay aporta ~10 veces más placas con hallazgos): el equilibrio entre salidas no debe dejar a la Etapa 0 sin señal.
- La partición por paciente de VetXRay y la de la UNNE deben mantenerse comparables con las corridas previas; ningún paciente puede estar en entrenamiento y validación a la vez.
- Mejora en una etapa y empeoramiento en otra (la regla de decisión lo resuelve, no la intuición).
- Felinos: se reportan aparte; la decisión principal no depende de ellos.
- Una semilla falla o diverge: figura como fallida, no se oculta ni se promedia.
- La Etapa 1 en la UNNE tiene solo 98 pacientes: su resultado es exploratorio y no puede, por sí solo, bloquear ni aprobar la promoción.
- Exportar el modelo único deja de coincidir con el original (paridad): el candidato no se promueve.

## Requisitos *(obligatorio)*

### Requisitos funcionales

- **FR-001**: El sistema DEBE permitir entrenar una variante de modelo con **una base compartida y tres salidas** (región, sano/no sano, hallazgos), alternativa (a).
- **FR-002**: Cada placa DEBE contribuir **solo a las salidas cuya etiqueta existe**: una placa sin región no aporta a la salida de región; una placa sin hallazgos no aporta a la de hallazgos.
- **FR-003**: El sistema DEBE permitir fijar y **registrar** la ponderación entre las tres pérdidas, y entrenar con más de una configuración para compararlas.
- **FR-004**: El sistema DEBE permitir evaluar también la alternativa (b): un modelo con dos salidas (Etapas 1 y 2) y la Etapa 0 aparte, y la alternativa (c): mantener los tres modelos.
- **FR-005**: Todas las alternativas DEBEN evaluarse con la **misma partición por paciente**, comparable con las corridas previas (la validación de la Etapa 0 oficial: 1.601 imágenes sin pacientes compartidos), y reportar la huella de la partición.
- **FR-006**: Cada alternativa DEBE medirse con **3 semillas** y reportar media ± desvío de la métrica de cada etapa; una diferencia menor que el desvío entre semillas no se considera mejora.
- **FR-007**: La **evaluación principal DEBE ser solo en perros**; los felinos se reportan por separado y no entran en la decisión.
- **FR-008**: Los **criterios de promoción por etapa** DEBEN quedar fijados antes de entrenar: Etapa 0 ≥ 0,90 de balanced accuracy (igual que hoy); Etapas 1 y 2: no peor que la línea base de los modelos separados (media ± desvío) con el mismo protocolo [criterio numérico exacto: ver Supuestos].
- **FR-009**: La **regla de decisión** entre (a), (b) y (c) DEBE estar escrita de antemano, incluyendo qué hacer cuando una etapa mejora y otra empeora (ninguna etapa puede quedar bajo su umbral de promoción).
- **FR-010**: **Todas** las corridas y mediciones DEBEN registrarse con el seguimiento de la spec 009 (un experimento por etapa, mismo registro), con la configuración, las semillas, la huella de partición y las métricas de las tres salidas.
- **FR-011**: El entrenamiento DEBE ser **reanudable por época** (Colab con cortes posibles) y reanudar la misma corrida registrada.
- **FR-012**: El sistema DEBE medir el **efecto de la fuente** (control que predice solo con el hospital de origen) y reportarlo junto a cada resultado.
- **FR-013**: Los modelos oficiales actuales y la app **NO DEBEN modificarse** hasta que un candidato pase los criterios de promoción.
- **FR-014**: Un candidato promovible DEBE poder **exportarse** manteniendo la paridad con el modelo original dentro de una tolerancia fijada.
- **FR-015**: El sistema NO DEBE registrar ni exponer identificadores de pacientes: solo conteos y huellas (Principio IV).
- **FR-016**: La decisión final y su evidencia DEBEN quedar documentadas (tabla de decisión generada desde el registro, con las corridas citadas).
- **FR-017**: La funcionalidad NO DEBE iniciarse sin cumplir las precondiciones (seguimiento corrido en Colab real; histórico importado; línea base con 3 semillas).

### Entidades clave

- **Alternativa de modelo**: (a) base compartida y tres salidas, (b) dos salidas más la Etapa 0 aparte, (c) tres modelos separados. Atributos: configuración, ponderación de pérdidas, tamaño del modelo.
- **Fuente de datos**: UNNE o VetXRay. Atributos: qué etiquetas trae (región, sano/no sano, hallazgos) y cuántas placas y pacientes aporta.
- **Corrida**: una ejecución registrada (semilla, alternativa, huella de partición, métricas por etapa, estado).
- **Línea base**: grupo de 3 semillas de los modelos separados por etapa, con media ± desvío.
- **Criterio de promoción**: umbral por etapa fijado de antemano.
- **Veredicto**: resultado de aplicar la regla de decisión (adoptar / no adoptar / inconcluso), con la evidencia.

## Contraste con la constitution

- **Principio I (Spec primero)**: cumple; esta spec precede a cualquier código.
- **Principio II (datos reales)**: cumple; la spec parte de las cifras medidas y de lo que cada fuente realmente trae.
- **Principio IV (datos de pacientes)**: cumple (FR-015).
- **Principio V (simplicidad / sin etapas especulativas)**: **requiere contraste explícito.** El principio prohíbe construir las Etapas 1 y 2 antes de la anotación clínica. Hoy VetXRay aporta anotación real, y las Etapas 1 y 2 ya existen como mediciones. Esta funcionalidad **no es especulativa** porque (i) parte de datos anotados disponibles, (ii) se evalúa contra los modelos actuales y (iii) incluye explícitamente la opción de **no** adoptar nada (c). Aun así, el cambio de contexto (la anotación que faltaba ahora existe) merece una **enmienda de la constitution** vía `/speckit-constitution` antes de implementar; la decisión es del equipo.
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
- **SC-008**: El tamaño total de lo que se despliega para las tres etapas se informa por alternativa, para que el ahorro (o la falta de él) frente a los ~84 MB actuales sea un dato y no una suposición.

## Supuestos

- Los usuarios son Stiven y Lucas; la decisión es del equipo, aplicando la regla fijada de antemano.
- **Criterio numérico para las Etapas 1 y 2** (a confirmar en `/speckit-plan` con los desvíos reales de la línea base): «no peor» significa que la media del candidato no cae por debajo de la media de la línea base menos 1 desvío entre semillas; y «mejor» exige superar la media más 1 desvío. Si el desvío no se puede estimar, la comparación es inconclusa.
- La métrica principal es la AUC en las Etapas 1 y 2 y la balanced accuracy en la Etapa 0; la AUC de la Etapa 1 en la UNNE es exploratoria y no decide sola.
- Los resultados históricos disponibles en Drive son la fuente de la línea base importada; lo que no exista se mide de nuevo con el protocolo común.
- El número de ejemplos por fuente es muy desparejo (VetXRay ≫ UNNE en hallazgos): el equilibrio entre salidas se trata como parámetro a evaluar, no como decisión fija.
- No se cambia la preparación de datos ni la anonimización; se usan las mismas particiones y archivos de las corridas previas.
- Alcance: perros para la decisión; felinos aparte. La integración en la app web, el cambio de umbrales y de niveles de confianza quedan fuera de esta spec y son un incremento posterior condicionado a la promoción.
- El entrenamiento corre en Colab con GPU (cortes posibles) y los resultados se analizan en la máquina local.
- Se asume que el seguimiento de la spec 009 se ajusta si hace falta (por ejemplo, una salida más por corrida); esas modificaciones serían parte del plan de esta funcionalidad.
