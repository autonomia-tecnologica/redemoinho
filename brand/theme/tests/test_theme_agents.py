"""Temas dos agentes gerados pelo `make_theme.py`.

Cobre Herdr, OpenCode, Claude e a statusline do Claude. Os fixtures compartilhados
estão em `theme_support.py`.

Rodar: python3 -m unittest discover -s brand/theme/tests -p 'test_*.py'
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
import unittest

from theme_support import ROOT, TOKENS, BuildCase, contrast, mt


class HerdrTests(BuildCase):
    def test_fragment_has_the_theme_tables_and_accent(self):
        text = self.read("herdr/redemoinho.toml")
        for table in ("[theme]", "[theme.custom]"):
            with self.subTest(table=table):
                self.assertIn(f"{table}\n", text)
        self.assertIn('name = "catppuccin"', text)
        self.assertIn('accent = "#8fd0f0"', text)
        self.assertIn(mt.HEADER, text)
        self.assertNotIn("[ui]", text)
        self.assertNotIn("[theme.custom.light]", text)

    def test_roles_come_from_tokens_in_lowercase(self):
        data = tomllib.loads(self.read("herdr/redemoinho.toml"))
        custom = data["theme"]["custom"]
        dark = mt.herdr_palette(TOKENS)
        self.assertEqual(set(dark), set(mt.HERDR_ROLES))
        for role in mt.HERDR_ROLES:
            with self.subTest(role=role):
                self.assertEqual(custom[role], dark[role])
        self.assertEqual(dark["accent"], TOKENS["theme"]["dark"]["accent"])
        self.assertEqual(dark["blue"], TOKENS["terminal"]["ansi"][4])
        self.assertEqual(dark["teal"], TOKENS["terminal"]["ansi"][6])
        self.assertEqual(dark["mauve"], TOKENS["terminal"]["ansi"][13])
        self.assertEqual(dark["peach"], TOKENS["terminal"]["ansi"][11])
        for color in dark.values():
            with self.subTest(color=color):
                self.assertRegex(color, r"^#[0-9a-f]{6}$")


class OpenCodeThemeTests(BuildCase):
    def data(self) -> dict:
        return json.loads(self.read("opencode/redemoinho.json"))

    def test_schema_base_and_modes(self):
        data = self.data()
        self.assertEqual(data["$schema"], "https://opencode.ai/theme.json")
        self.assertIn("base", data)
        self.assertIn("dark", data)
        self.assertNotIn("light", data)
        self.assertEqual(set(data["dark"]["hue"]),
                         set(mt.OPENCODE_HUES) | set(mt.OPENCODE_HUE_ALIASES))
        for alias in mt.OPENCODE_HUE_ALIASES:
            with self.subTest(alias=alias):
                self.assertRegex(data["dark"]["hue"][alias], r"^\$hue\.[a-z]+$")

    def test_base_has_every_token_group(self):
        base = self.data()["base"]
        for group in ("text", "background", "border", "scrollbar", "diff",
                      "syntax", "markdown", "@dialog", "categorical"):
            with self.subTest(group=group):
                self.assertIn(group, base)
        for key in ("base", "muted", "faint", "action", "formfield", "feedback"):
            self.assertIn(key, base["text"])
        for action in ("primary", "secondary", "destructive"):
            self.assertIn(action, base["text"]["action"])
            self.assertIn(action, base["background"]["action"])
        for key in ("base", "raised", "action", "formfield", "feedback"):
            self.assertIn(key, base["background"])
        for state in ("base", "high", "max"):
            self.assertIn(state, base["background"]["raised"])
        for section in ("text", "background", "highlight", "lineNumber"):
            self.assertIn(section, base["diff"])
        for key in ("comment", "keyword", "function", "variable", "string",
                    "number", "type", "operator", "punctuation"):
            self.assertIn(key, base["syntax"])
        for key in ("text", "heading", "link", "linkText", "code", "blockQuote",
                    "emphasis", "strong", "horizontalRule", "listItem",
                    "listEnumeration", "image", "imageText", "codeBlock"):
            self.assertIn(key, base["markdown"])
        self.assertEqual(base["@dialog"]["background"]["base"],
                         "$background.raised.base")

    def test_hue_palettes_have_all_nine_steps(self):
        steps = [str(step) for step in range(100, 1000, 100)]
        for hue in mt.OPENCODE_HUES:
            values = self.data()["dark"]["hue"][hue]
            with self.subTest(hue=hue):
                self.assertEqual(list(values), steps)
                for color in values.values():
                    self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_hue_direction_follows_the_mode(self):
        for hue in mt.OPENCODE_HUES:
            values = self.data()["dark"]["hue"][hue]
            lums = [mt.relative_luminance(values[str(step)])
                    for step in range(100, 1000, 100)]
            with self.subTest(hue=hue):
                lums = [-value for value in lums]
                for previous, current in zip(lums, lums[1:]):
                    self.assertLessEqual(previous, current + 1e-9)

    def test_categorical_only_uses_known_names(self):
        valid = set(mt.OPENCODE_HUES) | {"accent", "interactive", "neutral"}
        for hue in self.data()["base"]["categorical"]:
            with self.subTest(hue=hue):
                self.assertIn(hue, valid)

    def test_luna_colors_reach_the_semantic_groups(self):
        data = self.data()
        dark = TOKENS["theme"]["dark"]
        base = data["base"]
        self.assertEqual(base["background"]["base"], dark["bg"])
        self.assertEqual(base["background"]["raised"]["base"], dark["surface"])
        self.assertEqual(base["text"]["base"], dark["text"])
        self.assertEqual(base["text"]["muted"], dark["muted"])
        self.assertEqual(base["border"]["base"], dark["line"])
        self.assertEqual(base["diff"]["text"]["added"], dark["ok"])
        self.assertEqual(base["diff"]["text"]["removed"], dark["bad"])
        self.assertEqual(base["syntax"]["comment"], dark["muted"])
        self.assertEqual(base["syntax"]["string"], dark["ok"])
        self.assertEqual(base["syntax"]["number"], dark["warn"])
        self.assertEqual(base["markdown"]["heading"], dark["accent"])

    def test_selected_item_text_contrasts_with_highlight(self):
        # Bug corrigido: o texto do item selecionado/em foco não pode ser a
        # mesma cor do fundo de destaque (a letra sumia no highlight).
        base = self.data()["base"]
        text_primary = base["text"]["action"]["primary"]
        bg_primary = base["background"]["action"]["primary"]
        for state in ("$focused", "$selected"):
            with self.subTest(state=state):
                self.assertNotEqual(text_primary[state], bg_primary[state])
                self.assertGreaterEqual(
                    contrast(text_primary[state], bg_primary[state]), 4.5)

    def test_every_color_is_hex_transparent_or_a_reference(self):
        data = self.data()
        hue_names = set(mt.OPENCODE_HUES) | set(mt.OPENCODE_HUE_ALIASES)
        found: list[tuple[str, str]] = []

        def walk(item, path: str) -> None:
            if isinstance(item, dict):
                for key, value in item.items():
                    walk(value, f"{path}.{key}" if path else key)
            elif isinstance(item, list):
                for index, value in enumerate(item):
                    walk(value, f"{path}[{index}]")
            elif isinstance(item, str) and path != "$schema" and not path.startswith("base.categorical"):
                found.append((path, item))

        walk(data, "")
        for path, value in found:
            with self.subTest(path=path, value=value):
                if value.startswith("$hue."):
                    self.assertIn(value.split(".")[1], hue_names)
                elif value.startswith("$"):
                    self.assertRegex(value, r"^\$[a-z]+\.")
                else:
                    self.assertTrue(
                        value == "transparent" or re.fullmatch(r"#[0-9a-f]{6}", value),
                        value,
                    )

    def test_json_is_deterministic(self):
        self.assertEqual(self.read("opencode/redemoinho.json"),
                         mt.opencode_theme(TOKENS))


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


class ClaudeStatuslineTests(unittest.TestCase):
    SCRIPT = ROOT / "brand/desktop/claude-statusline.py"

    def run_statusline(self, payload: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.SCRIPT)],
            input=payload,
            capture_output=True,
            text=True,
            check=False,
        )

    def plain(self, text: str) -> str:
        return re.sub(r"\x1b\[[0-9;]*m", "", text)

    def test_minimal_and_invalid_input_still_print_a_line(self):
        for payload in ("", "{}", '{"model": {}}', "not json"):
            with self.subTest(payload=payload):
                result = self.run_statusline(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.strip())
                self.assertNotIn("Traceback", result.stderr)

    def test_shows_model_repo_branch_and_context(self):
        payload = json.dumps({
            "model": {"display_name": "Flash"},
            "workspace": {
                "current_dir": "/tmp/redemoinho",
                "project_dir": "/tmp/redemoinho",
                "repo": {"name": "redemoinho"},
            },
            "worktree": {"branch": "desktop/themes"},
            "context_window": {"used_percentage": 42},
        })
        result = self.run_statusline(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("\x1b[38;2;", result.stdout)
        text = self.plain(result.stdout)
        for chunk in ("Flash", "redemoinho", "desktop/themes", "42%"):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, text)

    def test_context_falls_back_to_current_usage(self):
        payload = json.dumps({
            "context_window": {
                "context_window_size": 200000,
                "current_usage": {"input_tokens": 100000},
            }
        })
        result = self.run_statusline(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("50%", self.plain(result.stdout))


if __name__ == "__main__":
    unittest.main()
