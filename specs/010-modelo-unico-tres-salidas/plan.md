# Plan de implementación: Modelo único con tres salidas (una por etapa)

**Rama**: `010-modelo-unico-tres-salidas` | **Fecha**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Entrada**: Especificación de la funcionalidad en `specs/010-modelo-unico-tres-salidas/spec.md` (aclarada el 2026-12-05)

## Resumen

Entrenar y comparar, con un solo protocolo, tres alternativas: (a) una base DenseNet-121 compartida con tres
salidas, (b) Etapas 1 y 2 fusionadas con la Etapa 0 aparte y (c) los tres modelos separados. El resultado es una
**tabla de decisión generada del registro de MLflow**, no una intuición. El modelo oficial (Corrida 4) no cambia
hasta que un candidato pase las compuertas con aprobación humana.

Enfoque (detalle y alternativas en [research.md](research.md)):

1. **Un solo entrenador** (`scripts/entrenar_unico.py`) con `--cabezas`: las tres alternativas y las líneas base
   salen del mismo código de datos, partición, procesamiento y evaluación (D1). Las cifras históricas de las
   Etapas 1 y 2 no sirven de línea base: se miden de nuevo.
2. **El atajo de fuente se ataca desde el primer paso** y antes de entrenar: procesamiento común `ig1` (D3),
   variaciones de aspecto iguales para ambas clases (D8), **prueba de fuente** con umbral fijado de antemano (D7),
   dos tablas separadas (D11) y confianza por fuente con las mismas imágenes (D12).
3. **Partición de tres vías por paciente** (entrenamiento, ajuste, validación) en los dos datasets; la mejor
   época se elige con el ajuste, nunca con la validación oficial (D5, D10).
4. **Pérdidas enmascaradas**: cada placa aporta solo a las cabezas cuya etiqueta existe; las etiquetas de la UNNE
   sobre sano / no sano no se cargan al entrenar (D9).
5. **MLflow**: tres corridas (una por etapa) por entrenamiento conjunto, etiquetas opcionales nuevas sin tocar el
   contrato de la spec 009 (D2, D14). Todo modelo entrenado se registra como versión retadora en un experimento
   aparte, con firma ONNX; promover es una orden humana aparte (D14).
6. **Imagen enchufable**: el paso del jpg de 454 px al `.png` de 16 bits cambia solo el lector (D4). Los `.png`
   no se suben sin la verificación local en verde (D16).

## Contexto técnico

**Lenguaje/Versión**: Python 3.13 (Colab: la de su imagen).

**Dependencias principales**: PyTorch / TorchVision, TorchXRayVision, scikit-learn 1.9.1, OpenCV 5.0.0, NumPy,
pandas, ONNX Runtime (todas ya declaradas), `mlflow` (declarada como `>=2.12`; se prueba con 3.16.0 y se sube el
mínimo a `>=3.0` en el mismo cambio, **a confirmar la versión exacta**, D14). Ninguna dependencia nueva.

**Almacenamiento**: `mlflow.db` (SQLite) y, junto a él en Drive, la carpeta de artefactos de
`vetvision-modelos`; manifiestos y cachés de imágenes en Drive (no en el repositorio); probabilidades por placa
en `.npz`. Todo bajo `.gitignore`.

**Pruebas**: pytest. Tests sin torch para manifiestos, partición, procesamiento común, prueba de fuente, regla de
decisión y verificación de `.png`; tests con torch (omitibles si falta) para la pérdida enmascarada y el modelo.
CI no instala MLflow ni torch pesado: los tests que los necesitan usan `importorskip`.

**Plataforma objetivo**: Windows (desarrollo y análisis) y Linux con GPU L4/A100 (Colab Pro).

**Tipo de proyecto**: bibliotecas internas (`src/`) + scripts de línea de comandos y cuadernos de Colab +
verificación en el harness.

**Objetivos de rendimiento**: caché de ≈ 12.800 placas de 512×512 `uint8` (≈ 3,4 GB, cabe en la GPU como hoy; cuenta con las 6.902 de perro de la UNNE, de las que habrá algo menos con jpg). El
tiempo de una corrida de tres cabezas **no está medido**; la Etapa 0 mezclada declara «30 a 40 minutos» con 15
épocas. Latencia de inferencia de punta a punta ≤ 2 s en CPU (G8; el modelo de tres cabezas no cambia el costo por
imagen frente a uno solo).

**Restricciones**: el registro nunca interrumpe un entrenamiento; ningún identificador llega al registro ni a Drive
sin verificación (Principio IV); Colab Pro con cortes posibles (todo reanudable por época); sin plazo fijo, pero
cada hito deja un resultado utilizable.

**Escala/Alcance**: UNNE 6.902 placas de perro de todas las regiones (de 8.158 estudios; algo menos con jpg), VetXRay 5.899 placas de perro usables; unas
10 configuraciones × 3 semillas × 3 etapas de registro.

## Verificación contra la constitution (v1.1.0)

