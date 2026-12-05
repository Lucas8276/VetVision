"""El script de Colab usa el núcleo compartido (src/seguimiento.py); el detalle del núcleo se prueba en
tests/test_seguimiento_nucleo.py. Acá solo la costura entre ambos."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import entrenar_rapido_colab as script  # noqa: E402
from src import seguimiento  # noqa: E402


def test_el_script_usa_el_nucleo_compartido():
    assert script.Seguimiento is seguimiento.Seguimiento
    assert script.carpeta_por_defecto is seguimiento.carpeta_por_defecto


def test_sin_el_modulo_el_entrenamiento_sigue_sin_registro():
    sin = script._SinSeguimiento()
    assert sin.iniciar("x", "y", None, False, {}, {}) is False
    sin.epoca({"val_loss": 1.0}, 0)
    sin.fin({"auc": 1.0})
    sin.instalar_gancho()
