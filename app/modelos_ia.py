"""Registro de modelos de IA disponibles (spec 004, FR-002, FR-003, FR-011, FR-013).

Agregar un modelo nuevo (por ejemplo la Etapa 1) es agregar una entrada a DEFINICIONES: la API, la
base y la interfaz no cambian. Si el archivo del modelo no esta en disco, la aplicacion arranca
igual y lo informa (no es un error fatal).

El preprocesamiento (`preparar_entrada`) es EXACTAMENTE el de entrenamiento
(`src/preprocessing.py` + `xrv.utils.normalize(img, maxval=255, reshape=True)`), replicado sin
importar `torchxrayvision` para que arrancar la aplicacion sea liviano; `normalizar_rango_xrv` se
compara contra la funcion original en los tests cuando la biblioteca esta instalada.

Si esta el archivo del modelo unico (`DEFINICION_UNICO`, spec 010 FR-034), reemplaza a los modelos separados de
DEFINICIONES y usa su propio preprocesamiento (`preparar_entrada_unico`).
"""
import threading
import time
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Dict, List

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent

# Mismo orden que ETIQUETAS_A_IDX en src/dataset.py: {"NO_TORAX": 0, "TORAX": 1}.
DEFINICIONES = {
    "etapa0_region": {
        "papel": "region",
        "ruta": "models/etapa0_region.onnx",
        "clases": ["NO_TORAX", "TORAX"],
    },
    # Etapa 1 (sano / no sano). Se exporta con `python -m src.export_onnx --etapa 1`, con 2 logits
    # [SANO, NO_SANO]. Si el archivo no esta, la app arranca igual (queda "no disponible").
    "etapa1_sano_no_sano": {
        "papel": "hallazgos",
        "ruta": "models/etapa1_sano_no_sano.onnx",
        "clases": ["SANO", "NO_SANO"],
        "hallazgo_por_clase": {"SANO": "sin_hallazgos", "NO_SANO": "no_sano"},
        # No calibrada para el hospital de origen: en 932 placas de la UNNE la probabilidad de «no sano» no
        # informa (con p < 0,3 el 63 % de las placas eran no sanas; con p > 0,7, el 73 %; prevalencia 68 %).
        # Por eso su nivel se muestra siempre «baja» (ver `nivel_sin_calibrar`).
        "calibrado": False,
    },
    # Etapa 2 (hallazgos multi-etiqueta). Se exporta con `python -m src.export_onnx --etapa 2`: un logit por
    # hallazgo (orden = checkpoint["hallazgos"]) y la sigmoide se aplica aca. Un hallazgo se propone si su
    # probabilidad supera `umbral`. Cada uno lo valida el veterinario.
    # El umbral es 0,9 (conservador) y NO esta calibrado: con 0,5 el modelo propuso algun hallazgo en el 79 %
    # de 90 placas sanas de la UNNE (y en el 84 % de 90 no sanas); con 0,9, en el 11 % y el 22 %
    # (jpg reducido). Eleccion de visualizacion tomada despues de mirar esas placas, no es un resultado.
    "etapa2_hallazgos": {
        "papel": "hallazgos",
        "tipo": "multietiqueta",
        "ruta": "models/etapa2_hallazgos.onnx",
        "umbral": 0.9,
        # El archivo tiene ocho salidas, pero la aplicacion solo propone los cinco hallazgos informados del
        # proyecto (spec 010, protocolo version 2): masa, megaesofago y neumotorax se calculan y se descartan.
        "informados": ["cardiomegaly", "alveolar_pattern", "bronchial_pattern", "pleural_effusion",
                       "interstitial_pattern"],
        "clases": ["alveolar_pattern", "bronchial_pattern", "cardiomegaly", "interstitial_pattern",
                   "mass", "megaesophagus", "pleural_effusion", "pneumothorax"],
        "hallazgo_por_clase": {
            "alveolar_pattern": "patron_alveolar", "bronchial_pattern": "patron_bronquial",
            "cardiomegaly": "cardiomegalia", "interstitial_pattern": "patron_intersticial",
            "mass": "masa_nodulo", "megaesophagus": "megaesofago",
            "pleural_effusion": "efusion_pleural", "pneumothorax": "neumotorax",
        },
    },
}

