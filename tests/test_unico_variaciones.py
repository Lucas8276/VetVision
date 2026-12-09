"""Variaciones de aspecto iguales para toda placa (spec 010, FR-019, research D8)."""
import inspect

import pytest

torch = pytest.importorskip("torch")

from src.multitarea import variaciones_aspecto  # noqa: E402


def _lote(n=64, ruido=False, seed=0):
    g = torch.Generator().manual_seed(seed)
    base = torch.rand(n, 1, 32, 32, generator=g)
    if not ruido:
        base = torch.nn.functional.interpolate(torch.rand(n, 1, 4, 4, generator=g), size=(32, 32), mode="bilinear")
    return (base * 2 - 1) * 1024.0


def test_conserva_forma_tipo_y_rango():
    x = _lote()
    y = variaciones_aspecto(x, torch.Generator().manual_seed(1))
    assert y.shape == x.shape and y.dtype == x.dtype and y.min() >= -1024.0 - 1e-3 and y.max() <= 1024.0 + 1e-3


def test_es_reproducible_con_la_misma_semilla_y_cambia_con_otra():
    x = _lote()
    a = variaciones_aspecto(x, torch.Generator().manual_seed(1))
    b = variaciones_aspecto(x, torch.Generator().manual_seed(1))
    c = variaciones_aspecto(x, torch.Generator().manual_seed(2))
    assert torch.equal(a, b) and not torch.equal(a, c)


def test_la_funcion_no_recibe_fuente_ni_etiqueta():
    assert list(inspect.signature(variaciones_aspecto).parameters) == ["lote", "generador"]


def test_la_fraccion_alterada_no_depende_de_la_fuente_ni_de_la_clase():
    """Dos 'fuentes' muy distintas (campos suaves y ruido): la fraccion de placas que cambian es la misma."""
    def fraccion(ruido):
        x = _lote(n=200, ruido=ruido)
        y = variaciones_aspecto(x, torch.Generator().manual_seed(5))
        cambio = (x - y).abs().flatten(1).amax(dim=1) > 1.0
        return cambio.float().mean().item()

    assert abs(fraccion(False) - fraccion(True)) < 0.1


def test_una_placa_aparece_alterada_o_igual_segun_el_azar_no_segun_su_contenido():
    x = _lote(n=100)
    y = variaciones_aspecto(x, torch.Generator().manual_seed(7))
    y2 = variaciones_aspecto(x.flip(0), torch.Generator().manual_seed(7))      # mismo azar, otro orden de placas
    ya_cambio = ((x - y).abs().flatten(1).amax(dim=1) > 1.0)
    ya_cambio2 = ((x.flip(0) - y2).abs().flatten(1).amax(dim=1) > 1.0)
    assert torch.equal(ya_cambio, ya_cambio2)


# ---------- variaciones geometricas (solo exploracion, FR-036) ----------

def test_la_geometria_conserva_forma_tipo_y_rango_y_es_reproducible():
    from src.multitarea import variaciones_geometria

    x = _lote()
    a = variaciones_geometria(x, torch.Generator().manual_seed(1))
    b = variaciones_geometria(x, torch.Generator().manual_seed(1))
    c = variaciones_geometria(x, torch.Generator().manual_seed(2))
    assert a.shape == x.shape and a.dtype == x.dtype and a.min() >= -1024.0 - 1e-3 and a.max() <= 1024.0 + 1e-3
    assert torch.equal(a, b) and not torch.equal(a, c)
    assert list(inspect.signature(variaciones_geometria).parameters) == ["lote", "generador"]


def test_la_geometria_mueve_la_placa_poco_y_rellena_con_negro():
    from src.multitarea import variaciones_geometria

    x = torch.full((32, 1, 64, 64), 1024.0)                       # placas totalmente blancas
    y = variaciones_geometria(x, torch.Generator().manual_seed(3))
    centro = y[:, :, 16:48, 16:48]
    assert torch.allclose(centro, torch.full_like(centro, 1024.0), atol=1e-2)   # el centro nunca sale de la placa
    assert (y < 0).any() and y.min() >= -1024.0 - 1e-3            # en algun borde entra el relleno, que es negro
    assert (y > 0).float().mean() > 0.8                           # el movimiento es leve: la placa sigue casi entera
