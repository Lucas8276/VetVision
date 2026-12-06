# MLOps y MLflow para VetVision: investigación y plan de aplicación desde la Etapa 0

> Escrito el 2026-12-02 para Stiven y Lucas. Documento público: no contiene datos de pacientes ni
> contactos externos. Complementa `docs/MLFLOW.md` (cómo se usa el registro hoy) y
> `specs/009-seguimiento-mediciones-mlflow/` (contrato del registro). El «nuevo modelo» es el que se
> entrenará a continuación: la Etapa 0 v2 (UNNE + placas de tórax de VetXRay) y, después, el modelo único
> con tres salidas (`specs/010-modelo-unico-tres-salidas/`).

## 0. Resumen en diez líneas

1. **MLOps** es llevar prácticas de ingeniería de software (versionado, pruebas, automatización,
   monitoreo) al ciclo de vida de un modelo, para que entrenar, evaluar y desplegar sea repetible y
   auditable. No es una herramienta; es una forma de trabajar.
2. La guía de Google lo ordena en **tres niveles de madurez**. VetVision está hoy entre el nivel 0
   (manual, guiado por notebooks) y el 1: tiene registro de metadatos (spec 009), pero **no** tiene
   pipeline automatizado, entrenamiento continuo ni monitoreo.
3. **No conviene** subir al nivel 2 antes del 13/12: sin datos nuevos entrando de forma continua, un
   orquestador y un CI/CD de modelos cuestan más de lo que aportan. Lo que sí rinde es: **protocolo
   congelado, registro completo, compuertas de promoción automáticas y un registro de modelos
   liviano** (§6).
4. **MLflow** ya está elegido y parcialmente implementado. Lo que falta no es MLflow en sí sino usar
   lo que ya trae: **Model Registry con alias**, **firma del modelo**, **sabor ONNX** y **registro de
   datasets por huella** (§3).
5. El riesgo científico más grande de la Etapa 0 v2 no es técnico: al sumar VetXRay solo como positivos
   de TORAX, **la fuente de la imagen queda correlacionada con la etiqueta** (todo VetXRay es tórax; todo
   NO_TORAX es de la UNNE). Es el patrón de «atajo» descrito por DeGrave et al. (§2.7). El plan lo trata
   como compuerta obligatoria (control de fuente + validación solo-UNNE).
6. El plan tiene siete fases (§6). Para el cierre del 13/12 alcanza con las **fases 0 a 3 y la tarjeta
   del modelo (fase 5)**; el registro de modelos (fase 4) y el monitoreo mínimo (fase 6) son livianos y
   opcionales; la fase 7 (Etapas 1 y 2, modelo único) es posterior.
7. Todo lo que se registre sigue las reglas del repo: solo conteos y huellas, nunca identificadores.

## 1. Qué es MLOps (con fuentes)

### 1.1 Definición

Kreuzberger, Kühl y Hirschl (2022/2023, revisión de 194 trabajos más entrevistas a expertos) definen
MLOps como un **paradigma** que incluye buenas prácticas, conceptos y una cultura de desarrollo para la
conceptualización, implementación, monitoreo, despliegue y escalado de productos de ML; lo describen
como una práctica de ingeniería que combina aprendizaje automático, ingeniería de software (sobre todo
DevOps) e ingeniería de datos, y cuyo fin es llevar sistemas de ML a producción cerrando la brecha entre
desarrollo y operación. *(Paráfrasis del texto completo, leído del PDF.)*

### 1.2 Nueve principios y nueve componentes (Kreuzberger et al.)

| Principio | Qué pide |
|---|---|
| P1 Automatización CI/CD | Construir, probar, entregar y desplegar con retroalimentación rápida |
| P2 Orquestación de flujos | Coordinar las tareas del flujo de ML como un grafo de dependencias |
| P3 Reproducibilidad | Poder repetir un experimento y obtener los mismos resultados |
| P4 Versionado | Versionar datos, modelo y código (reproducibilidad y trazabilidad para auditoría) |
| P5 Colaboración | Trabajar en equipo sobre datos, modelo y código, y reducir los silos entre roles |
| P6 Entrenamiento y evaluación continuos | Reentrenar periódicamente con datos nuevos, siempre con una evaluación que mida el cambio de calidad |
| P7 Registro de metadatos | Guardar por cada corrida: fecha, duración, parámetros, métricas, y linaje (datos y código usados) |
| P8 Monitoreo continuo | Evaluar de forma periódica datos, modelo, código, recursos y desempeño en servicio |
| P9 Bucles de retroalimentación | Llevar lo observado en calidad y monitoreo de vuelta al desarrollo y al reentrenamiento |

