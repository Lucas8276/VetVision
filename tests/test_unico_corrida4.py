"""Re-medicion de la Corrida 4 y confianza por fuente (spec 010 T042/T045): nucleos sin modelos reales."""
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import evaluar_corrida4 as ec  # noqa: E402
import medir_confianza as mc  # noqa: E402
from tests.ayudas_unico import manifiestos_listos  # noqa: E402


class Falso(torch.nn.Module):
    """Modelo de 2 logits que depende del brillo medio: cualquier imagen produce una probabilidad definida."""

    def forward(self, x):
        m = x.mean(dim=(1, 2, 3)) / 1024.0
        return torch.stack([-m * 4, m * 4], dim=1)


def _imagenes(M):
    return np.random.default_rng(0).integers(0, 256, (len(M), 32, 32), dtype=np.uint8)


def _manifiesto():
    import pandas as pd

    u, v = manifiestos_listos()
    return pd.concat([u, v], ignore_index=True)


def test_p_torax_devuelve_una_probabilidad_por_imagen():
    p = ec.p_torax(Falso(), np.random.default_rng(0).integers(0, 256, (5, 32, 32), dtype=np.uint8), lote=2)
    assert p.shape == (5,) and ((p >= 0) & (p <= 1)).all()


def test_medir_produce_t1_t2_y_confianza_sobre_las_mismas_placas():
    M = _manifiesto()
    X = _imagenes(M)
    r = ec.medir(M, X, lambda im: ec.p_torax(Falso(), im), imagenes_de_propias=lambda idx: np.asarray(X[idx]))
    assert set(r) == {"n_validacion", "propio", "ig1"} and r["n_validacion"] == int((M.rol == "validacion").sum())
    for clave in ("propio", "ig1"):
        assert {"T1", "T2", "confianza"} <= set(r[clave])
        assert r[clave]["T1"]["n"] > 0 and set(r[clave]["confianza"]) == {"unne_torax", "unne_no_torax", "vx_fuji", "vx_carestream8"}
    assert r["propio"]["T1"] == r["ig1"]["T1"]            # mismas imagenes y mismo modelo: mismo resultado


def test_sin_fuente_de_imagenes_propias_solo_se_mide_ig1():
    M = _manifiesto()
    r = ec.medir(M, _imagenes(M), lambda im: ec.p_torax(Falso(), im))
    assert "propio" not in r and "ig1" in r


def test_el_script_de_corrida4_no_modifica_models():
    texto = (RAIZ / "scripts" / "evaluar_corrida4.py").read_text(encoding="utf-8")
    assert "torch.save" not in texto and "shutil" not in texto and "to_onnx" not in texto


def test_marcar_champion_sin_aprobador_no_promueve(tmp_path):
    pytest.importorskip("mlflow")
    from src import registro_modelos as rm

    with pytest.raises(ValueError):
        rm.marcar_champion(tmp_path / "x.db", "vetvision-etapa0", 1, "")


def test_p_unico_lee_la_cabeza_de_region(tmp_path):
    from src.multitarea import ModeloMultitarea, base_mini

    m = ModeloMultitarea("0", base=base_mini(), n_features=8)
    torch.save(m.state_dict(), tmp_path / "m.pt")
    X = np.random.default_rng(0).integers(0, 256, (4, 32, 32), dtype=np.uint8)
    p = mc.p_unico(tmp_path / "m.pt", X, np.arange(4), base=base_mini(), n_features=8)
    assert p.shape == (4,) and ((p >= 0) & (p <= 1)).all()
    torch.save(ModeloMultitarea("1", base=base_mini(), n_features=8).state_dict(), tmp_path / "t.pt")
    with pytest.raises(ValueError, match="region"):
        mc.p_unico(tmp_path / "t.pt", X, np.arange(4), base=base_mini(), n_features=8)