# Modelo unico con tres salidas (spec 010, FR-034). Si el archivo esta en disco, REEMPLAZA a los tres modelos separados de
# arriba: una sola red (salidas `region`, `triaje` y `hallazgos`) que se ejecuta una vez por imagen. Si no esta, la
# aplicacion usa los modelos separados como siempre: volver atras es quitar el archivo. Diferencias con los separados:
#   - la imagen se prepara con el procesamiento comun `ig1` (el del entrenamiento del modelo unico), no solo CLAHE y 512;
#   - `hallazgos` tiene seis salidas (orden de src/manifiesto.py::HALLAZGOS); `mass` se calcula y no se propone;
#   - ninguna probabilidad de triaje ni de hallazgos esta calibrada para el hospital de origen (mismos niveles que antes).
# El umbral 0,9 de los hallazgos se hereda del modelo anterior: NO se midio con este modelo sobre placas de la UNNE.
DEFINICION_UNICO = {
    "ruta": "models/vetvision_unico.onnx",
    "region": {"nombre": "unico_region", "clases": ["NO_TORAX", "TORAX"]},
    "triaje": {"nombre": "unico_triaje", "clases": ["SANO", "NO_SANO"],
               "hallazgo_por_clase": {"SANO": "sin_hallazgos", "NO_SANO": "no_sano"}},
    "hallazgos": {
        "nombre": "unico_hallazgos", "umbral": 0.9,
        "clases": ["cardiomegaly", "alveolar_pattern", "bronchial_pattern", "pleural_effusion", "mass",
                   "interstitial_pattern"],
        "informados": ["cardiomegaly", "alveolar_pattern", "bronchial_pattern", "pleural_effusion",
                       "interstitial_pattern"],
        "hallazgo_por_clase": {
            "cardiomegaly": "cardiomegalia", "alveolar_pattern": "patron_alveolar",
            "bronchial_pattern": "patron_bronquial", "pleural_effusion": "efusion_pleural",
            "mass": "masa_nodulo", "interstitial_pattern": "patron_intersticial",
        },
    },
}

# Cortes de nivel de confianza, tomados de la calibracion medida de la Etapa 0 (docs/MEMORIA.md,
# Estado 2026-11-17): por debajo de 0,70 el acierto observado ronda el 60-70%.
UMBRAL_ALTA = 0.90
UMBRAL_MEDIA = 0.70


def nivel_de_confianza(confianza):
    if confianza >= UMBRAL_ALTA:
        return "alta"
    if confianza >= UMBRAL_MEDIA:
        return "media"
    return "baja"


def nivel_modelo_no_calibrado(probabilidad):
    """Nivel para un modelo cuya probabilidad NO esta calibrada en el hospital de origen (Etapa 1): siempre
    «baja», para no dar una falsa seguridad. La probabilidad se sigue mostrando."""
    return "baja"


def nivel_hallazgo_sin_calibrar(probabilidad):
    """Nivel para los hallazgos de la Etapa 2: su probabilidad NO esta calibrada (el entrenamiento pondera
    los positivos), asi que nunca se muestra como «alta»: como maximo «media»."""
    return "media" if probabilidad >= UMBRAL_MEDIA else "baja"


# Puerta de region: se declara TORAX solo si P(TORAX) llega a este valor; por debajo es NO_TORAX. Con el corte
# natural de 0,5 el modelo unico acepto como torax una foto de una flor con P = 0,73 (2026-12-13).
UMBRAL_TORAX = 0.8


def decidir_region(clases, probabilidades, umbral_torax=UMBRAL_TORAX):
    """(etiqueta, confianza) de la puerta de region con el corte `umbral_torax` sobre P(TORAX).
    La confianza es la probabilidad de la etiqueta elegida, de modo que un NO_TORAX por debajo del corte muestra
    una confianza baja (1 - P(TORAX)) y no una seguridad que el modelo no tiene."""
    p_torax = float(probabilidades[list(clases).index("TORAX")])
    if p_torax >= umbral_torax:
        return "TORAX", p_torax
    return "NO_TORAX", 1.0 - p_torax