Componentes que los instrumentan: C1 CI/CD, C2 repositorio de código, C3 orquestación, C4 *feature
store*, C5 infraestructura de entrenamiento, **C6 registro de modelos**, **C7 almacén de metadatos**,
C8 servicio del modelo y C9 monitoreo. El paper cita explícitamente a MLflow como ejemplo de registro de
modelos y de almacén de metadatos. Roles: de negocio, arquitecto de soluciones, científico de datos,
ingeniero de datos, ingeniero de software, DevOps, ingeniero de backend e ingeniero de ML/MLOps.
En un equipo de dos personas cada uno cubre varios roles; lo importante es que cada responsabilidad
tenga dueño (§7).

### 1.3 Niveles de madurez (guía de Google Cloud)

La guía «MLOps: Continuous delivery and automation pipelines in machine learning» distingue:

| Nivel | Nombre | Rasgos principales |
|---|---|---|
| 0 | Proceso manual | Todo por scripts y notebooks; desconexión entre quien entrena y quien despliega (riesgo de *training-serving skew*); pocas versiones por año; sin CI; sin CD; **sin monitoreo activo** |
| 1 | Automatización del pipeline de ML | Entrenamiento continuo (CT) con disparadores; mismo pipeline en desarrollo y producción; código modular; **validación de datos y de modelo** dentro del pipeline; almacén de metadatos |
| 2 | Automatización CI/CD del pipeline | Todo lo anterior más integración y entrega continuas del *pipeline* mismo; registro de modelos, *feature store*, orquestador |

Ideas de la guía que sí aplican a este proyecto aunque no se llegue al nivel 1:

- La validación **antes de promover** es obligatoria: «hay que asegurarse de que el modelo nuevo rinde
  mejor que el actual antes de pasarlo a producción» (validación offline sobre un conjunto de prueba,
  comparación contra el modelo vigente y **por segmentos de datos**).
- El registro de metadatos permite **linaje, reproducibilidad, depuración y retomar desde el último paso
  exitoso**. Debe incluir versiones del pipeline, parámetros, punteros a artefactos, punteros al modelo
  anterior (para volver atrás) y métricas de evaluación.
- Tipos de disparador de reentrenamiento: a demanda, programado, por datos nuevos, por degradación del
  desempeño, por cambio de distribución. Para VetVision el único realista hoy es **a demanda**.
- La guía dice que el nivel 0 «puede ser suficiente cuando los modelos rara vez cambian»: es el caso de
  un PFG con cierre fijo, siempre que lo que sí se haga quede registrado.

## 2. Lo que dice la literatura y por qué importa acá

Fuentes ordenadas por utilidad para el proyecto. En §9 está qué se leyó completo y qué solo en resumen.

### 2.1 Deuda técnica del ML (Sculley et al., NeurIPS 2015)
Los sistemas de ML acumulan costos de mantenimiento que no se ven: erosión de límites entre
componentes, entrelazamiento, bucles de retroalimentación ocultos, consumidores no declarados,
dependencias de datos y problemas de configuración. **Aplicación:** los cuadernos de Colab que copian
scripts con `%%writefile` ya son un caso de configuración duplicada; por eso `scripts/sincronizar_cuadernos.py`
y la protección de los cuadernos de las Corridas 7 a 9.

### 2.2 Puntaje de pruebas de ML (Breck et al., 2017)
Propone **28 pruebas y necesidades de monitoreo** para medir si un sistema de ML está listo para
producción y para reducir su deuda técnica (resumen leído; la lista completa no). **Aplicación:** sirve
de lista de verificación para las compuertas de la fase 3; no hace falta cumplir las 28.

### 2.3 MLflow (Zaharia et al., IEEE Data Eng. Bull. 2018; Databricks, DEEM 2020)
Plataforma para tres problemas: **experimentación, reproducibilidad y despliegue**, con APIs genéricas
(cualquier biblioteca y lenguaje). El trabajo de 2020 describe después el **Model Registry** y el
autologging. Detalle del producto en §3.

### 2.4 Varianza entre corridas (Bouthillier et al., MLSys 2021)
Modela las fuentes de variación de un *benchmark* (muestreo de datos, inicialización de parámetros,
elección de hiperparámetros) y muestra que **importan de forma marcada**; propone un criterio de
decisión basado en la probabilidad de que un algoritmo supere a otro en una corrida, no en una sola
diferencia de promedios. **Aplicación directa:** la regla del proyecto («una diferencia menor que el
desvío entre 3 semillas no se considera mejora») es una versión simple y defendible de esta idea.

