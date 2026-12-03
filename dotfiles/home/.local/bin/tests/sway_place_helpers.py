"""Helpers compartilhados dos testes do sway-place (carregamento do script e fabricas de arvore).

Nao casa com `test_*.py`, entao o discover nao o trata como suite.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "sway-place"
# O script não tem sufixo .py: o loader explícito faz o spec_from_file_location aceitá-lo.
loader = importlib.machinery.SourceFileLoader("sway_place", str(SCRIPT))
spec = importlib.util.spec_from_file_location("sway_place", SCRIPT, loader=loader)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ROOT = Path(__file__).resolve().parents[5]
SWAY_CONF = ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf"
WAYBAR_CONF = ROOT / "dotfiles/home/.config/waybar/config.jsonc"
SIDES = ("esquerda", "direita")


def output(name, x, y=0, active=True):
    return {"name": name, "active": active, "rect": {"x": x, "y": y, "width": 1920, "height": 1080}}


def window(**extra):
    con = {"id": 10, "app_id": "ghostty", "pid": 1234, "type": "con"}
    con.update(extra)
    return con


def tree(output_name, nodes=(), floating=()):
    return {
        "type": "root",
        "nodes": [
            {
                "type": "output",
                "name": output_name,
                "nodes": list(nodes),
                "floating_nodes": list(floating),
            }
        ],
    }
