# Evidencia: corrida de variantes de la Etapa 1 (24/11/2026)

> Copia pública de la evidencia citada en el Anexo III del documento del proyecto. No contiene datos de pacientes ni de dueños.
> Publicada el 2026-12-16 a partir del registro original del equipo (24 y 25/11/2026); el contenido es el mismo, salvo las rutas a
> archivos locales no versionados, que se reemplazaron por su descripción.


Transcripción de las cifras del log y del resumen de la corrida, pegados por Stiven el 2026-11-24. Corrida en Google Colab
(GPU, precisión bf16) con `scripts/vetxray_variantes.py`: validación cruzada de 5 pliegues por paciente sobre VetXRay
[@banzato2026vetxray]. El log original vive en Drive/Colab; este archivo es la fuente de los hechos del documento.

Conjunto: 7.547 imágenes, 3.173 pacientes, 49,7 % no sano (tras descartar las 2.230 placas con TAG `exclude` sin anotación de
lesiones y Quality exclude, duplicadas, sin paciente, sin jpg, menores de 256 px y ambiguas). Sano = única etiqueta `no_finding`.

AUC por imagen:

- base (ajuste parcial denseblock4+norm5, LR del backbone 0,1x, 12 épocas): AUC 0,8097, IC95 bootstrap por paciente [0,7986; 0,8204],
  AUC por paciente 0,7991, exactitud balanceada 0,7345; por pliegue [0,8043; 0,8030; 0,8038; 0,8118; 0,8330]; gato 0,7939 (n=1648),
  perro 0,8125 (n=5899); fuente 14 bits MONOCHROME1 0,8063 (n=2270), 8 bits MONOCHROME2 0,8100 (n=5268).
- v1_multi (hallazgos como objetivos auxiliares): 0,8120 (+0,0022), IC95 [0,8003; 0,8228], por paciente 0,8017: descartada.
- v2_aug_cosine_20ep (aumentación suave sin volteo, cosine, 20 épocas): 0,7853 (-0,0259), IC95 [0,7737; 0,7976]: descartada.
- v3_completo (todo el backbone, LR 0,01x): 0,7862 (-0,0245), IC95 [0,7743; 0,7988]: descartada.
- Regla fija previa: aceptar si la AUC media por pliegue sube >= 0,01 y mejora en >= 4 de 5 pliegues. Receta ganadora: base.
- AUC por hallazgo (v1_multi, auxiliar): pleural_effusion 0,9117; alveolar_pattern 0,8208; pneumothorax 0,8113;
  interstitial_pattern 0,7581; cardiomegaly 0,7425; bronchial_pattern 0,7075; megaesophagus 0,6613; mass 0,6573.
- Modelo final: receta base entrenada con todo VetXRay (488 s), guardado como `modelo_etapa1_final.pt` (sin exportar a ONNX ni integrar a la app).

## Medición VetXRay -> UNNE (2026-11-24, Colab con GPU, bf16; pegada por Stiven)

**NO VÁLIDA (corregido 2026-11-25):** el log de esta ejecución indica «salteo (ya hecho)» para la sonda y el ajuste parcial y reproduce, al cuarto decimal, las cifras ya invalidadas el 24/11 (0,5643; 0,6118; 0,5945). Reutilizó resultados guardados de la corrida anterior con etiquetas sin corregir. No se cita. Las cifras válidas de VetXRay → UNNE son las de la comparación (sección «Brazos restantes»). Se conserva la transcripción solo como registro.

Modelos entrenados con VetXRay (partición corregida) y evaluados sobre las placas de la UNNE con diagnóstico: 932 imágenes,
334 estudios, 287 pacientes, 68,2 % no sano. Métrica por estudio (promedio de las imágenes), IC95 por bootstrap de pacientes.

- sonda lineal: AUC por estudio 0,5643, IC95 [0,4945; 0,6282], exactitud balanceada 0,5193, sensibilidad no sano 0,7489,
  especificidad sano 0,2897, AUC por imagen 0,5577.
- parcial (receta base): AUC por estudio 0,6118, IC95 [0,5477; 0,6727], exactitud balanceada 0,5865, sensibilidad 0,6123,
  especificidad 0,5607, AUC por imagen 0,5905; solo caninos 0,5989 (n=313).
- ensamble: AUC por estudio 0,5945, IC95 [0,5303; 0,6573], exactitud balanceada 0,5558, sensibilidad 0,7004,
  especificidad 0,4112, AUC por imagen 0,5792.

## Comparación UNNE (entrenada y evaluada dentro de la UNNE) (2026-11-24, Colab con GPU, fp16; pegada por Stiven)

Mismo protocolo: las mismas 334 placas-estudio de la UNNE (932 imágenes, 287 pacientes, 68,2 % no sano), 5 pliegues por paciente con
semilla fija, 3 repeticiones; métrica AUC por estudio con IC95 por bootstrap de pacientes. Sin imágenes de VetXRay en esta corrida.

- UNNE sonda lineal: AUC por estudio 0,5892 (3 semillas, sin variación), IC95 [0,5196; 0,6564], exactitud balanceada 0,5921;
  por pliegue [0,5811; 0,5798; 0,6865; 0,6076; 0,4750].