### 2.5 Fallas metodológicas en imagen médica (Varoquaux y Cheplygina, 2022)
Se leyó el texto del *preprint* (la versión publicada en *npj Digital Medicine* pide inicio de sesión).
Puntos que tocan a VetVision:

- **Fuga entre entrenamiento y prueba**: cita el caso de «mediciones repetidas de un individuo repartidas
  entre entrenamiento y prueba», donde el modelo aprende al individuo y no la condición. Es exactamente
  lo que pasó en la Corrida 3 (91,9 % de la validación con paciente compartido) y lo que resuelve
  `src/particion.py`. Recomienda separar todo el conjunto de prueba **antes** de cualquier transformación.
- **Sesgo de datos**: diferencia entre la distribución de entrenamiento y la población donde se usará
  el modelo; se detecta entrenando en una fuente y probando en otra. Da ejemplos de correlaciones
  espurias en radiografías de tórax (p. ej. un drenaje torácico en imágenes de neumotórax).
- **Tamaño de la prueba**: pide «al menos varios cientos de muestras, idealmente miles». La Etapa 0
  (1.601 imágenes) cumple; la Etapa 1 en la UNNE (98 pacientes) no, y por eso es exploratoria.
- **Significancia**: pocas publicaciones aplican pruebas estadísticas; recomienda pruebas de
  superioridad frente a un umbral (cita a Bouthillier et al.). Habla de ruido, de significancia y de la
  falta de calibración, **no** de intervalos de confianza como tales (el proyecto los usa igual: IC95 por
  bootstrap de pacientes).
- **Reproducibilidad y sesgo de publicación**: recomienda datos abiertos, pre-registro y publicar
  resultados negativos. **Aplicación:** el registro de corridas «no se borran corridas viejas aunque
  hayan salido mal» (`ENTRENAMIENTOS.md`) es la versión local de esto.

### 2.6 Buenas prácticas de ML para dispositivos médicos (FDA, Health Canada y MHRA, 2021)
Diez principios rectores publicados en octubre de 2021 para dispositivos médicos con ML, con un
documento de seguimiento de transparencia (2024) y un documento final del IMDRF en enero de 2025 que
parte de ellos. Se leyeron solo los resúmenes oficiales, **no** los diez principios uno por uno.
**Aplicación:** VetVision es veterinario y no está bajo esa regulación; se cita como referencia de
prácticas (datos representativos, separación entre entrenamiento y prueba, información clara al
usuario), no como requisito. *(Esta última frase es una valoración nuestra, a confirmar con el
docente.)*

### 2.7 Atajos en radiografías (DeGrave, Janizek y Lee, *Nature Machine Intelligence* 2021)
Los modelos publicados para detectar COVID-19 en radiografías de tórax usaban **marcadores de texto y
posición del paciente propios de cada conjunto** en lugar de signos clínicos. La causa era el
*confounding* de fuente: todos los positivos venían de un conjunto y todos los negativos de otro. La
recomendación es que cada institución aporte positivos **y** negativos y aplicar explicabilidad de forma
sistemática. **Aplicación a la Etapa 0 v2:** VetXRay aporta solo tórax y la UNNE aporta todo el
NO_TORAX; sin control, el modelo puede aprender «es VetXRay» = TORAX. Ya hay una señal medida: la puerta
oficial acepta ~95 % del tórax UNNE pero solo ~62 % del de VetXRay (spec 010, Contexto).

### 2.8 Tarjetas de modelo (Mitchell et al., FAT* 2019)
Registros de una o dos páginas que acompañan a un modelo: **uso previsto**, resultados **desagregados por
grupos y condiciones** y limitaciones. Se plantean como complemento de las *datasheets* de datasets.
**Aplicación:** una tarjeta por versión promovida, generada desde el registro (fase 5).

## 3. MLflow: lo que ofrece y lo que ya usamos

Datos verificados en la documentación oficial (páginas *Tracking*, *Model Registry* y *Models*).

