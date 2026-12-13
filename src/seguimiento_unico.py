"""Seguimiento de UN entrenamiento conjunto como VARIAS corridas, una por etapa (specs/010, research D2).

`src/seguimiento.py` usa la API "fluent" de MLflow, que admite una sola corrida activa a la vez. Un modelo de tres
cabezas necesita tres corridas abiertas en paralelo (una por etapa, cada una en su experimento), asi que esta clase
usa `MlflowClient` con ids de corrida explicitos. Reutiliza todo lo demas de `src/seguimiento.py` (etiquetas
obligatorias, saneado de valores, clave de reanudacion, volcado atomico a Drive), asi que el contrato de la spec 009
no cambia. Mismos principios: registrar NUNCA interrumpe la medicion y NUNCA guarda un identificador.
"""
import hashlib
import sys
from pathlib import Path

from src import seguimiento as base
from src.seguimiento import EXPERIMENTOS, _avisar, _hash, _nombre_valido, _numero, sanear_parametros, valor_seguro


def hash_modelo_unico(*partes):
    """Valor de la etiqueta `modelo_unico`: une las corridas de un mismo entrenamiento (12 caracteres)."""
    return hashlib.sha256("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()[:12]


class SeguimientoUnico:
    def __init__(self, etapas, en_drive=None, ruta_trabajo=None):
        self.etapas = list(etapas)
        self.cliente = None
        self.activa = False
        self.run_ids = {}                       # etapa -> run_id
        self.local = self.destino = None
        self._en_drive = en_drive
        self._ruta_trabajo = Path(ruta_trabajo) if ruta_trabajo else Path(base.RUTA_TRABAJO_COLAB)
        self._gancho = None
        self._seg_volcado = base.Seguimiento(0, en_drive=en_drive, ruta_trabajo=ruta_trabajo)   # solo para reutilizar _volcar

    def iniciar(self, carpeta, nombre, reanudando, etiquetas_por_etapa, params):
        """`etiquetas_por_etapa`: {etapa: {etiquetas}}; `params` se comparten entre las corridas."""
        try:
            import shutil

            import mlflow
            from mlflow import MlflowClient

            self.destino = Path(carpeta).resolve() / "mlflow.db"
            self.destino.parent.mkdir(parents=True, exist_ok=True)
            en_drive = self._en_drive
            if en_drive is None:
                en_drive = str(self.destino).replace("\\", "/").startswith("/content/drive")
            self.local = self._ruta_trabajo if en_drive else self.destino
            if en_drive and self.destino.exists() and not self.local.exists():
                shutil.copy(self.destino, self.local)
            uri = "sqlite:///" + str(self.local).replace("\\", "/")
            mlflow.set_tracking_uri(uri)
            self.cliente = MlflowClient(tracking_uri=uri)
            nombre_seguro = valor_seguro(nombre) or "medicion"
            limpios, rechazadas = sanear_parametros(params)
            for etapa in self.etapas:
                exp = self.cliente.get_experiment_by_name(EXPERIMENTOS[etapa])
                exp_id = exp.experiment_id if exp else self.cliente.create_experiment(EXPERIMENTOS[etapa])
                tags = base.completar_etiquetas(etapa, etiquetas_por_etapa.get(etapa, {}), limpios, nombre_seguro)
                clave = _hash(etapa, nombre_seguro, tags["script"], tags["datos"], tags["huella_particion"],
                              {k: v for k, v in limpios.items() if k not in base._PARAMETROS_VOLATILES})
                run_id = None
                if reanudando:
                    previas = self.cliente.search_runs([exp_id], filter_string=f"tags.clave_medicion = '{clave}'", max_results=1)
                    run_id = previas[0].info.run_id if previas else None
                if run_id:
                    print(f"MLflow: continuando la corrida '{nombre_seguro}' de la etapa {etapa}", flush=True)
                else:
                    run_id = self.cliente.create_run(exp_id, run_name=nombre_seguro).info.run_id
                    for k, v in limpios.items():
                        self.cliente.log_param(run_id, k, v)
                    print(f"MLflow: corrida '{nombre_seguro}' registrada (etapa {etapa}, {self.destino})", flush=True)
                for k, v in {**tags, "clave_medicion": clave}.items():
                    self.cliente.set_tag(run_id, k, v)
                if rechazadas:
                    self.cliente.set_tag(run_id, "parametros_rechazados", ",".join(rechazadas)[:base.LONGITUD_MAXIMA_VALOR])
                self.run_ids[etapa] = run_id
            self.activa = True
            self._volcar()
            return True
        except Exception as e:  # noqa: BLE001 - el seguimiento nunca debe tumbar una medicion
            _avisar(f"desactivado ({type(e).__name__}: {str(e)[:200]}). La medición sigue sin registro.")
            self.activa = False
            return False

    def _volcar(self):
        self._seg_volcado.local, self._seg_volcado.destino = self.local, self.destino
        self._seg_volcado._volcar()

    def _metricas(self, etapa, metricas, step=0):
        from mlflow.entities import Metric

        ahora = int(__import__("time").time() * 1000)
        lote = [Metric(_nombre_valido(k), n, ahora, step) for k, v in (metricas or {}).items()
                if k != "epoca" and (n := _numero(v)) is not None]
        if lote:
            self.cliente.log_batch(self.run_ids[etapa], metrics=lote)

    def epoca(self, filas_por_etapa, epoca):
        if not self.activa:
            return
        try:
            for etapa, fila in filas_por_etapa.items():
                if etapa in self.run_ids:
                    self._metricas(etapa, fila, step=epoca)
            self._volcar()
        except Exception as e:  # noqa: BLE001
            _avisar(f"no se pudo registrar la época {epoca + 1} ({type(e).__name__}).")

    def fin(self, metricas_por_etapa, estado="terminada", motivos_sin_auc=None):
        if not self.activa:
            return
        try:
            for etapa, run_id in self.run_ids.items():
                self._metricas(etapa, (metricas_por_etapa or {}).get(etapa, {}))
                self.cliente.set_tag(run_id, "estado_medicion", estado)
                motivo = (motivos_sin_auc or {}).get(etapa)
                if motivo:
                    self.cliente.set_tag(run_id, "motivo_sin_auc", valor_seguro(motivo) or "no calculable")
                self.cliente.set_terminated(run_id, "FAILED" if estado == "fallida" else "FINISHED")
            self.activa = False
            self._volcar()
        except Exception as e:  # noqa: BLE001
            self.activa = False
            _avisar(f"no se pudo cerrar el registro ({type(e).__name__}).")
        finally:
            self.desinstalar_gancho()

    def instalar_gancho(self):
        """Si el script termina con una excepcion no atrapada, las corridas quedan `fallida`."""
        previo = sys.excepthook

        def gancho(tipo, valor, traza):
            try:
                self.fin({}, estado="fallida")
            except Exception:  # noqa: BLE001
                pass
            previo(tipo, valor, traza)

        sys.excepthook = gancho
        self._gancho = (gancho, previo)

    def desinstalar_gancho(self):
        if self._gancho and sys.excepthook is self._gancho[0]:
            sys.excepthook = self._gancho[1]
        self._gancho = None


class SinSeguimiento:
    """Reemplazo sin efecto: con --mlflow no, o si el registro no esta disponible."""

    activa = False
    run_ids = {}

    def iniciar(self, *a, **k):
        return False

    def epoca(self, *a, **k):
        pass

    def fin(self, *a, **k):
        pass

    def instalar_gancho(self):
        pass
