# Arquitectura de VetVision AI

> Estado al 2026-11-24. Describe lo que existe en el repositorio, no lo deseado. Lo previsto va marcado
> como **previsto**. Sin datos de pacientes (repositorio público). Cifras de modelos: ver
> `docs/MEMORIA.md` y `ENTRENAMIENTOS.md`; las de Etapa 1 y 2 están en `docs/ICEBOX.md` y en el documento de entrega.

## 1. Visión general

VetVision AI ayuda a interpretar radiografías de perros y gatos. Es una **cascada** de tres modelos y
un MVP web que la sirve, más una capa de verificación (harness) y agentes de apoyo al desarrollo.

```mermaid
flowchart LR
    subgraph Datos
      A[".ddo / .hq (equipo FCR PRIMA, UNNE)"] --> B["src/ddo_parser.py + limpiar_datos_fcr.py"]
      B --> C["jpg + png 16 bit + .txt metadata"]
      V["VetXRay (Zenodo, CC BY 4.0)"] --> W["scripts/vetxray_*.py (conversión + partición por paciente)"]
    end
    C --> E0["Etapa 0: TORAX / NO_TORAX"]
    W --> E1["Etapa 1: sano / no sano"]
    C -.-> E1
    E1 --> E2["Etapa 2: hallazgos multi-etiqueta (demostración)"]
    E0 --> ONNX["export ONNX"]
    E1 --> ONNX
    ONNX --> APP["MVP: FastAPI + ONNX Runtime + SQLite"]
    APP --> VET["Veterinario valida, corrige o descarta"]
```

| Etapa | Estado | Datos de entrenamiento | Modelo |
|---|---|---|---|
| 0 puerta de región | **implementada**, en el MVP | solo UNNE (VetXRay es solo tórax, no tiene negativos) | DenseNet-121 (TorchXRayVision), ajuste parcial |
| 1 sano / no sano | **medida**, en el MVP como demostración técnica (niveles de confianza sin calibrar) | VetXRay principal (AUC 0,81 por imagen); UNNE como línea base y comparación (AUC por estudio 0,57 a 0,60) | misma arquitectura; receta base (ajuste parcial, 12 épocas) |
| 2 hallazgos | **primera medición**, en el MVP como demostración técnica (umbral 0,9, sin calibrar) | VetXRay (8 hallazgos con al menos 100 placas positivas; AUC medio 0,79); sin medición con la UNNE | misma receta que la Etapa 1, inicializada desde TorchXRayVision (desde la Etapa 1 por pliegue queda como trabajo futuro) |

## 2. Capas del repositorio

| Capa | Dónde | Qué hace |
|---|---|---|
| Extracción | `src/ddo_parser.py`, `limpiar_datos_fcr.py`, `src/parser_fcr.py` | Lee el binario `.ddo` propietario (ingeniería inversa en `formato_ddo_hq_FCR_PRIMA.md`), decodifica `.hq` (JPEG-Lossless) a PNG de 16 bits, genera y lee el `.txt` de metadata. Clasifica archivos en CONSERVAR / SOBRANTE / REVISAR. |
| Datos de entrenamiento | `src/dataset.py`, `src/preprocessing.py`, `src/particion.py`, `src/diagnosticos.py` | Dataset de Etapa 0 (región → TORAX/NO_TORAX), normalización (CLAHE + 512 px, 1 canal), partición por paciente, normalizador de diagnósticos a etiquetas. |
| Modelo | `src/model.py`, `src/train.py`, `src/evaluate.py`, `src/export_onnx.py` | DenseNet-121 de 1 canal, congelado o con ajuste parcial (`--unfreeze-layers`, LR del backbone 0,1× el de la cabeza); guarda el mejor checkpoint por `val_balanced_acc`; evaluación y umbral de promoción (0,90); exportación ONNX (opset 18, el del spec). |
| Etapa 1 / VetXRay | `scripts/vetxray_particion.py`, `vetxray_etapa1.py`, `vetxray_a_unne.py`, `etapa1_comparacion.py`, `vetxray_variantes.py` | Partición por paciente (con IDs combinados como `11/760`), validación cruzada de 5 folds con tres brazos (sonda lineal, parcial, completo), medición cruzada VetXRay→UNNE, comparación con el mismo protocolo en ambos conjuntos, y variantes con regla de aceptación fija. |
| MVP web | `app/` (`api.py`, `modelos_ia.py`, `almacen.py`, `validacion.py`, `config.py`, `errores.py`, `static/`) | API FastAPI con contrato OpenAPI, inferencia con ONNX Runtime, persistencia en SQLite. Un solo proceso: `python -m app`. |
| Verificación | `harness/`, `tests/`, `.githooks/`, `.github/workflows/verificar.yml` | Ver sección 4. |
| Especificaciones | `specs/` | Contratos YAML (`data-contract`, `model-tensor`, `ground-truth-annotation`) y specs por funcionalidad (001 a 008). Spec primero: si el código no coincide con el spec, el código está mal. |

### MVP: endpoints

`GET /api/salud` · `POST /api/estudios` · `GET /api/estudios` · `GET /api/estudios/{codigo}` ·
`GET /api/estudios/{codigo}/imagen` · `POST /api/estudios/{codigo}/hallazgos` ·
`PATCH /api/estudios/{codigo}/hallazgos/{id}` · `POST /api/estudios/{codigo}/cerrar`.

Flujo: el archivo se valida por contenido, corre la puerta de región (si no es tórax, **avisa y no
bloquea**), se muestra el borrador con confianza y descargo, y el informe solo se cierra cuando el
veterinario resolvió cada hallazgo. Un test comprueba la paridad ONNX ↔ PyTorch.

