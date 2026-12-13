# Especificación de la funcionalidad: Seguimiento de todas las mediciones con MLflow

**Rama de la funcionalidad**: `009-vetxray-prueba` (no se creó una rama nueva: hay cambios sin commit de la integración Etapa 0 + Colab, `docs/MLFLOW.md`, que esta funcionalidad extiende)

**Creada**: 2026-11-25

**Estado**: Borrador

**Entrada**: Descripción del usuario: "Seguimiento de experimentos con MLflow para todas las mediciones del proyecto: extender el registro que hoy cubre solo el entrenamiento de la Etapa 0 en Colab a las mediciones de las Etapas 1 y 2 sobre VetXRay y UNNE. Una sola vista comparable de cada corrida con datos usados, huella de partición por paciente, semilla, AUC con IC95 por bootstrap sobre pacientes, n, commit y parámetros; mediciones repetidas con 3 semillas para ver el ruido; registro compartido y tolerante a fallos; un experimento por etapa en el mismo registro; importador de las mediciones ya hechas, marcadas como importadas con parámetros reconstruidos; sin datos personales; compatible con Colab y con ejecución local; verificable por el harness y con tests."

## Contexto y datos reales observados *(Principio II)*

- Hoy solo el entrenamiento de la Etapa 0 en Colab se registra (`scripts/entrenar_rapido_colab.py`, `docs/MLFLOW.md`). Las mediciones de las Etapas 1 y 2 salen como archivos `resultados*.json` y `predicciones_unne.csv` en carpetas de Drive, y sus cifras se copian a mano a `ENTRENAMIENTOS.md` y a las bitácoras.
- Scripts de medición existentes y su salida: `vetxray_etapa1.py` (brazos sonda/parcial/completo, 5 folds por paciente, semilla única por defecto), `vetxray_etapa2.py` (AUC por hallazgo con IC95 por bootstrap de pacientes), `vetxray_variantes.py` (variantes de la Etapa 1, regla de aceptación fija), `vetxray_a_unne.py` (entrena con VetXRay y mide en la UNNE, una sola medición), `etapa1_comparacion.py` (UNNE vs VetXRay vs ambas, `--repeticiones`), `etapa1_colab.py` (exploratoria, 3 repeticiones, control con etiquetas barajadas).
- Cifras vigentes que deben poder rastrearse a una corrida: Etapa 1 AUC 0,8125 en perros de VetXRay (n = 5.899); Etapa 1 AUC 0,57 en la UNNE (n = 98 pacientes con veredicto); AUC por hallazgo de la Etapa 2 en perros.
- Casi todas las mediciones de VetXRay se hicieron con una sola semilla: no se conoce su variación por azar.

## Escenarios de usuario y pruebas *(obligatorio)*

### Historia de usuario 1 - Ver y comparar todas las mediciones en una sola vista (Prioridad: P1)

Quien analiza resultados (Stiven, Lucas) abre una sola herramienta y ve, para cada medición de las Etapas 0, 1 y 2, sus parámetros, sus datos, su AUC con intervalo de confianza y su n, y puede ponerlas lado a lado.

**Por qué esta prioridad**: es el objetivo de la funcionalidad: hoy las cifras están dispersas y no se pueden comparar con fiabilidad.

**Prueba independiente**: ejecutar una medición de la Etapa 1 en modo de humo (muestra pequeña) y comprobar que aparece una corrida con todos los campos requeridos en el experimento de la Etapa 1.

**Escenarios de aceptación**:

1. **Dado** una medición de la Etapa 1 o 2 que termina bien, **Cuando** se consulta el registro, **Entonces** existe una corrida con: datos usados, huella de la partición por paciente, semilla, n, AUC con IC95, commit y parámetros del comando.
2. **Dado** corridas de distintas etapas, **Cuando** se abre la vista de comparación, **Entonces** cada etapa tiene su propio experimento y las corridas de una misma etapa se pueden comparar entre sí.
3. **Dado** dos corridas con distinta huella de partición, **Cuando** se comparan, **Entonces** la diferencia de partición es visible (no se presentan como comparables sin aviso).

---

### Historia de usuario 2 - Medir el ruido con tres semillas (Prioridad: P1)

Para las mediciones principales (Etapa 1 sobre VetXRay, Etapa 1 sobre la UNNE y Etapa 2) se repite la medición con 3 semillas y se ve cuánto varía el resultado solo por azar.

**Por qué esta prioridad**: sin eso no se sabe si una diferencia entre dos recetas es real o casualidad; es la debilidad principal de las mediciones actuales.

**Prueba independiente**: correr una medición con 3 semillas en modo de humo y comprobar que quedan 3 corridas del mismo grupo, con una vista que muestre media y dispersión de la AUC.

**Escenarios de aceptación**:

