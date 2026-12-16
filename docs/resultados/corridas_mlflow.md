# Resultados por corrida, exportados del registro de mediciones

Origen: `mlflow.db del 10/12/2026 (Google Drive del equipo)`. Generado con `scripts/exportar_resultados_mlflow.py`; no se edita a mano.

Corridas de medicion terminadas: 116 (6 de humo, de 1 epoca, que no se promedian). Metrica por etapa, la de la regla de decision: Etapa 0, exactitud balanceada; Etapa 1, AUC; Etapa 2, AUC macro de los hallazgos informados (cardiomegaly, alveolar_pattern, bronchial_pattern, pleural_effusion, interstitial_pattern). Las horas estan en UTC. El desvio es el muestral entre semillas. La tabla completa, con intervalos de confianza y demas metricas, esta en `corridas_mlflow.csv`.

## Resumen por configuracion

| Etapa | Corrida | Alternativa | Cabezas | Receta | Ponderacion | Variante / candidato | Epocas | Datos | Semillas | Metrica | Media | Desvio | Primera corrida (UTC) | Grupo | Commit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | unico_mezclada_0_completa | mezclada | 0 | completa | no_aplica | - | 15 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9066 | 0,0048 | 2026-12-07 00:53 | 2bd20bc2594a | 0829659 |
| 0 | corrida4_remedida | linea_base | 0 |  |  | - | - | unne | - | exactitud balanceada | 0,8896 | sin repeticion | 2026-12-07 12:05 | ed0c345d9ed0 | 5685334 |
| 0 | unico_linea_base_0_completa | linea_base | 0 | completa | no_aplica | - | 15 | unne | 42,43,44 | exactitud balanceada | 0,8970 | 0,0048 | 2026-12-07 17:18 | e373b9cc7ccb | 7d1453b |
| 0 | unico_a_0+1+2_completa | a | 0+1+2 | completa | igual | - | 15 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9018 | 0,0070 | 2026-12-07 20:30 | 590af9e8119d | 7d1453b |
| 0 | unico_a_0+1+2_parcial | a | 0+1+2 | parcial | igual | - | 15 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9121 | 0,0039 | 2026-12-07 23:07 | a0210d45f660 | 7d1453b |
| 0 | unico_a_0+1+2_completa | a | 0+1+2 | completa | equilibrada | - | 15 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,8958 | 0,0033 | 2026-12-08 00:50 | c0b12964fa3a | 7d1453b |
| 0 | unico_a_0+1+2_parcial | a | 0+1+2 | parcial | equilibrada | - | 15 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9115 | 0,0052 | 2026-12-08 15:11 | e4dd1b4eafff | 41c8de4 |
| 0 | unico_a_0+1+2_parcial_x_e30 | a | 0+1+2 | parcial | igual | e30 | 30 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9176 | 0,0010 | 2026-12-09 16:19 | 9b221b34cd07 | b4ba979 |
| 0 | unico_a_0+1+2_parcial_x_sin_aspecto | a | 0+1+2 | parcial | igual | sin_aspecto | 15 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9170 | 0,0022 | 2026-12-09 16:47 | 3d107e9b2f08 | b4ba979 |
| 0 | unico_a_0+1+2_parcial_x_geometria | a | 0+1+2 | parcial | igual | geometria | 15 | vetxray+unne | 42 | exactitud balanceada | 0,9045 | sin repeticion | 2026-12-09 17:00 | 11c03d869fac | b4ba979 |
| 0 | unico_a_0+1+2_parcial_x_geometria_e30 | a | 0+1+2 | parcial | igual | geometria_e30 | 30 | vetxray+unne | 42 | exactitud balanceada | 0,9048 | sin repeticion | 2026-12-09 17:15 | e0c8092353a2 | b4ba979 |
| 0 | unico_a_0+1+2_parcial_x_lr_bajo | a | 0+1+2 | parcial | igual | lr_bajo | 15 | vetxray+unne | 42 | exactitud balanceada | 0,8975 | sin repeticion | 2026-12-09 17:42 | 2ac5626e2d0b | b4ba979 |
| 0 | unico_a_0+1+2_parcial_x_e60 | a | 0+1+2 | parcial | igual | e60 | 60 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9180 | 0,0024 | 2026-12-09 22:40 | 635a78e6ac9e | 27e2549 |
| 0 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | a | 0+1+2 | parcial | igual | e60_sin_aspecto | 60 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9139 | 0,0041 | 2026-12-10 01:25 | f51d010f4a29 | 27e2549 |
| 0 | unico_a_0+1+2_parcial_e60 | a | 0+1+2 | parcial | igual | e60 | 60 | vetxray+unne | 42,43,44 | exactitud balanceada | 0,9159 | 0,0026 | 2026-12-10 11:59 | 6351b15869dc | 1e727df |
| 1 | unico_linea_base_1_parcial | linea_base | 1 | parcial | no_aplica | - | 12 | vetxray | 42,43,44 | AUC | 0,7888 | 0,0041 | 2026-12-07 18:47 | 94e31794ea29 | 7d1453b |
| 1 | unico_a_0+1+2_completa | a | 0+1+2 | completa | igual | - | 15 | vetxray+unne | 42,43,44 | AUC | 0,7984 | 0,0117 | 2026-12-07 20:30 | 1fb197551b03 | 7d1453b |
| 1 | unico_a_0+1+2_parcial | a | 0+1+2 | parcial | igual | - | 15 | vetxray+unne | 42,43,44 | AUC | 0,7891 | 0,0016 | 2026-12-07 23:07 | 7376a49818f9 | 7d1453b |
| 1 | unico_b_1+2_parcial | b | 1+2 | parcial | igual | - | 12 | vetxray | 42,43,44 | AUC | 0,7962 | 0,0016 | 2026-12-08 00:16 | c5ab25aaedfa | 7d1453b |
| 1 | unico_a_0+1+2_completa | a | 0+1+2 | completa | equilibrada | - | 15 | vetxray+unne | 42,43,44 | AUC | 0,8038 | 0,0106 | 2026-12-08 00:50 | 142cf1a390d5 | 7d1453b |
| 1 | unico_a_0+1+2_parcial | a | 0+1+2 | parcial | equilibrada | - | 15 | vetxray+unne | 42,43,44 | AUC | 0,7894 | 0,0025 | 2026-12-08 15:11 | 742f9159ea2d | 41c8de4 |
| 1 | unico_a_0+1+2_parcial_x_e30 | a | 0+1+2 | parcial | igual | e30 | 30 | vetxray+unne | 42,43,44 | AUC | 0,8107 | 0,0044 | 2026-12-09 16:19 | 8d3f57ec3965 | b4ba979 |
| 1 | unico_a_0+1+2_parcial_x_sin_aspecto | a | 0+1+2 | parcial | igual | sin_aspecto | 15 | vetxray+unne | 42,43,44 | AUC | 0,8067 | 0,0052 | 2026-12-09 16:47 | a926582ac1b9 | b4ba979 |
| 1 | unico_a_0+1+2_parcial_x_geometria | a | 0+1+2 | parcial | igual | geometria | 15 | vetxray+unne | 42 | AUC | 0,7867 | sin repeticion | 2026-12-09 17:00 | 7580b25d12c4 | b4ba979 |
| 1 | unico_a_0+1+2_parcial_x_geometria_e30 | a | 0+1+2 | parcial | igual | geometria_e30 | 30 | vetxray+unne | 42 | AUC | 0,8091 | sin repeticion | 2026-12-09 17:15 | e09e3bfcafa5 | b4ba979 |
| 1 | unico_a_0+1+2_parcial_x_lr_bajo | a | 0+1+2 | parcial | igual | lr_bajo | 15 | vetxray+unne | 42 | AUC | 0,7562 | sin repeticion | 2026-12-09 17:42 | df05fa86f5a0 | b4ba979 |
| 1 | unico_a_0+1+2_parcial_x_e60 | a | 0+1+2 | parcial | igual | e60 | 60 | vetxray+unne | 42,43,44 | AUC | 0,8143 | 0,0110 | 2026-12-09 22:40 | d2420064a008 | 27e2549 |
| 1 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | a | 0+1+2 | parcial | igual | e60_sin_aspecto | 60 | vetxray+unne | 42,43,44 | AUC | 0,8215 | 0,0073 | 2026-12-10 01:25 | 5d91d8eb4509 | 27e2549 |
| 1 | unico_a_0+1+2_parcial_e60 | a | 0+1+2 | parcial | igual | e60 | 60 | vetxray+unne | 42,43,44 | AUC | 0,8103 | 0,0046 | 2026-12-10 11:59 | 7d006c9fd098 | 1e727df |
| 2 | unico_linea_base_2_parcial | linea_base | 2 | parcial | no_aplica | - | 12 | vetxray | 42,43,44 | AUC macro de 5 hallazgos | 0,7713 | 0,0045 | 2026-12-07 19:16 | 65f3dc544583 | 7d1453b |
| 2 | unico_a_0+1+2_completa | a | 0+1+2 | completa | igual | - | 15 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7586 | 0,0113 | 2026-12-07 20:30 | 4cc6f66debe9 | 7d1453b |
| 2 | unico_a_0+1+2_parcial | a | 0+1+2 | parcial | igual | - | 15 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7725 | 0,0049 | 2026-12-07 23:07 | ff4f6ed5da11 | 7d1453b |
| 2 | unico_b_1+2_parcial | b | 1+2 | parcial | igual | - | 12 | vetxray | 42,43,44 | AUC macro de 5 hallazgos | 0,7747 | 0,0015 | 2026-12-08 00:16 | 0ada48cb94d8 | 7d1453b |
| 2 | unico_a_0+1+2_completa | a | 0+1+2 | completa | equilibrada | - | 15 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7646 | 0,0101 | 2026-12-08 00:50 | 24832b6dc25a | 7d1453b |
| 2 | unico_a_0+1+2_parcial | a | 0+1+2 | parcial | equilibrada | - | 15 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7733 | 0,0045 | 2026-12-08 15:11 | 68fd9113f9b0 | 41c8de4 |
| 2 | unico_a_0+1+2_parcial_x_e30 | a | 0+1+2 | parcial | igual | e30 | 30 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7928 | 0,0013 | 2026-12-09 16:19 | 6800ef0e1e44 | b4ba979 |
| 2 | unico_a_0+1+2_parcial_x_sin_aspecto | a | 0+1+2 | parcial | igual | sin_aspecto | 15 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7890 | 0,0006 | 2026-12-09 16:47 | f0ace9cd8f1f | b4ba979 |
| 2 | unico_a_0+1+2_parcial_x_geometria | a | 0+1+2 | parcial | igual | geometria | 15 | vetxray+unne | 42 | AUC macro de 5 hallazgos | 0,7703 | sin repeticion | 2026-12-09 17:00 | 77b39d2c6c67 | b4ba979 |
| 2 | unico_a_0+1+2_parcial_x_geometria_e30 | a | 0+1+2 | parcial | igual | geometria_e30 | 30 | vetxray+unne | 42 | AUC macro de 5 hallazgos | 0,7887 | sin repeticion | 2026-12-09 17:15 | 55cdd5a460be | b4ba979 |
| 2 | unico_a_0+1+2_parcial_x_lr_bajo | a | 0+1+2 | parcial | igual | lr_bajo | 15 | vetxray+unne | 42 | AUC macro de 5 hallazgos | 0,7460 | sin repeticion | 2026-12-09 17:42 | f09aea7a84a7 | b4ba979 |
| 2 | unico_a_0+1+2_parcial_x_e60 | a | 0+1+2 | parcial | igual | e60 | 60 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7994 | 0,0113 | 2026-12-09 22:40 | 2c84f6052b95 | 27e2549 |
| 2 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | a | 0+1+2 | parcial | igual | e60_sin_aspecto | 60 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7958 | 0,0016 | 2026-12-10 01:25 | 70eb2e3b3048 | 27e2549 |
| 2 | unico_a_0+1+2_parcial_e60 | a | 0+1+2 | parcial | igual | e60 | 60 | vetxray+unne | 42,43,44 | AUC macro de 5 hallazgos | 0,7921 | 0,0050 | 2026-12-10 11:59 | 2ba41c88d56d | 1e727df |

