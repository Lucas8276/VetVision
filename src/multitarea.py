"""Modelo de tres cabezas con perdida enmascarada (specs/010-modelo-unico-tres-salidas, research D9).

Una base DenseNet-121 (la de `src/model.py`, TorchXRayVision, 1 canal) con tres cabezas lineales, de las que solo se
crean las pedidas en `cabezas`:
  region    2 logits  (entropia cruzada: NO_TORAX / TORAX; como la Etapa 0 de hoy)
  triaje    1 logit   (BCE: P(no sano))
  hallazgos 6 logits  (BCE con peso por hallazgo acotado a 10, como scripts/vetxray_etapa2.py)
Cada placa aporta solo a las cabezas cuya etiqueta existe (mascara). Un lote sin etiquetas para una cabeza da
perdida 0 para esa cabeza, sin NaN. Total: suma de w_k * L_k.
"""
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

NOMBRES_CABEZA = {"0": "region", "1": "triaje", "2": "hallazgos"}
SALIDAS = {"region": 2, "triaje": 1, "hallazgos": 6}
PESO_MAX = 10.0
CABEZAS_VALIDAS = ("0", "1", "2", "1+2", "0+1+2")


def cabezas_activas(cabezas):
    if cabezas not in CABEZAS_VALIDAS:
        raise ValueError(f"cabezas invalidas: {cabezas!r} (validas: {', '.join(CABEZAS_VALIDAS)})")
    return [NOMBRES_CABEZA[c] for c in cabezas.split("+")]


def base_mini():
    """Base diminuta para pruebas y corridas de humo: ningun peso preentrenado, 8 canales de salida."""
    return nn.Sequential(nn.Conv2d(1, 8, 3, stride=2, padding=1), nn.ReLU(), nn.Conv2d(8, 8, 3, stride=2, padding=1))


def base_densenet(unfreeze_layers=None, freeze_backbone=True):
    """(features, n_features) del DenseNet-121 de TorchXRayVision, congelado salvo `unfreeze_layers`."""
    from src.model import build_model_etapa0

    m = build_model_etapa0(num_classes=2, freeze_backbone=freeze_backbone, unfreeze_layers=unfreeze_layers or [])
    return m.features, m.classifier.in_features


class ModeloMultitarea(nn.Module):
    def __init__(self, cabezas="0+1+2", base=None, n_features=None, unfreeze_layers=None, freeze_backbone=True):
        super().__init__()
        self.cabezas = cabezas
        self.activas = cabezas_activas(cabezas)
        if base is None:
            base, n_features = base_densenet(unfreeze_layers, freeze_backbone)
        if n_features is None:
            raise ValueError("falta n_features para una base propia")
        self.features = base
        self.pool = nn.AdaptiveAvgPool2d(1)
        for nombre in self.activas:
            setattr(self, nombre, nn.Linear(n_features, SALIDAS[nombre]))

    def forward(self, x):
        h = torch.relu(self.features(x))
        h = self.pool(h).flatten(1)
        return {nombre: getattr(self, nombre)(h) for nombre in self.activas}


def pesos_positivos(Y, tope=PESO_MAX):
    """pos_weight por hallazgo = negativos / positivos del entrenamiento, acotado a `tope` (como la Etapa 2)."""
    pos = np.asarray(Y, dtype=np.float64).mean(axis=0).clip(1e-6, 1 - 1e-6)
    return np.minimum((1 - pos) / pos, tope).astype(np.float32)


def pesos_perdida(modo, n_por_cabeza):
    """`igual`: 1 por cabeza. `equilibrada`: w_k proporcional a 1/sqrt(n_k), normalizada a la cantidad de cabezas."""
    if modo == "igual":
        return {k: 1.0 for k in n_por_cabeza}
    if modo == "equilibrada":
        crudo = {k: 1.0 / float(np.sqrt(max(n, 1))) for k, n in n_por_cabeza.items()}
        escala = len(crudo) / sum(crudo.values())
        return {k: v * escala for k, v in crudo.items()}
    raise ValueError(f"ponderacion desconocida: {modo!r} (igual o equilibrada)")


def _media_enmascarada(por_placa, mascara):
    m = mascara.to(por_placa.dtype)
    return (por_placa * m).sum() / m.sum().clamp(min=1.0)


def perdida_enmascarada(salidas, etiquetas, mascaras, pesos, pos_weight=None):
    """(total, {cabeza: perdida}). `etiquetas`: region LongTensor[B], triaje Float[B], hallazgos Float[B, 6]
    (los valores de las placas sin etiqueta no importan, pero deben ser finitos). `mascaras`: bool[B] por cabeza."""
    por_cabeza = {}
    for nombre, logits in salidas.items():
        logits = logits.float()
        if nombre == "region":
            por_placa = F.cross_entropy(logits, etiquetas["region"], reduction="none")
        elif nombre == "triaje":
            por_placa = F.binary_cross_entropy_with_logits(logits[:, 0], etiquetas["triaje"].float(), reduction="none")
        else:
            por_placa = F.binary_cross_entropy_with_logits(logits, etiquetas["hallazgos"].float(), pos_weight=pos_weight,
                                                           reduction="none").mean(dim=1)
        por_cabeza[nombre] = _media_enmascarada(por_placa, mascaras[nombre])
    total = sum(pesos[k] * v for k, v in por_cabeza.items())
    return total, por_cabeza


