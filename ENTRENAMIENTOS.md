# Log de entrenamientos — Etapa 0 (Tórax vs. No-Tórax)

Registro de cada corrida real de entrenamiento del modelo, para que el equipo (Stiven y Lucas)
tenga visibilidad de qué se probó, qué resultado dio, y por qué se tomó cada decisión — sin tener
que levantar MLflow local de quien corrió el entrenamiento para enterarse.

Cada entrada nueva se agrega al final. No se borran corridas viejas aunque hayan salido mal — el
"por qué no funcionó" es tan útil como el "qué funcionó".

## Cómo leer este log

- **Config**: comando exacto usado.
- **Dataset**: de dónde salieron las imágenes y cuántas entraron.
- **Resultado**: métricas reales, no estimadas.
- **Duración real**: tiempo de reloj, no estimado — importa para planificar la próxima corrida.
- **Conclusión**: qué se decidió a partir de este resultado.

---

## Corrida 1 — 2026-09-28 — validación rápida, 3 épocas

**Contexto**: primera vez que se corre `src/train.py` contra datos reales de punta a punta. En el
camino se encontraron y corrigieron 3 bugs que nunca se habían disparado porque el pipeline nunca
se había ejecutado hasta ahora:

1. `_encontrar_jpg_pesado` usaba `glob(f"{stem}*.jpg")` (coincidencia por *prefijo*, no nombre
   exacto) — con miles de estudios reales, esto podía emparejar la metadata de un paciente con la
   imagen de **otro** paciente (ej. `FCR1.txt` matcheando `FCR10.jpg`), además de ser
   cuasi-cuadrático en tiempo (colgaba con el dataset completo). Corregido: lookup por nombre
   exacto, indexado una sola vez.
2. `src/preprocessing.py` convertía la imagen a RGB (3 canales), pero el backbone de
   TorchXRayVision espera **1 canal**. Crasheaba el forward pass.
3. La normalización de píxeles usaba `/255.0` (rango `[0,1]`), pero TorchXRayVision espera
   `~[-1024, 1024]` (`xrv.utils.normalize`). No crasheaba, pero degradaba el entrenamiento
   silenciosamente si no se corregía.

Ver `specs/002-etapa0-torax-clasificador/` y `CLAUDE.md` (sección "Known gotchas") para el detalle
de cada corrección.

**Config**:
```bash
python -m src.train --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --epochs 3 --batch-size 8 --lr 1e-4
```
(semilla fija para el split train/val agregada *después* de esta corrida — ver Corrida 2 en
adelante)

**Dataset**: 8015 imágenes reales (Hospital de Clínicas F.C.V., vía FCR PRIMA), 0 excluidas por
región `"DESCONOCIDA"` (confirma el fix de `specs/001-fcr-metadata-extraction/`). Balance de
clases: 4219 `NO_TORAX` / 3796 `TORAX`. Split 80/20 → 6412 train / 1603 validación.

**Resultado** (accuracy simple sobre el split de validación — todavía no se midió
`balanced_accuracy`/F1 para esta corrida puntual, ver nota abajo):

| Época | train_loss | val_loss | val_acc |
|---|---|---|---|
| 1 | 0.6219 | 0.5851 | 79.48% |
| 2 | 0.5408 | 0.5514 | 80.85% |
| 3 | 0.4952 | 0.5364 | 81.22% |

**Duración real**: ~92 minutos (3 épocas), en CPU (sin GPU disponible), usando ~2.7 de 12 núcleos.
Más lento de lo estimado inicialmente por una prueba de un solo batch — el costo real por imagen
varía más en la práctica.

**Nota metodológica**: esta corrida no tenía semilla fija para el split train/validación, así que
`src/evaluate.py` no puede reconstruir hoy exactamente qué 1603 imágenes quedaron como held-out
para calcular `balanced_accuracy`/F1 de forma confiable sobre este checkpoint específico
(`models/etapa0_region.pt` de esta corrida). El único número confiable de esta corrida es el
`val_acc` de la tabla de arriba. Se corrigió agregando una semilla fija (`seed=42` por defecto) y
persistiendo los índices de validación (`models/etapa0_region_val_indices.json`) para que las
próximas corridas sí sean evaluables después con la métrica completa.

**Conclusión**: la tendencia es sana (pérdida bajando, accuracy subiendo, sin estancarse en 3
épocas) — no llegó al umbral de 90% de exactitud balanceada (`UMBRAL_PROMOCION_ACC`), pero es
esperable con solo 3 de 15 épocas. Sirvió para validar que el pipeline completo funciona de punta a
punta sobre datos reales por primera vez. Próximo paso: corrida completa de 15 épocas con el fix de
semilla aplicado.

---

## Corrida 2 — 2026-09-29 — 15 épocas completas, con semilla fija

**Config**:
```bash
python -m src.train --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --epochs 15 --batch-size 8 --lr 1e-4
python -m src.evaluate --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --model-path models/etapa0_region.pt
```

**Dataset**: mismas 8015 imágenes, mismo split 6412 train / 1603 validación (semilla `seed=42`,
reproducible — `models/etapa0_region_val_indices.json` persistido junto al checkpoint).

**Resultado por época** (val_acc, accuracy simple durante el loop de entrenamiento):

| Época | train_loss | val_loss | val_acc |
|---|---|---|---|
| 1 | 0.6181 | 0.5705 | 80.16% |
| 2 | 0.5383 | 0.5319 | 81.60% |
| 3 | 0.4984 | 0.5231 | 81.85% |
| 4 | 0.4714 | 0.5104 | 83.78% |
| 5 | 0.4515 | 0.5049 | 84.40% |
| 6 | 0.4423 | 0.4848 | 83.66% |
| 7 | 0.4378 | 0.5323 | 83.22% |
| 8 | 0.4164 | 0.5166 | 85.90% |
| 9 | 0.4101 | 0.4772 | 82.97% |
| 10 | 0.4054 | 0.4903 | 85.65% |
| 11 | 0.4054 | 0.5069 | 84.72% |
| 12 | 0.4081 | 0.5312 | 84.03% |
| 13 | 0.3986 | 0.4463 | 84.90% |
| 14 | 0.3967 | 0.5109 | 85.78% |
| 15 | 0.3931 | 0.5209 | 84.90% |

**Resultado final** (`src/evaluate.py`, sobre el held-out real de 1603 imágenes, vía
`etapa0_region_val_indices.json`):

| Métrica | Valor |
|---|---|
| accuracy | 84.90% |
| **balanced_accuracy** | **85.17%** |
| f1_macro | 84.90% |
| **promovible a producción** | **No** (umbral: 90% balanced_accuracy) |

**Duración real**: ~7h47m (15 épocas), CPU, background.

**Lectura de la tendencia**: `train_loss` baja de forma sostenida y consistente (0.62 → 0.39) en
toda la corrida, pero `val_acc` se **estanca alrededor de 83-86% desde la época ~4-5 en
adelante**, oscilando sin mejora clara hasta la época 15. Esto es la firma típica de un modelo que
llegó al techo de su capacidad actual: con el backbone congelado (`freeze_backbone=True`, solo se
entrena la última capa lineal), agregar más épocas no va a subir el desempeño — el cuello de
botella no es "faltan épocas", es la capacidad del modelo tal como está configurado hoy.

