# Icebox: ideas para probar si sobra tiempo

> Ideas sin probar, ordenadas por lo que cada una podría aportar. **Ninguna está validada**: cada una trae
> la evidencia que la motiva y por qué todavía es solo una hipótesis. Estado al 2026-11-25. Sin datos de
> pacientes (repositorio público).

## 1. Usar las imágenes de origen de la UNNE (mayor calidad)

> **Estado 25/11/2026 (actualizado):** EJECUTADO. Reentrenar solo con la UNNE en alta calidad subió la sonda lineal de 0,5892 a 0,6601 (IC95 0,5941 a 0,725; mejora en 4 de 5 pliegues) y no mejoró el ajuste parcial (0,5706 a 0,5449, dentro del ruido). El modelo de VetXRay sin reentrenar sube de 0,5766 a 0,6193 (intervalos solapados). La mayor calidad ayuda en tres de cuatro comparaciones; es exploratorio.

- **Idea:** entrenar y evaluar con el PNG de 16 bits decodificado del `.hq`, en vez del jpg reducido.
- **Evidencia:** el jpg mide unos 373×454 px y el PNG unos 4280×3520 px. Con el modelo final de VetXRay,
  sin reentrenar, el AUC por estudio pasó de 0,565 a 0,639 (diferencia +0,073, IC95 [+0,017; +0,130],
  324 estudios). Detalle en `docs/privado/documento/evidencia-etapa1-variantes.md`.
- **Por qué es solo hipótesis:** prueba exploratoria, planteada después de ver los demás resultados, con un
  solo modelo y sin reentrenar con imágenes de este tipo. 70 imágenes no se pudieron procesar (causa sin investigar).
- **Requisitos:** el PNG viene en bruto, con la polaridad invertida y una orientación distinta por placa
  (se alineó con el jpg como guía); y **subir PNG a la nube exige anonimizarlos antes**, y
  `scripts/anonimizar_dataset_para_cloud.py` hoy no lo hace con PNG.

## 2. Mayor resolución de entrada (768 o 1.024 px en vez de 512)

- **Idea:** cambiar solo el tamaño de entrada de `normalizar_jpg_veterinario` y repetir la receta base con
  los mismos folds por paciente.
- **Por qué podría ayudar:** VetXRay mide unos 2.100 px por lado y se reduce unas 4 veces; los hallazgos
  sutiles (intersticial, bronquial, masa) son los de peor AUC.
- **Por qué podría ayudar poco:** el backbone se preentrenó a menor resolución (por lo que sé, 224 px), el
  costo crece 2,25 veces o más, y lo que más pesa en el AUC general son hallazgos grandes que ya se ven a 512 px.
- **Solo tiene sentido con fuentes que tengan el detalle:** con el jpg de la UNNE (373×454) solo agranda.
  Más útil para la Etapa 2 que para la Etapa 1.

## 3. Robustez ante imágenes precarias

- **Idea:** aumentación que simule degradación (bajar la resolución y volver a subirla, ruido, menos
  contraste), para que el modelo dependa menos del detalle fino.
- **Nota:** la aumentación suave de la variante v2 (rotación, escala, brillo, contraste) fue otra cosa y
  empeoró (AUC 0,7853 contra 0,8097), pero iba mezclada con cosine y 20 épocas.

## 4. Etapa 2 inicializada desde la Etapa 1 (como prevé la arquitectura)

- **Idea:** entrenar la Etapa 1 de cada fold y, desde esos pesos, la Etapa 2 del mismo fold.
- **Por qué no se hizo:** inicializar desde `modelo_etapa1_final.pt` filtraría los pacientes de validación
  (ese modelo vio todo VetXRay). Hacerlo bien duplica el tiempo de entrenamiento.

## 5. Separar qué empeoró en las variantes v2 y v3

- **Idea:** probar por separado más épocas, aumentación y cosine (v2 cambió tres cosas a la vez), y otros
  LR del backbone para el ajuste completo (solo se probó 0,01×).
- **Por qué:** no se sabe cuál cambio empeoró v2; la explicación de sobreajuste es una hipótesis.

## 6. Revisar las etiquetas «no sano» de la UNNE

- **Idea:** revisar, caso por caso, qué diagnósticos clínicos transcritos no son visibles en una placa de
  tórax. Entrenar dentro de la UNNE tampoco separó bien (AUC por estudio 0,57 a 0,59), lo que sugiere que
  parte del límite está en las etiquetas; no se verificó.

## 7. Calibrar los niveles de confianza de la Etapa 1 en la aplicación

- **Idea:** los umbrales 0,90 y 0,70 son de la Etapa 0. Hace falta calibrar los de la Etapa 1 con
  predicciones fuera de muestra (por validación cruzada) antes de mostrarlos como confiables.

## 8. Pendientes de verificación fuera del entrenamiento

- Licencia de los pesos de TorchXRayVision para uso comercial: sin verificar.
- Causa de las 70 imágenes que no pudieron procesarse en la prueba con PNG.

## 9. Pistas del análisis de la Etapa 2 por subgrupo (25/11/2026)

- **Imágenes de 14 bits:** la Etapa 2 rinde peor en los patrones sutiles (bronquial 0,680 frente a 0,775; intersticial 0,682 frente a 0,782). Las placas de la UNNE vienen de 16 bits, así que un mejor procesamiento de las imágenes de alta profundidad (otra ventana de contraste que el estirado por percentiles 2 a 98) podría ayudar en el hospital de origen. Hipótesis sin probar.
- **Gatos:** cardiomegalia 0,609 frente a 0,767 en perros, con solo el 22 % de las imágenes. Más datos de gatos, o un modelo por especie, quedan como idea.
- **Proyección VD:** la más escasa (782 imágenes) y la de peores resultados.
