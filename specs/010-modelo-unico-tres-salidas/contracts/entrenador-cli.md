# Contrato de línea de comandos: `scripts/entrenar_unico.py`

Interfaz que usan los cuadernos de Colab y los tests. Se escribe antes que el código (Principio I).

```text
python scripts/entrenar_unico.py
    --manifiestos CARPETA          # manifiesto_unne.csv, manifiesto_vetxray.csv y la caché de imágenes (Drive)
    --cabezas {0,1,2,1+2,0+1+2}    # qué salidas se entrenan; define la alternativa
    --alternativa {a,b,c,mezclada,linea_base}
    --receta {completa,parcial}
    --ponderacion {igual,equilibrada}      # solo con más de una cabeza
    --semilla N                    # 42, 43 o 44; no cambia la partición
    --epocas N
    --procesamiento ig1            # versión del procesamiento común
    --variante-imagen {jpg454,png16}
    --carpeta-resultados CARPETA   # Drive: punto de control, probabilidades (.npz), ONNX
    --reanudar                     # continúa la MISMA corrida desde la última época completa
    --prueba                       # humo: datos sintéticos, 1 época, humo=si en el registro
    --mlflow {si,no}
    --mlflow-dir CARPETA           # registro de MLflow; vacio: <Drive>/mlflow en Colab, ./mlflow afuera
    --nombre-corrida TEXTO
    --n-vx N                       # placas de VetXRay para la cabeza de region; 0 = linea base solo UNNE (defecto 2500)
    --sin-vetxray-region           # igual que --n-vx 0
    --variaciones-aspecto {si,no}  # defecto si: variaciones de aspecto iguales para toda placa (D8)
    --variaciones-geometria {si,no}  # defecto no: giro, acercamiento y corrimiento leves, iguales para toda placa (solo exploracion, FR-036)
    --variante <nombre>            # exploracion (FR-036): grupo de semillas propio, sin version registrada y fuera de la tabla de decision
    --candidato <sufijo>           # corrida del protocolo con grupo de semillas propio (FR-037): registra version y entra en la tabla (fila a_<receta>_<pond>_<sufijo>)
    --etiquetas-externas <csv>     # veredictos anonimos de la UNNE (stem, grupo, y_nosano): SOLO la evaluacion los lee (T5, FR-027)
    --registrar-modelo {si,no}     # defecto si: exporta el ONNX y lo registra como version retadora si la corrida termino y no es de humo
    --batch N  --lr X  --backbone-lr-factor X   # defectos: 16, el de la receta (completa 1e-4, parcial 1e-3), 0.1
    --base {densenet,mini}         # mini: base diminuta solo para pruebas; --prueba la usa sola
    --amp {auto,no}
```

**Salidas** en `--carpeta-resultados`: `reanudar.pt` (por época), `modelo_<semilla>.pt`, `probs_<semilla>.npz`
(probabilidades por placa, por cabeza y rol; sin nombres), `modelo_<semilla>.onnx` y `resultados_<semilla>.json`
(métricas agregadas, `mejor_epoca` y huellas; el registro se alimenta de este mismo archivo). Nada de eso contiene identificadores.

**Códigos de salida**: 0 terminó; 1 error de datos (placas faltantes, grupos compartidos entre roles, manifiesto
inválido); 2 punto de control de otra partición o de otra semilla (no reanuda).

**Reglas**: el registro nunca interrumpe el entrenamiento; con `--mlflow no` el archivo de resultados queda
idéntico byte a byte (SC-004 de la spec 009); las etiquetas sano / no sano de la UNNE nunca se leen aquí.

Otros comandos de la funcionalidad:

| Comando | Para qué |
|---|---|
| `python -m scripts.preparar_manifiestos` | arma manifiestos, partición de tres vías y las 2.500 de VetXRay |
| `python -m scripts.medir_fuente` | prueba de fuente (D7) en las tres condiciones |
| `python -m scripts.medir_confianza` | mismas imágenes en dos modelos; confianza por fuente (FR-032) |
| `python -m src.decision` | tabla de decisión desde el registro (FR-016) |
| `python -m src.registro_modelos` | registrar versiones y mover alias; `promover` exige `--aprobado-por` |
| `python scripts/verificar_png_unne.py` | verificación previa a subir los `.png` (FR-026) |