**Conclusión**: no llegó al umbral de 90%. No se recomienda otra corrida idéntica con más épocas
(el estancamiento indica que no va a mejorar solo por entrenar más tiempo). Alternativas a evaluar
antes de la próxima corrida: descongelar parcialmente el backbone (fine-tuning de las últimas
capas, no solo la cabeza), agregar aumentación de datos (hoy no se usa ninguna), o revisar si el
umbral de 90% era razonable para esta tarea específica.

---

## Corrida 3 — 2026-09-29 — 15 épocas, fine-tuning parcial (`denseblock4` + `norm5`)

**Config**:
```bash
python -m src.train --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --epochs 15 --batch-size 8 --lr 1e-4 --unfreeze-layers denseblock4,norm5
python -m src.evaluate --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --model-path models/etapa0_region.pt
```

**Cambio respecto a la Corrida 2**: en vez de mantener el backbone 100% congelado (solo entrenaba
la última capa lineal, ~2 mil parámetros), se descongelaron el último bloque denso
(`denseblock4`) y `norm5` — **2.162.178 parámetros entrenables** de 6.949.634 totales. El backbone
descongelado usa un learning rate 10x más bajo (`lr * 0.1`) que la cabeza nueva, para no destruir
de un salto los pesos preentrenados (práctica estándar de fine-tuning parcial). Mismo dataset,
mismo split (semilla `seed=42`, igual que la Corrida 2).

**Resultado por época**:

| Época | train_loss | val_loss | val_acc |
|---|---|---|---|
| 1 | 0.6136 | 0.5620 | 81.22% |
| 2 | 0.4979 | 0.5139 | 84.34% |
| 3 | 0.4334 | 0.4833 | 84.84% |
| 4 | 0.4059 | 0.4577 | 85.40% |
| 5 | 0.3727 | 0.4416 | 86.96% |
| 6 | 0.3497 | 0.4496 | 87.09% |
| 7 | 0.3300 | 0.4267 | 89.52% |
| 8 | 0.3289 | 0.3469 | 89.96% |
| 9 | 0.3045 | 0.4108 | 89.89% |
| 10 | 0.3044 | 0.4411 | 91.64% |
| 11 | 0.2862 | 0.3810 | 91.64% |
| 12 | 0.2782 | 0.3946 | 91.83% |
| 13 | 0.2765 | 0.3289 | 92.26% |
| 14 | 0.2653 | 0.4243 | 92.26% |
| 15 | 0.2611 | 0.3538 | **92.70%** |

**Resultado final** (`src/evaluate.py`, held-out real de 1603 imágenes):

| Métrica | Valor |
|---|---|
| accuracy | 92.70% |
| **balanced_accuracy** | **92.45%** |
| f1_macro | 92.63% |
| **promovible a producción** | **✅ Sí** (umbral: 90% balanced_accuracy) |

**Duración real**: ~8 horas (10:30 → 18:34), CPU, background. La sesión de Claude Code se cerró a
mitad de la corrida (el usuario tuvo que cortar) — el entrenamiento **siguió corriendo igual como
proceso de fondo del sistema operativo** y terminó solo, sin que nadie lo estuviera monitoreando en
vivo. Confirma que no hace falta mantener la sesión abierta para que una corrida larga termine.

**Lectura de la tendencia**: a diferencia de la Corrida 2 (estancada en ~83-86% desde la época 4),
acá `val_acc` **sigue subiendo de forma sostenida hasta la última época**, sin señales de
estancamiento ni de sobreajuste (train_loss y val_loss bajan juntos, no se separan). Confirma la
hipótesis de la Corrida 2: el cuello de botella era la capacidad del backbone congelado, no la
cantidad de épocas ni los datos.

**Conclusión**: primer modelo que cumple SC-002. Como `val_acc` seguía subiendo en la época 15 sin
aplanarse, es probable que unas pocas épocas más (o descongelar un bloque adicional) sigan dando
mejora — pero ya no es necesario para cumplir el criterio de éxito definido. Queda como
optimización opcional, no como bloqueante.

**Nota agregada el 2026-11-17**: esta corrida partió entrenamiento y validación **al azar por
imagen**. Al auditar el modelo se encontró que el 91,9 % de las imágenes de validación (1473 de
1603) pertenecía a un paciente que también tenía imágenes en el conjunto de entrenamiento — ver
Corrida 4. El 92,45 % de esta corrida queda documentado con esa salvedad; el checkpoint y el ONNX
de esta corrida se conservan como `models/etapa0_region_c3.pt` / `.onnx`, ya no son los que usa la
aplicación en producción.

---

## Corrida 4 — 2026-11-17 — misma configuración, partición por paciente (spec 007)

**Contexto**: auditoría del modelo el 2026-11-17 encontró que las corridas 1 a 3 partieron
entrenamiento y validación al azar **por imagen**, sin verificar que las distintas placas de un
mismo paciente quedaran del mismo lado. En la Corrida 3, el 91,9 % de las imágenes de validación
(1473 de 1603) correspondía a un paciente que también tenía imágenes en entrenamiento — el modelo
podía estar reconociendo al paciente, no solo el patrón radiográfico, y la métrica podía estar
inflada. Se especificó la corrección (`specs/007-evaluacion-modelo`, incremento 1):
`src/particion.py` agrupa las placas por paciente (mismo identificador, sin el sufijo numérico) y
garantiza que ningún grupo quede partido entre entrenamiento y validación.

**Config** (idéntica a la Corrida 3; lo único que cambia es la partición):
```bash
python -m src.train --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --epochs 15 --batch-size 8 --lr 1e-4 --unfreeze-layers denseblock4,norm5 --split paciente --seed 42 --model-path models\etapa0_region_c4_paciente.pt
python -m src.evaluate --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --model-path models\etapa0_region_c4_paciente.pt
```

**Dataset**: mismas 8015 imágenes. Partición por paciente, semilla 42: 6414 entrenamiento / 1601
validación (2157 grupos de paciente en total; 0 grupos compartidos entre los dos lados — verificado
antes de entrenar).

**Resultado por época**:

| Época | train_loss | val_loss | val_acc |
|---|---|---|---|
| 1 | 0.6123 | 0.5757 | 77.58% |
| 2 | 0.4948 | 0.5397 | 81.89% |
| 3 | 0.4334 | 0.5309 | 82.82% |
| 4 | 0.3915 | 0.5203 | 82.57% |
| 5 | 0.3614 | 0.4991 | 84.63% |
| 6 | 0.3449 | 0.4640 | 84.26% |
| 7 | 0.3283 | 0.4213 | 87.57% |
| 8 | 0.3143 | 0.4116 | 89.38% |
| 9 | 0.3055 | 0.4793 | 88.19% |
| 10 | 0.2863 | 0.4455 | 91.19% |
| 11 | 0.2776 | 0.4211 | 91.19% |
| 12 | 0.2804 | 0.4359 | 91.07% |
| 13 | 0.2578 | 0.4879 | **91.57%** |
| 14 | 0.2651 | 0.4397 | 90.69% |
| 15 | 0.2549 | 0.3817 | 91.07% |