@dataclass
class Prediccion:
    etiqueta: str
    confianza: float
    probabilidades: Dict[str, float]


def huella_sha256(rutas):
    """Hash combinado del contenido de uno o mas archivos (identifica la version de un modelo)."""
    h = sha256()
    for ruta in sorted(str(r) for r in rutas):
        h.update(Path(ruta).read_bytes())
    return h.hexdigest()


def normalizar_rango_xrv(imagen):
    """Replica xrv.utils.normalize(img, maxval=255, reshape=True): a [-1024, 1024], canal primero."""
    normalizada = (2 * (imagen.astype(np.float32) / 255.0) - 1.0) * 1024.0
    return normalizada[None, :, :]


def preparar_entrada(ruta_imagen):
    """Imagen -> tensor (1, 1, 512, 512) float32, igual que en entrenamiento (src/dataset.py)."""
    from src.preprocessing import normalizar_jpg_veterinario

    imagen = normalizar_jpg_veterinario(ruta_imagen)
    entrada = normalizar_rango_xrv(imagen)
    return entrada[None, :, :, :].astype(np.float32)


def preparar_entrada_unico(ruta_imagen):
    """Imagen -> tensor (1, 1, 512, 512) float32 con el procesamiento del modelo unico (src/imagen_comun.py, `ig1`)."""
    from src.imagen_comun import leer_jpg454, preparar

    imagen = preparar(leer_jpg454(ruta_imagen), "ig1")
    return normalizar_rango_xrv(imagen)[None, :, :, :].astype(np.float32)


def _softmax(logits):
    logits = logits - np.max(logits)
    exp = np.exp(logits)
    return exp / exp.sum()


class ModeloOnnx:
    """Modelo de inferencia real via ONNX Runtime. `papel`: "region" u "hallazgos"."""

    def __init__(self, nombre, papel, ruta, clases, hallazgo_por_clase=None, calibrado=True):
        self.calibrado = calibrado
        self.nombre = nombre
        self.papel = papel
        self.ruta = Path(ruta)
        self.clases = list(clases)
        self.hallazgo_por_clase = hallazgo_por_clase or {}
        self.huella = huella_sha256([self.ruta])
        self._sesion = None

    def _cargar(self):
        if self._sesion is None:
            import onnxruntime as ort

            self._sesion = ort.InferenceSession(str(self.ruta), providers=["CPUExecutionProvider"])
        return self._sesion

    def predecir(self, ruta_imagen):
        sesion = self._cargar()
        entrada = preparar_entrada(ruta_imagen)
        salida = sesion.run(None, {sesion.get_inputs()[0].name: entrada})[0][0]
        probabilidades = _softmax(salida)
        if self.papel == "region" and "TORAX" in self.clases:
            etiqueta, confianza = decidir_region(self.clases, probabilidades)
        else:
            idx = int(np.argmax(probabilidades))
            etiqueta, confianza = self.clases[idx], float(probabilidades[idx])
        return Prediccion(
            etiqueta=etiqueta,
            confianza=confianza,
            probabilidades={c: float(p) for c, p in zip(self.clases, probabilidades)},
        )


def _sigmoide(logits):
    return 1.0 / (1.0 + np.exp(-logits))