## 3. Entrenamiento: herramientas y entornos

| Herramienta | Uso |
|---|---|
| PyTorch + TorchXRayVision | Backbone DenseNet-121 preentrenado en tórax humano (pesos `all`); normalización `xrv.utils.normalize`. |
| scikit-learn | Regresión logística sobre embeddings congelados (sonda lineal), `StratifiedGroupKFold` para folds por paciente, métricas. |
| MLflow (`mlflow.db`) | Parámetros y métricas de las corridas locales. Sin registro de modelos central. |
| DVC | Inicializado, **sin remoto**: hoy no versiona datos ni modelos. |
| ONNX / ONNX Runtime | Separa entrenamiento de inferencia; opset 18; la Etapa 1 se exporta con `python -m src.export_onnx --etapa 1` (2 logits SANO/NO_SANO) y la Etapa 2 con `--etapa 2` (un logit por hallazgo, sigmoide en la aplicación). |
| Google Colab | Corridas con GPU (L4 o T4, bf16 en L4/A100, fp16 en T4) lanzadas como proceso en segundo plano, **reanudables por fold** con archivos en Drive. Notebooks en `notebooks/colab/`. |
| Máquina local | Sin GPU CUDA: CPU (unos 0,18 s por imagen en inferencia por lotes); sirve para desarrollo, tests y el MVP. |

Convenciones de entrenamiento que protegen la validez de las métricas:
- Partición **por paciente**, nunca por imagen (la fuga por imagen inflaba la métrica en la Corrida 3).
- Folds fijos (semilla fija) para comparar UNNE y VetXRay con el mismo protocolo.
- Las etiquetas de VetXRay se verifican antes de usarse: `TAG == exclude` significa placa sin
  anotación de lesiones, no «no sano» (error propio de 2026-11-24 que invalidó cifras previas).
- Regla de aceptación de variantes fijada de antemano: AUC media por fold +0,01 y mejora en al menos
  4 de 5 folds.
- Todo entrenamiento debe ser reanudable (cortes de energía posibles).

Datos: **nunca entran a git** (`.gitignore` + DVC); la anonimización aún no está implementada y
**bloquea el uso de la nube**.

## 4. Harness y verificación

`python -m harness` corre tres verificadores y devuelve 0 (ok), 1 (falla) o 2 (error interno, nunca
se interpreta como «pasó»):

| Subcomando | Qué verifica |
|---|---|
| `contratos` | Los campos de `specs/*.spec.yaml` contra el código real (ej. detectó opset 17 vs 18 y los 3 canales vs 1). |
| `guardia` | Datos personales en lo preparado para commit o en el árbol (lista de valores ficticios permitidos en `harness/valores_ficticios.txt`). |
| `documento` | El documento de entrega: hechos con fuente, citas, datos personales, descargo, revisión humana pendiente y, con `D-FORMATO`, la forma del documento (numeración y fuente de tablas y figuras, índices, elementos de la plantilla, apartados, sintaxis de citas, bibliografía), configurada en `formato:` de `normativa.yaml`. |
| (tests) | `pytest` sobre `tests/` (excluye los marcados `contratos`). |

Dónde corre: hooks de Claude (`.claude/settings.json`: guardia antes de `git commit`, validación tras
editar), hooks de git opcionales (`python scripts/instalar_hooks.py` activa `.githooks`) y CI
(`verificar`, GitHub Actions: instala torch CPU y corre `python -m harness` en cada push y PR).
`main` está protegida: los cambios van por rama y pull request con `verificar` en verde.

## 5. Flujo de trabajo con agentes

| Pieza | Rol |
|---|---|
| Spec-kit (`.claude/skills/speckit-*`, `.specify/`) | Spec-Driven Development: constitution → specify → plan → tasks → implement. |
| Agente `bitacora` (`.claude/agents/bitacora.md`) | Mantiene `docs/Bitacoras/` (Stiven: corridas; Lucas: análisis; conjunta: el resto). Una fila por hecho, con evidencia; `[completar]` si falta un dato, `(a confirmar)` si se infiere. Un hook `Stop` y `scripts/bitacora_pendiente.sh` recuerdan lo que falta registrar. Las bitácoras son solo locales. |
| Agentes de documento | Editan los capítulos de `docs/privado/documento/` (privados) y el Google Doc con ediciones puntuales, validando con `harness documento`. Nunca marcan una sección como revisada: eso lo hace una persona. |
| Permisos | `permissions.ask` obliga a **dos confirmaciones separadas**: una para `git commit` y otra para `git push`. Repositorio público: ningún nombre ni ID real. |

Todo uso de IA generativa se registra en una declaración de uso y cada sección la revisa una persona.

## 6. Limitaciones conocidas

- La Etapa 0 es la única validada para uso en la aplicación. Las Etapas 1 y 2 están conectadas como demostración técnica, con niveles de confianza sin calibrar; sobre placas de la UNNE la Etapa 1 separa débilmente (AUC por estudio 0,57 a 0,60) y la Etapa 2 no separa sanas de no sanas con el umbral 0,5 (por eso la aplicación usa 0,9).
- Dominio: Etapa 0 se entrena y mide con datos de un solo hospital; felinos con peor desempeño
  (86,8 % vs 91,9 % en caninos), por lo que el alcance evaluado es canino.
- Sin anonimización no hay nube; sin remoto DVC no hay versionado de datos.
- Grad-CAM previsto, no implementado.
- Licencia de los pesos de TorchXRayVision para uso comercial: sin verificar.