| Pieza | Qué es | Estado en VetVision |
|---|---|---|
| **Tracking** | Corridas (ejecuciones), experimentos, parámetros, métricas, artefactos y etiquetas. Almacén por archivos (`mlruns`) o por base de datos (SQLite, PostgreSQL, MySQL) | **Usado** (`src/seguimiento.py`, SQLite). Un experimento por etapa |
| **Autologging** | `mlflow.autolog()` antes del entrenamiento, para PyTorch, scikit-learn, etc. | No usado: el registro es explícito (a propósito: controla qué se guarda y evita identificadores) |
| **Corridas hijas** | Varias corridas bajo una madre, p. ej. una por pliegue | Parcial: agrupación por semilla con etiqueta `grupo_semillas` |
| **Datasets** | `mlflow.log_input()` asocia un dataset a una corrida | **No usado**; hoy solo la huella de la partición |
| **Models** | Formato con *flavors*, **firma** (esquema de entradas y salidas) y ejemplo de entrada. Sabor `onnx` (`mlflow.onnx.log_model`), que al cargarse usa ONNX Runtime | **No usado**; los `.pt`/`.onnx` se guardan como archivos en `models/` |
| **Model Registry** | Modelo registrado con nombre único, **versiones** numeradas, **alias** (referencia mutable a una versión, p. ej. `models:/Nombre@champion`), **etiquetas** y notas; cada versión enlaza a la corrida que la produjo | **No usado** |

Hechos que condicionan el diseño:

- **El registro de modelos exige un almacén por base de datos.** La documentación lo indica así en la
  sección de preguntas frecuentes. VetVision ya usa SQLite, así que no hace falta cambiar nada.
- **Las «etapas» del registro (Staging/Production) están en desuso a favor de alias y etiquetas**
  (anuncio de MLflow 2.9; la documentación actual habla de alias). Usar `challenger` / `champion`, no etapas.
- **Versión instalada en este entorno: MLflow 3.16.0**; `requirements.txt` pide `>=2.12`. Conviene fijar un
  mínimo que garantice los alias y las firmas (a decidir en el plan, §7) y recordar que **CI no instala
  mlflow** a propósito (`requirements-ci.txt`).
- La documentación **no** declara en desuso el almacén por archivos; la decisión de usar SQLite en este
  proyecto es nuestra (y `docs/MLFLOW.md` ya la fundamenta con el modo mantenimiento de `mlruns/` en 3.x;
  esa afirmación es de la investigación previa y **no se pudo confirmar** en las páginas leídas hoy).
- Una **firma** de modelo se infiere automáticamente si no se da, pero conviene fijarla: documenta que la
  entrada es 1 canal, 512×512, rango de `xrv.utils.normalize` (la lección del spec con RGB de 3 canales).

## 4. Dónde está VetVision hoy

Nivel de madurez: **entre 0 y 1** (según los niveles de Google). Mapeo contra los principios de
Kreuzberger et al.:

| Principio | Qué hay | Qué falta |
|---|---|---|
| P1 CI/CD | CI en GitHub Actions (`python -m harness` en cada push/PR); hooks de Claude y de git | Nada que pruebe un **modelo** nuevo antes de promoverlo; la promoción es manual |
| P2 Orquestación | Scripts y cuadernos lanzados a mano | Decisión explícita de **no** adoptar orquestador (§8) |
| P3 Reproducibilidad | Semillas, partición por paciente con huella, reanudación por época | Instantánea del entorno (versiones), indicador de «árbol sucio», huella de los datos |
| P4 Versionado | Git para código; DVC configurado (`.dvc/config`; no hay archivos `.dvc` de datos en el repo, a confirmar qué se versiona) | Versión formal de cada modelo; los checkpoints viven como archivos en `models/` |
| P5 Colaboración | Bitácoras, cuadernos compartidos, spec-kit | Cada integrante tiene su propio `mlflow.db` en su Drive |
| P6 Entrenamiento continuo | — | Por decisión: manual y a demanda |
| P7 Metadatos | Spec 009 implementada: etiquetas obligatorias, huellas, estados, importador; harness `seguimiento` | **Nunca corrió en Colab real**; histórico sin importar (T029); `src/train.py` usa otro experimento (`sadrv-vetvision-etapa0`) |
| P8 Monitoreo | — | La app no agrega métricas de uso ni de confianza (a confirmar contra `app/`) |
| P9 Retroalimentación | La app guarda la decisión del veterinario (validar, corregir, descartar) | Esa señal no se vuelve a usar para evaluar el modelo |
| C6 Registro de modelos | — | Ver fase 4 |

## 5. Principios de diseño del plan

1. **Spec primero y protocolo congelado antes de entrenar** (constitución, Principio I). Los criterios
   de promoción se escriben antes de ver resultados.
2. **Una sola fuente de verdad: el registro** (`mlflow.db`). Los documentos (PIF, bitácoras,
   `ENTRENAMIENTOS.md`) citan corridas; ningún número sin corrida o archivo de origen.
