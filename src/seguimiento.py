"""Seguimiento de las mediciones del proyecto con MLflow (specs/009-seguimiento-mediciones-mlflow).

Un único registro (archivo SQLite `mlflow.db`) con un experimento por etapa. Principios:

* Registrar NUNCA interrumpe ni altera una medición: toda función pública atrapa sus errores y solo avisa.
* Nunca entra al registro un identificador de paciente: solo conteos y huellas (Principio IV).
* En Colab se trabaja sobre una copia en el disco local de la sesión y se vuelca a Drive, de forma
  atómica, al terminar cada época o medición (SQLite directamente sobre Drive es poco fiable).
* Sin torch ni pandas a nivel de módulo: lo usan los scripts de Colab, el harness y los tests.
"""
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_DRIVE = "/content/drive/MyDrive/ResultadosdeEntrenamientoVetVision"
RUTA_TRABAJO_COLAB = "/content/mlflow_trabajo.db"
LONGITUD_MAXIMA_VALOR = 120

# Estas constantes replican contracts/registro-medicion.yaml (un test y el harness las comparan).
EXPERIMENTOS = {0: "vetxray-etapa0", 1: "vetxray-etapa1", 2: "vetxray-etapa2"}
ETIQUETAS_OBLIGATORIAS = ("origen", "estado_medicion", "fuente", "commit", "script", "datos",
                          "huella_particion", "grupo_semillas")
ETIQUETAS_SOLO_IMPORTADAS = ("parametros_reconstruidos", "parametros_desconocidos", "clave_importacion")
VALORES_PERMITIDOS = {
    "origen": ("registrada", "importada"),
    "estado_medicion": ("terminada", "fallida", "incompleta"),
    "fuente": ("colab", "local"),
    "datos": ("vetxray", "unne", "vetxray+unne", "desconocido"),
}

# Extension de la spec 010 (contracts/registro-unico.yaml): etiquetas OPCIONALES. Nunca son obligatorias: las
# corridas de la spec 009 siguen siendo validas. Un test y el harness las comparan con el contrato.
EXPERIMENTOS_ADICIONALES = ("vetvision-modelos",)
ETIQUETAS_OPCIONALES = ("alternativa", "cabezas", "modelo_unico", "variante_imagen", "procesamiento", "receta", "ponderacion",
                        "especie", "huella_ajuste", "huella_validacion", "regla_decision", "arbol_sucio", "rol", "promovible")
VALORES_PERMITIDOS_OPCIONALES = {
    "alternativa": ("a", "b", "c", "mezclada", "linea_base", "prueba_fuente"),
    "cabezas": ("0", "1", "2", "1+2", "0+1+2"),
    "variante_imagen": ("jpg454", "png16"),
    "receta": ("completa", "parcial"),
    "ponderacion": ("igual", "equilibrada", "no_aplica"),
    "especie": ("perro",),
    "rol": ("retador", "champion"),
    "promovible": ("si", "no"),
    "arbol_sucio": ("si", "no"),
}
# Lo que, ademas de los parametros, distingue una receta de otra: entra al grupo de semillas (FR-025).
ETIQUETAS_EN_GRUPO = ("variante_imagen", "procesamiento", "receta", "ponderacion", "cabezas", "alternativa")
_FORMA_HUELLA = re.compile(r"^(?:[0-9a-f]{12}|desconocida)$")
ETIQUETAS_HUELLA = ("huella_ajuste", "huella_validacion")

# Mismos criterios que harness/guardia.py (id suelto, nombre estilo DICOM, estudio FCR).
_MAY = "A-ZÁÉÍÓÚÑ"
PATRONES_IDENTIFICADOR = (
    re.compile(r"(?<![\w.\-/])(\d{3,4}-\d)(?![\w\-])"),
    re.compile(rf"(?<![\w^])[{_MAY}]{{3,}}\^[{_MAY}]{{2,}}(?:\^[{_MAY}]+)*(?![\w^])"),
    re.compile(r"\bFCR\d+\b"),
)