Mejor época: 13 (la que se guarda, no la última).

**Resultado final** (`src/evaluate.py`, held-out real de 1601 imágenes, sin pacientes compartidos
con entrenamiento):

| Métrica | Corrida 3 (con fuga) | Corrida 4 (sin fuga) |
|---|---|---|
| accuracy | 92.70% | 91.57% |
| **balanced_accuracy** | 92.45% | **91.45%** |
| f1_macro | 92.63% | 91.53% |
| **promovible a producción** | Sí (con la salvedad de la fuga) | **✅ Sí** (umbral: 90%) |

**Duración real**: ~7 h 18 min (01:18 a 08:36), CPU, en segundo plano, con cortes y relanzamientos
intermedios (ver nota de proceso). Evaluación: ~5 min.

**Lectura de la tendencia**: el patrón es el mismo que en la Corrida 3 (mejora sostenida sin
estancamiento ni señales claras de sobreajuste), con una curva algo más ruidosa época a época —
esperable con una partición más chica por grupos en vez de por imagen individual.

## Corrida 5 — 2026-11-18 — augmentación de datos (flip, rotación, brillo/contraste)

**Contexto**: a partir de la pregunta de cómo mejorar el modelo con los datos ya disponibles, se
implementó augmentación de entrenamiento (`src/dataset.py::construir_augmentacion_entrenamiento`,
flag `--augmentar` en `src/train.py`), aplicada solo a las imágenes de entrenamiento en cada época
(nunca a validación): flip horizontal, rotación leve (±10°) y variación de brillo/contraste.
`albumentations` ya estaba declarada en `requirements.txt` pero sin usarse hasta ahora.

**Config** (idéntica a la Corrida 4, con `--augmentar` agregado):
```bash
python -m src.train --data-dir "C:\Users\Usuario\Music\DatasetVetVision" --epochs 15 --batch-size 8 --lr 1e-4 --unfreeze-layers denseblock4,norm5 --split paciente --seed 42 --model-path models/etapa0_region_c5_augmentar.pt --augmentar
```

**Dataset**: misma partición exacta que la Corrida 4 (mismo seed 42, split por paciente): 6414
entrenamiento / 1601 validación, 0 grupos de paciente compartidos.

**Resultado por época** (`val_acc`): 79.76%, 83.20%, 83.39%, 83.32%, 85.26%, 84.32%, 87.45%,
89.07%, 86.76%, 89.76%, 90.51%, 90.51%, **90.94%**, 89.82%, 90.51%. Mejor época: 13 (la que se
guarda).

**Resultado final** (evaluación completa con bootstrap, IC95 sobre 1601 imágenes, el mismo script
que la Corrida 4 — `docs/privado/evaluacion/corrida5/eval_etapa0.json`):

| Métrica | Corrida 4 (sin augmentación) | Corrida 5 (con augmentación) |
|---|---|---|
| accuracy | 91,57 % | 90,94 % |
| **balanced_accuracy** | 91,45 % [90,08–92,79] | **90,83 % [89,38–92,20]** |
| f1_macro | 91,53 % | 90,90 % |
| roc_auc | 94,47 % [93,10–95,73] | 94,59 % [93,22–95,79] |
| sensibilidad TORAX | 89,31 % | 88,79 % |
| especificidad NO_TORAX | 93,59 % | 92,88 % |
| calibración (ECE) | 3,6 % | **2,3 %** (mejor) |
| latencia mediana CPU | 0,189 s/imagen | 0,180 s/imagen |
| acierto felino (n=197) | 86,80 % | 85,79 % |
| acierto canino (n=1352) | 91,94 % | 91,42 % |

**Lectura**: todas las diferencias caen dentro del intervalo de confianza de la otra corrida — no
hay una mejora ni un empeoramiento estadísticamente significativo. El ROC-AUC (que mide la
capacidad de separar las dos clases, sin depender del umbral de decisión) es prácticamente
idéntico o levemente mejor con augmentación; lo que bajó un poco es la accuracy en el umbral por
defecto (0,5). Probando umbrales sobre las mismas probabilidades guardadas (`val_probs.npz`): el
mejor umbral para la Corrida 4 es 0,66 (balanced_accuracy 91,74 %) y para la Corrida 5 es 0,60
(balanced_accuracy 91,10 %) — ni ajustando el umbral la Corrida 5 alcanza a la Corrida 4. La
calibración sí mejoró de forma más clara (ECE 3,6 % → 2,3 %), lo único donde esta corrida es
consistentemente mejor.

**Conclusión**: con esta receta de augmentación (flip + rotación ±10° + brillo/contraste) y el
mismo presupuesto de 15 épocas, el modelo no mejora sobre la Corrida 4; en el punto de operación
por defecto, incluso empeora un poco (dentro del margen de error). **No se promovió a
producción** — sigue siendo la Corrida 4 el checkpoint oficial (`models/etapa0_region.pt`). El
checkpoint de esta corrida se conserva en `models/etapa0_region_c5_augmentar.pt` para referencia.
Hipótesis sin probar: puede que la augmentación necesite más épocas para converger al mismo nivel
(está introduciendo variación nueva que el modelo tiene que aprender a tolerar), o que esta tarea
en particular (distinguir tórax de otras regiones) ya sea fácil para el patrón visual y la
augmentación solo agregue ruido sin agregar información útil.

**Duración real**: ~8 h 14 min (00:24 a 08:39), CPU, en segundo plano. Evaluación completa con
bootstrap: unos pocos minutos.

**Conclusión**: la caída de 92,45 % a 91,45 % (1 punto porcentual) muestra que la fuga por paciente
inflaba la métrica de la Corrida 3, pero no de forma dramática: el modelo generaliza razonablemente
bien a pacientes que nunca vio, y sigue por encima del umbral de promoción. **Esta es la métrica
que se usa de ahora en adelante.** Se promovió este checkpoint a producción:
`models/etapa0_region_c4_paciente.pt` se copió a `models/etapa0_region.pt` (y se reexportó a
`models/etapa0_region.onnx`, usado por el MVP web); los artefactos de la Corrida 3 se conservan
con el sufijo `_c3` para referencia, ya no son los que usa la aplicación.

**Nota de proceso**: esta corrida se interrumpió una vez a pedido explícito (para reprogramarla a
un horario sin otro trabajo en curso) y se relanzó completa desde cero minutos después; no quedó
ningún archivo a medio escribir porque el mejor checkpoint se guarda en disco en cada mejora, no
solo al final.

## Corrida 6 — 2026-11-18/19 — unfreeze más profundo (denseblock3+4+norm5), en Colab (GPU)