## Corridas, una por fila

| Fecha (UTC) | Etapa | Corrida | Semilla | Epocas | n | Valor | AUC | IC95 inf. | IC95 sup. | Grupo | Commit | Humo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-06 21:45 | 0 | unico_a_0+1+2_parcial | 42 | 1 | 49 | 0,5000 | 0,5143 | 0,3740 | 0,6434 | 6582be353f59 | c493e4e | si |
| 2026-12-06 21:45 | 1 | unico_a_0+1+2_parcial | 42 | 1 | 130 | 0,4800 | 0,4800 | 0,3725 | 0,5705 | 7525de570252 | c493e4e | si |
| 2026-12-06 21:45 | 2 | unico_a_0+1+2_parcial | 42 | 1 | 130 | 0,4913 | 0,4982 |  |  | d5cea1e27663 | c493e4e | si |
| 2026-12-06 23:22 | 0 | unico_a_0+1+2_parcial | 42 | 1 | 49 | 0,5000 | 0,5143 | 0,3740 | 0,6434 | 6582be353f59 | bd89154 | si |
| 2026-12-06 23:22 | 1 | unico_a_0+1+2_parcial | 42 | 1 | 130 | 0,4800 | 0,4800 | 0,3725 | 0,5705 | 7525de570252 | bd89154 | si |
| 2026-12-06 23:22 | 2 | unico_a_0+1+2_parcial | 42 | 1 | 130 | 0,4913 | 0,4982 |  |  | d5cea1e27663 | bd89154 | si |
| 2026-12-07 00:53 | 0 | unico_mezclada_0_completa | 42 | 15 | 1385 | 0,9107 | 0,9659 | 0,9505 | 0,9757 | 2bd20bc2594a | 0829659 |  |
| 2026-12-07 12:05 | 0 | corrida4_remedida | - | - | 1385 | 0,8896 | 0,9314 | 0,8971 | 0,9529 | ed0c345d9ed0 | 5685334 |  |
| 2026-12-07 12:50 | 0 | unico_mezclada_0_completa | 43 | 15 | 1385 | 0,9013 | 0,9638 | 0,9494 | 0,9748 | 2bd20bc2594a | 0829659 |  |
| 2026-12-07 13:34 | 0 | unico_mezclada_0_completa | 44 | 15 | 1385 | 0,9079 | 0,9657 | 0,9524 | 0,9768 | 2bd20bc2594a | 0829659 |  |
| 2026-12-07 15:16 | 0 | corrida4_remedida | - | - | 1385 | 0,8896 | 0,9314 | 0,8971 | 0,9529 | ed0c345d9ed0 | 0829659 |  |
| 2026-12-07 17:18 | 0 | unico_linea_base_0_completa | 42 | 15 | 1385 | 0,8921 | 0,9578 | 0,9371 | 0,9705 | e373b9cc7ccb | 7d1453b |  |
| 2026-12-07 17:48 | 0 | unico_linea_base_0_completa | 43 | 15 | 1385 | 0,9016 | 0,9533 | 0,9325 | 0,9674 | e373b9cc7ccb | 7d1453b |  |
| 2026-12-07 18:17 | 0 | unico_linea_base_0_completa | 44 | 15 | 1385 | 0,8973 | 0,9641 | 0,9484 | 0,9752 | e373b9cc7ccb | 7d1453b |  |
| 2026-12-07 18:47 | 1 | unico_linea_base_1_parcial | 42 | 12 | 1277 | 0,7842 | 0,7842 | 0,7521 | 0,8115 | 94e31794ea29 | 7d1453b |  |
| 2026-12-07 18:56 | 1 | unico_linea_base_1_parcial | 43 | 12 | 1277 | 0,7920 | 0,7920 | 0,7621 | 0,8180 | 94e31794ea29 | 7d1453b |  |
| 2026-12-07 19:06 | 1 | unico_linea_base_1_parcial | 44 | 12 | 1277 | 0,7904 | 0,7904 | 0,7620 | 0,8165 | 94e31794ea29 | 7d1453b |  |
| 2026-12-07 19:16 | 2 | unico_linea_base_2_parcial | 42 | 12 | 1277 | 0,7715 | 0,7569 |  |  | 65f3dc544583 | 7d1453b |  |
| 2026-12-07 19:26 | 2 | unico_linea_base_2_parcial | 43 | 12 | 1277 | 0,7757 | 0,7574 |  |  | 65f3dc544583 | 7d1453b |  |
| 2026-12-07 19:35 | 2 | unico_linea_base_2_parcial | 44 | 12 | 1277 | 0,7667 | 0,7489 |  |  | 65f3dc544583 | 7d1453b |  |
| 2026-12-07 20:30 | 0 | unico_a_0+1+2_completa | 42 | 15 | 1385 | 0,8973 | 0,9655 | 0,9503 | 0,9757 | 590af9e8119d | 7d1453b |  |
| 2026-12-07 20:30 | 1 | unico_a_0+1+2_completa | 42 | 15 | 1277 | 0,7884 | 0,7884 | 0,7556 | 0,8142 | 1fb197551b03 | 7d1453b |  |
| 2026-12-07 20:30 | 2 | unico_a_0+1+2_completa | 42 | 15 | 1277 | 0,7476 | 0,7297 |  |  | 4cc6f66debe9 | 7d1453b |  |
| 2026-12-07 21:23 | 0 | unico_a_0+1+2_completa | 43 | 15 | 1385 | 0,8983 | 0,9648 | 0,9499 | 0,9746 | 590af9e8119d | 7d1453b |  |
| 2026-12-07 21:23 | 1 | unico_a_0+1+2_completa | 43 | 15 | 1277 | 0,7955 | 0,7955 | 0,7664 | 0,8201 | 1fb197551b03 | 7d1453b |  |
| 2026-12-07 21:23 | 2 | unico_a_0+1+2_completa | 43 | 15 | 1277 | 0,7581 | 0,7362 |  |  | 4cc6f66debe9 | 7d1453b |  |
| 2026-12-07 22:15 | 0 | unico_a_0+1+2_completa | 44 | 15 | 1385 | 0,9099 | 0,9698 | 0,9579 | 0,9782 | 590af9e8119d | 7d1453b |  |
| 2026-12-07 22:15 | 1 | unico_a_0+1+2_completa | 44 | 15 | 1277 | 0,8112 | 0,8112 | 0,7829 | 0,8365 | 1fb197551b03 | 7d1453b |  |
| 2026-12-07 22:15 | 2 | unico_a_0+1+2_completa | 44 | 15 | 1277 | 0,7702 | 0,7529 |  |  | 4cc6f66debe9 | 7d1453b |  |
| 2026-12-07 23:07 | 0 | unico_a_0+1+2_parcial | 42 | 15 | 1385 | 0,9109 | 0,9578 | 0,9374 | 0,9709 | a0210d45f660 | 7d1453b |  |
| 2026-12-07 23:07 | 1 | unico_a_0+1+2_parcial | 42 | 15 | 1277 | 0,7873 | 0,7873 | 0,7509 | 0,8168 | 7376a49818f9 | 7d1453b |  |
| 2026-12-07 23:07 | 2 | unico_a_0+1+2_parcial | 42 | 15 | 1277 | 0,7781 | 0,7580 |  |  | ff4f6ed5da11 | 7d1453b |  |
| 2026-12-07 23:30 | 0 | unico_a_0+1+2_parcial | 43 | 15 | 1385 | 0,9089 | 0,9545 | 0,9337 | 0,9697 | a0210d45f660 | 7d1453b |  |
| 2026-12-07 23:30 | 1 | unico_a_0+1+2_parcial | 43 | 15 | 1277 | 0,7903 | 0,7903 | 0,7571 | 0,8182 | 7376a49818f9 | 7d1453b |  |
| 2026-12-07 23:30 | 2 | unico_a_0+1+2_parcial | 43 | 15 | 1277 | 0,7687 | 0,7541 |  |  | ff4f6ed5da11 | 7d1453b |  |
| 2026-12-07 23:53 | 0 | unico_a_0+1+2_parcial | 44 | 15 | 1385 | 0,9165 | 0,9635 | 0,9453 | 0,9749 | a0210d45f660 | 7d1453b |  |
| 2026-12-07 23:53 | 1 | unico_a_0+1+2_parcial | 44 | 15 | 1277 | 0,7897 | 0,7897 | 0,7556 | 0,8181 | 7376a49818f9 | 7d1453b |  |
| 2026-12-07 23:53 | 2 | unico_a_0+1+2_parcial | 44 | 15 | 1277 | 0,7707 | 0,7522 |  |  | ff4f6ed5da11 | 7d1453b |  |
| 2026-12-08 00:16 | 1 | unico_b_1+2_parcial | 42 | 12 | 1277 | 0,7953 | 0,7953 | 0,7635 | 0,8219 | c5ab25aaedfa | 7d1453b |  |
| 2026-12-08 00:16 | 2 | unico_b_1+2_parcial | 42 | 12 | 1277 | 0,7731 | 0,7581 |  |  | 0ada48cb94d8 | 7d1453b |  |
| 2026-12-08 00:26 | 1 | unico_b_1+2_parcial | 43 | 12 | 1277 | 0,7953 | 0,7953 | 0,7663 | 0,8227 | c5ab25aaedfa | 7d1453b |  |
| 2026-12-08 00:26 | 2 | unico_b_1+2_parcial | 43 | 12 | 1277 | 0,7749 | 0,7541 |  |  | 0ada48cb94d8 | 7d1453b |  |
| 2026-12-08 00:36 | 1 | unico_b_1+2_parcial | 44 | 12 | 1277 | 0,7981 | 0,7981 | 0,7684 | 0,8258 | c5ab25aaedfa | 7d1453b |  |
| 2026-12-08 00:36 | 2 | unico_b_1+2_parcial | 44 | 12 | 1277 | 0,7761 | 0,7572 |  |  | 0ada48cb94d8 | 7d1453b |  |
| 2026-12-08 00:50 | 0 | unico_a_0+1+2_completa | 42 | 15 | 1385 | 0,8944 | 0,9629 | 0,9478 | 0,9736 | c0b12964fa3a | 7d1453b |  |
| 2026-12-08 00:50 | 1 | unico_a_0+1+2_completa | 42 | 15 | 1277 | 0,7955 | 0,7955 | 0,7648 | 0,8201 | 142cf1a390d5 | 7d1453b |  |
| 2026-12-08 00:50 | 2 | unico_a_0+1+2_completa | 42 | 15 | 1277 | 0,7556 | 0,7369 |  |  | 24832b6dc25a | 7d1453b |  |
| 2026-12-08 01:43 | 0 | unico_a_0+1+2_completa | 43 | 15 | 1385 | 0,8935 | 0,9630 | 0,9469 | 0,9732 | c0b12964fa3a | 7d1453b |  |
| 2026-12-08 01:43 | 1 | unico_a_0+1+2_completa | 43 | 15 | 1277 | 0,8002 | 0,8002 | 0,7706 | 0,8246 | 142cf1a390d5 | 7d1453b |  |
| 2026-12-08 01:43 | 2 | unico_a_0+1+2_completa | 43 | 15 | 1277 | 0,7628 | 0,7406 |  |  | 24832b6dc25a | 7d1453b |  |
| 2026-12-08 02:36 | 0 | unico_a_0+1+2_completa | 44 | 15 | 1385 | 0,8995 | 0,9681 | 0,9562 | 0,9771 | c0b12964fa3a | 7d1453b |  |
| 2026-12-08 02:36 | 1 | unico_a_0+1+2_completa | 44 | 15 | 1277 | 0,8158 | 0,8158 | 0,7865 | 0,8414 | 142cf1a390d5 | 7d1453b |  |
| 2026-12-08 02:36 | 2 | unico_a_0+1+2_completa | 44 | 15 | 1277 | 0,7755 | 0,7575 |  |  | 24832b6dc25a | 7d1453b |  |
| 2026-12-08 15:11 | 0 | unico_a_0+1+2_parcial | 42 | 15 | 1385 | 0,9123 | 0,9566 | 0,9362 | 0,9698 | e4dd1b4eafff | 41c8de4 |  |
| 2026-12-08 15:11 | 1 | unico_a_0+1+2_parcial | 42 | 15 | 1277 | 0,7868 | 0,7868 | 0,7509 | 0,8169 | 742f9159ea2d | 41c8de4 |  |
| 2026-12-08 15:11 | 2 | unico_a_0+1+2_parcial | 42 | 15 | 1277 | 0,7785 | 0,7785 |  |  | 68fd9113f9b0 | 41c8de4 |  |
| 2026-12-08 15:34 | 0 | unico_a_0+1+2_parcial | 43 | 15 | 1385 | 0,9060 | 0,9482 | 0,9262 | 0,9639 | e4dd1b4eafff | 41c8de4 |  |
| 2026-12-08 15:34 | 1 | unico_a_0+1+2_parcial | 43 | 15 | 1277 | 0,7895 | 0,7895 | 0,7559 | 0,8177 | 742f9159ea2d | 41c8de4 |  |
| 2026-12-08 15:34 | 2 | unico_a_0+1+2_parcial | 43 | 15 | 1277 | 0,7702 | 0,7702 |  |  | 68fd9113f9b0 | 41c8de4 |  |
| 2026-12-08 15:56 | 0 | unico_a_0+1+2_parcial | 44 | 15 | 1385 | 0,9163 | 0,9615 | 0,9424 | 0,9732 | e4dd1b4eafff | 41c8de4 |  |
| 2026-12-08 15:56 | 1 | unico_a_0+1+2_parcial | 44 | 15 | 1277 | 0,7918 | 0,7918 | 0,7577 | 0,8211 | 742f9159ea2d | 41c8de4 |  |
| 2026-12-08 15:56 | 2 | unico_a_0+1+2_parcial | 44 | 15 | 1277 | 0,7712 | 0,7712 |  |  | 68fd9113f9b0 | 41c8de4 |  |
| 2026-12-09 16:19 | 0 | unico_a_0+1+2_parcial_x_e30 | 42 | 30 | 1385 | 0,9170 | 0,9659 | 0,9487 | 0,9770 | 9b221b34cd07 | b4ba979 |  |
| 2026-12-09 16:19 | 1 | unico_a_0+1+2_parcial_x_e30 | 42 | 30 | 1277 | 0,8073 | 0,8073 | 0,7808 | 0,8350 | 8d3f57ec3965 | b4ba979 |  |
| 2026-12-09 16:19 | 2 | unico_a_0+1+2_parcial_x_e30 | 42 | 30 | 1277 | 0,7938 | 0,7938 |  |  | 6800ef0e1e44 | b4ba979 |  |
| 2026-12-09 16:47 | 0 | unico_a_0+1+2_parcial_x_sin_aspecto | 42 | 15 | 1385 | 0,9145 | 0,9607 | 0,9408 | 0,9742 | 3d107e9b2f08 | b4ba979 |  |
| 2026-12-09 16:47 | 1 | unico_a_0+1+2_parcial_x_sin_aspecto | 42 | 15 | 1277 | 0,8008 | 0,8008 | 0,7693 | 0,8305 | a926582ac1b9 | b4ba979 |  |
| 2026-12-09 16:47 | 2 | unico_a_0+1+2_parcial_x_sin_aspecto | 42 | 15 | 1277 | 0,7896 | 0,7896 |  |  | f0ace9cd8f1f | b4ba979 |  |
| 2026-12-09 17:00 | 0 | unico_a_0+1+2_parcial_x_geometria | 42 | 15 | 1385 | 0,9045 | 0,9531 | 0,9341 | 0,9664 | 11c03d869fac | b4ba979 |  |
| 2026-12-09 17:00 | 1 | unico_a_0+1+2_parcial_x_geometria | 42 | 15 | 1277 | 0,7867 | 0,7867 | 0,7556 | 0,8130 | 7580b25d12c4 | b4ba979 |  |
| 2026-12-09 17:00 | 2 | unico_a_0+1+2_parcial_x_geometria | 42 | 15 | 1277 | 0,7703 | 0,7703 |  |  | 77b39d2c6c67 | b4ba979 |  |
| 2026-12-09 17:15 | 0 | unico_a_0+1+2_parcial_x_geometria_e30 | 42 | 30 | 1385 | 0,9048 | 0,9626 | 0,9469 | 0,9737 | e0c8092353a2 | b4ba979 |  |
| 2026-12-09 17:15 | 1 | unico_a_0+1+2_parcial_x_geometria_e30 | 42 | 30 | 1277 | 0,8091 | 0,8091 | 0,7755 | 0,8351 | e09e3bfcafa5 | b4ba979 |  |
| 2026-12-09 17:15 | 2 | unico_a_0+1+2_parcial_x_geometria_e30 | 42 | 30 | 1277 | 0,7887 | 0,7887 |  |  | 55cdd5a460be | b4ba979 |  |
| 2026-12-09 17:42 | 0 | unico_a_0+1+2_parcial_x_lr_bajo | 42 | 15 | 1385 | 0,8975 | 0,9510 | 0,9302 | 0,9651 | 2ac5626e2d0b | b4ba979 |  |
| 2026-12-09 17:42 | 1 | unico_a_0+1+2_parcial_x_lr_bajo | 42 | 15 | 1277 | 0,7562 | 0,7562 | 0,7221 | 0,7858 | df05fa86f5a0 | b4ba979 |  |
| 2026-12-09 17:42 | 2 | unico_a_0+1+2_parcial_x_lr_bajo | 42 | 15 | 1277 | 0,7460 | 0,7460 |  |  | f09aea7a84a7 | b4ba979 |  |
| 2026-12-09 17:59 | 0 | unico_a_0+1+2_parcial_x_e30 | 43 | 30 | 1385 | 0,9170 | 0,9664 | 0,9475 | 0,9776 | 9b221b34cd07 | b4ba979 |  |
| 2026-12-09 17:59 | 1 | unico_a_0+1+2_parcial_x_e30 | 43 | 30 | 1277 | 0,8157 | 0,8157 | 0,7865 | 0,8445 | 8d3f57ec3965 | b4ba979 |  |
| 2026-12-09 17:59 | 2 | unico_a_0+1+2_parcial_x_e30 | 43 | 30 | 1277 | 0,7933 | 0,7933 |  |  | 6800ef0e1e44 | b4ba979 |  |
| 2026-12-09 18:27 | 0 | unico_a_0+1+2_parcial_x_sin_aspecto | 43 | 15 | 1385 | 0,9176 | 0,9506 | 0,9255 | 0,9679 | 3d107e9b2f08 | b4ba979 |  |
| 2026-12-09 18:27 | 1 | unico_a_0+1+2_parcial_x_sin_aspecto | 43 | 15 | 1277 | 0,8088 | 0,8088 | 0,7770 | 0,8365 | a926582ac1b9 | b4ba979 |  |
| 2026-12-09 18:27 | 2 | unico_a_0+1+2_parcial_x_sin_aspecto | 43 | 15 | 1277 | 0,7885 | 0,7885 |  |  | f0ace9cd8f1f | b4ba979 |  |
| 2026-12-09 18:40 | 0 | unico_a_0+1+2_parcial_x_e30 | 44 | 30 | 1385 | 0,9187 | 0,9601 | 0,9382 | 0,9733 | 9b221b34cd07 | b4ba979 |  |
| 2026-12-09 18:40 | 1 | unico_a_0+1+2_parcial_x_e30 | 44 | 30 | 1277 | 0,8093 | 0,8093 | 0,7767 | 0,8375 | 8d3f57ec3965 | b4ba979 |  |
| 2026-12-09 18:40 | 2 | unico_a_0+1+2_parcial_x_e30 | 44 | 30 | 1277 | 0,7914 | 0,7914 |  |  | 6800ef0e1e44 | b4ba979 |  |
| 2026-12-09 19:08 | 0 | unico_a_0+1+2_parcial_x_sin_aspecto | 44 | 15 | 1385 | 0,9189 | 0,9557 | 0,9353 | 0,9697 | 3d107e9b2f08 | b4ba979 |  |
| 2026-12-09 19:08 | 1 | unico_a_0+1+2_parcial_x_sin_aspecto | 44 | 15 | 1277 | 0,8105 | 0,8105 | 0,7806 | 0,8364 | a926582ac1b9 | b4ba979 |  |
| 2026-12-09 19:08 | 2 | unico_a_0+1+2_parcial_x_sin_aspecto | 44 | 15 | 1277 | 0,7888 | 0,7888 |  |  | f0ace9cd8f1f | b4ba979 |  |
| 2026-12-09 22:40 | 0 | unico_a_0+1+2_parcial_x_e60 | 42 | 60 | 1385 | 0,9194 | 0,9584 | 0,9369 | 0,9742 | 635a78e6ac9e | 27e2549 |  |
| 2026-12-09 22:40 | 1 | unico_a_0+1+2_parcial_x_e60 | 42 | 60 | 1277 | 0,8079 | 0,8079 | 0,7779 | 0,8350 | d2420064a008 | 27e2549 |  |
| 2026-12-09 22:40 | 2 | unico_a_0+1+2_parcial_x_e60 | 42 | 60 | 1277 | 0,7905 | 0,7905 |  |  | 2c84f6052b95 | 27e2549 |  |
| 2026-12-09 23:34 | 0 | unico_a_0+1+2_parcial_x_e60 | 43 | 60 | 1385 | 0,9152 | 0,9685 | 0,9513 | 0,9794 | 635a78e6ac9e | 27e2549 |  |
| 2026-12-09 23:34 | 1 | unico_a_0+1+2_parcial_x_e60 | 43 | 60 | 1277 | 0,8079 | 0,8079 | 0,7812 | 0,8371 | d2420064a008 | 27e2549 |  |
| 2026-12-09 23:34 | 2 | unico_a_0+1+2_parcial_x_e60 | 43 | 60 | 1277 | 0,7956 | 0,7956 |  |  | 2c84f6052b95 | 27e2549 |  |
| 2026-12-10 00:28 | 0 | unico_a_0+1+2_parcial_x_e60 | 44 | 60 | 1385 | 0,9194 | 0,9662 | 0,9496 | 0,9777 | 635a78e6ac9e | 27e2549 |  |
| 2026-12-10 00:28 | 1 | unico_a_0+1+2_parcial_x_e60 | 44 | 60 | 1277 | 0,8270 | 0,8270 | 0,7984 | 0,8537 | d2420064a008 | 27e2549 |  |
| 2026-12-10 00:28 | 2 | unico_a_0+1+2_parcial_x_e60 | 44 | 60 | 1277 | 0,8122 | 0,8122 |  |  | 2c84f6052b95 | 27e2549 |  |
| 2026-12-10 01:25 | 0 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 42 | 60 | 1385 | 0,9137 | 0,9514 | 0,9258 | 0,9681 | f51d010f4a29 | 27e2549 |  |
| 2026-12-10 01:25 | 1 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 42 | 60 | 1277 | 0,8131 | 0,8131 | 0,7881 | 0,8379 | 5d91d8eb4509 | 27e2549 |  |
| 2026-12-10 01:25 | 2 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 42 | 60 | 1277 | 0,7948 | 0,7948 |  |  | 70eb2e3b3048 | 27e2549 |  |
| 2026-12-10 02:15 | 0 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 43 | 60 | 1385 | 0,9180 | 0,9543 | 0,9342 | 0,9684 | f51d010f4a29 | 27e2549 |  |
| 2026-12-10 02:15 | 1 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 43 | 60 | 1277 | 0,8260 | 0,8260 | 0,7955 | 0,8517 | 5d91d8eb4509 | 27e2549 |  |
| 2026-12-10 02:15 | 2 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 43 | 60 | 1277 | 0,7950 | 0,7950 |  |  | 70eb2e3b3048 | 27e2549 |  |
| 2026-12-10 03:06 | 0 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 44 | 60 | 1385 | 0,9099 | 0,9521 | 0,9278 | 0,9669 | f51d010f4a29 | 27e2549 |  |
| 2026-12-10 03:06 | 1 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 44 | 60 | 1277 | 0,8252 | 0,8252 | 0,8004 | 0,8479 | 5d91d8eb4509 | 27e2549 |  |
| 2026-12-10 03:06 | 2 | unico_a_0+1+2_parcial_x_e60_sin_aspecto | 44 | 60 | 1277 | 0,7977 | 0,7977 |  |  | 70eb2e3b3048 | 27e2549 |  |
| 2026-12-10 11:59 | 0 | unico_a_0+1+2_parcial_e60 | 42 | 60 | 1385 | 0,9183 | 0,9605 | 0,9379 | 0,9750 | 6351b15869dc | 1e727df |  |
| 2026-12-10 11:59 | 1 | unico_a_0+1+2_parcial_e60 | 42 | 60 | 1277 | 0,8135 | 0,8135 | 0,7837 | 0,8403 | 7d006c9fd098 | 1e727df |  |
| 2026-12-10 11:59 | 2 | unico_a_0+1+2_parcial_e60 | 42 | 60 | 1277 | 0,7977 | 0,7977 |  |  | 2ba41c88d56d | 1e727df |  |
| 2026-12-10 13:27 | 0 | unico_a_0+1+2_parcial_e60 | 43 | 60 | 1385 | 0,9131 | 0,9623 | 0,9422 | 0,9748 | 6351b15869dc | 1e727df |  |
| 2026-12-10 13:27 | 1 | unico_a_0+1+2_parcial_e60 | 43 | 60 | 1277 | 0,8122 | 0,8122 | 0,7862 | 0,8384 | 7d006c9fd098 | 1e727df |  |
| 2026-12-10 13:27 | 2 | unico_a_0+1+2_parcial_e60 | 43 | 60 | 1277 | 0,7883 | 0,7883 |  |  | 2ba41c88d56d | 1e727df |  |
| 2026-12-10 14:55 | 0 | unico_a_0+1+2_parcial_e60 | 44 | 60 | 1385 | 0,9164 | 0,9677 | 0,9501 | 0,9791 | 6351b15869dc | 1e727df |  |
| 2026-12-10 14:55 | 1 | unico_a_0+1+2_parcial_e60 | 44 | 60 | 1277 | 0,8050 | 0,8050 | 0,7765 | 0,8332 | 7d006c9fd098 | 1e727df |  |
| 2026-12-10 14:55 | 2 | unico_a_0+1+2_parcial_e60 | 44 | 60 | 1277 | 0,7904 | 0,7904 |  |  | 2ba41c88d56d | 1e727df |  |

