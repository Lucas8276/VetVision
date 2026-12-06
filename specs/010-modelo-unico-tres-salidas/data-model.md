# Modelo de datos: Modelo único con tres salidas

**Fecha**: 2026-12-06 | **Spec**: [spec.md](spec.md) | **Decisiones**: [research.md](research.md)

Ningún archivo de esta lista contiene nombres ni IDs reales de pacientes en el **registro** de MLflow: solo
conteos y huellas. Los manifiestos viven en Drive o en la máquina local, fuera del repositorio.

## Placa (una fila del manifiesto)

Archivo `manifiesto_<dataset>.csv`, ignorado por git. Una fila por placa usable.

| Campo | Tipo | Regla |
|---|---|---|
| `archivo` | texto | nombre base de la imagen (en VetXRay, el de la planilla pública; en la UNNE, el número de estudio del equipo ya presente en la copia anonimizada) |
| `dataset` | `unne` \| `vetxray` | |
| `fuente` | `unne` \| `vx_fuji` \| `vx_carestream8` | `vx_carestream12` se cuenta y se excluye |
| `especie` | `perro` | gatos y sin dato quedan fuera (FR-007) |
| `grupo` | hash de 16 caracteres | paciente (`grupo_paciente` en la UNNE; el agrupamiento por paciente de la planilla en VetXRay) |
| `rol` | `entrenamiento` \| `ajuste` \| `validacion` | un grupo tiene un solo rol (SC-010) |
| `y_region` | 0 / 1 / vacío | vacío = sin etiqueta de región (máscara). UNNE: etiqueta de los metadatos; VetXRay: 1 solo para el conjunto de las 2.500 |
| `y_triaje` | 0 / 1 / vacío | solo VetXRay. Las etiquetas de la UNNE **no** están en este archivo (FR-027) |
| `y_hallazgo_*` | 0 / 1 / vacío | 6 columnas, solo VetXRay |
| `proyeccion` | `LL` \| `DV` \| `VD` \| `otra` | |
| `en_mezcla` | 0 / 1 | pertenece a las 2.500 de VetXRay |

Las **máscaras** son derivadas: una cabeza recibe la placa si su etiqueta no está vacía. Validaciones: un
`rol` por `grupo`; `en_mezcla = 1` solo si `dataset = vetxray`, `rol = entrenamiento` y `y_region = 1`;
ninguna fila con `dataset = unne` tiene `y_triaje` ni `y_hallazgo_*`.

## Partición

Resultado de `particion_tres_vias(manifiesto)`: la asignación de `rol` por grupo.

| Dato | Detalle |
|---|---|
| `huella_validacion`, `huella_ajuste`, `huella_entrenamiento` | `huella_pares([(grupo, rol)])` por dataset |
| `grupos_compartidos` | debe ser 0 en cada par de roles |
| Semillas | UNNE `42` (heredada de la Corrida 4); ajuste `7`; VetXRay pliegue de validación `0` |

## Corrida (en MLflow)

Una por etapa (D2), en su experimento. Las 8 etiquetas obligatorias de la spec 009 no cambian. Se agregan
etiquetas **opcionales** (contrato: [contracts/registro-unico.yaml](contracts/registro-unico.yaml)).

| Etiqueta opcional | Valores | Para qué |
|---|---|---|
| `alternativa` | `a`, `b`, `c`, `mezclada`, `linea_base` | a qué alternativa de la spec pertenece |
| `cabezas` | `0`, `1`, `2`, `1+2`, `0+1+2` | qué salidas entrenó |
| `modelo_unico` | hash de 12 caracteres | une las tres corridas de un mismo entrenamiento |
| `variante_imagen` | `jpg454`, `png16` | FR-025 |
| `procesamiento` | `sin_igualar`, `ig1`, … | FR-018 |
| `receta` | `completa`, `parcial` | |
| `ponderacion` | `igual`, `equilibrada`, `no_aplica` | FR-003 |
| `especie` | `perro` | FR-007 |
| `huella_ajuste`, `huella_validacion` | hash de 12 caracteres | FR-005, FR-023 |
| `regla_decision` | `v1` | D13 |
| `arbol_sucio` | `si`, `no` | código sin commitear |
| `rol`, `promovible` | `retador` / `si`, `no` | versiones de modelo (FR-030) |

Métricas (nombres validados por `_nombre_valido`):

- Por época: `train_loss`, `train_loss_region`, `train_loss_triaje`, `train_loss_hallazgos`, `ajuste_region`,
  `ajuste_aceptacion_vx`, `ajuste_auc_triaje`, `ajuste_auc_macro_hallazgos`, `puntaje_ajuste`.
- Finales de la **Etapa 0**: `n`, `auc`, `val_balanced_acc`, `val_sensibilidad`, `val_especificidad`, `val_ece`,
  `aceptacion_vx_fuji`, `aceptacion_vx_carestream`, `mediana_confianza_<fuente>`, `frac_conf_090_<fuente>`,
  `frac_conf_070_<fuente>`, `mejor_epoca`.
- Finales de la **Etapa 1**: `n`, `auc`, `auc_ic95_inf`, `auc_ic95_sup`, `auc_vx_fuji`, `auc_vx_carestream`,
  `auc_unne_externa` (exploratoria).
- Finales de la **Etapa 2**: `n`, `auc` (macro), `auc/<hallazgo>` y `auc_ic95_inf/<hallazgo>` para los 6.
- Prueba de fuente: `fuente_ba_embeddings`, `fuente_ba_estadisticas` (una corrida propia de medición, etapa 0,
  `alternativa=prueba_fuente`).

Estados: `incompleta` → `terminada` / `fallida` (spec 009). Una corrida `fallida` nunca se promedia ni se oculta.

## Grupo de semillas

Corridas de una misma etapa que difieren solo en la semilla. El cálculo de `grupo_semillas` pasa a incluir
`variante_imagen`, `procesamiento`, `receta`, `ponderacion`, `cabezas`, `alternativa` y los parámetros nuevos.
Un grupo con huellas de partición distintas no se promedia (ya vigente). La **línea base** de una etapa es el
grupo `alternativa=linea_base` con 3 semillas terminadas.

## Versión de modelo (Model Registry)

Nombre registrado (`vetvision-etapa0`, `vetvision-etapa1`, `vetvision-etapa2`, `vetvision-unico`), versión,
corrida de origen (`corrida_origen`), `huella_validacion`, `variante_imagen`, `procesamiento`, `rol=retador`,
`promovible`, firma (D14) y a lo sumo un alias (`champion` o `challenger`). Vive en el experimento
`vetvision-modelos`. Transiciones: *retador* → (compuertas) → `promovible=si|no` → *champion* solo por orden
humana.

## Prueba de fuente

| Campo | Detalle |
|---|---|
| `condicion` | `sin_igualar`, `ig1`, `ig1+variaciones` |
| `sonda` | `embeddings` (decide), `estadisticas` (informativa) |
| `balanced_accuracy` | UNNE contra VetXRay; y por pares UNNE-Fuji, UNNE-Carestream |
| `n_por_fuente`, `n_pacientes` | conteos |
| `veredicto` | `suficiente` si `embeddings` ≤ 0,70 y baja ≥ 0,10 frente a `sin_igualar`; si no, `insuficiente` |

## Veredicto de decisión

Fila generada por `src/decision.py` desde el registro: alternativa, por etapa la media ± desvío de la métrica,
la línea base, «peor / igual / mejor» según D13, compuertas, tamaño del modelo, `regla_decision` y las corridas
citadas (el 100 % de las cifras se rastrea a una corrida, SC-003).
