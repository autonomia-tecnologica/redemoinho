"""Preset de cor da câmera no render final (assets/grade-preset.json).

O Lumetri não publica a conta, então o preset não é uma tradução dos sliders: é uma **LUT 3D medida**
comparando o render sem ajuste com a exportação do Premiere já com o Lumetri (campo `lut`). Os sliders
ficam no JSON só como registro. Vale só para a câmera (docs/tools/teach-imagem.md).
"""
import json
from pathlib import Path

PRESET = Path(__file__).resolve().parent.parent / "assets/grade-preset.json"


def load(path=PRESET):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def lut_path(preset=None):
    return PRESET.parent / (preset or load())["lut"]


def filter_chain(preset=None):
    """Filtros ffmpeg (terminados em vírgula) para a câmera, antes do scale.

    Trabalha em 16 bits e volta com difusão de erro: em 8 bits o fundo escuro vira faixas."""
    return ("zscale=min=709:rin=limited,format=gbrp16le,"
            f"lut3d=file='{lut_path(preset)}':interp=tetrahedral,"
            "zscale=m=709:r=limited:d=error_diffusion,format=yuv420p,unsharp=5:5:0.35:5:5:0,")