PARAMETROS_CONOCIDOS = frozenset({
    "semilla", "epocas", "batch", "lr_cabeza", "lr", "brazo", "metodo", "medicion", "n_extra", "scheduler",
    "unfreeze_layers", "backbone_lr_factor", "seed_particion", "etiquetas_entrenamiento", "precision",
    "n_total", "n_train", "n_val", "n_extra_train", "n_extra_val", "grupos_compartidos",
    # spec 010
    "receta", "cabezas", "ponderacion", "variante_imagen", "procesamiento", "n_vx_fuji", "n_vx_carestream",
    "proporcion_vx_lote", "pesos_perdida", "negativos_prop", "negativos_propias", "negativos_fotos",
})
# No identifican la receta ni la medición: cambian de una ejecución a otra sin ser algo distinto (rutas, hilos).
_PARAMETROS_VOLATILES = frozenset({
    "reanudar", "workers", "param.workers", "param.reanudar",
    "param.data_dir", "param.out", "param.model_path", "param.checkpoint_dir", "param.particion",
    "param.vetxray_jpg", "param.unne_dir", "param.unne_csv", "param.base_json", "param.pesos_etapa0",
    "param.etiquetas", "param.extra_torax_dir", "param.extra_torax_particion",
})
# Además de lo volátil, la semilla: las corridas de un grupo difieren solo en ella.
_PARAMETROS_FUERA_DEL_GRUPO = _PARAMETROS_VOLATILES | {"semilla", "seed", "param.seed", "param.semilla"}


def _avisar(mensaje):
    print(f"MLflow: {mensaje}", file=sys.stderr, flush=True)


# ---------- utilidades puras ----------
def _a_texto(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple, set, frozenset)):
        return ",".join(str(x) for x in v)
    return str(v)


def valor_seguro(texto):
    """Texto apto para el registro, o None si parece un identificador de paciente."""
    texto = _a_texto(texto)
    if any(p.search(texto) for p in PATRONES_IDENTIFICADOR):
        return None
    if "/" in texto or "\\" in texto:
        texto = re.split(r"[\\/]", texto.rstrip("/\\"))[-1]
    return texto[:LONGITUD_MAXIMA_VALOR]


def _nombre_valido(nombre):
    return re.sub(r"[^\w\-. /]", "_", str(nombre))[:250]


def sanear_parametros(parametros):
    """(parametros limpios, claves rechazadas). Las claves fuera de PARAMETROS_CONOCIDOS llevan prefijo `param.`.

    Un valor con forma de identificador de paciente se descarta: ni se registra ni se devuelve."""
    limpio, rechazadas = {}, []
    for clave, valor in (parametros or {}).items():
        seguro = valor_seguro(valor)
        if seguro is None:
            rechazadas.append(str(clave))
            continue
        k = str(clave)
        k = k if (k in PARAMETROS_CONOCIDOS or k.startswith("param.")) else f"param.{k}"
        limpio[_nombre_valido(k)] = seguro
    return limpio, rechazadas


def huella_pares(pares):
    """Hash corto (12 caracteres) de un conjunto de pares (paciente, fold). El paciente se hashea antes: nunca en claro."""
    pares = list(pares)
    if not pares:
        return "desconocida"
    items = sorted(f"{hashlib.sha256(str(p).encode('utf-8')).hexdigest()[:16]}|{f}" for p, f in pares)
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()[:12]


def _hash(*partes):
    texto = json.dumps(partes, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]


def grupo_semillas(etapa, script, nombre, datos, huella, parametros, extras=None):
    """Hash de lo que identifica la receta SIN la semilla: las corridas con igual grupo difieren solo en ella.

    `extras` (spec 010): etiquetas que tambien identifican la receta (variante de imagen, procesamiento, receta,
    ponderacion, cabezas, alternativa). Sin extras el hash es el de siempre (las corridas viejas no cambian)."""
    estables = {k: v for k, v in (parametros or {}).items() if k not in _PARAMETROS_FUERA_DEL_GRUPO}
    extras = {k: v for k, v in (extras or {}).items() if v not in (None, "")}
    return _hash(etapa, script, nombre, datos, huella, estables, extras) if extras else _hash(etapa, script, nombre, datos, huella, estables)


