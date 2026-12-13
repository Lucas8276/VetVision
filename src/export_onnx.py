import argparse

import torch

from src.dataset import ETIQUETAS_A_IDX
from src.model import build_model_etapa0


def exportar_onnx(model_path, output_path="models/etapa0_region.onnx", opset=18):
    model = build_model_etapa0(num_classes=len(ETIQUETAS_A_IDX))
    model.load_state_dict(torch.load(model_path, map_location="cpu"))
    model.eval()

    dummy_input = torch.randn(1, 1, 512, 512)  # 1 canal - ver src/dataset.py
    torch.onnx.export(
        model,
        dummy_input,
        output_path,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
        opset_version=opset,
    )
    print(f"modelo exportado a {output_path}")


class _Etapa1DosLogits(torch.nn.Module):
    """Envuelve el modelo de Etapa 1 (un logit = P(no sano), mas logits auxiliares si fue multi) para
    que salga como 2 logits [SANO, NO_SANO] = [0, logit]: el softmax de la app da exactamente
    [1 - p, p] con p = sigmoid(logit). Asi la app (softmax sobre `clases`) no cambia (spec 004, FR-003)."""

    def __init__(self, modelo):
        super().__init__()
        self.modelo = modelo

    def forward(self, x):
        logit = self.modelo(x)[:, :1]
        return torch.cat([torch.zeros_like(logit), logit], dim=1)


def cargar_etapa1(model_path):
    """Reconstruye el modelo de Etapa 1 desde el checkpoint de scripts/vetxray_variantes.py
    (`{"state_dict", "config", "hallazgos"}`). Devuelve (modelo, config)."""
    ck = torch.load(model_path, map_location="cpu")
    n_out = ck["state_dict"]["classifier.weight"].shape[0]
    modelo = build_model_etapa0(2)
    modelo.classifier = torch.nn.Linear(modelo.classifier.in_features, n_out)
    modelo.load_state_dict(ck["state_dict"])
    modelo.eval()
    return modelo, ck.get("config", {})


def exportar_onnx_etapa1(model_path, output_path="models/etapa1_sano_no_sano.onnx", opset=18):
    modelo, config = cargar_etapa1(model_path)
    envuelto = _Etapa1DosLogits(modelo).eval()
    torch.onnx.export(
        envuelto,
        torch.randn(1, 1, 512, 512),
        output_path,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
        opset_version=opset,
    )
    print(f"modelo de Etapa 1 exportado a {output_path} (config: {config.get('nombre', '?')})")


def exportar_onnx_etapa2(model_path, output_path="models/etapa2_hallazgos.onnx", opset=18):
    """Etapa 2 (hallazgos multi-etiqueta): un logit por hallazgo, en el orden de `ck["hallazgos"]`.
    La sigmoide se aplica en la aplicacion (cada hallazgo es una pregunta si/no independiente)."""
    modelo, config = cargar_etapa1(model_path)  # el cargador sirve para cualquier cantidad de salidas
    torch.onnx.export(
        modelo.eval(),
        torch.randn(1, 1, 512, 512),
        output_path,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
        opset_version=opset,
    )
    print(f"modelo de Etapa 2 exportado a {output_path} (config: {config.get('nombre', '?')})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--etapa", choices=["0", "1", "2"], default="0")
    parser.add_argument("--model-path", default=None)
    parser.add_argument("--output-path", default=None)
    args = parser.parse_args()
    if args.etapa == "2":
        exportar_onnx_etapa2(args.model_path or "models/modelo_etapa2_final.pt",
                             args.output_path or "models/etapa2_hallazgos.onnx")
    elif args.etapa == "1":
        exportar_onnx_etapa1(args.model_path or "models/modelo_etapa1_final.pt",
                             args.output_path or "models/etapa1_sano_no_sano.onnx")
    else:
        exportar_onnx(args.model_path or "models/etapa0_region.pt",
                      args.output_path or "models/etapa0_region.onnx")


class _SalidasNombradas(torch.nn.Module):
    """Adapta ModeloMultitarea (devuelve un dict) a una tupla en el orden de `activas`, para nombrar las salidas del ONNX."""

    def __init__(self, modelo):
        super().__init__()
        self.modelo = modelo

    def forward(self, x):
        s = self.modelo(x)
        return tuple(s[n] for n in self.modelo.activas)


def exportar_onnx_unico(model_path, output_path, cabezas="0+1+2", opset=18, base=None, n_features=None):
    """ONNX del modelo de varias cabezas (specs/010): entrada `input` float32 [B,1,512,512], salidas nombradas
    `region` [B,2], `triaje` [B,1] y/o `hallazgos` [B,6] (solo las cabezas pedidas). `model_path` es el state_dict que
    guarda scripts/entrenar_unico.py (o un dict ya cargado). No toca los archivos de models/ ni las otras funciones."""
    from src.multitarea import ModeloMultitarea

    estado = model_path if isinstance(model_path, dict) else torch.load(model_path, map_location="cpu", weights_only=False)
    modelo = ModeloMultitarea(cabezas, base=base, n_features=n_features)
    modelo.load_state_dict(estado)
    modelo.eval()
    envuelto = _SalidasNombradas(modelo).eval()
    nombres = list(modelo.activas)
    torch.onnx.export(
        envuelto,
        torch.randn(1, 1, 512, 512),
        str(output_path),
        input_names=["input"],
        output_names=nombres,
        dynamic_axes={"input": {0: "batch_size"}, **{n: {0: "batch_size"} for n in nombres}},
        opset_version=opset,
        dynamo=False,
    )
    return nombres


class _UnaCabeza(torch.nn.Module):
    """Una sola cabeza de ModeloMultitarea con la salida `output` que la app ya espera (spec 004, FR-003)."""

    def __init__(self, modelo, cabeza):
        super().__init__()
        self.modelo, self.cabeza = modelo, cabeza

    def forward(self, x):
        s = self.modelo(x)[self.cabeza]
        if self.cabeza == "triaje":                          # 1 logit -> 2 logits [SANO, NO_SANO] = [0, logit], como _Etapa1DosLogits
            return torch.cat([torch.zeros_like(s), s], dim=1)
        return s


ARCHIVO_POR_CABEZA = {"region": "etapa0_region.onnx", "triaje": "etapa1_sano_no_sano.onnx", "hallazgos": "etapa2_hallazgos.onnx"}


def exportar_onnx_por_cabeza(model_path, carpeta, cabezas="0+1+2", opset=18, base=None, n_features=None):
    """Un ONNX por cabeza con el formato de los modelos separados (entrada `input`, salida `output`). `carpeta` es
    obligatoria y explicita: nunca se escribe en `models/` por omision. Devuelve {cabeza: ruta}."""
    from pathlib import Path

    from src.multitarea import ModeloMultitarea

    estado = model_path if isinstance(model_path, dict) else torch.load(model_path, map_location="cpu", weights_only=False)
    modelo = ModeloMultitarea(cabezas, base=base, n_features=n_features)
    modelo.load_state_dict(estado)
    modelo.eval()
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = {}
    for cabeza in modelo.activas:
        ruta = carpeta / ARCHIVO_POR_CABEZA[cabeza]
        torch.onnx.export(_UnaCabeza(modelo, cabeza).eval(), torch.randn(1, 1, 512, 512), str(ruta), input_names=["input"],
                          output_names=["output"], dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
                          opset_version=opset, dynamo=False)
        rutas[cabeza] = ruta
    return rutas