3. **Registrar nunca interrumpe una medición** y **nunca guarda identificadores** (ya vigente).
4. **Comparar solo lo comparable**: misma partición (huella), misma métrica, 3 semillas.
5. **Lo oficial no cambia hasta que un candidato pase todas las compuertas** (FR-013 de la spec 010).
6. **Lo mínimo que alcance**: sin orquestador, sin servidor de MLflow, sin Kubernetes. La app no
   depende de MLflow: lee archivos de `models/`.

## 6. Plan de aplicación, empezando por la Etapa 0 del nuevo modelo

**Por qué empezar por la Etapa 0:** tiene etiqueta automática (sin anotación clínica), una línea base
oficial con partición por paciente (Corrida 4: 91,45 % de *balanced accuracy* sobre 1.601 imágenes),
umbral de promoción ya definido (0,90) y varias corridas históricas. Es el mejor lugar para
**probar el proceso** antes de aplicarlo a las Etapas 1 y 2, donde los datos son escasos y las métricas
más ruidosas. El candidato concreto es la **Etapa 0 v2**: `scripts/entrenar_rapido_colab.py` con
`--extra-torax-dir` y `--extra-torax-particion` (2.500 placas de VetXRay como positivos).
Esfuerzo: **S** = unas horas, **M** = un día, **L** = varios días.

### Fase 0. Cimientos (precondiciones; esfuerzo M)

- [ ] **Primera corrida real del seguimiento en Colab** y volcado a Drive (hoy solo probado con datos
  sintéticos y tests).
- [ ] **T029**: importar los resultados históricos de las Etapas 1 y 2 (`resultados*.json`), y registrar
  como importadas las corridas de la Etapa 0 que consten en `ENTRENAMIENTOS.md` (parámetros
  reconstruidos solo desde ahí; lo demás `desconocido`).
- [ ] **Unificar** el entrenamiento local: `src/train.py` debe registrar con `src/seguimiento.py` (mismo
  `mlflow.db` y experimento `vetxray-etapa0`) o declararse obsoleto. Dos registros paralelos rompen P7.
- [ ] Aprobar y **commitear** el trabajo pendiente de la spec 009 (dos aprobaciones, commit y push).
- [ ] Acordar **una carpeta de Drive compartida** para `mlflow.db` o un procedimiento de copia (límite
  conocido de `docs/MLFLOW.md`).

### Fase 1. Protocolo congelado de la Etapa 0 v2 (spec primero; esfuerzo S)

Escribir una spec corta (`specs/011-etapa0-v2-protocolo/` o un anexo de la 007) con:

| Elemento | Definición propuesta |
|---|---|
| Datos | UNNE + 2.500 placas de tórax de VetXRay como positivos; NO_TORAX solo UNNE; felinos aparte |
| Partición | Misma que la Corrida 4: validación de 1.601 imágenes, 0 pacientes compartidos, **misma huella** |
| Métrica de promoción | *Balanced accuracy* ≥ 0,90 en la validación de la UNNE (población objetivo) |
| Métricas de apoyo | AUC con IC95 (bootstrap de pacientes), sensibilidad y especificidad, ECE, latencia punta a punta |
| Ruido | 3 semillas por receta; diferencia < desvío no es mejora (Bouthillier; spec 009) |
| Criterio de mejora | Media del candidato > media de la línea base + 1 desvío, o «no peor» (media ≥ línea base − 1 desvío) y mejor en un eje declarado (p. ej. aceptación de tórax VetXRay) |
| **Control de fuente** | Clasificador que predice solo con la fuente (UNNE/VetXRay): el modelo debe superarlo y el desempeño **dentro de la UNNE** no puede bajar |
| Por subgrupo | Especie (canino/felino), fuente, proyección; se reportan, no se promedian |

### Fase 2. Entrenamiento reproducible y rastreado (esfuerzo M)

**Estado (2026-12-06, spec 010):** implementado y probado con datos sintéticos (`scripts/entrenar_unico.py`, `src/seguimiento_unico.py`); **sin corrida real** todavía (corrida de origen: ninguna).

Registrar en MLflow, además de lo que ya exige el contrato de la spec 009 (etiquetas obligatorias,
huella de partición, semilla, `n`, IC95, estado):

