# Guía de validación rápida: Modelo único con tres salidas

**Fecha**: 2026-12-06 | **Spec**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Valida la funcionalidad de punta a punta con datos **sintéticos y ficticios** (sin pacientes reales). Los
detalles de formatos están en [data-model.md](data-model.md) y [contracts/](contracts/); no se repiten acá.

## Prerrequisitos

```powershell
venv\Scripts\activate
pip install -r requirements.txt          # incluye mlflow>=3.0
python -m harness                        # línea base: 0 fallas
```

## 1. Cimientos locales (H1, sin GPU)

```powershell
pytest tests/test_unico_manifiesto.py tests/test_unico_particion.py tests/test_unico_imagen_comun.py -v
pytest tests/test_unico_perdida.py tests/test_unico_tres_salidas.py tests/test_unico_png.py tests/test_unico_png16.py -v
```

Esperado: la partición no comparte ningún grupo entre roles; las 2.500 salen con la cuota por fuente (con un
aviso si Fuji no alcanza); una placa de VetXRay no aporta a la cabeza de región y una de la UNNE aporta solo a ella;
una cabeza sin etiquetas en el lote da pérdida 0 sin NaN.

## 2. Prueba de humo del entrenador

```powershell
python scripts/entrenar_unico.py --prueba --cabezas 0+1+2 --alternativa a --receta parcial --ponderacion igual ^
    --semilla 42 --epocas 1 --carpeta-resultados salida_prueba --mlflow-dir salida_prueba/mlf
python -m src.seguimiento listar --db salida_prueba/mlf/mlflow.db
```

Esperado: **tres** corridas (una por experimento) unidas por `modelo_unico`, marcadas `humo=si`, con las 8 etiquetas
obligatorias y las opcionales; un `.onnx` con tres salidas nombradas (`modelo_42.onnx`); como es de humo, **no** se registra como versión retadora. Repetir con `--reanudar` no crea corridas
nuevas. Con `--mlflow no`, `resultados_42.json` queda idéntico byte a byte.

## 3. Prueba de fuente con dos «fuentes» sintéticas

```powershell
python scripts/medir_fuente.py --prueba --salida salida_fuente --mlflow no
```

Esperado: con las dos fuentes sintéticas distintas solo en nitidez, la sonda de embeddings las separa
(`sin_igualar`) y deja de separarlas con `ig1` (balanced accuracy ≤ 0,70 y baja ≥ 0,10).

## 4. Registro de modelos

```powershell
python -m src.registro_modelos registrar --db salida_prueba/mlf/mlflow.db --modelo vetvision-unico --onnx salida_prueba/modelo_42.onnx --corrida-origen prueba
python -m src.registro_modelos listar --db salida_prueba/mlf/mlflow.db
```

Esperado: una versión con `rol=retador`, firma de tres salidas y la corrida de origen; recargarla da la misma salida
que el ONNX original (diferencia ≤ 1e-3 y misma decisión en el 100 % de las placas de la prueba). `promover` sin
`--aprobado-por` se rechaza y `models/` queda idéntico.

## 5. Harness y privacidad

```powershell
python -m harness seguimiento --db salida_prueba/mlf/mlflow.db
python -m harness guardia
python -m harness
```

Esperado: 0 fallas. Una etiqueta o parámetro con forma de ID (por ejemplo `0000-1`) hace fallar el chequeo sin
imprimir el valor.

## 6. Verificación de los `.png` (antes de subirlos)

```powershell
python scripts/verificar_png_unne.py --png-dir <carpeta_local_de_pngs> --anonimizada <carpeta_dataset_anonimizado> --hoja salida_png/contactos.png
```

Esperado: código 0 solo si no hay archivos acompañantes, ni texto en los metadatos del `.png`, ni nombres con forma
de identificador. La hoja de contactos se revisa **a ojo** antes de subir: el programa no puede ver texto grabado
en los píxeles.

## 7. En Colab (H0 y siguientes)

1. Subir la rama `010-modelo-unico-tres-salidas` (requiere tu aprobación de push) y abrir el cuaderno
   `colab_unico_00_preparar.ipynb`.
2. Correr la corrida de humo; comprobar que aparece en `ResultadosdeEntrenamientoVetVision/mlflow/mlflow.db`.
3. Seguir el orden H2 a H5 del plan. Un corte de sesión se resuelve volviendo a ejecutar la celda de lanzamiento
   (continúa desde la última época).

## Resultado de recorrerla (2026-12-06, solo secciones 1 a 5; la 6 y la 7 necesitan los `.png` y Colab)

- Humo del entrenador: 3 corridas `terminada` (`humo=si`), `modelo_42.onnx` con las tres salidas, sin versión retadora (corrida de humo).
- Prueba de fuente sintética: `sin_igualar` 1,000; `ig1` 0,469; `ig1+variaciones` 0,542 (balanced accuracy de la sonda de embeddings; datos ficticios, no es un resultado del proyecto).
- Registro de versiones: versión 1 de `vetvision-unico` con `rol=retador`; `python -m harness seguimiento`: 4 corridas verificadas, 0 fallas.
