"""Tests for the YAML config: the stdlib subset parser and reading the YAML. Every test points AT_WS_CONFIG (or HOME) at a temporary folder, so the real
~/.config/forced-harness is never read or written."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from redemoinho_cli.core.config import store  # noqa: E402
from redemoinho_cli.base import yaml_min  # noqa: E402
from redemoinho_cli.base.i18n import _STRINGS  # noqa: E402

EXAMPLE = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli" / "config" / "config.example.yaml"


class YamlMinTest(unittest.TestCase):
    def test_example_config_loads_and_roundtrips(self):
        cfg = yaml_min.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.assertIs(cfg["manage"], True)
        self.assertEqual(cfg["profiles"], {"claude": "claude"})
        self.assertNotIn("claude-deepseek", cfg["profiles"])
        self.assertEqual(yaml_min.loads(yaml_min.dumps(cfg)), cfg)

    def test_example_config_has_only_the_headless_keys(self):
        cfg = yaml_min.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(set(cfg), {"manage", "harness_managed", "ask_gate", "decisions", "profiles"})

    def test_scalars_comments_and_flow(self):
        doc = (
            "# comment\n"
            "main: ~/Repos/main   # trailing\n"
            "n: 3\nf: 1.5\nflag: true\nnothing: ~\n"
            "q: \"say \\\"hi\\\" # not a comment\"\n"
            "s: 'it''s'\n"
            "hash: ~/repo#1\n"
            "sib: [~/b, \"~/c d\", null]\n"
            "empty: []\nmap: {}\n"
        )
        self.assertEqual(yaml_min.loads(doc), {
            "main": "~/Repos/main", "n": 3, "f": 1.5, "flag": True, "nothing": None,
            "q": 'say "hi" # not a comment', "s": "it's", "hash": "~/repo#1",
            "sib": ["~/b", "~/c d", None], "empty": [], "map": {},
        })

    def test_sequences_of_mappings_and_nesting(self):
        doc = (
            "groups:\n"
            "  Pair:\n"
            "    - path: ~/a\n"
            "      siblings:\n"
            "        - ~/b\n"
            "    - ~/b\n"
            "items:\n"
            "- one\n"
            "- two\n"
        )
        self.assertEqual(yaml_min.loads(doc), {
            "groups": {"Pair": [{"path": "~/a", "siblings": ["~/b"]}, "~/b"]},
            "items": ["one", "two"],
        })

    def test_writer_quotes_only_what_needs_it_and_reads_back(self):
        weird = {"s": ["-x", "a: b", "#h", "x #y", " pad ", "ç ação", "", "~", "null", "yes",
                       "tab\there", "back\\slash", "1.0", "it's", "~/Repos/ok"], "n": None}
        self.assertEqual(yaml_min.loads(yaml_min.dumps(weird)), weird)
        self.assertIn("  - ~/Repos/ok", yaml_min.dumps(weird))   # plain path stays unquoted

    def test_empty_and_root_cases(self):
        self.assertIsNone(yaml_min.loads(""))
        self.assertEqual(yaml_min.loads("{}"), {})
        self.assertEqual(yaml_min.dumps({}), "{}\n")
        with self.assertRaises(TypeError):
            yaml_min.dumps(["not", "a", "mapping"])

    def test_unsupported_or_broken_input_raises_with_line(self):
        cases = {
            "a: |\n  x": 1,        # block scalar
            "a: &x 1": 1,         # anchor
            "a: 1\n---\nb: 2": 2,  # second document
            "\ta: 1": 1,          # tab indentation
            "a: 1\na: 2": 2,      # duplicate key
            "x: [1, 2": 1,        # flow sequence cut across lines
            "a: 1\n  b: 2": 2,    # bad indentation
            "{a: 1}": 1,          # flow mapping
            "just text": 1,       # not a mapping
        }
        for text, line in cases.items():
            with self.subTest(text=text):
                with self.assertRaises(yaml_min.YamlError) as ctx:
                    yaml_min.loads(text)
                self.assertEqual(ctx.exception.line, line)


class ConfigTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name).resolve()
        env = mock.patch.dict(os.environ, {"AT_WS_CONFIG": str(self.dir / "config.yaml")})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self._tmp.cleanup)
        store.CONFIG_ERROR = None

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path


class YamlConfigTest(ConfigTestCase):
    def test_bad_yaml_gives_empty_config_and_marks_the_error(self):
        path = self.write("config.yaml", "profiles:\n  claude: claude\n\tbroken: 1\n")
        self.assertEqual(store.read_config(), {})
        self.assertEqual(store.CONFIG_ERROR, (str(path), 3))

    def test_manage_and_harness_managed_defaults(self):
        self.assertTrue(store.manage_enabled())
        self.assertTrue(store.harness_managed())
        self.write("config.yaml", "manage: false\nharness_managed: false\n")
        self.assertFalse(store.manage_enabled())
        self.assertFalse(store.harness_managed())


class StringsTest(unittest.TestCase):
    def test_cli_strings_exist_in_pt_br(self):
        for key in ("cli.version", "cli.unknown_command", "cli.backlog.item",
                    "cli.hooks.usage", "cli.harness.usage", "cli.hooks.registered"):
            self.assertIn(key, _STRINGS)


if __name__ == "__main__":
    unittest.main()