| Qué | Cómo | Para qué |
|---|---|---|
| Versión de código | `commit` + etiqueta `arbol_sucio=si/no` | P3/P4: saber si se corrió código sin commitear |
| Entorno | versiones de `torch`, `torchvision`, `torchxrayvision`, `mlflow`, GPU y `amp`, como etiquetas o artefacto | P3: reproducibilidad entre Colab y local |
| Datos | **huella** del listado de archivos y de las etiquetas (hash, nunca nombres) y `mlflow.log_input` con ese resumen | P4/P7: linaje de datos |
| Preprocesamiento | versión de `normalizar_jpg_veterinario` (CLAHE, 512, 1 canal) | Evita que un cambio silencioso invalide comparaciones |
| Curvas y figuras | pérdida y *balanced accuracy* por época, matriz de confusión, curva ROC como artefactos | Auditoría sin reentrenar |
| Checkpoint | mejor época por `val_balanced_acc` (ya) + hash del archivo | Vincular corrida y archivo |
| Semillas | 3 (42, 43, 44), cada una su corrida; `grupo_semillas` las une | P3, ruido |

Reanudación por época y estados `incompleta`/`fallida` ya están. **Límite honesto:** repetir una corrida
en GPU no garantiza resultados idénticos bit a bit; el proyecto exige repetir dentro del desvío entre
semillas, no igualdad exacta (no verificado experimentalmente acá).

### Fase 3. Compuertas de promoción automáticas (esfuerzo M)

**Estado (2026-12-06, spec 010):** implementado como `python -m harness promocion --corrida ID --db RUTA` (`harness/promocion.py`, 18 pruebas). Solo informa; la evidencia que falta (control de fuente, paridad, latencia, felinos) cuenta como `sin_verificacion`, nunca como aprobada. Corrida de origen: ninguna (ningún candidato real evaluado).

Un único comando (propuesta: `python -m harness promocion --corrida <id>` o `src/promover.py`) que lea el
registro y diga **promovible / no promovible** con el motivo. Compuertas, inspiradas en la validación
offline de la guía de Google y en el puntaje de pruebas de Breck:

| # | Compuerta | Umbral | Fuente |
|---|---|---|---|
| G1 | *Balanced accuracy* en validación UNNE | ≥ 0,90 | `src/evaluate.py` |
| G2 | Misma huella de partición que la línea base | igual | spec 007, 009 |
| G3 | Pacientes compartidos entre entrenamiento y validación | 0 | `src/particion.py` |
| G4 | Frente a la línea base con 3 semillas | no peor y/o mejor que 1 desvío | spec 009, 010 |
| G5 | Control de fuente | el modelo lo supera; UNNE no baja | Fase 1 |
| G6 | Registro sin identificadores | harness `seguimiento` en verde | spec 009 |
| G7 | Paridad PyTorch ↔ ONNX (opset 18) | diferencia máxima ≤ tolerancia fijada | spec 010 FR-014 |
| G8 | Latencia de punta a punta en CPU | ≤ 2 s por imagen | spec 004 |
| G9 | Felinos reportados aparte | informe presente | spec 010 FR-007 |
| G10 | Calibración (ECE) | informada; no bloquea | medición Corrida 4 |

Resultado: un archivo `promocion.json` en la carpeta de la corrida y una etiqueta `promovible=si/no`.
**Si falla una compuerta, `models/` y la app no se tocan** (SC-004 de la spec 010).

### Fase 4. Registro de modelos liviano (esfuerzo S a M; opcional antes del 13/12)

**Estado (2026-12-06, spec 010):** implementado en `src/registro_modelos.py` (versiones retadoras, alias `challenger` por mediana, `promover` con aprobación humana). Medido en este equipo con la Corrida 4: ≈ 29 MB por versión. Sin versiones reales registradas todavía.

- Registrar cada candidato que **pase** la fase 3 como versión de un modelo (`vetvision-etapa0`), con
  `mlflow.onnx.log_model(..., signature=..., registered_model_name=...)` o registrando el `.onnx`
  como artefacto de la corrida.
- Etiquetas de versión: `corrida`, `huella_particion`, `promovible`, `validacion=aprobada|rechazada`.
- Alias: `challenger` para el candidato aprobado y `champion` para el oficial. **La Corrida 4 se
  registra como versión 1 con alias `champion`** (línea base y punto de retorno).
- **Promover = una operación atómica**: copiar el archivo a `models/` y mover el alias `champion`, en un
  solo comando que registre el motivo. Volver atrás = mover el alias a la versión anterior (el «puntero al
  modelo anterior» que pide la guía de Google).
- La app **no** consulta MLflow; sigue cargando archivos de `models/`.

### Fase 5. Tarjeta de modelo y *datasheet* (esfuerzo S; entra en el cierre)

