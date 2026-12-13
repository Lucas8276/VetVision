"""scripts/sincronizar_cuadernos.py: mantiene al día las celdas %%writefile de los cuadernos de Colab."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sincronizar_cuadernos import PROTEGIDOS, sincronizar  # noqa: E402


def _cuaderno(ruta, celdas):
    nb = {"cells": [{"cell_type": t, "metadata": {}, "source": s.splitlines(keepends=True),
                     **({"outputs": [], "execution_count": None} if t == "code" else {})} for t, s in celdas],
          "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    ruta.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    return ruta


def _fuente(nb, i):
    return "".join(json.loads(nb.read_text(encoding="utf-8"))["cells"][i]["source"])


def test_reemplaza_la_celda_writefile_por_el_script_actual(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "mi_script.py").write_text("print('nuevo')\n", encoding="utf-8")
    nb = _cuaderno(tmp_path / "colab_prueba.ipynb", [
        ("markdown", "# titulo"),
        ("code", "%%writefile mi_script.py\nprint('viejo')\n"),
        ("code", "!python mi_script.py"),
    ])
    res = sincronizar(nb, scripts)
    assert res["celdas"] == ["mi_script.py"]
    assert _fuente(nb, 1) == "%%writefile mi_script.py\nprint('nuevo')\n"
    assert _fuente(nb, 0) == "# titulo" and _fuente(nb, 2) == "!python mi_script.py"


def test_no_toca_un_writefile_sin_script_equivalente(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    nb = _cuaderno(tmp_path / "colab_otro.ipynb", [("code", "%%writefile otro.py\nx = 1\n")])
    assert sincronizar(nb, scripts)["celdas"] == []
    assert _fuente(nb, 0) == "%%writefile otro.py\nx = 1\n"


def test_cambia_la_rama_del_clon(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    nb = _cuaderno(tmp_path / "colab_rama.ipynb", [
        ("code", "!git clone --branch 005-harness-v2 --depth 1 https://github.com/x/y.git\n%cd y")])
    assert sincronizar(nb, scripts, rama="009-vetxray-prueba")["rama"] is True
    assert "--branch 009-vetxray-prueba --depth 1" in _fuente(nb, 0)


@pytest.mark.parametrize("nombre", sorted(PROTEGIDOS))
def test_los_cuadernos_de_corridas_reproducibles_estan_protegidos(tmp_path, nombre):
    nb = _cuaderno(tmp_path / nombre, [("code", "%%writefile mi_script.py\nprint('viejo')\n")])
    with pytest.raises(SystemExit):
        sincronizar(nb, tmp_path)
    assert "viejo" in _fuente(nb, 0)


def test_es_idempotente_y_conserva_el_formato(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "a.py").write_text("x = 1\n", encoding="utf-8")
    nb = _cuaderno(tmp_path / "colab_idem.ipynb", [("code", "%%writefile a.py\nx = 0\n")])
    sincronizar(nb, scripts)
    primero = nb.read_bytes()
    sincronizar(nb, scripts)
    assert nb.read_bytes() == primero and b"\r" not in primero
