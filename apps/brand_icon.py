"""Rasteriza um SVG da marca para os ícones dos apps (apps.apk e alertas.apk).

A fonte é o SVG de entrada (`brand/redemoinho.svg` no app de aplicações, `brand/apps/alertas.svg`
no alertas): o `rect` de fundo sai (o fundo do ícone adaptativo é a cor sólida de
`ic_launcher.xml`, `#10304b`) e sobra o desenho. Caminhos relativos são resolvidos a partir da raiz
do repo. O PNG sai pelo `rsvg-convert` (librsvg), nunca desenhado à parte (regra do
`brand/README.md`).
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


def brand_foreground(size: int, svg: str | Path) -> Image.Image:
    """O desenho do SVG, sem o fundo, em RGBA de `size` × `size` (dentro da zona segura)."""
    if shutil.which("rsvg-convert") is None:
        sys.exit("rsvg-convert não encontrado (pacote librsvg): necessário para o ícone da marca")
    svg_path = Path(svg)
    if not svg_path.is_absolute():
        svg_path = REPO_ROOT / svg_path
    text = svg_path.read_text(encoding="utf-8")
    foreground = re.sub(r"<rect\b[^>]*/>", "", text, count=1)
    with tempfile.TemporaryDirectory(prefix="brand-icon-") as tmp_name:
        src = Path(tmp_name) / "foreground.svg"
        png = Path(tmp_name) / "foreground.png"
        src.write_text(foreground, encoding="utf-8")
        subprocess.run(["rsvg-convert", "-w", str(size), "-o", str(png), str(src)], check=True)
        with Image.open(png) as im:
            return im.convert("RGBA")
