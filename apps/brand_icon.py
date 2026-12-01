"""Rasteriza um SVG da marca para os ícones dos apps (apps.apk e alertas.apk).

A fonte é o SVG de entrada (`brand/redemoinho.svg` no app de aplicações, `brand/apps/alertas.svg`
no alertas): o `rect` de fundo sai (o fundo do ícone adaptativo é a cor sólida de
`ic_launcher.xml`, `#10304b`) e sobra o desenho. Caminhos relativos são resolvidos a partir da raiz
do repo. O PNG sai pelo `rsvg-convert` (librsvg), nunca desenhado à parte (regra do
`brand/README.md`).

O ícone adaptativo mostra a janela visível de 72 de 108; `OPTICAL_SCALE` reduz o desenho em torno
do centro para ele ocupar a mesma fração dessa janela que ocupa no tile inteiro do portal (item
258). A zona segura de raio 33 continua sendo um máximo, não o tamanho alvo.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent

# A janela visível do adaptativo é 72 de 108; o portal mostra o tile de 108 inteiro.
OPTICAL_SCALE = 72 / 108


def _wrap_scaled(text: str, scale: float) -> str:
    """Envolve o desenho num grupo escalado em torno do centro (54, 54)."""
    if scale == 1.0:
        return text
    transform = f"translate(54 54) scale({scale:.6f}) translate(-54 -54)"
    opening = re.search(r"<svg\b[^>]*>", text, flags=re.IGNORECASE)
    if opening is None:
        raise ValueError("SVG sem <svg>")
    closing = text.rindex("</svg>")
    return (
        f'{text[:opening.end()]}<g transform="{transform}">'
        f"{text[opening.end():closing]}</g>{text[closing:]}"
    )


def brand_foreground(size: int, svg: str | Path, scale: float = 1.0) -> Image.Image:
    """O desenho do SVG, sem o fundo, em RGBA de `size` × `size` (dentro da zona segura).

    `scale` é opcional (padrão 1.0) e é aplicado ao desenho depois de remover o `rect`, em torno
    do centro (54, 54).
    """
    if shutil.which("rsvg-convert") is None:
        sys.exit("rsvg-convert não encontrado (pacote librsvg): necessário para o ícone da marca")
    svg_path = Path(svg)
    if not svg_path.is_absolute():
        svg_path = REPO_ROOT / svg_path
    text = svg_path.read_text(encoding="utf-8")
    foreground = re.sub(r"<rect\b[^>]*/>", "", text, count=1)
    foreground = _wrap_scaled(foreground, scale)
    with tempfile.TemporaryDirectory(prefix="brand-icon-") as tmp_name:
        src = Path(tmp_name) / "foreground.svg"
        png = Path(tmp_name) / "foreground.png"
        src.write_text(foreground, encoding="utf-8")
        subprocess.run(["rsvg-convert", "-w", str(size), "-o", str(png), str(src)], check=True)
        with Image.open(png) as im:
            return im.convert("RGBA")