- UNNE parcial: AUC por estudio 0,5706 (±0,0105, 3 semillas), IC95 [0,4845; 0,6302], exactitud balanceada 0,5444;
  por pliegue [0,5537; 0,4694; 0,6912; 0,6810; 0,4286].

## Brazos restantes de la comparación y prueba exploratoria con PNG (2026-11-25 de madrugada; pegado por Stiven y calculado en esta sesión)

Comparación UNNE, mismas 334 placas-estudio y mismos pliegues por paciente, AUC por estudio, imagen jpg:
- VetXRay solo, sonda: 0,5689, IC95 [0,4968; 0,6353], exactitud balanceada 0,5374.
- VetXRay solo, parcial: 0,5763, IC95 [0,5080; 0,6423], exactitud balanceada 0,5797.
- VetXRay + UNNE (entrenamiento de cada pliegue), sonda: 0,6007, IC95 [0,5315; 0,6723], exactitud balanceada 0,5529.
- VetXRay + UNNE, parcial: 0,5830, IC95 [0,5109; 0,6512], exactitud balanceada 0,5258.
(Los dos brazos solo-UNNE están en la sección anterior.)

Prueba exploratoria PNG (calculada localmente con models/etapa1_sano_no_sano.onnx, modelo final de VetXRay sin reentrenar;
script y probabilidades en una carpeta local no versionada): el jpg de la UNNE mide 373×454 px y el PNG de 16 bits, 4280×3520 px.
El PNG viene con polaridad invertida y orientación variable por placa; se alineó con el jpg como guía (rotación, volteo y polaridad
por correlación, mediana |corr| 0,94), se normalizó con percentiles 2-98, CLAHE y 512 px. 862 de 932 imágenes válidas
(70 sin procesar, causa no investigada), 324 de 334 estudios. Sobre esos 324 estudios: AUC jpg 0,5651, AUC PNG 0,6388;
diferencia PNG-jpg +0,0730, IC95 por bootstrap de pacientes [+0,0174; +0,1299].

## Etapa 2 (hallazgos) sobre VetXRay, medición real (2026-11-25, Colab GPU bf16; pegada por Stiven desde Drive, carpeta etapa2)

Receta de la Etapa 1 sin ajustar (parcial, 12 épocas), 5 pliegues por paciente, 7547 imágenes, 3173 pacientes, 8 hallazgos con al menos 100 placas positivas; inicializada desde TorchXRayVision. AUC por imagen, IC95 por bootstrap de pacientes. Modelo final con todo VetXRay: 492 s (`modelo_etapa2_final.pt` en Drive).

- patrón alveolar: contra todas las placas 0,839 [0,8228; 0,8548]; solo entre las no sanas 0,7522 [0,7315; 0,7742]; positivos 1025.
- patrón bronquial: contra todas las placas 0,7473 [0,7273; 0,7668]; solo entre las no sanas 0,6915 [0,6649; 0,7175]; positivos 682.
- cardiomegalia: contra todas las placas 0,7444 [0,7275; 0,7599]; solo entre las no sanas 0,6774 [0,6538; 0,7015]; positivos 1729.
- patrón intersticial: contra todas las placas 0,7596 [0,7315; 0,7825]; solo entre las no sanas 0,6502 [0,6172; 0,6852]; positivos 388.
- masa: contra todas las placas 0,664 [0,6288; 0,7012]; solo entre las no sanas 0,5602 [0,5241; 0,5999]; positivos 433.
- megaesófago: contra todas las placas 0,6965 [0,6077; 0,7759]; solo entre las no sanas 0,6937 [0,6088; 0,77]; positivos 104.
- derrame pleural: contra todas las placas 0,9419 [0,9308; 0,9533]; solo entre las no sanas 0,906 [0,8894; 0,9226]; positivos 463.
- neumotórax: contra todas las placas 0,8909 [0,8643; 0,9177]; solo entre las no sanas 0,8867 [0,8548; 0,9162]; positivos 161.
- Media macro: contra todas 0,7854; solo entre las no sanas 0,7272.

## Exportación ONNX de la Etapa 1 con el modelo real (2026-11-24, medición local en CPU)

Paridad ONNX frente a PyTorch con entradas aleatorias: diferencia máxima de probabilidad 7,8e-11. Latencia del modelo solo: mediana 0,128 s por imagen (5 corridas, sin puerta de región ni carga del archivo).

## Etapa 2 dentro de la aplicación y comportamiento sobre placas de la UNNE (2026-11-25, medición local en CPU)

La Etapa 2 se exportó a ONNX (`python -m src.export_onnx --etapa 2`, un logit por hallazgo, sigmoide en la aplicación) y se registró en la aplicación como modelo multi-etiqueta. Paridad ONNX frente a PyTorch con el modelo real: diferencia máxima de probabilidad 1,8e-7. Latencia del modelo solo: unos 105 ms por imagen en CPU; la cascada de los tres modelos, unos 340 ms por subida de punta a punta.