**Contexto**: segundo experimento de la misma tanda que la Corrida 5 (misma pregunta: cómo mejorar
el modelo con los datos ya disponibles), esta vez descongelando una capa más del backbone
(`denseblock3`, además de `denseblock4` y `norm5` que ya descongelaba la Corrida 4), sin
augmentación. Se corrió en Google Colab (GPU T4) en vez de la máquina local, porque un corte de
luz interrumpió el primer intento local a mitad de camino (época 4/15, sin checkpoint-resume en
`src/train.py`, así que no se pudo continuar desde ahí).

**Dataset usado en Colab**: copia anonimizada del dataset real (`scripts/anonimizar_dataset_para_cloud.py`,
nuevo en este período — reemplaza `ID del paciente` por un pseudónimo secuencial y quita `Nombre
del paciente` antes de subir cualquier dato a una nube ajena, por la misma razón que bloquea usar
AWS hoy: ver CLAUDE.md y `docs/MEMORIA.md`). Primer intento de ese script tenía un bug real: el
pseudónimo `PAC-000001` terminaba con un sufijo `-N` que `src/particion.py` interpreta como "visita
distinta del mismo animal" y le recorta — como casi ningún paciente real tenía ese sufijo, casi
todos quedaban agrupados bajo el mismo grupo base `PAC`, y la partición por paciente salió
rotísima (8010 train / 5 val en vez de ~80/20). Se corrigió el formato del pseudónimo a `PAC000001`
(sin guion) antes del sufijo real, se verificó localmente que la partición volvía a dar 6414/1601
como las Corridas 4 y 5, y se regeneró el dataset subido a Drive.

**Config**:
```bash
python -m src.train --data-dir /content/dataset --epochs 15 --batch-size 8 --lr 1e-4 --unfreeze-layers denseblock3,denseblock4,norm5 --split paciente --seed 42 --model-path models/etapa0_region_c6_denseblock3.pt
```

**Partición obtenida en Colab**: 6369 entrenamiento / 1646 validación, 0 grupos de paciente
compartidos — una partición válida (sin fuga), pero no es la partición exacta de las Corridas 4 y
5 (6414/1601): lo más probable es que Colab instaló una versión de `scikit-learn` distinta a la
local, y `StratifiedGroupKFold` no garantiza el mismo resultado exacto entre versiones aunque se
use la misma semilla. No invalida la comparación (el tamaño y la composición son muy similares),
pero es una salvedad real a tener en cuenta.

**Resultado por época** (`val_acc`): 79,71 %, 82,14 %, 83,54 %, 78,68 %, 86,33 %, 88,21 %, 88,94 %,
89,31 %, 89,67 %, 89,85 %, 90,58 %, **90,77 %**, 90,22 %, 90,52 %, 90,64 %. Mejor época: 12 de 15
(`val_balanced_acc` 90,50 %, la que se guarda).

**Resultado final** (evaluación completa con bootstrap, IC95, sobre las 1646 imágenes de
validación de esta corrida — `docs/privado/evaluacion/corrida6/eval_etapa0.json`):

| Métrica | Corrida 4 (unfreeze denseblock4) | Corrida 5 (+ augmentación) | Corrida 6 (+ denseblock3) |
|---|---|---|---|
| n validación | 1601 | 1601 | 1646 |
| accuracy | 91,57 % | 90,94 % | 90,77 % |
| **balanced_accuracy** | **91,45 % [90,08–92,79]** | 90,83 % [89,38–92,20] | 90,50 % [89,00–91,90] |
| f1_macro | 91,53 % | 90,90 % | 90,64 % |
| roc_auc | 94,47 % [93,10–95,73] | 94,59 % [93,22–95,79] | 93,07 % [91,46–94,53] |
| sensibilidad TORAX | 89,31 % | 88,79 % | 87,75 % |
| especificidad NO_TORAX | 93,59 % | 92,88 % | 93,24 % |
| calibración (ECE) | 3,6 % | 2,3 % | 3,5 % |
| acierto felino | 86,80 % (n=197) | 85,79 % | 89,57 % (n=230) |
| acierto canino | 91,94 % (n=1352) | 91,42 % | 90,76 % (n=1385) |
| mejor umbral (balanced_accuracy) | 0,66 → 91,74 % | 0,60 → 91,10 % | 0,52 → 90,57 % |

**Lectura**: las tres corridas caen dentro de un rango de 1 a 1,5 puntos de balanced_accuracy entre
sí, con intervalos de confianza que se solapan ampliamente — ninguna de las dos variantes probadas
(augmentación sola, unfreeze más profundo solo) mejora de forma estadísticamente significativa
sobre la Corrida 4. Descongelar `denseblock3` además no ayudó; si acaso, el ROC-AUC bajó un poco
más que en la Corrida 5 (93,07 % vs. 94,47 % de la Corrida 4), aunque dentro del intervalo de
confianza.

**Conclusión**: con los datos y el backbone actuales, la Etapa 0 parece estar cerca de su techo
alrededor de 90-91,5 % de balanced_accuracy; ni más profundidad de fine-tuning ni augmentación de
datos la movieron de ahí en esta tanda de experimentos. **No se promovió a producción** — sigue
siendo la Corrida 4 el checkpoint oficial (`models/etapa0_region.pt`). El checkpoint de esta
corrida se conserva en `models/etapa0_region_c6_denseblock3.pt` para referencia. Pendiente sin
probar: fine-tuning completo del backbone (todas las capas, no solo las últimas), que es el
experimento que más información nueva podría aportar de los que quedan razonables con este
dataset; si tampoco mejora, conviene dejar de iterar sobre la Etapa 0 y priorizar otro trabajo.

**Duración**: ~53 minutos (03:16 a 04:09, según los timestamps del notebook ejecutado), frente a
las ~8 horas en CPU local de las Corridas 4 y 5 — una mejora real de casi 9x con GPU T4, pese a que
`src/train.py` crea el `DataLoader` sin `num_workers` (un solo proceso cargando y preprocesando
imágenes): el cuello de botella de preprocesamiento en CPU existe, pero no se comió toda la
ganancia de usar GPU.

---

## Corrida 7 — 2026-11-19 — fine-tuning completo del backbone (todas las capas), en Colab (GPU)

**Contexto**: es el experimento que dejó pendiente la Corrida 6: descongelar **todo** el backbone
(`conv0` hasta `norm5`), no solo las últimas capas, para ver si el límite de ~91 % de la Etapa 0 se
debía a que el backbone preentrenado en tórax humano quedaba demasiado congelado. Misma receta que
las Corridas 4 a 6 (sin augmentación, partición por paciente, semilla 42), así que la única variable
que cambia es la profundidad del fine-tuning. Se corrió en Google Colab (GPU T4) con el dataset
anonimizado (`scripts/anonimizar_dataset_para_cloud.py`), igual que la Corrida 6
(`notebooks/colab/etapa0/colab_corrida7_finetune_completo.ipynb`).