## Versiones en el registro de modelos

| Modelo | Version | Creada (UTC) | Corrida de origen | Alias | Puntaje | Aprobada por una persona | Motivo |
|---|---|---|---|---|---|---|---|
| vetvision-etapa0 | 1 | 2026-12-07 15:16 | unico_mezclada_0_completa-s42 | - | 0.960741 | - | - |
| vetvision-etapa0 | 2 | 2026-12-07 15:17 | unico_mezclada_0_completa-s43 | - | 0.957811 | - | - |
| vetvision-etapa0 | 3 | 2026-12-07 15:18 | unico_mezclada_0_completa-s44 | - | 0.957749 | - | - |
| vetvision-etapa0 | 4 | 2026-12-07 17:47 | unico_linea_base_0_completa-s42 | - | 0.903128 | - | - |
| vetvision-etapa0 | 5 | 2026-12-07 18:17 | unico_linea_base_0_completa-s43 | - | 0.911416 | - | - |
| vetvision-etapa0 | 6 | 2026-12-07 18:46 | unico_linea_base_0_completa-s44 | challenger | 0.905294 | - | - |
| vetvision-etapa1 | 1 | 2026-12-07 18:56 | unico_linea_base_1_parcial-s42 | challenger | 0.781491 | - | - |
| vetvision-etapa1 | 2 | 2026-12-07 19:06 | unico_linea_base_1_parcial-s43 | - | 0.773332 | - | - |
| vetvision-etapa1 | 3 | 2026-12-07 19:16 | unico_linea_base_1_parcial-s44 | - | 0.787485 | - | - |
| vetvision-etapa2 | 1 | 2026-12-07 19:25 | unico_linea_base_2_parcial-s42 | - | 0.758398 | - | - |
| vetvision-etapa2 | 2 | 2026-12-07 19:35 | unico_linea_base_2_parcial-s43 | challenger | 0.756103 | - | - |
| vetvision-etapa2 | 3 | 2026-12-07 19:45 | unico_linea_base_2_parcial-s44 | - | 0.755050 | - | - |
| vetvision-unico | 1 | 2026-12-07 21:23 | unico_a_0+1+2_completa-s42 | - | 0.815149 | - | - |
| vetvision-unico | 2 | 2026-12-07 22:15 | unico_a_0+1+2_completa-s43 | - | 0.813859 | - | - |
| vetvision-unico | 3 | 2026-12-07 23:07 | unico_a_0+1+2_completa-s44 | - | 0.822909 | - | - |
| vetvision-unico | 4 | 2026-12-07 23:30 | unico_a_0+1+2_parcial-s42 | - | 0.832862 | si | compuertas G1 a G10 en verde (cuaderno 04) |
| vetvision-unico | 5 | 2026-12-07 23:53 | unico_a_0+1+2_parcial-s43 | - | 0.830630 | - | - |
| vetvision-unico | 6 | 2026-12-08 00:16 | unico_a_0+1+2_parcial-s44 | - | 0.833793 | - | - |
| vetvision-unico | 7 | 2026-12-08 00:26 | unico_b_1+2_parcial-s42 | - | 0.774526 | - | - |
| vetvision-unico | 8 | 2026-12-08 00:36 | unico_b_1+2_parcial-s43 | - | 0.768687 | - | - |
| vetvision-unico | 9 | 2026-12-08 00:46 | unico_b_1+2_parcial-s44 | - | 0.775927 | - | - |
| vetvision-unico | 10 | 2026-12-08 01:43 | unico_a_0+1+2_completa-s42 | - | 0.822532 | - | - |
| vetvision-unico | 11 | 2026-12-08 02:36 | unico_a_0+1+2_completa-s43 | - | 0.816453 | - | - |
| vetvision-unico | 12 | 2026-12-08 03:29 | unico_a_0+1+2_completa-s44 | - | 0.826331 | - | - |
| vetvision-unico | 13 | 2026-12-08 15:33 | unico_a_0+1+2_parcial-s42 | - | 0.834032 | - | - |
| vetvision-unico | 14 | 2026-12-08 15:56 | unico_a_0+1+2_parcial-s43 | - | 0.828865 | - | - |
| vetvision-unico | 15 | 2026-12-08 16:19 | unico_a_0+1+2_parcial-s44 | - | 0.835331 | - | - |
| vetvision-unico | 16 | 2026-12-10 13:27 | unico_a_0+1+2_parcial_e60-s42 | - | 0.856316 | - | - |
| vetvision-unico | 17 | 2026-12-10 14:54 | unico_a_0+1+2_parcial_e60-s43 | challenger | 0.863303 | - | - |
| vetvision-unico | 18 | 2026-12-10 16:22 | unico_a_0+1+2_parcial_e60-s44 | champion | 0.866132 | si | e60 (60 epocas) supera a la referencia con 3 semillas y pasa las compuertas G1 a G10 (cuadernos 08 y 09) |
