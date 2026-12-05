# Guía de validación rápida: Seguimiento de mediciones con MLflow

Escenarios ejecutables para comprobar la funcionalidad de punta a punta. Detalle de campos en [data-model.md](data-model.md) y [contracts/registro-medicion.yaml](contracts/registro-medicion.yaml).

**Prerrequisitos**: `venv` activo, `pip install -r requirements.txt`. Todos los datos de estas pruebas son sintéticos; no hace falta Drive ni GPU.

## 1. Tests del núcleo, los adaptadores y el importador (sin torch)

```bash
pytest tests/test_seguimiento_*.py tests/test_harness_seguimiento.py tests/test_sincronizar_cuadernos.py tests/test_entrenar_seguimiento.py -v
```

Esperado: todos pasan. Cubren FR-001 a FR-004, FR-008 a FR-010, FR-012 a FR-014.

## 2. Registrar una medición de humo (Historia 1)

```bash
# con un particion.csv + jpg sintéticos (la misma forma que VetXRay), carpeta de registro propia:
VETVISION_MLFLOW_DIR=mlflow python scripts/vetxray_etapa1.py --data-dir <jpg> --particion <particion.csv> --out <salida> --brazos sonda --muestra 100 --workers 2
python -m src.seguimiento listar --db mlflow/mlflow.db
```

Esperado: una corrida por medición en `vetxray-etapa1` (sonda y los dos controles) con `origen=registrada`, `humo=si`, `estado_medicion=terminada`, `huella_particion`, `commit`, `n` y `n_pacientes`.

## 3. Tres semillas y resumen (Historia 2)

```bash
# el mismo comando con --semilla 0, 1 y 2
python -m src.seguimiento resumir --db mlflow/mlflow.db
```

Esperado: un grupo con 3 corridas, media y desvío de la AUC, y **una sola** huella de partición. Si se mezclan huellas, el resumen lo avisa.

## 4. Importar lo anterior (Historia 3)

```bash
python scripts/importar_mediciones_mlflow.py <carpeta_de_resultados> --etapa 1 --db mlflow/mlflow.db
python scripts/importar_mediciones_mlflow.py <carpeta_de_resultados> --etapa 1 --db mlflow/mlflow.db   # repetir
```

Esperado: la primera crea corridas con `origen=importada`; la segunda informa «0 nuevas, N ya importadas».

## 5. El registro no rompe la medición (Historia 4)

```bash
VETVISION_MLFLOW=no python scripts/<medicion>.py ...        # registro apagado
VETVISION_MLFLOW_DIR=<un archivo, no una carpeta> python scripts/<medicion>.py ...   # registro roto
```

Esperado: la medición termina y su `resultados.json` es idéntico byte a byte al de una corrida con registro (verificado con `sha256sum`); con el registro roto avisa «desactivado».

## 6. Harness (Historia 5)

```bash
python -m harness seguimiento                       # contrato vs código
python -m harness seguimiento --db mlflow/mlflow.db # además valida las corridas del registro
python -m harness                                   # todo
```

Esperado: `OK` con un registro válido; `FALLA` con una corrida a la que se le borra una etiqueta obligatoria o a la que se le agrega un valor con forma de ID (`0000-1`).

## 7. Comparar en la interfaz

```bash
python -m mlflow ui --backend-store-uri sqlite:///mlflow/mlflow.db
```

Abrir `http://localhost:5000`, elegir el experimento `vetxray-etapa1`, marcar dos corridas y pulsar **Compare**.
