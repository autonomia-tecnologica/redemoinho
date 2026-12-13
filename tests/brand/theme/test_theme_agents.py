"""Temas dos agentes gerados pelo `make_theme.py`.

Cobre o Claude Code e a statusline do Claude. Os fixtures compartilhados
estão em `theme_support.py`.

Rodar: python3 -m unittest discover -s tests/brand/theme -p 'test_*.py'
"""
from __future__ import annotations

import json
import re
import unittest

from theme_support import ROOT, TOKENS, BuildCase, contrast, mt


class ClaudeThemeTests(BuildCase):
    def data(self) -> dict:
        return json.loads(self.read("claude/redemoinho.json"))

    def test_header_and_base(self):
        data = self.data()
        self.assertEqual(data["name"], "Redemoinho")
        self.assertEqual(data["base"], "dark")
        self.assertIn("overrides", data)

    def test_overrides_cover_text_status_input_and_subagents(self):
        overrides = self.data()["overrides"]
        for token in (
            "claude", "text", "inverseText", "inactive", "subtle", "suggestion",
            "permission", "remember", "success", "error", "warning", "merged",
            "promptBorder", "planMode", "autoAccept", "bashBorder", "ide",
            "fastMode", "effortUltra", "diffAdded", "diffRemoved",
            "diffAddedDimmed", "diffRemovedDimmed", "diffAddedWord",
            "diffRemovedWord", "userMessageBackground", "userMessageBackgroundHover",
            "bashMessageBackgroundColor", "memoryBackgroundColor", "selectionBg",
            "composerSidebarBackground", "rate_limit_fill", "rate_limit_empty",
            "briefLabelYou", "briefLabelClaude",
        ):
            with self.subTest(token=token):
                self.assertIn(token, overrides)
        for hue in ("red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"):
            with self.subTest(hue=hue):
                self.assertIn(f"{hue}_FOR_SUBAGENTS_ONLY", overrides)

    def test_colors_are_valid_and_come_from_the_palette(self):
        overrides = self.data()["overrides"]
        dark = TOKENS["theme"]["dark"]
        self.assertEqual(overrides["claude"], dark["accent"])
        self.assertEqual(overrides["text"], dark["text"])
        self.assertEqual(overrides["inverseText"], dark["onAccent"])
        self.assertEqual(overrides["success"], dark["ok"])
        self.assertEqual(overrides["error"], dark["bad"])
        self.assertEqual(overrides["warning"], dark["warn"])
        self.assertEqual(overrides["selectionBg"], dark["accent"])
        for token, value in overrides.items():
            with self.subTest(token=token):
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_selection_text_contrasts_with_selection_background(self):
        # O texto selecionado (inverseText) precisa contrastar com o fundo de
        # seleção (selectionBg); nunca a mesma cor nos dois.
        overrides = self.data()["overrides"]
        self.assertNotEqual(overrides["inverseText"], overrides["selectionBg"])
        self.assertGreaterEqual(
            contrast(overrides["inverseText"], overrides["selectionBg"]), 4.5)

    def test_json_is_deterministic(self):
        self.assertEqual(self.read("claude/redemoinho.json"), mt.claude_theme(TOKENS))


if __name__ == "__main__":
    unittest.main()
