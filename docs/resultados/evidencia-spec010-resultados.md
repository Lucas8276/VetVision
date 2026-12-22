# Evidencia: resultados de la spec 010 (modelo único con tres salidas)

> Copia pública de la evidencia citada en el Anexo III del documento del proyecto. No contiene datos de pacientes ni de dueños.
> Publicada el 2026-12-16 a partir del registro original del equipo (08 y 09/12/2026); el contenido es el mismo, salvo las rutas a
> archivos locales no versionados, que se reemplazaron por su descripción.
> Cubre la promoción de la versión 4 (09/12/2026); las cifras de la versión 18, vigente desde el 10/12/2026, están en `corridas_mlflow.md`.


Leído el 2026-12-08 del `mlflow.db` de Drive (`MyDrive/ResultadosdeEntrenamientoVetVision/mlflow/mlflow.db`) y de
`confianza/confianza_por_fuente.json`. Sin identificadores de pacientes. Las cifras son media ± desvío entre las semillas 42, 43 y 44.

## Conjuntos de validación

- Etapa 0: perros de la UNNE, n = 1385 imágenes de 371 pacientes, sin pacientes compartidos con entrenamiento. Métrica: balanced accuracy (BA).
- Etapas 1 y 2: VetXRay (perros), n = 1277. Métrica: AUC (Etapa 1) y AUC macro de hallazgos (Etapa 2).
- Huellas de validación: `7fea6d44a3c8` (Etapa 0), `e01f5c2ef53f` (Etapas 1 y 2).
- Regla de decisión etiquetada en todas las corridas: `v1:de22d8574553`. Umbral = max(desvío de la línea base; 0,005).

## Tres cuadernos, 24 entrenamientos

| Cuaderno | Qué entrenó | Corridas |
|---|---|---|
| 01 | Etapa 0 mezclada (UNNE + 2.500 placas de tórax de VetXRay: 1.143 Fuji y 1.357 Carestream) | 3 |
| 02 | Líneas base: un modelo separado por etapa, con el protocolo nuevo | 9 |
| 03 | Modelo único con tres salidas (alternativa A, dos recetas y dos ponderaciones) y con dos salidas (alternativa B) | 12 (9 de tres salidas y 3 de dos; en el registro cada salida figura como una corrida de su etapa) |

## Resultados por configuración

| Configuración | Etapa 0 (BA) | Etapa 1 (AUC) | Etapa 2 (AUC macro, 6 hallazgos) | Etapa 2 (AUC macro, 5 hallazgos, sin masa) |
|---|---|---|---|---|
| Línea base (modelos separados) | 0,8970 ± 0,0048 | 0,7888 ± 0,0041 | 0,7544 ± 0,0048 | 0,7713 ± 0,0045 |
| Etapa 0 mezclada (una sola salida) | 0,9066 ± 0,0048 | — | — | — |
| A, tres salidas, receta parcial, ponderación igual | 0,9121 ± 0,0039 | 0,7891 ± 0,0016 | 0,7548 ± 0,0030 | 0,7725 ± 0,0049 |
| A, tres salidas, receta completa, ponderación igual | 0,9018 ± 0,0070 | 0,7984 ± 0,0117 | 0,7396 ± 0,0120 | 0,7586 ± 0,0113 |
| A, tres salidas, receta completa, ponderación equilibrada | 0,8958 ± 0,0033 | 0,8038 ± 0,0106 | 0,7450 ± 0,0110 | 0,7646 ± 0,0101 |
| B, dos salidas (1 y 2), receta parcial | — | 0,7962 ± 0,0016 | 0,7565 ± 0,0021 | 0,7747 ± 0,0015 |

Clasificación frente a la línea base (regla aplicada a mano; la tabla formal `python -m src.decision tabla` todavía no se generó):

