"""Preset de cor da câmera no render final (assets/grade-preset.json).

O Lumetri não publica a conta, então o preset não é uma tradução dos sliders: são **curvas R/G/B medidas**
comparando o render sem ajuste com a exportação do Premiere já com o Lumetri (campo `curvas`). Os sliders
ficam no JSON só como registro. Vale só para a câmera (docs/tools/teach-imagem.md).
"""
import json
from pathlib import Path

PRESET = Path(__file__).resolve().parent.parent / "assets/grade-preset.json"


def load(path=PRESET):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def filter_chain(preset=None):
    """Filtros ffmpeg (terminados em vírgula) para a câmera, antes do scale."""
    curves = (preset or load())["curvas"]
    parts = ":".join(f"{c}='" + " ".join(f"{x:.4f}/{y:.4f}" for x, y in curves[c]) + "'" for c in "rgb")
    return f"format=gbrp,curves={parts}:interp=pchip,format=yuv420p,unsharp=5:5:0.35:5:5:0,"
