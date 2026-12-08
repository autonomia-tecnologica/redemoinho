"""Caminhos do gerador de marca.

O código mora em `apps/brand-generator/`; o dado (tokens, SVG-fonte, manifesto e
`dist/`) continua em `brand/`. Este módulo é o único lugar que resolve os dois
lados, para os geradores não repetirem `parents[...]`.
"""

from __future__ import annotations

import pathlib

CODE_ROOT = pathlib.Path(__file__).resolve().parent
REPO_ROOT = CODE_ROOT.parents[1]
BRAND_ROOT = REPO_ROOT / "brand"