- A parcial igual: Etapa 0 mejor, Etapa 1 no peor, Etapa 2 no peor. **Único candidato de un solo modelo que no queda peor en ninguna etapa.**
- A completa igual: Etapa 0 no peor, Etapa 1 mejor, Etapa 2 peor.
- A completa equilibrada: Etapa 0 no peor, Etapa 1 mejor, Etapa 2 peor.
- B: Etapa 1 mejor, Etapa 2 no peor.

Otros datos de la Etapa 0: AUC de la línea base 0,9584 ± 0,0054; mezclada 0,9651 ± 0,0011; A parcial 0,9586 ± 0,0045; A completa igual 0,9667 ± 0,0027.

## Parámetros

- Receta completa: todo el backbone descongelado, lr 1e-4, 15 épocas. Receta parcial: solo `denseblock4` y `norm5`, lr 1e-3 (15 épocas en A, 12 en B y en las líneas base de las etapas 1 y 2).
- Ponderación igual: pesos 1/1/1. Equilibrada: región 0,818, triaje 1,091, hallazgos 1,091.
- n de entrenamiento: 9.050 (A), 4.154 (B y líneas base de etapas 1 y 2), 4.896 (línea base de Etapa 0), 7.396 (Etapa 0 mezclada).
- Con receta completa la mejor época fue la última (15) en las seis corridas: no llegó a converger. Con parcial fue entre la 12 y la 14.

## AUC por hallazgo (A parcial igual, media de 3 semillas)

Derrame pleural 0,9005; patrón alveolar 0,7707; patrón intersticial 0,7609; cardiomegalia 0,7271; patrón bronquial 0,7033; masa 0,6661.

## Enmienda del 2026-12-08: masa queda fuera (protocolo versión 2)

Stiven decidió el 2026-12-08, **después de ver los resultados**, informar 5 hallazgos y excluir masa (AUC entre 0,64 y 0,67 en todas las
configuraciones). No se reentrena: el modelo conserva la salida, que no se muestra ni cuenta en el promedio. La clasificación de las
alternativas no cambia. Falta el acuerdo de Lucas. Detalle: `specs/010-modelo-unico-tres-salidas/research.md`, D18.

## Confianza por fuente (modelo único A completa igual, semilla 42, frente a la Corrida 4)

| Fuente | Modelo único | Corrida 4 |
|---|---|---|
| VetXRay Carestream: placas de tórax aceptadas como tórax (n = 939) | 99,9 % | 55,8 % |
| VetXRay Fuji: placas de tórax aceptadas como tórax (n = 338) | 99,7 % | 73,7 % |
| UNNE no tórax: acierto (n = 726) | 90,1 % | 91,7 % |
| UNNE tórax: acierto (n = 659) | 89,2 % | 89,1 % |

Esta medición se hizo sobre la receta completa, no sobre el candidato (receta parcial); falta repetirla.

## Comparación con los mejores modelos anteriores

- Etapa 0: la Corrida 4 (modelo oficial) tiene 91,45 % de BA en su propia validación (n = 1601, perros y gatos). Remedida sobre la validación
  nueva (n = 1385, solo perros): BA 0,9040 con su propio procesamiento y 0,8896 con el procesamiento común `ig1` (AUC 0,9314). El candidato
  A parcial da 0,9121 ± 0,0039 sobre ese mismo conjunto.
- Etapa 1: la cifra histórica (validación cruzada de 5 pliegues: AUC 0,8097 sobre 7.547 imágenes de perros y gatos; 0,8125 solo perros, n = 5.899; cifras del documento, corregido el 2026-12-08) **no es comparable** de forma directa: otro protocolo
  y otra partición (research.md, D1). La línea base del cuaderno 02 es el mismo tipo de modelo medido con el protocolo nuevo: 0,7888.
- Etapa 2: buscar la cifra anterior en `ENTRENAMIENTOS.md` y en la evaluación local de la Etapa 2 (no versionada); si no es comparable, decirlo.

## Estado

Nada promovido: la Corrida 4 sigue siendo el modelo oficial. Faltan la tabla de decisión formal, las compuertas G1 a G10
(`python -m harness promocion`), la confianza sobre el candidato parcial y la aprobación de una persona. No se midió la combinación
receta parcial + ponderación equilibrada.