class ModeloOnnxMultietiqueta(ModeloOnnx):
    """Modelo de hallazgos multi-etiqueta: un logit por clase; cada clase es una pregunta si/no."""

    multietiqueta = True

    def __init__(self, nombre, papel, ruta, clases, hallazgo_por_clase=None, umbral=0.5, informados=None):
        super().__init__(nombre, papel, ruta, clases, hallazgo_por_clase, calibrado=False)
        self.umbral = float(umbral)
        # Clases que se pueden proponer; None = todas. Las demas salidas del archivo se ignoran.
        self.informados = set(informados) if informados is not None else set(self.clases)

    def predecir_hallazgos(self, ruta_imagen):
        """Lista de (clase, probabilidad) de las clases informadas que superan el umbral, de mayor a menor."""
        return [(c, p) for c, p in self.probabilidades_hallazgos(ruta_imagen) if p >= self.umbral]

    def probabilidades_hallazgos(self, ruta_imagen):
        """(clase, probabilidad) de TODAS las clases informadas, superen o no el umbral, de mayor a menor."""
        sesion = self._cargar()
        entrada = preparar_entrada(ruta_imagen)
        salida = sesion.run(None, {sesion.get_inputs()[0].name: entrada})[0][0]
        probabilidades = _sigmoide(np.asarray(salida, dtype=np.float64))
        return sorted(((c, float(p)) for c, p in zip(self.clases, probabilidades) if c in self.informados),
                      key=lambda x: x[1], reverse=True)