**Config**:
```bash
python -m src.train --data-dir /content/dataset --epochs 15 --batch-size 8 --lr 1e-4 --unfreeze-layers conv0,norm0,denseblock1,transition1,denseblock2,transition2,denseblock3,transition3,denseblock4,norm5 --split paciente --seed 42 --model-path models/etapa0_region_c7_finetune_completo.pt
```

**Partición**: 6369 entrenamiento / 1646 validación, 0 grupos de paciente compartidos. Es la misma
partición que la Corrida 6 (misma versión de `scikit-learn` en Colab), no la de las Corridas 4 y 5
(6414 / 1601): la comparación con la 4 y la 5 tiene la salvedad ya anotada en la Corrida 6, la
comparación con la 6 es exacta.

**Resultado por época** (`val_balanced_acc`): 82,09 %, 83,60 %, 84,79 %, 85,28 %, 87,98 %, 89,01 %,
89,50 %, 89,51 %, 90,16 %, 90,07 %, 90,42 %, 90,87 %, 90,67 %, 90,42 %, **91,31 %**. Mejor época: la
15 de 15 (la última), es decir que el entrenamiento no llegó a estabilizarse y 15 épocas pueden ser
pocas para esta configuración.

**Resultado final** (evaluación completa con bootstrap, IC95, sobre las 1646 imágenes de validación
— `docs/privado/evaluacion/corrida7/eval_etapa0.json`):

| Métrica | Corrida 4 (denseblock4) | Corrida 5 (+ augmentación) | Corrida 6 (+ denseblock3) | Corrida 7 (todo el backbone) |
|---|---|---|---|---|
| n validación | 1601 | 1601 | 1646 | 1646 |
| accuracy | 91,57 % | 90,94 % | 90,77 % | 91,49 % |
| **balanced_accuracy** | 91,45 % [90,08–92,79] | 90,83 % [89,38–92,20] | 90,50 % [89,00–91,90] | **91,31 % [89,84–92,58]** |
| f1_macro | 91,53 % | 90,90 % | 90,64 % | 91,39 % |
| roc_auc | 94,47 % [93,10–95,73] | 94,59 % [93,22–95,79] | 93,07 % [91,46–94,53] | 94,21 % [92,71–95,61] |
| sensibilidad TORAX | 89,31 % | 88,79 % | 87,75 % | 89,37 % |
| especificidad NO_TORAX | 93,59 % | 92,88 % | 93,24 % | 93,24 % |
| calibración (ECE) | 3,6 % | 2,3 % | 3,5 % | 3,5 % |
| acierto felino | 86,80 % (n=197) | 85,79 % | 89,57 % (n=230) | 88,26 % (n=230) |
| acierto canino | 91,94 % (n=1352) | 91,42 % | 90,76 % (n=1385) | 91,91 % (n=1385) |
| mejor umbral (balanced_accuracy) | 0,66 → 91,74 % | 0,60 → 91,10 % | 0,52 → 90,57 % | 0,68 → 91,55 % |
| latencia mediana CPU | 0,189 s/imagen | 0,180 s/imagen | 0,134 s/imagen | 0,181 s/imagen |

Por región (Corrida 7): TORAX 89,37 % (n=743), ABDOMEN 74,4 % (n=125, la región que más confunde),
CERVICAL 89,1 %, CRÁNEO 96,3 %, EXTREMIDADES 97,2 %, PELVIS 98,3 %. Con confianza ≥ 0,90 el modelo
responde el 81,6 % de los casos y acierta el 95,3 % de esos.

**Lectura**: el fine-tuning completo es la mejor de las tres variantes nuevas (Corridas 5, 6 y 7) y
vuelve al nivel de la Corrida 4, pero **no la supera**: 91,31 % contra 91,45 % de balanced_accuracy,
con intervalos que se solapan casi por completo. Frente a la Corrida 6 (la misma partición) sube
0,8 puntos de balanced_accuracy y 1,1 de ROC-AUC, también dentro del margen de error. Descongelar
más capas no cambió el resultado de forma significativa y no justifica por sí solo cambiar el
checkpoint oficial.

**Conclusión**: con los datos y el backbone actuales la Etapa 0 se estabiliza en 90,5 a 91,5 % de
balanced_accuracy sin importar cuánto se descongele (cuatro variantes probadas: 4, 5, 6 y 7).
**No se promovió a producción**: sigue siendo la Corrida 4 el checkpoint oficial
(`models/etapa0_region.pt`). El checkpoint se conserva en `models/etapa0_region_c7_finetune_completo.pt`
(más sus índices de validación). Recomendación: dejar de iterar sobre la Etapa 0 (supera el umbral
de promoción de 0,90 y el límite parece estar en los datos, no en la arquitectura) y priorizar la
Etapa 1 y el etiquetado. Queda sin probar solo una variante: la misma corrida con más épocas, porque
la mejor época fue la última.

**Duración real**: unos 96 minutos en Colab (T4), entre las 11:09 (inicio del entrenamiento) y las
12:45 (copia a Drive) según los timestamps del notebook; más que la Corrida 6 (~53 min) porque
entrena todas las capas.

---

## Corrida 8 — 2026-11-20 — fine-tuning completo, 30 épocas, entrenador rápido en Colab (GPU L4)

**Contexto**: la Corrida 7 tuvo su mejor época en la última (15 de 15), así que no se sabía si ya se había
estabilizado. Esta corrida repite la misma configuración con **30 épocas**. Se usó el nuevo entrenador
`scripts/entrenar_rapido_colab.py` (imágenes procesadas una vez y guardadas en la GPU, precisión mixta bf16,
punto de control por época en Drive) en una **GPU L4**; la partición es la misma de la Corrida 7
(6369 entrenamiento / 1646 validación, 0 grupos de paciente compartidos), así que la comparación con la 7 es exacta.
La única salvedad: precisión mixta (bf16) en vez de fp32, que cambia levemente la numérica respecto de las corridas anteriores.

**Config**: mismo `--unfreeze-layers` completo, `--batch-size 8`, `--lr 1e-4`, `--backbone-lr-factor 0.1`, semilla 42,
sin augmentación, sin scheduler, etiquetas originales; `--epochs 30`.

**Velocidad**: 92 s por época (69 imágenes/s), 30 épocas en ~47 minutos (la primera época tardó 138 s por la
puesta en marcha). La Corrida 7 en la T4 tardó ~6,4 minutos por época: unas **4 veces más rápido por época**.
No se separó cuánto aporta la GPU más potente y cuánto el entrenador nuevo.

**Resultado por época** (`val_balanced_acc`, etiquetas originales): subió hasta la época ~16 (90,67 %) y desde ahí
**se queda en una meseta** entre 89,1 % y 91,4 % (media de las épocas 16 a 30: 90,62 %). Mejor época: la **28**
(91,36 %), pero la diferencia con las vecinas es ruido, no una mejora. La pérdida de validación tuvo su mínimo en la
época 19 (0,413) y después sube hasta ~0,49 mientras la pérdida de entrenamiento baja a 0,13: el modelo empieza a
sobreajustar aunque la accuracy no empeore.