**Estado (2026-12-06, spec 010):** pendiente; `scripts/tarjeta_modelo.py` (T071) solo se escribe si algún candidato pasa las compuertas.

Generar desde el registro un `docs/modelos/etapa0-<versión>.md` (público, sin identificadores) con:
uso previsto y fuera de alcance, datos (cantidades, fuentes, partición y huella), métricas con IC95 y
**desagregadas** (especie, fuente, proyección), calibración, latencia, limitaciones conocidas (felinos
86,8 %, dominio, el hallazgo de IDs repetidos por animal), compuertas pasadas y corridas de origen.
Es la fuente de las cifras del apartado de resultados del PIF: «ningún número sin fuente».

### Fase 6. Monitoreo mínimo en el MVP (esfuerzo M; posterior al cierre salvo que sobre tiempo)

- Contadores **agregados y sin identificadores** en la app: placas aceptadas y rechazadas por la
  puerta, distribución de confianza por etapa y latencia.
- **Comparación contra la validación**: si la tasa de aceptación o la distribución de confianza se
  alejan de lo medido, alerta manual (no automática). Es la versión mínima de P8 y del disparador «por
  cambio de distribución».
- **Bucle de retroalimentación (P9):** contar cuántas veces el veterinario corrige o descarta cada
  hallazgo; esa tasa es una señal de calidad en producción. Reentrenar sigue siendo **a demanda**.

### Fase 7. Extensión a las Etapas 1 y 2 y al modelo único (posterior)

Repetir fases 1 a 5 por etapa. Para el modelo único (spec 010), reutilizar el mismo esquema: un
experimento por etapa, métricas de las tres salidas en la misma corrida y una **tabla de decisión generada
desde el registro**. La spec 010 ya exige que su inicio dependa de las fases 0 a 2.

### Calendario sugerido hasta el 13/12/2026

| Cuándo | Qué | Fases |
|---|---|---|
| 2 al 4/12 | Cerrar precondiciones, commit de la spec 009, primera corrida real en Colab | 0 |
| 4 al 5/12 | Escribir y congelar el protocolo de la Etapa 0 v2 | 1 |
| 5 al 8/12 | Lanzar la línea base (3 semillas) y la v2 (3 semillas) con el registro completo | 2 |
| 8 al 10/12 | Compuertas y decisión sobre la v2 | 3 |
| 10 al 12/12 | Tarjeta de modelo y cifras al PIF; registro de modelos si sobra tiempo | 5, 4 |
| 13/12 | Cierre. **Si no está todo listo, no se presenta y la fecha se extiende.** | — |

Las fechas son una propuesta, no un compromiso: dependen de la GPU disponible y de que el seguimiento
corra bien en Colab real, que es lo que todavía no se probó.

## 7. Decisiones que necesita el equipo

1. ¿Se **registra `src/train.py` en el mismo `mlflow.db`** que Colab o se declara obsoleto el
   entrenamiento local?
2. ¿Carpeta de Drive **compartida** para `mlflow.db` o cada integrante el suyo con copia manual?
3. ¿Se hace la **fase 4 (registro de modelos)** antes del cierre o se deja para después? Recomendación:
   solo si las fases 0 a 3 y 5 están cerradas.
4. **Versión mínima de MLflow** que fijar en `requirements.txt` (alias y firmas); CI sigue sin instalarlo.
5. **Tolerancia de paridad ONNX** (valor numérico) y **criterio exacto de «no peor»** para las Etapas 1 y 2.
6. ¿Quién es **dueño** de cada rol (§1.2)? Propuesta, coherente con las bitácoras: Stiven = corridas y
   entrenamiento, integración en la app y promoción; Lucas = análisis de las corridas, compuertas y tarjetas.
7. ¿Se enmienda la constitución (Principio V) como pide la spec 010 antes de implementar el modelo único?

## 8. Qué no hacer (y por qué)

| Tentación | Por qué no ahora |
|---|---|
| Orquestador (Airflow, Kubeflow) | Sin datos continuos ni pipeline de producción, el costo de montarlo supera el beneficio; los scripts reanudables ya cubren el caso |
| Servidor de seguimiento de MLflow | SQLite en Drive alcanza para dos personas; un servidor agrega superficie de seguridad y un costo |
| Entrenamiento continuo automático | No hay datos nuevos entrando; reentrenar es una decisión humana con spec |
| *Feature store* | La entrada es una imagen; no hay características tabulares |
| Autologging | Registra de más y puede capturar rutas con identificadores |
| Promover automáticamente | Lo oficial solo cambia con aprobación humana, aunque las compuertas estén en verde |
| Dos registros paralelos | Rompe la fuente única de verdad (principio 2 de §5) |