def commit_actual():
    if os.environ.get("VETVISION_COMMIT"):
        return os.environ["VETVISION_COMMIT"][:12]
    try:
        p = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True, timeout=10)
        return p.stdout.strip() or "desconocido"
    except Exception:  # noqa: BLE001
        return "desconocido"


def fuente_actual():
    return "colab" if (Path(CARPETA_DRIVE).exists() or "COLAB_RELEASE_TAG" in os.environ) else "local"


def carpeta_por_defecto():
    if os.environ.get("VETVISION_MLFLOW_DIR"):
        return os.environ["VETVISION_MLFLOW_DIR"]
    return str(Path(CARPETA_DRIVE) / "mlflow") if Path(CARPETA_DRIVE).exists() else "mlflow"


def completar_etiquetas(etapa, etiquetas, parametros, nombre):
    """Etiquetas obligatorias del contrato, con valores por defecto honestos ('desconocido'), saneadas y validadas."""
    e = {"origen": "registrada", "estado_medicion": "incompleta", "fuente": fuente_actual(), "commit": commit_actual(),
         "script": "desconocido", "datos": "desconocido", "huella_particion": "desconocida"}
    e.update({k: v for k, v in (etiquetas or {}).items() if v is not None})
    for clave, validos in VALORES_PERMITIDOS.items():
        if e[clave] not in validos:
            raise ValueError(f"etiqueta {clave} invalida (permitidos: {', '.join(validos)})")
    for clave, validos in VALORES_PERMITIDOS_OPCIONALES.items():
        if clave in e and e[clave] not in validos:
            raise ValueError(f"etiqueta {clave} invalida (permitidos: {', '.join(validos)})")
    for clave in ETIQUETAS_HUELLA:
        if clave in e and not _FORMA_HUELLA.match(str(e[clave])):
            raise ValueError(f"etiqueta {clave} invalida: debe ser un hash de 12 caracteres")
    for k, v in list(e.items()):
        seguro = valor_seguro(v)
        e[k] = "rechazado" if seguro is None else seguro
    if "grupo_semillas" not in e:
        e["grupo_semillas"] = grupo_semillas(etapa, e["script"], nombre, e["datos"], e["huella_particion"], parametros,
                                             {k: e[k] for k in ETIQUETAS_EN_GRUPO if k in e})
    return e