**Resultado final** (evaluación completa con bootstrap, IC95, 1646 imágenes de validación —
`docs/privado/evaluacion/corrida8/eval_etapa0.json`):

| Métrica | Corrida 4 | Corrida 6 | Corrida 7 (15 ép.) | Corrida 8 (30 ép.) |
|---|---|---|---|---|
| n validación | 1601 | 1646 | 1646 | 1646 |
| accuracy | 91,57 % | 90,77 % | 91,49 % | 91,80 % |
| **balanced_accuracy** | 91,45 % [90,08–92,79] | 90,50 % [89,00–91,90] | 91,31 % [89,84–92,58] | **91,38 % [89,96–92,79]** |
| f1_macro | 91,53 % | 90,64 % | 91,39 % | 91,65 % |
| roc_auc | 94,47 % | 93,07 % | 94,21 % [92,71–95,61] | 94,62 % [93,25–95,95] |
| sensibilidad TORAX | 89,31 % | 87,75 % | 89,37 % | 87,08 % |
| especificidad NO_TORAX | 93,59 % | 93,24 % | 93,24 % | 95,68 % |
| calibración (ECE) | 3,6 % | 3,5 % | 3,5 % | **4,7 %** (peor) |
| acierto felino | 86,80 % | 89,57 % | 88,26 % | 88,26 % |
| acierto canino | 91,94 % | 90,76 % | 91,91 % | 92,27 % |
| con confianza ≥ 0,90 | 73,6 % de los casos, 96,1 % de acierto | 79,0 %, 94,5 % | 81,6 %, 95,3 % | 87,0 %, 95,5 % |

Por región (Corrida 8): TORAX 87,1 % (sensibilidad, 79 → 96 errores), ABDOMEN 84,8 % (antes 74,4 %), CERVICAL 94,1 %
(antes 89,1 %), CRÁNEO 98,2 %, EXTREMIDADES 96,8 %, PELVIS 99,0 %. El modelo cambió de equilibrio: acierta más lo que
no es tórax y deja pasar más tórax como "no tórax".

**Con las etiquetas de hombro corregidas** (las placas de hombro que el equipo registra con código `CHEST` pasan a
NO_TORAX; solo para medir, sobre las mismas predicciones): Corrida 8 **92,23 %** y Corrida 7 **92,50 %**. Es decir,
corrigiendo el ruido de etiquetas las dos corridas suben alrededor de un punto y siguen empatadas. Mejor umbral de
decisión: 0,44 para la 8 (91,65 %) y 0,68 para la 7 (91,55 %).

**Lectura**: duplicar las épocas **no cambió el resultado**: 91,38 % contra 91,31 % de balanced_accuracy, con
intervalos que se solapan casi por completo. El valor "mejor época" sobreestima un poco: la media de las últimas 15
épocas es 90,6 %. La calibración empeoró (más seguridad de la que corresponde) y la sensibilidad del tórax bajó,
ambas señales de sobreajuste, coherentes con la pérdida de validación que sube.

**Conclusión**: la meseta de ~91 % de la Etapa 0 se confirma con una quinta variante (profundidad del
fine-tuning y número de épocas ya no la mueven). **No se promovió a producción**: sigue siendo la Corrida 4 el
checkpoint oficial (`models/etapa0_region.pt`); el de esta corrida queda en
`models/etapa0_region_c8_finetune_completo_30ep.pt`. Lo que sí quedó claro es que (1) el entrenador nuevo permite
iterar rápido (47 minutos por corrida de 30 épocas) y (2) el límite está en las etiquetas, no en el modelo: ver
el hallazgo sobre las placas de hombro y columna torácica con código `CHEST`.

---

## Medición con las etiquetas de hombro corregidas (Corridas 4 a 8) — 2026-11-20

**Por qué**: el equipo registra con código `CHEST` también los estudios de hombro y de columna torácica. De las
3860 imágenes con ese código, 119 son de **hombro** (3,1 %) y 459 de **columna torácica** (11,9 %). El modelo rechaza
bien el hombro (dice "tórax" en el 22,6 % de los casos), así que muchos de sus "errores" eran etiquetas mal puestas.
La columna torácica se deja como está: es anatómicamente ambigua (el modelo la llama tórax en el 86 % de los casos)
y forzarla a "no tórax" empeora la métrica; queda como decisión pendiente con la radióloga.

**Qué se midió**: las mismas predicciones guardadas de cada corrida (sin reentrenar), con las placas de hombro
etiquetadas como tórax pasadas a NO_TORAX. Umbral 0,5.

| Corrida | n validación | hombro en validación | balanced_accuracy originales | **balanced_accuracy corregida** |
|---|---|---|---|---|
| 4 (parcial, denseblock4) | 1601 | 19 | 91,45 % | **92,04 %** (+0,6) |
| 5 (+ augmentación) | 1601 | 19 | 90,83 % | **91,68 %** (+0,8) |
| 6 (+ denseblock3) | 1646 | 31 | 90,50 % | **91,90 %** (+1,4) |
| 7 (todo el backbone, 15 ép.) | 1646 | 31 | 91,31 % | **92,50 %** (+1,2) |
| 8 (todo el backbone, 30 ép.) | 1646 | 31 | 91,38 % | **92,23 %** (+0,9) |

**Lectura**: la corrección sube la métrica entre 0,6 y 1,4 puntos en todas las corridas, y **no cambia el orden** ni
la conclusión: las cinco variantes siguen dentro de un margen de error de ±1,4 puntos. Ojo con la cantidad de casos:
la validación tiene solo 19 a 31 placas de hombro, así que el efecto de entrenar con la etiqueta corregida no se puede
medir con este conjunto; la corrección se justifica como arreglo de datos, no como experimento.

**Decisión de proceso (2026-11-20)**: de acá en adelante todas las corridas informan `val_balanced_acc` (etiquetas
originales, comparable con el historial) **y** `val_balanced_acc_corr` (hombro corregido), y el entrenador rápido
(`scripts/entrenar_rapido_colab.py`) entrena por defecto con la etiqueta de hombro corregida
(`--etiquetas-entrenamiento hombro`; con `originales` reproduce las Corridas 4 a 8). Además, `--seed-particion`
(42 por defecto) separa la semilla de la partición de la del entrenamiento: así se puede repetir una corrida con
otra semilla sin cambiar el conjunto de validación, que es lo que hace falta para medir el ruido entre corridas.

---

## Corrida 8b — 2026-11-20 — la Corrida 8 repetida con otra semilla (ruido entre corridas)

**Contexto**: para saber cuánto de las diferencias entre corridas es ruido, se repitió la Corrida 8 **sin cambiar
nada salvo la semilla del entrenamiento** (43 en vez de 42): misma configuración (todo el backbone, 30 épocas,
sin augmentación, etiquetas originales), misma GPU (L4), mismo entrenador (`scripts/entrenar_rapido_colab.py`) y
**la misma partición** (semilla de partición 42: 6369 entrenamiento / 1646 validación, 0 grupos compartidos). Lo único
que cambia es la inicialización de la capa final y el orden de los lotes. Duración: ~47 minutos.