## Promoción del candidato (2026-12-09)

Leído el 2026-12-09 de Drive (`ResultadosdeEntrenamientoVetVision/modelo_oficial_unico/promocion.json` y `unico/a_parcial/promocion/evidencia.json`), de `Bitácora conjunta.md` (filas del 08/12 y del 09/12) y de una corrida local de las pruebas de la aplicación. Sin identificadores de pacientes. Candidato: `a_parcial_igual`, semilla 42, corrida de Etapa 0 `34f5b8ec66c94a6394da249ebb936d9d`; se eligió la semilla con la mediana de la balanced accuracy del grupo (0,9089 / 0,9109 / 0,9165).

- Tabla de decisión automática: eligió `b_parcial_igual` por desempate de tamaño; B no tiene salida de Etapa 0, así que no es el modelo único de tres salidas. Se recomendó y se usó `a_parcial_igual`. `a_parcial_equilibrada` empató: 0,9115 / 0,7894 / 0,7733.
- G1: balanced accuracy 0,9109 sobre 1.385 placas de perro de la UNNE (mínimo 0,90). Frente a la Corrida 4 en las mismas placas, 0,9040: diferencia 0,0069 (con la media del grupo, 0,9121 menos 0,9040, diferencia 0,0081).
- G5 (control de fuente): modelo 0,9464 frente a 0,8298 de un control que solo mira la fuente, sobre 2.662 placas de validación (1.385 UNNE y 1.277 VetXRay); dentro de la UNNE, 0,9109 frente a 0,9040 de la Corrida 4, margen 0,005, "unne_baja": false.
- G7 (paridad PyTorch / ONNX): diferencia máxima 1,7e-5 (1.7404556274414062e-05) sobre 200 placas; decisión idéntica en todas.
- G8 (latencia de punta a punta en CPU de Colab, 50 placas de la UNNE): percentil 95 de 0,67 s, mediana de 0,60 s; máximo permitido 2 s.
- G9: informe presente; 1.228 placas de la UNNE y 1.648 de VetXRay excluidas por no ser de perro (fuera de alcance, spec 010, FR-007).
- G10: ECE 0,03 (informado; no bloquea).
- Las 10 compuertas en ok, promovible = si. Las definiciones operativas de G5, G7, G8 y G9 se escribieron el 08/12/2026, antes de medir este candidato pero después de conocer sus resultados de entrenamiento; la revisión del otro autor está pendiente.
- Confianza por fuente del candidato (`a_parcial_igual`, semilla 42) frente a la Corrida 4: tórax de VetXRay aceptado como tórax, 99,6 % frente a 55,8 % (Carestream, n = 939) y 100 % frente a 73,7 % (Fuji, n = 338); acierto en la UNNE, 93,3 % frente a 91,7 % en no tórax (n = 726) y 88,9 % frente a 89,1 % en tórax (n = 659).
- Promoción: `vetvision-unico` versión 4, alias `champion`, aprobación humana registrada en el registro; respaldo de la Corrida 4 (`etapa0_region.pt`, huella SHA-256 verificada) en `corrida4_respaldo`, sin borrar ni pisar. Salida en `modelo_oficial_unico`: `vetvision_unico.onnx` (28.206.964 bytes), `vetvision_unico.pt` y `promocion.json`.
- Primer intento de promoción: falló porque la copia del modelo que guarda el registro de MLflow estaba en el disco temporal de la sesión de Colab; arreglo `972f68c` (usar el ONNX del entrenamiento con verificación de tamaño); el 09/12/2026 se agregó un respaldo permanente del ONNX junto a la base (`modelos_registrados/`, commit `b4ba979`).
- Aplicación: commit `69eb2c0` (09/12/2026, integración del modelo único y comparativa con mapa de calor). Pruebas de la aplicación (`tests/test_app_*.py`): 79 passed en una corrida local del 2026-12-09.
- Exploración (spec 010, FR-036, cuaderno 06): en curso, sin resultados.