1. **Dado** una medición lanzada con 3 semillas, **Cuando** terminan, **Entonces** quedan 3 corridas enlazadas a un mismo grupo y se informa la media y la dispersión de la AUC.
2. **Dado** que las 3 semillas comparten la partición por paciente, **Cuando** se revisa el registro, **Entonces** la huella de partición es igual en las 3 y solo cambia la semilla de entrenamiento.
3. **Dado** que una de las 3 semillas falla, **Cuando** terminan las otras dos, **Entonces** las dos corridas completas quedan registradas y la fallida figura como fallida, sin ocultarla.

---

### Historia de usuario 3 - Importar las mediciones ya hechas (Prioridad: P2)

Las mediciones anteriores (sus resultados guardados en Drive) se cargan al registro para tener historia, marcadas de forma inequívoca como importadas.

**Por qué esta prioridad**: da contexto histórico, pero sus parámetros no se registraron en su momento y hay que reconstruirlos; es menos fiable que lo registrado en vivo.

**Prueba independiente**: importar un archivo de resultados de ejemplo y comprobar que la corrida resultante lleva la marca «importada» y la lista de parámetros reconstruidos.

**Escenarios de aceptación**:

1. **Dado** un archivo de resultados anterior, **Cuando** se importa, **Entonces** se crea una corrida marcada como «importada, parámetros reconstruidos», con las métricas tal como estaban en el archivo.
2. **Dado** un parámetro que no se puede reconstruir con certeza, **Cuando** se importa, **Entonces** queda como «desconocido» y no se inventa un valor.
3. **Dado** que el mismo archivo se importa dos veces, **Cuando** termina la segunda importación, **Entonces** no hay corridas duplicadas.

---

### Historia de usuario 4 - Que registrar nunca rompa una medición (Prioridad: P1)

Una medición larga en Colab no se interrumpe si el registro falla (disco lleno, Drive lento, librería ausente).

**Por qué esta prioridad**: una sesión de Colab cuesta horas de GPU; perderla por el seguimiento sería peor que no tenerlo.

**Prueba independiente**: forzar un fallo del registro y comprobar que la medición termina y que sus resultados en archivo son idénticos a los de una corrida sin registro.

**Escenarios de aceptación**:

1. **Dado** que el registro no está disponible, **Cuando** corre una medición, **Entonces** la medición termina con normalidad y avisa que no se registró.
2. **Dado** que una sesión de Colab se corta y se reanuda, **Cuando** continúa, **Entonces** la corrida registrada sigue siendo la misma, sin duplicados.

---

### Historia de usuario 5 - Verificar el registro con el harness (Prioridad: P3)

El harness del repositorio comprueba que las mediciones registradas cumplen el contrato (campos obligatorios, sin datos personales).

**Por qué esta prioridad**: protege la calidad del registro a largo plazo, pero la funcionalidad aporta valor sin ella.

**Prueba independiente**: ejecutar `python -m harness` con una corrida válida y con una que viole el contrato.

**Escenarios de aceptación**:

1. **Dado** una corrida a la que le falta un campo obligatorio o que contiene un identificador de paciente, **Cuando** corre el harness, **Entonces** falla señalando la corrida y el motivo.

### Casos límite

- Una medición se interrumpe a mitad: la corrida queda como incompleta y no se confunde con una terminada.
- Dos sesiones escriben al mismo registro a la vez en Colab: se advierte en la documentación y la segunda no destruye lo ya registrado (ver supuestos).
- La medición no produce AUC (clase única en un fold, n demasiado pequeño): se registra sin AUC y con el motivo, no con un valor inventado.
- Cifras con IC95 por bootstrap sobre pocos pacientes: se registra el n de pacientes para que se vea que el intervalo es ancho.
- Nombres o IDs reales de pacientes aparecen en un parámetro, una etiqueta o un nombre de archivo: no deben llegar al registro (solo conteos).
- El registro se crea en Colab y se abre en Windows: debe poder leerse sin depender de rutas absolutas de Colab.

## Requisitos *(obligatorio)*

### Requisitos funcionales