**Resultado final** (evaluación completa, IC95, 1646 imágenes —
`docs/privado/evaluacion/corrida8b_semilla43/eval_etapa0.json`):

| Métrica | Corrida 8 (semilla 42) | Corrida 8b (semilla 43) | Diferencia |
|---|---|---|---|
| balanced_accuracy | 91,38 % [89,96–92,79] | **91,97 % [90,53–93,22]** | 0,59 |
| balanced_accuracy con el hombro corregido | 92,23 % | **92,86 %** | 0,63 |
| accuracy | 91,80 % | 92,28 % | 0,48 |
| roc_auc | 94,62 % | 94,24 % | −0,38 |
| sensibilidad TORAX | 87,08 % | 88,69 % | 1,61 |
| especificidad NO_TORAX | 95,68 % | 95,24 % | −0,44 |
| calibración (ECE) | 4,7 % | 3,6 % | −1,1 |
| acierto felino / canino | 88,26 % / 92,27 % | 87,39 % / 92,92 % | |
| mejor época (según el log) | 28 | 25 | |
| media de las épocas 16 a 30 | 90,62 % | 91,10 % | 0,48 |

**Lo que mide el ruido**:
- Entre las dos semillas, la métrica final difiere en **~0,6 puntos** (dentro de los intervalos de confianza de
  ±1,4), y época por época en **0,8 puntos de promedio con picos de 2,3**.
- Las dos semillas dan una predicción distinta en **54 de 1646 imágenes (3,3 %)**. Los errores son 135 y 127, de los
  cuales **104 son comunes**: más del 75 % de los errores se repiten con cualquier semilla. Son errores
  "estructurales" (etiquetas ambiguas o ruidosas, estudios de tórax y abdomen en una sola placa), no azar del
  entrenamiento.

**Conclusión**: **diferencias menores a ~1 punto entre corridas no se pueden interpretar**: están al nivel del ruido
de cambiar la semilla. Eso incluye todo lo comparado hasta acá: las Corridas 4 a 8 (91,3 % a 91,5 %, y 92,0 % a
92,9 % con el hombro corregido) son indistinguibles entre sí. La mejor semilla (91,97 %) es la más alta de todas las
corridas, pero es la misma configuración que dio 91,38 %: es suerte, no una mejora. Cualquier mejora futura
(augmentación, etiquetas corregidas) solo se puede afirmar si supera ~1 punto de forma sostenida o se repite en
varias semillas. Conviene reportar siempre la media de las últimas épocas, no el máximo. **No se promovió nada**;
sigue siendo la Corrida 4 el modelo oficial. Queda pendiente la Corrida 9 (reentrenar con el hombro corregido) para medir
si cambia algo.

---

## Corrida 9 — 2026-11-20 — entrenar con el hombro corregido (dos semillas)

**Configuración**: igual que la Corrida 7 (todo el backbone, 15 épocas, sin augmentación, lr 1e-4, L4 bf16, ~23 min por semilla) con **una sola diferencia**: las placas de hombro que el equipo registra con código CHEST se entrenan como NO_TORAX (`--etiquetas-entrenamiento hombro`). Misma partición por paciente (semilla de partición 42, 1646 imágenes de validación, 0 grupos compartidos). Semillas de entrenamiento 42 y 43. El log imprime «hombro etiquetado torax: 113» en este modo también: ese número cuenta las etiquetas **originales**, no indica que la corrección esté apagada.

**Resultados**:

| | Semilla 42 (solo log) | Semilla 43 (evaluación completa) |
|---|---|---|
| mejor época | 15 | 14 |
| balanced accuracy, etiquetas originales | 90,83 % | 90,91 % [89,44–92,24] |
| balanced accuracy, hombro corregido | 92,72 % | 92,94 % |
| ROC-AUC | 93,50 % | 93,56 % |
| sensibilidad TORAX / especificidad NO_TORAX | — | 86,14 % / 95,68 % |

Del modelo de la semilla 42 solo se conserva el log: no se descargó su `.pt` (la carpeta de Drive que llegó es la de la semilla 43), así que no tiene evaluación completa.

**Lectura**:
- La corrección **sí hace lo que se esperaba en el hombro**: de las 31 placas de hombro de la validación, el modelo de la Corrida 9 predice las 31 como NO_TORAX; la Corrida 8b (etiquetas originales) acertaba 22 (9 imágenes, ~0,5 % de la validación).
- Esa mejora **no se traduce en una mejora global**: con el hombro corregido, 92,94 % (C9, semilla 43) contra 92,71 % (C8b, semilla 43, mismo cálculo) y 92,72 % de la semilla 42. La diferencia, ~0,2 puntos, es menor que el ruido entre semillas (~0,6, ver Corrida 8b). Con las etiquetas originales rinde menos (90,91 % contra 91,97 %), como corresponde: ahora clasifica bien placas que esa métrica da por mal etiquetadas.
- Las dos corridas difieren en 57 de 1646 predicciones; 106 de los 141 errores de la Corrida 9 coinciden con los de la 8b: los errores restantes son estructurales, no del hombro.
- La sensibilidad del tórax bajó (86,1 % contra 88,7 %); es una sola semilla, no es concluyente.

**Conclusión**: corregir el hombro en el entrenamiento es correcto y no hace daño, pero **no mueve la meseta de ~91–92 %**. No se promueve nada; el modelo oficial sigue siendo el de la Corrida 4. Lo que queda por decidir es la columna torácica (445 imágenes entrenadas como tórax), que pesa 4 veces más que el hombro y sigue sin criterio con la radióloga.

---

## Etapa 1 exploratoria (sano / no sano) — 2026-11-21 — resultado: señal débil, no utilizable

**Qué es**: primer intento de la Etapa 1 con lo ya diagnosticado: 746 imágenes, 270 estudios, 237 pacientes, 60,5 % no sanos (`docs/privado/etiquetas/cruce_dataset/estudios_unidos.csv`; `sano=True` se interpreta como sano, **a confirmar con las fichas**). Colab L4 (`scripts/etapa1_colab.py`, `notebooks/colab/colab_etapa1_exploratoria.ipynb`), ~30 min en total. Validación cruzada de 5 pliegues **agrupada por paciente**, 3 repeticiones; métrica **por estudio** (promedio de sus placas), IC95 por bootstrap de pacientes. Sin elegir época ni umbral con la validación. No es un resultado clínico: es una medición de si hay señal.

**Resultados** (AUC por estudio, media de 3 repeticiones; balanced accuracy entre paréntesis):

| Enfoque | Desde TorchXRayVision | Desde la Etapa 0 |
|---|---|---|
| Sonda lineal (embeddings congelados) | 0,587 (0,56) — IC95 0,52–0,66 | 0,634 (0,59) — IC95 0,57–0,71 |
| Fine-tuning parcial (`denseblock4` + `norm5`, 12 épocas) | 0,625 ± 0,015 (0,59) — IC95 0,55–0,70 | 0,629 ± 0,014 (0,59) — IC95 0,56–0,71 |