Prueba exploratoria sobre placas de la UNNE (muestra al azar con semilla fija: 90 sanas y 90 no sanas, de los 334 estudios con diagnóstico; sin reentrenar): con el umbral 0,5, el 79 % de las sanas y el 84 % de las no sanas reciben algún hallazgo propuesto; con el umbral 0,7, el 47 % y el 52 %; con el umbral 0,9, el 11 % y el 22 % con el jpg reducido, y el 3 % y el 11 % con la imagen de alta calidad. Las probabilidades medias por hallazgo son casi iguales en sanas y no sanas. El umbral de la aplicación se fijó en 0,9 por esa razón: es una elección de visualización tomada después de mirar esas placas, no un resultado validado.

## Reentrenar con las placas de la UNNE en alta calidad, reproducibilidad de la línea base y control con el modelo de VetXRay (2026-11-25; pegado por Stiven y calculado en esta sesión)

**Corrida de alta calidad** (Colab, GPU con bf16, 15:10 a 15:22; cuaderno `colab_etapa1_comparacion_unne_hq.ipynb`; resultados en la carpeta `etapa1_comparacion_hq` de Drive): las 932 placas de la UNNE preparadas con el PNG alineado, en el mismo formato que VetXRay (8 bits, lado mayor 1024 px, percentiles 2 a 98; 909 en alta calidad y 23 con respaldo del jpg original). Mismo protocolo que la línea base solo UNNE: 334 estudios, 5 pliegues por paciente, 12 épocas, 3 semillas, AUC por estudio.
- Sonda lineal: AUC por estudio 0,6601, IC95 [0,5941; 0,725], exactitud balanceada 0,6048 (con el jpg reducido: 0,5892). Por pliegue: [0,67; 0,7141; 0,6567; 0,7324; 0,5571], frente a [0,5811; 0,5798; 0,6865; 0,6076; 0,475] con el jpg reducido: mejora en 4 de los 5 pliegues.
- Ajuste parcial: AUC por estudio 0,5449 (±0,012), IC95 [0,4619; 0,5964], exactitud balanceada 0,5285 (con el jpg reducido: 0,5706). Dentro del ruido.

**Reproducibilidad de la línea base con el jpg reducido** (Colab, bf16, 14:23 a 14:35; cuaderno original `colab_etapa1_comparacion_unne.ipynb` ejecutado otra vez con las rutas nuevas; no es la corrida de alta calidad): sonda 0,5895 (IC95 [0,5198; 0,6563]) y ajuste parcial 0,5696 (±0,0092; IC95 [0,4849; 0,6283]), frente a 0,5892 y 0,5706 de la primera ejecución: diferencias de 0,001 atribuibles a la precisión de la GPU.

**Control calculado localmente** (modelo final de la Etapa 1 entrenado con VetXRay, sin reentrenar, con el mismo camino del entrenamiento: CLAHE y 512 px), sobre los mismos 334 estudios: jpg reducido 0,5766, IC95 [0,5089; 0,6421]; alta calidad de 1024 px 0,6193, IC95 [0,5603; 0,6851]. Los intervalos se solapan.

## Niveles de confianza de la Etapa 1 (4b) y Etapa 2 por subgrupo (4a) (2026-11-25, cálculo local)

**Calibración de la Etapa 1 sobre placas de la UNNE** (modelo final de VetXRay sin reentrenar, 932 imágenes con el jpg reducido; prevalencia de no sano 68 %; AUC por imagen 0,5546): la probabilidad de «no sano» no informa en ese hospital. Con una probabilidad menor de 0,3, el 63 % de esas placas eran no sanas (161 placas); con una probabilidad de 0,7 o más, el 73 % (321 placas). Con las placas en alta calidad (862 imágenes procesadas; AUC por imagen 0,6085) la relación mejora algo, pero sigue débil: 54 % de no sanas con probabilidad menor de 0,3 y 76 % con probabilidad entre 0,7 y 0,9. Por eso la aplicación muestra siempre el nivel «baja» para la Etapa 1.

**Etapa 2 por subgrupo** (validación cruzada sobre VetXRay, las mismas predicciones fuera de muestra guardadas por pliegue; la alineación con los metadatos se verificó reproduciendo las AUC publicadas; solo se reportan grupos con al menos 20 positivos y 20 negativos):
- Por especie (gatos 1648 imágenes, perros 5899): cardiomegalia 0,609 en gatos frente a 0,767 en perros; neumotórax 0,769 frente a 0,927; patrón intersticial 0,693 frente a 0,777; derrame pleural 0,927 frente a 0,939.
- Por fuente técnica (imágenes de 14 bits, 2270; de 8 bits, 5268): patrón bronquial 0,680 con 14 bits frente a 0,775 con 8 bits; patrón intersticial 0,682 frente a 0,782; derrame pleural 0,913 frente a 0,953.
- Por proyección (DV 2407, LL 4358, VD 782): la proyección VD, la más escasa, tiene los valores más bajos en la mayoría de los hallazgos (por ejemplo, patrón bronquial 0,647 y patrón intersticial 0,670).
El detalle por subgrupo queda en un archivo local no versionado.