- **FR-001**: El sistema DEBE registrar cada medición de las Etapas 1 y 2 (los scripts de VetXRay y UNNE listados en el contexto) como una corrida con: nombre, datos usados, huella de la partición por paciente, semilla, n de imágenes y de pacientes, AUC con IC95 por bootstrap de pacientes, commit y parámetros del comando.
- **FR-002**: El sistema DEBE guardar las corridas de cada etapa en un experimento propio (Etapa 0, Etapa 1, Etapa 2) dentro de un mismo registro único.
- **FR-003**: El sistema DEBE ofrecer una función de registro compartida por todos los scripts, de modo que todos registren los mismos campos con los mismos nombres.
- **FR-004**: Un fallo del registro NUNCA DEBE interrumpir ni alterar el resultado de una medición; solo se avisa.
- **FR-005**: El sistema DEBE permitir repetir una medición principal con 3 semillas, agrupar esas corridas y reportar media y dispersión de la AUC.
- **FR-006**: Las 3 semillas de un grupo DEBEN compartir la misma partición por paciente; solo cambia el azar del entrenamiento.
- **FR-007**: El sistema DEBE registrar la huella de la partición en cada corrida y hacer visible cuando dos corridas comparadas no la comparten.
- **FR-008**: El sistema DEBE importar mediciones anteriores desde sus archivos de resultados, marcándolas como «importada» y listando qué parámetros fueron reconstruidos; los parámetros inciertos DEBEN quedar como «desconocido».
- **FR-009**: La importación DEBE ser idempotente: importar dos veces el mismo archivo no crea duplicados.
- **FR-010**: El sistema NO DEBE registrar nombres, IDs reales ni cualquier identificador de paciente o dueño: solo conteos y la huella de partición.
- **FR-011**: El registro DEBE funcionar en Colab (trabajando en el disco local de la sesión y volcando a Drive de forma segura) y en ejecución local, y ser legible en otra máquina sin depender de rutas absolutas del origen.
- **FR-012**: Una corrida reanudada tras un corte DEBE continuar el mismo registro, sin duplicados.
- **FR-013**: Una medición fallida o interrumpida DEBE quedar visible como tal en el registro.
- **FR-014**: Cuando una medición no puede calcular la AUC, DEBE registrarse sin ese valor y con el motivo.
- **FR-015**: El harness DEBE verificar que las corridas registradas incluyen los campos obligatorios y que ningún valor contiene identificadores de pacientes.
- **FR-016**: Toda dependencia nueva DEBE declararse en `requirements.txt` en el mismo cambio, y la documentación (`docs/MLFLOW.md`) DEBE actualizarse con el uso, los límites y la comparación entre Drives.

### Entidades clave

- **Corrida**: una ejecución de una medición. Atributos: etapa, nombre, estado (terminada, fallida, incompleta), origen (registrada en vivo o importada), semilla, datos usados, huella de partición, n de imágenes y pacientes, AUC con IC95, commit, parámetros.
- **Grupo de semillas**: conjunto de corridas que solo difieren en la semilla; tiene media y dispersión de la AUC.
- **Experimento**: agrupación por etapa (0, 1, 2).
- **Corrida importada**: corrida cuyos parámetros se reconstruyeron a partir de un archivo de resultados; lleva la lista de parámetros reconstruidos y los desconocidos.

## Criterios de éxito *(obligatorio)*

### Resultados medibles

- **SC-001**: El 100 % de las mediciones nuevas de las Etapas 1 y 2 quedan registradas con todos los campos obligatorios, comprobado por el harness.
- **SC-002**: Una persona puede comparar dos mediciones cualesquiera de la misma etapa en menos de 2 minutos desde que abre la vista, sin abrir archivos de Drive.
- **SC-003**: Para las tres mediciones principales (Etapa 1 en VetXRay, Etapa 1 en la UNNE, Etapa 2) existe un grupo de 3 semillas con media y dispersión de la AUC.
- **SC-004**: Con el registro deshabilitado o roto, el 100 % de las mediciones termina y produce resultados idénticos a los de una corrida sin registro.
- **SC-005**: Ninguna corrida del registro contiene un identificador de paciente (verificado por el harness y por un test).
- **SC-006**: Importar los resultados históricos disponibles deja cada medición con su marca de «importada» y 0 duplicados al repetir la importación.
- **SC-007**: Las cifras que se citan en el documento de entrega (AUC de las Etapas 0, 1 y 2) se pueden rastrear a una corrida concreta del registro.

## Supuestos

- Los usuarios son Stiven y Lucas; cada uno tiene su propio Drive y por lo tanto su propio registro. Combinar registros de dos personas queda como procedimiento manual documentado, no automático.
- Se mantiene una sola sesión de Colab escribiendo a la vez por registro (límite ya documentado en `docs/MLFLOW.md`).
- Las 3 semillas se aplican a las mediciones principales; las exploratorias o de humo no están obligadas a repetirse.
- Las mediciones anteriores se importan desde los archivos de resultados que existan en Drive; los que no se encuentren no se reconstruyen de memoria.
- Los cuadernos de las Corridas 8, 8b y 9 conservan el script con el que se corrieron y no se modifican (reproducibilidad).
- No se agrega servidor de seguimiento remoto ni servicio de terceros: el registro es un archivo local/Drive, coherente con la protección de datos (Principio IV).
- Alcance: Etapas 0, 1 y 2. Registrar la evaluación de la app web o la latencia queda fuera de esta funcionalidad.
- Las dos funcionalidades de seguimiento (Etapa 0 ya hecha y esta) comparten el mismo archivo de registro y el mismo vocabulario de campos.