class SesionUnica:
    """El archivo del modelo unico y su ultima inferencia. Las tres cabezas piden la misma imagen una detras de otra:
    la red corre una sola vez y las otras dos leen el resultado guardado."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.huella = huella_sha256([self.ruta])
        self._sesion = None
        self._ultima = (None, None)
        self._candado = threading.Lock()

    def inferir(self, ruta_imagen):
        """{nombre de salida: vector de logits} para una imagen."""
        ruta_imagen = Path(ruta_imagen)
        dato = ruta_imagen.stat()
        clave = (str(ruta_imagen), dato.st_mtime_ns, dato.st_size)
        with self._candado:
            if self._ultima[0] == clave:
                return self._ultima[1]
            if self._sesion is None:
                import onnxruntime as ort

                self._sesion = ort.InferenceSession(str(self.ruta), providers=["CPUExecutionProvider"])
            nombres = [s.name for s in self._sesion.get_outputs()]
            salidas = self._sesion.run(None, {self._sesion.get_inputs()[0].name: preparar_entrada_unico(ruta_imagen)})
            resultado = {n: np.asarray(v[0], dtype=np.float64) for n, v in zip(nombres, salidas)}
            self._ultima = (clave, resultado)
            return resultado


class CabezaUnico:
    """Una salida del modelo unico con la misma interfaz que `ModeloOnnx`. `cabeza`: region, triaje u hallazgos."""

    def __init__(self, sesion, cabeza, nombre, clases, hallazgo_por_clase=None, umbral=0.5, informados=None):
        self.sesion, self.cabeza = sesion, cabeza
        self.nombre = nombre
        self.papel = "region" if cabeza == "region" else "hallazgos"
        self.ruta, self.huella = sesion.ruta, sesion.huella
        self.clases = list(clases)
        self.hallazgo_por_clase = hallazgo_por_clase or {}
        self.calibrado = cabeza == "region"
        self.multietiqueta = cabeza == "hallazgos"
        self.umbral = float(umbral)
        self.informados = set(informados) if informados is not None else set(self.clases)

    def predecir(self, ruta_imagen):
        logits = self.sesion.inferir(ruta_imagen)[self.cabeza]
        if self.cabeza == "triaje":                       # un solo logit: P(no sano)
            p = float(_sigmoide(logits[0]))
            probabilidades = np.array([1.0 - p, p])
        else:
            probabilidades = _softmax(logits)
        if self.cabeza == "region" and "TORAX" in self.clases:
            etiqueta, confianza = decidir_region(self.clases, probabilidades)
        else:
            idx = int(np.argmax(probabilidades))
            etiqueta, confianza = self.clases[idx], float(probabilidades[idx])
        return Prediccion(etiqueta=etiqueta, confianza=confianza,
                          probabilidades={c: float(p) for c, p in zip(self.clases, probabilidades)})

    def predecir_hallazgos(self, ruta_imagen):
        """Lista de (clase, probabilidad) de las clases informadas que superan el umbral, de mayor a menor."""
        return [(c, p) for c, p in self.probabilidades_hallazgos(ruta_imagen) if p >= self.umbral]

    def probabilidades_hallazgos(self, ruta_imagen):
        """(clase, probabilidad) de TODAS las clases informadas, superen o no el umbral, de mayor a menor."""
        probabilidades = _sigmoide(self.sesion.inferir(ruta_imagen)[self.cabeza])
        return sorted(((c, float(p)) for c, p in zip(self.clases, probabilidades) if c in self.informados),
                      key=lambda x: x[1], reverse=True)


def cabezas_del_unico(ruta, definicion=None):
    """Las tres cabezas del modelo unico como modelos del registro, sobre una sola sesion compartida."""
    d = definicion or DEFINICION_UNICO
    sesion = SesionUnica(ruta)
    return [CabezaUnico(sesion, cabeza, d[cabeza]["nombre"], d[cabeza]["clases"], d[cabeza].get("hallazgo_por_clase"),
                        d[cabeza].get("umbral", 0.5), d[cabeza].get("informados"))
            for cabeza in ("region", "triaje", "hallazgos")]


class RegistroModelos:
    """Modelos disponibles por papel, mas el motivo de los que no se pudieron cargar."""

    def __init__(self, modelos, no_disponibles=None, anteriores=None):
        self.modelos: List = list(modelos)
        self.no_disponibles: List[dict] = list(no_disponibles or [])
        # Modelos separados que quedan cargados SOLO para la comparativa cuando el modelo unico esta en uso (FR-035).
        self.anteriores: List = list(anteriores or [])

    def disponibles(self, papel):
        return [m for m in self.modelos if m.papel == papel]

    def estado(self):
        filas = [{"nombre": m.nombre, "papel": m.papel, "disponible": True} for m in self.modelos]
        filas += [{"nombre": m.nombre, "papel": m.papel, "disponible": True, "uso": "comparativa"} for m in self.anteriores]
        filas += [
            {"nombre": d["nombre"], "papel": d["papel"], "disponible": False,
             "motivo": d.get("motivo")}
            for d in self.no_disponibles
        ]
        return filas

    @classmethod
    def desde_definiciones(cls, definiciones=None, raiz=RAIZ):
        definiciones = definiciones if definiciones is not None else DEFINICIONES
        modelos, no_disponibles = [], []
        for nombre, d in definiciones.items():
            ruta = Path(raiz) / d["ruta"]
            if ruta.is_file():
                if d.get("tipo") == "multietiqueta":
                    modelos.append(ModeloOnnxMultietiqueta(
                        nombre=nombre, papel=d["papel"], ruta=ruta, clases=d["clases"],
                        hallazgo_por_clase=d.get("hallazgo_por_clase"), umbral=d.get("umbral", 0.5),
                        informados=d.get("informados")))
                else:
                    modelos.append(ModeloOnnx(nombre=nombre, papel=d["papel"], ruta=ruta,
                                              clases=d["clases"],
                                              hallazgo_por_clase=d.get("hallazgo_por_clase"),
                                              calibrado=d.get("calibrado", d["papel"] == "region")))
            else:
                no_disponibles.append(
                    {"nombre": nombre, "papel": d["papel"], "motivo": "archivo_no_encontrado"})
        ruta_unico = Path(raiz) / DEFINICION_UNICO["ruta"]
        if ruta_unico.is_file():
            # El modelo unico es el que responde. Los separados que esten en disco quedan cargados solo para la
            # comparativa (sus archivos no se tocan); el borrador del estudio sale siempre del modelo unico.
            return cls(modelos=cabezas_del_unico(ruta_unico), no_disponibles=no_disponibles, anteriores=modelos)
        return cls(modelos=modelos, no_disponibles=no_disponibles)


def medir_prediccion(modelo, ruta_imagen):
    """Ejecuta `modelo.predecir` y devuelve (Prediccion, tiempo_ms): el tiempo se mide aca, igual
    para un modelo real o uno falso de test, para no duplicar esa logica en cada modelo."""
    inicio = time.perf_counter()
    prediccion = modelo.predecir(ruta_imagen)
    return prediccion, (time.perf_counter() - inicio) * 1000