# ---------- variaciones de aspecto (research D8) ----------
SIGMA_MAX, GAMMA_RANGO, ESCALA_RANGO, P_VARIACION = 1.5, (0.7, 1.4), (0.5, 1.0), 0.5


def _gauss(u, sigma):
    radio = max(1, int(np.ceil(3 * sigma)))
    t = torch.arange(-radio, radio + 1, dtype=u.dtype, device=u.device)
    k = torch.exp(-(t ** 2) / (2 * sigma ** 2))
    k = (k / k.sum())
    u = F.conv2d(F.pad(u, (radio, radio, 0, 0), mode="reflect"), k.view(1, 1, 1, -1))
    return F.conv2d(F.pad(u, (0, 0, radio, radio), mode="reflect"), k.view(1, 1, -1, 1))


def variaciones_aspecto(lote, generador):
    """Degrada el ASPECTO (no la geometria) de cada placa de un lote normalizado (B, 1, H, W) en [-1024, 1024].

    Misma distribucion para toda placa: la funcion no recibe ni la fuente ni la etiqueta (FR-019). Por placa:
    desenfoque gaussiano (sigma ~ U(0; 1,5), con p = 0,5), gamma (log-uniforme en [0,7; 1,4]) y reducir y reescalar
    (factor ~ U(0,5; 1,0), con p = 0,5). Todo el azar sale de `generador` (CPU): reproducible con la misma semilla."""
    salida = []
    for x in lote:
        r = torch.rand(5, generator=generador)
        u = ((x.float() / 1024.0) + 1.0) / 2.0
        u = u.unsqueeze(0)
        if r[0] < P_VARIACION:
            u = _gauss(u, max(float(r[1]) * SIGMA_MAX, 1e-3))
        lo, hi = np.log(GAMMA_RANGO[0]), np.log(GAMMA_RANGO[1])
        u = u.clamp(1e-6, 1.0) ** float(np.exp(lo + float(r[2]) * (hi - lo)))
        if r[3] < P_VARIACION:
            f = ESCALA_RANGO[0] + float(r[4]) * (ESCALA_RANGO[1] - ESCALA_RANGO[0])
            h, w = u.shape[-2:]
            chico = F.interpolate(u, size=(max(2, round(h * f)), max(2, round(w * f))), mode="area")
            u = F.interpolate(chico, size=(h, w), mode="bilinear", align_corners=False)
        salida.append((u.squeeze(0).clamp(0, 1) * 2.0 - 1.0) * 1024.0)
    return torch.stack(salida).to(lote.dtype)


GIRO_MAX_GRADOS, ZOOM_RANGO, CORRIMIENTO_MAX = 8.0, (0.9, 1.1), 0.06


def variaciones_geometria(lote, generador):
    """Mueve la GEOMETRIA de cada placa de un lote normalizado (B, 1, H, W) en [-1024, 1024]: giro (hasta 8 grados),
    acercamiento (0,9 a 1,1) y corrimiento (hasta 6 % del lado). Sin espejado: cambiaria el lado del animal.

    Misma distribucion para toda placa: no recibe ni la fuente ni la etiqueta (FR-019). Lo que queda fuera de la placa
    se rellena con negro (-1024). Todo el azar sale de `generador` (CPU): reproducible con la misma semilla.
    Solo se usa en corridas de exploracion (FR-036); el modelo promovido no se entreno con esto."""
    n = lote.shape[0]
    r = torch.rand(n, 4, generator=generador)
    angulo = (r[:, 0] * 2 - 1) * (GIRO_MAX_GRADOS * np.pi / 180.0)
    zoom = ZOOM_RANGO[0] + r[:, 1] * (ZOOM_RANGO[1] - ZOOM_RANGO[0])
    theta = torch.zeros(n, 2, 3)
    theta[:, 0, 0], theta[:, 0, 1] = torch.cos(angulo) / zoom, -torch.sin(angulo) / zoom
    theta[:, 1, 0], theta[:, 1, 1] = torch.sin(angulo) / zoom, torch.cos(angulo) / zoom
    theta[:, :, 2] = (r[:, 2:4] * 2 - 1) * (2 * CORRIMIENTO_MAX)
    x = lote.float() + 1024.0                      # el relleno de grid_sample es 0: se corre para que 0 sea negro
    rejilla = F.affine_grid(theta.to(x.device), list(x.shape), align_corners=False)
    y = F.grid_sample(x, rejilla, mode="bilinear", padding_mode="zeros", align_corners=False)
    return (y - 1024.0).clamp(-1024.0, 1024.0).to(lote.dtype)