Otros datos: solo ALTA (173 estudios) 0,62 con ambas sondas; solo caninos 0,59 (xrv) y 0,65 (Etapa 0). **Control con etiquetas barajadas por paciente**: AUC 0,44 (xrv) y 0,50 (Etapa 0), es decir, ~0,5 como debe ser, así que el procedimiento no se está engañando solo. La sensibilidad y especificidad por estudio oscilan entre 0,46 y 0,72 según la repetición.

**Lectura**:
- Hay señal **estadísticamente distinta de 0,5** (los límites inferiores de los IC95 quedan entre 0,52 y 0,57), pero es **débil: AUC ≈ 0,60–0,65 y balanced accuracy ≈ 0,59**, lejos de ser un clasificador usable. La meta del proyecto (AUC > 0,85) es un objetivo, y esto está muy por debajo.
- Los cuatro enfoques son **indistinguibles entre sí** (diferencias de 0,05 con IC95 de ±0,07): ni partir de la Etapa 0 ni afinar el backbone ayudan de forma demostrable. El cuello de botella no es el método, es la cantidad y calidad de las etiquetas.
- Explicaciones posibles, sin separar todavía: (a) lo que distingue sano de no sano (patrón bronquial, cardiomegalia, efusión) es sutil y los modelos preentrenados en tórax humano no lo capturan con 237 pacientes; (b) la etiqueta es ruidosa: «s/p», «control» y «patrón bronquial» (frecuente y a menudo leve en perros) mezclan casos clínicamente distintos, y cada placa hereda el veredicto del estudio.
- Qué decir en el documento: la Etapa 1 se evaluó de forma exploratoria con validación por paciente y dio señal débil (AUC ≈ 0,63, IC95 ≈ 0,56–0,71); **no se promueve ni se integra al MVP**; la mejora depende de más anotación clínica, no de más cómputo.

**Análisis por tipo de hallazgo** (resultados guardados en `resultados_etapa1/`, `oof_*.npy`; ensamble de los 6 conjuntos de predicciones fuera de muestra, AUC por estudio de cada tipo contra los estudios sanos; AUC global del ensamble 0,641). Los hallazgos **groseros** se separan moderadamente y los **sutiles** no:

| Hallazgo (estudios) | AUC contra sanos |
|---|---|
| alveolar / broncoalveolar (13) | 0,79 |
| hernia diafragmática (5) | 0,77 |
| efusión pleural (22) | 0,75 |
| cardiomegalia (12) | 0,67 |
| metástasis (21) | 0,67 |
| colapso traqueal (7) | 0,57 |
| patrón vascular (12) | 0,56 |
| patrón bronquial (35) | 0,56 |

Los n son chicos (los IC95 de cada fila son anchos; es orientativo, sin intervalos calculados). Lo que sí muestra es que el patrón **bronquial**, el hallazgo más frecuente (35 de 164 estudios no sanos), queda al nivel del azar, y eso arrastra la AUC global hacia abajo. Esto apoya la explicación (a)/(b): la señal existe para lo evidente y no para lo sutil o ambiguo. La Etapa 1 como «sano / no sano» general no se sostiene con este dato; una versión acotada a hallazgos groseros podría, pero eso es una decisión de alcance con la radióloga, no un resultado.

## Etapa 1 exploratoria — repetición con etiquetas ampliadas — 2026-11-22 — misma conclusión: señal débil

Misma metodología que la sección anterior (validación cruzada de 5 pliegues agrupada por paciente, 3 repeticiones, sonda lineal y fine-tuning parcial `denseblock4`+`norm5` de 12 épocas, desde TorchXRayVision y desde la Etapa 0; métricas por estudio, IC95 por bootstrap de pacientes). Cambia solo el dato: se reconocieron las abreviaturas «p. bronquial», «p. alveolar», etc. del normalizador, y el conjunto pasó de 270 a **334 estudios** (932 imágenes, 287 pacientes; 107 sanos y 227 no sanos, 68,2 % no sanos). Corrida en Colab (L4, unos 48 s por pliegue). Evidencia: `resultados_etapa1_v2/` (log con `932 imagenes | 334 estudios | 287 pacientes`). Una corrida anterior con el mismo nombre de carpeta usó por error el CSV viejo y se descartó.

| Método (por estudio, n=334) | AUC | IC95 (bootstrap de pacientes) | Balanced acc. |
|---|---|---|---|
| Sonda lineal, init TorchXRayVision | 0,590 | 0,53–0,66 | 0,556 |
| Sonda lineal, init Etapa 0 | 0,615 | 0,56–0,69 | 0,588 |
| Fine-tuning, init TorchXRayVision (3 sem.) | 0,592 ± 0,017 | 0,53–0,67 | 0,574 |
| Fine-tuning, init Etapa 0 (3 sem.) | 0,605 ± 0,019 | 0,55–0,69 | 0,582 |
| Conjunto de las 6 predicciones fuera de pliegue | 0,613 | — | — |
| Solo calidad ALTA (222 estudios), sonda | 0,63 (xrv) / 0,67 (Etapa 0) | — | 0,60 / 0,61 |
| **Control con etiquetas barajadas** | 0,494 (xrv) / 0,529 (Etapa 0) | — | 0,50 |

Comparación con la corrida de 270 estudios (AUC 0,59–0,63): **no hay mejora interpretable**. Las diferencias entre métodos (≤ 0,025) están dentro del ruido entre semillas y los IC95 se solapan por completo; el límite inferior sigue cerca de 0,53–0,56. El control barajado da ≈ 0,5, así que el experimento no tiene fugas evidentes. Agregar 64 estudios no movió el resultado, y la sonda ya iguala al fine-tuning, que cuesta más.

AUC por hallazgo del conjunto de las 6 predicciones (estudios con ese hallazgo contra sanos; los n chicos hacen estos valores orientativos, sin intervalos):

| Hallazgo (estudios) | AUC |
|---|---|
| patrón intersticial (5) | 0,83 |
| hernia diafragmática (5) | 0,79 |
| efusión pleural (23) | 0,71 |
| patrón alveolar (32) | 0,70 |
| hallazgo no torácico (8) | 0,68 |
| cardiomegalia (12) | 0,66 |
| masa / nódulo / metástasis (61) | 0,62 |
| neumotórax (11) | 0,60 |
| patrón vascular (27) | 0,58 |
| patrón bronquial (59) | 0,55 |
| tráquea (7) | 0,52 |

**Lectura.** Se repite el patrón: lo grueso (efusión, alveolar, hernia) se detecta algo mejor; lo más frecuente (bronquial, 59 estudios) queda casi al azar. Con 107 sanos el cuello de botella sigue siendo la clase sana y su definición («sin alteraciones» / «control» tomado como sano, pendiente de confirmar con la radióloga). **Conclusión: la Etapa 1 se presenta como resultado exploratorio con señal débil (AUC ≈ 0,6), no utilizable clínicamente y fuera del MVP.** Hacerla útil requiere más estudios sanos confirmados y anotación clínica, no más cómputo.