def _numero(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return None if (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)


# ---------- registro ----------
class Seguimiento:
    """Una corrida en el registro. Si MLflow falta, está apagado o falla, todo es un no-op: la medición sigue.

    Se trabaja sobre un SQLite local y, si el destino está en Drive, se vuelca (copia atómica) al terminar
    cada época o medición. Las corridas no guardan artefactos: modelos e historial ya viven en Drive."""

    def __init__(self, etapa, en_drive=None, ruta_trabajo=None):
        self.etapa = etapa
        self.mlflow = None
        self.activa = False
        self.run_id = None
        self.local = self.destino = None
        self._en_drive = en_drive
        self._ruta_trabajo = Path(ruta_trabajo) if ruta_trabajo else Path(RUTA_TRABAJO_COLAB)
        self._gancho = None

    def iniciar(self, carpeta, nombre, ckpt_dir, reanudando, etiquetas, params):
        try:
            import mlflow

            self.destino = Path(carpeta).resolve() / "mlflow.db"
            self.destino.parent.mkdir(parents=True, exist_ok=True)
            en_drive = self._en_drive
            if en_drive is None:
                en_drive = str(self.destino).replace("\\", "/").startswith("/content/drive")
            self.local = self._ruta_trabajo if en_drive else self.destino
            if en_drive and self.destino.exists() and not self.local.exists():
                shutil.copy(self.destino, self.local)            # trae lo registrado en sesiones anteriores
            mlflow.set_tracking_uri("sqlite:///" + str(self.local).replace("\\", "/"))
            mlflow.set_experiment(EXPERIMENTOS[self.etapa])
            while mlflow.active_run():
                mlflow.end_run()
            nombre_seguro = valor_seguro(nombre) or "medicion"
            limpios, rechazadas = sanear_parametros(params)
            tags = completar_etiquetas(self.etapa, etiquetas, limpios, nombre_seguro)
            clave = _hash(self.etapa, nombre_seguro, tags["script"], tags["datos"], tags["huella_particion"],
                          {k: v for k, v in limpios.items() if k not in _PARAMETROS_VOLATILES})
            run_id = self._buscar(mlflow, clave) if reanudando else None
            if run_id:
                mlflow.start_run(run_id=run_id)
                print(f"MLflow: continuando la corrida '{nombre_seguro}' ({self.destino})", flush=True)
            else:
                mlflow.start_run(run_name=nombre_seguro)
                mlflow.log_params(limpios)
                print(f"MLflow: corrida '{nombre_seguro}' registrada en {self.destino}", flush=True)
            mlflow.set_tags({**tags, "clave_medicion": clave})
            if rechazadas:
                mlflow.set_tag("parametros_rechazados", ",".join(rechazadas)[:LONGITUD_MAXIMA_VALOR])
            self.run_id = mlflow.active_run().info.run_id
            self.mlflow, self.activa = mlflow, True
            self._volcar()
            return True
        except Exception as e:  # noqa: BLE001 - el seguimiento nunca debe tumbar una medicion
            _avisar(f"desactivado ({type(e).__name__}: {str(e)[:200]}). La medición sigue sin registro.")
            self.mlflow, self.activa = None, False
            return False

    def _buscar(self, mlflow, clave):
        encontradas = mlflow.search_runs(experiment_names=[EXPERIMENTOS[self.etapa]], output_format="list", max_results=1,
                                         filter_string=f"tags.clave_medicion = '{clave}'")
        return encontradas[0].info.run_id if encontradas else None

    def _volcar(self):
        """Copia el registro local a su destino (Drive) sin dejar un archivo a medias."""
        if not self.local or self.local == self.destino:
            return
        tmp = Path(str(self.destino) + ".tmp")
        origen, copia = sqlite3.connect(self.local), sqlite3.connect(tmp)
        try:
            origen.backup(copia)
        finally:
            copia.close()
            origen.close()
        os.replace(tmp, self.destino)

    def epoca(self, fila, epoca):
        if not self.activa:
            return
        try:
            self.mlflow.log_metrics({_nombre_valido(k): n for k, v in fila.items()
                                     if k != "epoca" and (n := _numero(v)) is not None}, step=epoca)
            self._volcar()
        except Exception as e:  # noqa: BLE001
            _avisar(f"no se pudo registrar la época {epoca + 1} ({type(e).__name__}).")

    def fin(self, metricas, estado="terminada", motivo_sin_auc=None):
        if not self.activa:
            return
        try:
            self.mlflow.log_metrics({_nombre_valido(k): n for k, v in (metricas or {}).items() if (n := _numero(v)) is not None})
            self.mlflow.set_tag("estado_medicion", estado)
            if motivo_sin_auc:
                self.mlflow.set_tag("motivo_sin_auc", valor_seguro(motivo_sin_auc) or "no calculable")
            self.mlflow.end_run("FAILED" if estado == "fallida" else "FINISHED")
            self.activa = False
            self._volcar()
        except Exception as e:  # noqa: BLE001
            self.activa = False
            _avisar(f"no se pudo cerrar el registro ({type(e).__name__}).")
        finally:
            self.desinstalar_gancho()

    def instalar_gancho(self):
        """Si el script termina con una excepción no atrapada, la corrida queda `fallida` y la excepción sigue su curso."""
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


def registrar_medicion(etapa, nombre, carpeta, etiquetas, parametros, metricas, estado="terminada",
                       motivo_sin_auc=None, reanudando=True):
    """Registra una medición completa de un solo paso. Devuelve True/False y NUNCA lanza."""
    try:
        seg = Seguimiento(etapa)
        if not seg.iniciar(carpeta or carpeta_por_defecto(), nombre, None, reanudando, etiquetas, parametros):
            return False
        seg.fin(metricas, estado, motivo_sin_auc)
        return True
    except Exception as e:  # noqa: BLE001
        _avisar(f"no se pudo registrar ({type(e).__name__}: {str(e)[:200]}).")
        return False


# ---------- registro a partir de archivos de resultados ----------
def _metricas_de(m, n_pacientes, n_por_defecto=None):
    """`n_por_defecto`: tamaño del conjunto medido, para los controles que el script informa sin n."""
    metricas = {"auc": m["auc"], "auc_ic95_inf": m["auc_ic95_inf"], "auc_ic95_sup": m["auc_ic95_sup"],
                "n": m["n"] if m["n"] is not None else n_por_defecto,
                "n_pacientes": m["n_pacientes"] if m["n_pacientes"] is not None else n_pacientes,
                "auc_desvio_repeticiones": m.get("auc_desvio")}
    metricas.update(m["metricas"])
    return metricas


def registrar_resultados(script, etapa, ruta_resultados, parametros, datos, huella="desconocida", n_pacientes=None,
                         carpeta=None, etiquetas_extra=None, n_por_defecto=None):
    """Registra una corrida por cada medición del archivo de resultados. Devuelve cuántas quedaron registradas.

    Nunca lanza ni modifica el archivo de resultados."""
    try:
        from src.seguimiento_adaptadores import adaptar

        resultados = json.loads(Path(ruta_resultados).read_text(encoding="utf-8"))
        mediciones = adaptar(resultados)
    except Exception as e:  # noqa: BLE001
        _avisar(f"no se pudieron leer los resultados ({type(e).__name__}); no se registra nada.")
        return 0
    registradas = 0
    for m in mediciones:
        etiquetas = {"script": script, "datos": datos, "huella_particion": huella, **(etiquetas_extra or {})}
        if m["control"]:
            etiquetas["control"] = "si"
        params = {**(parametros or {}), "medicion": m["nombre"], **m["extra_params"]}
        if registrar_medicion(etapa, f"{m['nombre']}", carpeta, etiquetas, params, _metricas_de(m, n_pacientes, n_por_defecto),
                              motivo_sin_auc=m["motivo_sin_auc"]):
            registradas += 1
    return registradas


class Sesion:
    """Una ejecución de un script de medición: nace `incompleta` y, al cerrar, se reemplaza por las corridas de cada
    medición. Si el script muere sin cerrar, la corrida `incompleta` queda visible (o `fallida`, si hubo una excepción)."""

    def __init__(self, script, etapa, nombre, parametros, datos, huella, n_pacientes, carpeta, etiquetas_extra=None,
                 n_por_defecto=None):
        self.script, self.etapa, self.parametros = script, etapa, parametros
        self.n_por_defecto = n_por_defecto
        self.datos, self.huella, self.n_pacientes, self.carpeta = datos, huella, n_pacientes, carpeta
        self.etiquetas_extra = dict(etiquetas_extra or {})
        self.seg = Seguimiento(etapa)
        try:
            self.seg.iniciar(carpeta or carpeta_por_defecto(), nombre, None, True,
                             {"script": script, "datos": datos, "huella_particion": huella, **self.etiquetas_extra},
                             {**(parametros or {}), "medicion": "sesion"})
            self.seg.instalar_gancho()
        except Exception as e:  # noqa: BLE001
            _avisar(f"no se pudo abrir la sesión ({type(e).__name__}).")

    def cerrar(self, ruta_resultados):
        """Registra las mediciones del archivo y retira la corrida provisoria. Devuelve cuántas mediciones registró."""
        try:
            run_id, mlflow, local = self.seg.run_id, self.seg.mlflow, self.seg.local
            self.seg.fin({}, estado="terminada")
            n = registrar_resultados(self.script, self.etapa, ruta_resultados, self.parametros, self.datos, self.huella,
                                     self.n_pacientes, self.carpeta, self.etiquetas_extra, self.n_por_defecto)
            if n and run_id and mlflow:
                mlflow.set_tracking_uri("sqlite:///" + str(local).replace("\\", "/"))
                mlflow.MlflowClient().delete_run(run_id)
                self.seg._volcar()
            return n
        except Exception as e:  # noqa: BLE001
            _avisar(f"no se pudo cerrar la sesión ({type(e).__name__}).")
            return 0


class _SesionNula:
    """Cuando el registro está apagado o no se pudo abrir: no hace nada y la medición sigue igual."""

    def cerrar(self, ruta_resultados):
        return 0


def abrir_medicion(script, etapa, nombre, parametros, datos, huella="desconocida", n_pacientes=None, carpeta=None,
                   etiquetas_extra=None, n_por_defecto=None):
    """Abre la sesión de una medición. Nunca lanza; con VETVISION_MLFLOW=no devuelve una sesión nula."""
    try:
        if os.environ.get("VETVISION_MLFLOW", "").lower() == "no":
            return _SesionNula()
        return Sesion(script, etapa, nombre, parametros, datos, huella, n_pacientes, carpeta, etiquetas_extra,
                      n_por_defecto)
    except Exception as e:  # noqa: BLE001
        _avisar(f"no se pudo abrir la medición ({type(e).__name__}).")
        return _SesionNula()


def abrir_para_script(script, etapa, args, datos, pares=None, n_pacientes=None, sufijo="", n=None):
    """Atajo para los scripts de medición: `args` es el Namespace de argparse; `pares` = [(paciente, fold)] de la partición;
    `n` = tamaño del conjunto medido (se usa para los controles que el script informa sin n)."""
    try:
        parametros = {k: v for k, v in vars(args).items()}
        nombre = Path(script).stem + (f"/{sufijo}" if sufijo else "")
        humo = bool(getattr(args, "muestra", 0) or getattr(args, "prueba", False))
        return abrir_medicion(script, etapa, nombre, parametros, datos, huella_pares(pares or []), n_pacientes,
                              etiquetas_extra={"humo": "si"} if humo else None, n_por_defecto=n)
    except Exception as e:  # noqa: BLE001
        _avisar(f"no se pudo abrir la medición ({type(e).__name__}).")
        return _SesionNula()


# ---------- importacion de mediciones historicas ----------
PARAMETROS_ESPERADOS = ("semilla", "epocas", "batch", "lr_cabeza")


def _clave_importacion(etapa, medicion, fuente):
    nucleo = {k: medicion[k] for k in ("nombre", "auc", "auc_ic95_inf", "auc_ic95_sup", "n", "metricas")}
    return _hash("importada", etapa, nucleo, medicion.get("extra_params"))


def _ya_importada(db, etapa, clave):
    if not Path(db).exists():
        return False
    import mlflow

    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    exp = mlflow.MlflowClient().get_experiment_by_name(EXPERIMENTOS[etapa])
    if exp is None:
        return False
    return bool(mlflow.search_runs(experiment_ids=[exp.experiment_id], filter_string=f"tags.clave_importacion = '{clave}'",
                                   output_format="list", max_results=1))


def _archivos_json(ruta):
    ruta = Path(ruta)
    return [ruta] if ruta.is_file() else sorted(ruta.rglob("*.json"))


def importar_archivo(ruta, etapa, carpeta, parametros=None, datos="desconocido", script="desconocido",
                     fuente_nombre=None):
    """Importa los resultados guardados (un archivo, o todos los .json de una carpeta) como corridas `importada`.

    Idempotente: la clave de importacion sale del CONTENIDO de cada medicion, asi que importar el mismo resultado dos
    veces (incluso desde otra carpeta o con otro nombre) no crea duplicados. Los parametros que no se suministran
    quedan en `parametros_desconocidos`: nunca se inventan. Devuelve {nuevas, ya_importadas, omitidos}."""
    from src.seguimiento_adaptadores import adaptar

    parametros = {k: v for k, v in (parametros or {}).items()}
    db = Path(carpeta).resolve() / "mlflow.db"
    resumen = {"nuevas": 0, "ya_importadas": 0, "omitidos": 0}
    fuente = valor_seguro(fuente_nombre) if fuente_nombre else None
    for archivo in _archivos_json(ruta):
        try:
            mediciones = adaptar(json.loads(archivo.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            mediciones = []
        if not mediciones:
            _avisar(f"{archivo.name}: forma no reconocida o ilegible; se omite.")
            resumen["omitidos"] += 1
            continue
        for m in mediciones:
            clave = _clave_importacion(etapa, m, fuente)
            if _ya_importada(db, etapa, clave):
                resumen["ya_importadas"] += 1
                continue
            conocidos = {**parametros, **m["extra_params"]}
            reconstruidos = sorted(k for k in PARAMETROS_ESPERADOS if k in conocidos)
            desconocidos = [k for k in PARAMETROS_ESPERADOS if k not in conocidos]
            etiquetas = {"origen": "importada", "script": script, "datos": datos, "huella_particion": "desconocida",
                         "grupo_semillas": _hash("importada", clave), "clave_importacion": clave,
                         "parametros_reconstruidos": ",".join(reconstruidos) or "ninguno",
                         "parametros_desconocidos": ",".join(desconocidos) or "ninguno"}
            if fuente:
                etiquetas["fuente_importacion"] = fuente
            if m["control"]:
                etiquetas["control"] = "si"
            params = {**conocidos, "medicion": m["nombre"]}
            if registrar_medicion(etapa, m["nombre"], carpeta, etiquetas, params, _metricas_de(m, None),
                                  motivo_sin_auc=m["motivo_sin_auc"], reanudando=False):
                resumen["nuevas"] += 1
            else:
                resumen["omitidos"] += 1
    return resumen


# ---------- consulta ----------
def _leer_corridas(db):
    import mlflow

    mlflow.set_tracking_uri("sqlite:///" + str(db).replace("\\", "/"))
    cliente = mlflow.MlflowClient()
    ids = [e.experiment_id for e in (cliente.get_experiment_by_name(n) for n in EXPERIMENTOS.values()) if e]
    if not ids:
        return [], cliente
    return mlflow.search_runs(experiment_ids=ids, output_format="list"), cliente


def _fmt(v, dec=4):
    return "" if v is None else (f"{v:.{dec}f}" if isinstance(v, float) else str(v))


def listar(db, salida=print):
    """Imprime una fila por corrida (experimento, nombre, estado, AUC, IC95, n, huella). Devuelve cuántas hay."""
    if not Path(db).exists():
        salida(f"No existe el registro: {db}")
        return 0
    corridas, cliente = _leer_corridas(db)
    nombres = {}
    salida(f"{'experimento':<16}{'corrida':<34}{'estado':<12}{'AUC':>8}{'IC95':>18}{'n':>7}  {'huella':<13}{'semilla':<8}origen")
    for r in sorted(corridas, key=lambda r: (r.info.experiment_id, r.info.start_time)):
        if r.info.experiment_id not in nombres:
            nombres[r.info.experiment_id] = cliente.get_experiment(r.info.experiment_id).name
        m, t, p = r.data.metrics, r.data.tags, r.data.params
        ic = f"{_fmt(m.get('auc_ic95_inf'), 3)}-{_fmt(m.get('auc_ic95_sup'), 3)}" if "auc_ic95_inf" in m else ""
        salida(f"{nombres[r.info.experiment_id]:<16}{(t.get('mlflow.runName') or '')[:32]:<34}{t.get('estado_medicion', ''):<12}"
               f"{_fmt(m.get('auc')):>8}{ic:>18}{_fmt(m.get('n'), 0):>7}  {t.get('huella_particion', ''):<13}"
               f"{p.get('semilla', ''):<8}{t.get('origen', '')}")
    return len(corridas)


def resumir_grupos(db, incluir_humo=False):
    """Una fila por grupo de semillas: n, media y desvío de la AUC, huellas de partición y avisos.

    Solo cuentan las corridas `terminada` con AUC; las `fallida` se cuentan aparte y se muestran. Si un grupo mezcla
    huellas de partición no se promedia (no serían comparables). Un grupo de una sola semilla no tiene desvío."""
    import statistics

    if not Path(db).exists():
        return []
    corridas, cliente = _leer_corridas(db)
    grupos = {}
    for r in corridas:
        t = r.data.tags
        if t.get("humo") == "si" and not incluir_humo:
            continue
        clave = (r.info.experiment_id, t.get("grupo_semillas", "sin_grupo"))
        grupos.setdefault(clave, []).append(r)
    filas = []
    for (exp_id, grupo), rs in grupos.items():
        rs.sort(key=lambda r: r.data.params.get("semilla", ""))
        ok = [r for r in rs if r.data.tags.get("estado_medicion") == "terminada" and "auc" in r.data.metrics]
        fallidas = [r for r in rs if r.data.tags.get("estado_medicion") == "fallida"]
        huellas = sorted({r.data.tags.get("huella_particion", "desconocida") for r in ok})
        aucs = [r.data.metrics["auc"] for r in ok]
        avisos = []
        media = desvio = None
        if len(huellas) > 1:
            avisos.append("el grupo mezcla particiones distintas: no se promedia (no son comparables)")
        elif aucs:
            media = statistics.fmean(aucs)
            if len(aucs) >= 2:
                desvio = statistics.stdev(aucs)
            else:
                avisos.append("sin repeticion: una sola semilla terminada, no se conoce el ruido")
        if fallidas:
            avisos.append(f"{len(fallidas)} semilla(s) fallida(s)")
        filas.append({
            "experimento": cliente.get_experiment(exp_id).name, "grupo": grupo,
            "nombre": rs[0].data.tags.get("mlflow.runName", ""), "n_terminadas": len(ok), "n_fallidas": len(fallidas),
            "semillas": [r.data.params.get("semilla", "?") for r in rs], "media": media, "desvio": desvio,
            "minimo": min(aucs) if aucs else None, "maximo": max(aucs) if aucs else None,
            "huellas": huellas, "avisos": avisos})
    return sorted(filas, key=lambda f: (f["experimento"], f["nombre"]))


def imprimir_resumen(db, salida=print, incluir_humo=False):
    filas = resumir_grupos(db, incluir_humo)
    salida(f"{'experimento':<16}{'medicion':<30}{'semillas':>9}{'AUC media':>11}{'desvio':>9}{'min-max':>16}  avisos")
    for f in filas:
        rango = f"{_fmt(f['minimo'], 3)}-{_fmt(f['maximo'], 3)}" if f["minimo"] is not None else ""
        salida(f"{f['experimento']:<16}{f['nombre'][:28]:<30}{f['n_terminadas']:>9}{_fmt(f['media']):>11}{_fmt(f['desvio']):>9}"
               f"{rango:>16}  {'; '.join(f['avisos'])}")
    return len(filas)


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(prog="python -m src.seguimiento", description="Consulta del registro de mediciones")
    ap.add_argument("comando", choices=["listar", "resumir"])
    ap.add_argument("--db", default=str(Path(carpeta_por_defecto()) / "mlflow.db"))
    args = ap.parse_args(argv)
    if args.comando == "listar":
        listar(args.db)
    else:
        imprimir_resumen(args.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