*PUERTA: aprobada antes de la Fase 0; re-verificada después del diseño de la Fase 1.*

| Principio | Estado | Observación |
|-----------|--------|-------------|
| I. Spec primero | ✅ | spec → clarify → plan → tasks → implement; los contratos CLI y de registro se escriben antes del código. |
| II. Specs basados en datos reales | ✅ | Cifras de fuente, tamaño y aceptación vienen de las mediciones del repositorio; lo no medido (tiempo de entrenamiento, causa de los 29 MB por versión) está marcado «a confirmar». |
| III. Pruebas primero para los parsers | ✅ (por analogía) | El armado de manifiestos, el lector de variantes y la verificación de `.png` leen datos externos: sus tests se escriben primero. |
| IV. Protección de datos de pacientes | ✅ con condición | Registro con solo conteos y huellas; manifiestos fuera de git; los `.png` no se suben sin `verificar_png_unne.py` en verde y revisión humana de la hoja de contactos (D16). La anonimización de `.png` **no** está implementada: esta funcionalidad **no** la implementa, solo verifica. |
| V. Simplicidad (enmendado) | ✅ | Condiciones: (1) línea base con 3 semillas y partición por paciente ✔ (D1, D5); (2) incluye la opción (c) de no adoptar nada ✔; (3) etiquetas de la UNNE solo como prueba externa ✔ (D9, FR-027); (4) nada sobre datos sin anotar ✔ (solo VetXRay anotado). |
| Dependencias en `requirements.txt` | ✅ | Solo el cambio de mínimo de `mlflow`, en el mismo cambio. |
| Windows / PowerShell | ✅ | `pathlib`; el volcado a Drive solo se activa bajo `/content/drive`. |
| Flujo: incrementos pequeños | ✅ | Hitos H0 a H7, cada uno demostrable por sí solo. |

**Re-verificación tras el diseño (Fase 1)**: sin violaciones. Sin entradas bloqueantes en «Seguimiento de
complejidad».

## Estructura del proyecto

### Documentación (esta funcionalidad)

```text
specs/010-modelo-unico-tres-salidas/
├── plan.md                         # este archivo
├── research.md                     # Fase 0: decisiones D1 a D17
├── data-model.md                   # Fase 1: manifiesto, partición, corridas, versiones
├── quickstart.md                   # Fase 1: validación de punta a punta
├── contracts/
│   ├── registro-unico.yaml         # etiquetas, valores, firma y paridad (extiende la spec 009)
│   └── entrenador-cli.md           # interfaz de scripts/entrenar_unico.py y comandos asociados
├── checklists/requirements.md
└── tasks.md                        # lo crea /speckit-tasks
```

### Código fuente (raíz del repositorio)

```text
src/
├── imagen_comun.py          # NUEVO: lectores de variante (jpg454, png16) y procesar_comun(version)      [sin torch]
├── particion_unico.py       # NUEVO: partición de tres vías, huellas, selección de las 2.500            [sin torch]
├── manifiesto.py            # NUEVO: lee y valida manifiestos; máscaras por cabeza                      [sin torch]
├── fuente.py                # NUEVO: prueba de fuente (sondas E y S)                                    [sklearn]
├── multitarea.py            # NUEVO: modelo de tres cabezas, pérdida enmascarada, variaciones de aspecto [torch]
├── registro_modelos.py      # NUEVO: Model Registry: versión, firma, alias, promoción humana           [mlflow]
├── decision.py              # NUEVO: tabla de decisión desde el registro (regla D13)
├── seguimiento.py           # CAMBIA: etiquetas y parámetros opcionales nuevos; grupo_semillas ampliado
├── export_onnx.py           # CAMBIA: exportación del modelo único con tres salidas nombradas
scripts/
├── preparar_manifiestos.py  # NUEVO
├── entrenar_unico.py        # NUEVO: entrenador reanudable (D1, D9, D10)
├── medir_fuente.py          # NUEVO
├── medir_confianza.py       # NUEVO (reutiliza lógica de medir_puerta_por_fuente.py)
├── verificar_png_unne.py    # NUEVO (FR-026; reutiliza unne_alta_calidad.py para el futuro lector png16)
harness/
├── seguimiento.py           # CAMBIA: valida etiquetas opcionales y el experimento vetvision-modelos
├── promocion.py             # NUEVO: compuertas G1 a G10 sobre una corrida (solo informa; no promueve)
notebooks/colab/unico/
├── colab_unico_00_preparar.ipynb         # NUEVO: caché, manifiestos, prueba de fuente
├── colab_unico_01_etapa0_mezclada.ipynb  # NUEVO: Corrida 4 re-medida + Etapa 0 mezclada, 3 semillas
├── colab_unico_02_linea_base.ipynb       # NUEVO: Etapas 1 y 2 separadas (alternativa c), 3 semillas
└── colab_unico_03_tres_cabezas.ipynb     # NUEVO: alternativas a y b, 3 semillas, tabla de decisión
tests/
└── test_unico_*.py          # NUEVOS, uno por módulo
specs/009-seguimiento-mediciones-mlflow/    # NO se modifica
docs/MLFLOW.md, docs/MLOPS.md               # se actualizan al cerrar cada hito
requirements.txt                            # mlflow>=3.0 (mismo cambio)
```