## 9. Riesgos y límites de esta investigación

**Riesgos del plan**

- El seguimiento **todavía no corrió en Colab real**: puede haber fallas de Drive o de versiones.
- **Fuente confundida con la etiqueta** en la Etapa 0 v2 (§2.7): si el control de fuente falla, el
  resultado de la v2 no es válido aunque supere 0,90.
- **IDs repetidos por animal** (hallazgo del 17/11): la partición por paciente agrupa por ID, no por
  animal real; puede seguir inflando levemente la validación. Es una limitación del dataset, no del plan.
- **Una sola GPU intermitente** (cortes de energía): por eso todo es reanudable y la calendarización es
  tentativa.

**Qué se leyó y qué no (para no citar de más)**

| Fuente | Cómo se leyó |
|---|---|
| Kreuzberger et al. (2022/2023) | Texto completo, desde el PDF |
| Guía de Google Cloud (MLOps) | Página completa |
| Documentación de MLflow (Tracking, Model Registry, Models) | Páginas leídas; la de *Models* se truncó (se usó la parte de firma y de ONNX, leída textual) |
| Varoquaux y Cheplygina (2022) | Texto completo del *preprint*; la versión publicada **no** se pudo abrir |
| Sculley et al.; Zaharia et al.; Breck et al.; Bouthillier et al.; Mitchell et al.; FDA/Health Canada/MHRA; DeGrave et al. | **Solo resúmenes y páginas de listado**; no se leyó el texto completo. Antes de citarlos en el PIF, leer el original |

Todo lo que no esté en las fuentes está marcado como valoración nuestra o «a confirmar».

## 10. Fuentes

- Kreuzberger, D., Kühl, N., Hirschl, S. (2023). *Machine Learning Operations (MLOps): Overview,
  Definition, and Architecture*. IEEE Access. DOI 10.1109/ACCESS.2023.3262138. arXiv:2205.02302.
  https://arxiv.org/abs/2205.02302
- Google Cloud. *MLOps: Continuous delivery and automation pipelines in machine learning*.
  https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning
- Zaharia, M. et al. (2018). *Accelerating the Machine Learning Lifecycle with MLflow*. IEEE Data
  Engineering Bulletin 41(4), 39–45. https://www.cs.berkeley.edu/~alig/papers/mlflow.pdf
- *Developments in MLflow* (taller DEEM, 2020; autoría a confirmar en el original).
  https://people.eecs.berkeley.edu/~matei/papers/2020/deem_mlflow.pdf
- MLflow. *Tracking*, *Model Registry*, *MLflow Models*. https://mlflow.org/docs/latest/ml/tracking ·
  https://mlflow.org/docs/latest/ml/model-registry · https://mlflow.org/docs/latest/ml/model
- Sculley, D. et al. (2015). *Hidden Technical Debt in Machine Learning Systems*. NIPS 28, 2503–2511.
  https://papers.nips.cc/paper/5656-hidden-technical-debt-in-machine-learning-systems.pdf
- Breck, E. et al. (2017). *The ML Test Score: A Rubric for ML Production Readiness and Technical Debt
  Reduction*. IEEE Big Data. https://research.google/pubs/pub46555/
- Bouthillier, X. et al. (2021). *Accounting for Variance in Machine Learning Benchmarks*. MLSys.
  https://arxiv.org/abs/2103.03098
- Varoquaux, G., Cheplygina, V. (2022). *Machine learning for medical imaging: methodological failures
  and recommendations for the future*. npj Digital Medicine 5, 48. DOI 10.1038/s41746-022-00592-y.
  Preprint: https://arxiv.org/abs/2103.10292
- DeGrave, A. J., Janizek, J. D., Lee, S.-I. (2021). *AI for radiographic COVID-19 detection selects
  shortcuts over signal*. Nature Machine Intelligence 3, 610–619. DOI 10.1038/s42256-021-00338-7.
- Mitchell, M. et al. (2019). *Model Cards for Model Reporting*. FAT*. DOI 10.1145/3287560.3287596.
  https://arxiv.org/abs/1810.03993
- FDA, Health Canada, MHRA (2021). *Good Machine Learning Practice for Medical Device Development:
  Guiding Principles*. https://www.fda.gov/medical-devices/software-medical-device-samd/good-machine-learning-practice-medical-device-development-guiding-principles
