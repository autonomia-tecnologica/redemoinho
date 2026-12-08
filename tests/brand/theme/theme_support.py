"""Fixtures compartilhados dos testes de tema: tokens, saída gerada e leitores.

`test_theme*.py` monta o tema uma vez por módulo e lê os arquivos gerados; os
helpers e o `BuildCase` moram aqui para cada módulo de teste ficar com uma
responsabilidade só. Este arquivo não é coletado pelo discover porque o nome não
começa com `test_`.
"""
from __future__ import annotations

import json
import pathlib
import re
import struct
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))

from theme import make_theme as mt  # noqa: E402

TOKENS = json.loads((ROOT / "brand/tokens.json").read_text(encoding="utf-8"))
TEXT_SUFFIXES = (".conf", ".snippet", ".css", ".colors", ".js", ".rasi", ".xml", ".html",
                 ".svg", ".toml", ".ini", ".java")

# Mesmos pares cobrados em tests/brand/theme/test_tokens.py.
CONTRAST_PAIRS = (
    ("text", "bg"),
    ("text", "surface"),
    ("muted", "bg"),
    ("muted", "surface"),
    ("muted", "hover"),
    ("muted", "active"),
    ("accent", "bg"),
    ("accent", "surface"),
    ("onPrimary", "primary"),
    ("ok", "surface"),
    ("warn", "surface"),
    ("bad", "surface"),
    ("ok", "bg"),
    ("warn", "bg"),
    ("bad", "bg"),
    ("onAccent", "ok"),
    ("onAccent", "warn"),
    ("onAccent", "bad"),
)


def css_rule(text: str, selector: str) -> str:
    """Corpo da regra cujo seletor ocupa a linha inteira (ou vazio)."""
    match = re.search(rf"(?m)^{re.escape(selector)}\s*\{{([^}}]*)\}}", text)
    return match.group(1) if match else ""


def contrast(a: str, b: str) -> float:
    high, low = sorted((mt.relative_luminance(a), mt.relative_luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def hex_colors(value) -> set[str]:
    found: set[str] = set()

    def walk(item):
        if isinstance(item, dict):
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
        elif isinstance(item, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", item):
            found.add(item)

    walk(value)
    return found


def text_of(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def ini_section(text: str, name: str) -> str:
    match = re.search(rf"\[{re.escape(name)}\](.*?)(?=\n\[|\Z)", text, re.S)
    assert match, name
    return match.group(1)


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    return struct.unpack(">II", data[16:24])


class BuildCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name) / "dist"
        cls.files = mt.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, rel: str) -> str:
        return text_of(self.out / rel)