**Decisión de estructura**: proyecto único (bibliotecas en `src/`, herramientas en `scripts/`), como el resto del
repositorio. Los scripts de la spec 009 no se tocan y los cuadernos de las Corridas 7, 8, 8b y 9 siguen
protegidos.

## Hitos y orden de trabajo

Cada hito deja evidencia en el registro o en un archivo citado. Se avanza «hasta donde se llegue» (decisión 8).

| Hito | Qué | Evidencia de salida | Necesita |
|------|-----|---------------------|----------|
| **H0** | Precondiciones: primera corrida real del seguimiento en Colab (humo); importar el histórico (T029) | corrida `humo=si` en el `mlflow.db` de Drive; archivo de importación | **tus** `resultados*.json` de Drive; push de la rama 010 |
| **H1** | Cimientos locales sin GPU: manifiestos, partición de tres vías, procesamiento común, pérdida enmascarada, regla de decisión, verificación de `.png`, harness ampliado | tests en verde; harness en verde | nada externo |
| **H2** | **Prueba de fuente** en las tres condiciones; se congelan `ig1` (o la versión que pase), los umbrales (D7) y la regla de decisión (D13) | `regla_decision=v1` y corrida `prueba_fuente` en el registro | Colab (corto) |
| **H3** | Corrida 4 re-medida en perros + **Etapa 0 mezclada** × 3 semillas; tablas T1 y T2; confianza por fuente; registro de versiones y de la Corrida 4 como `champion` | línea base de la Etapa 0 y primera prueba completa del protocolo | Colab Pro |
| **H4** | Líneas base (c) de las Etapas 1 y 2 × 3 semillas con el mismo entrenador | grupos `linea_base` con media ± desvío | Colab Pro |
| **H5** | Alternativas (a) y (b) × 3 semillas (2 recetas; ponderación sobre la mejor) y **tabla de decisión** | `python -m src.decision` | Colab Pro |
| **H6** | Compuertas G1 a G10 sobre los candidatos; paridad ONNX; tarjeta del modelo (si algo se promueve) | `promocion.json` por corrida; veredicto | tu aprobación humana |
| **H7** | Variante `png16` (solo si FR-026 en verde y los `.png` están en Drive): repetir H3 con la variante nueva | grupo propio, no mezclado con `jpg454` | tus `.png` verificados |

**Paralelo posible**: H1 puede avanzar mientras corre H0; H4 puede empezar en Colab mientras se analiza H3, porque
usa el mismo entrenador.

## Riesgos y lo que no se pudo verificar

- **El seguimiento nunca corrió en Colab real** (H0): puede haber fallas de Drive o de versiones. Mitigación: la
  corrida de humo va primero.
- **Una sonda lineal chica no demuestra que no haya atajo** (D7). Mitigación: tablas separadas, confianza por fuente y
  la regla de que la aceptación de VetXRay no puede compensar la métrica oficial.
- **Fuji no alcanza 1.250 placas de entrenamiento** (≈ 1.175 estimadas): se usan todas y se completa con Carestream
  (D6); la cantidad real queda registrada.
- **Tamaño de lo registrado**: ≈ 29 MB por versión (medido el 2026-12-06 con la Corrida 4); ≈ 0,9 GB en Drive con
  ≈ 30 versiones. La causa de que sea más que los ≈ 9 MB en disco **no se investigó**.
- **Con 3 semillas el desvío es muy ruidoso**: se usa un piso de 0,005 (D13), propuesta a confirmar.
- **La partición por ID** puede mezclar un mismo animal con IDs distintos (limitación heredada).
- **Tiempo de entrenamiento de las tres cabezas**: sin medir.
- **Mínimo exacto de `mlflow`** para `log_model(name=...)`: sin confirmar (se verifica al implementar).

## Seguimiento de complejidad

| Desvío | Por qué hace falta | Alternativa más simple descartada |
|--------|--------------------|-----------------------------------|
| Experimento adicional `vetvision-modelos` fuera de los tres de la spec 009 | MLflow guarda los artefactos por experimento; las versiones necesitan una carpeta propia en Drive y no deben ensuciar los experimentos medidos ni el contrato | Registrar los modelos dentro de los experimentos por etapa (sus `artifact_location` ya están fijados) |
| Tres corridas por entrenamiento conjunto | Respeta «un experimento por etapa» y el contrato de la spec 009 | Una corrida en un experimento nuevo (rompe `resumir` y el harness) |
| Entrenador único con máscaras en lugar de reutilizar los scripts de las Etapas 1 y 2 | Garantiza el mismo protocolo para las tres alternativas (FR-005) | Reutilizar `vetxray_etapa1/2.py` (validación cruzada y receta distintas) |
