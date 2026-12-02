"""Tests for the YAML config: the stdlib subset parser, reading the new YAML, the old settings.json
and the migration. Every test points AT_WS_CONFIG (or HOME) at a temporary folder, so the real
~/.config/ai-workspace is never read or written."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import lib  # noqa: E402
import yaml_min  # noqa: E402
from i18n import _STRINGS  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "config" / "config.example.yaml"


class YamlMinTest(unittest.TestCase):
    def test_example_config_loads_and_roundtrips(self):
        cfg = yaml_min.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.assertIs(cfg["manage"], True)
        self.assertEqual(cfg["profiles"], {"claude": "claude",
                                           "opencode": {"harness": "opencode", "command": "opencode"}})
        self.assertNotIn("claude-deepseek", cfg["profiles"])
        for legacy in ("opencode-claude", "opencode-deepseek", "opencode-openrouter", "opencode-free"):
            self.assertNotIn(legacy, cfg["profiles"])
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
        lib.CONFIG_ERROR = None

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def write_legacy(self, data):
        return self.write("config.json", json.dumps(data, indent=2, ensure_ascii=False))

    def sha(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()


class YamlConfigTest(ConfigTestCase):
    def test_bad_yaml_gives_empty_config_and_marks_the_error(self):
        path = self.write("config.yaml", "profiles:\n  claude: claude\n\tbroken: 1\n")
        self.assertEqual(lib.read_config(), {})
        self.assertEqual(lib.CONFIG_ERROR, (str(path), 3))

    def test_manage_and_harness_managed_defaults(self):
        self.assertTrue(lib.manage_enabled())
        self.assertTrue(lib.harness_managed())
        self.write("config.yaml", "manage: false\nharness_managed: false\n")
        self.assertFalse(lib.manage_enabled())
        self.assertFalse(lib.harness_managed())


class LegacyAndMigrationTest(ConfigTestCase):
    LEGACY = {
        "notifications": False, "agent": "claude",
        "profiles": {"claude": "claude", "deepseek": "claude --settings ~/.claude/settings.deepseek.json"},
        "prompts": ["I want to clear the session.", "Use \"quotes\" and # hash"],
        "options": [{"label": "Git status", "run": "git status -sb"}],
        "main": "~/Repos/main-repo",
        "plugins": {"claude": []},
    }

    def test_reads_old_settings_json_while_yaml_does_not_exist(self):
        self.write_legacy(self.LEGACY)
        self.assertEqual(lib.read_config(), self.LEGACY)
        self.assertTrue(lib.needs_migration())

    def test_migration_writes_yaml_and_never_touches_the_json(self):
        legacy = self.write_legacy(self.LEGACY)
        before = self.sha(legacy)
        destination = lib.migrate_config()
        self.assertEqual(destination, self.dir / "config.yaml")
        self.assertEqual(self.sha(legacy), before)                 # settings.json unchanged
        self.assertTrue(legacy.exists())                           # and not deleted
        self.assertEqual(yaml_min.loads(destination.read_text(encoding="utf-8")), self.LEGACY)
        self.assertEqual(lib.read_config(), self.LEGACY)            # YAML now wins
        self.assertFalse(lib.needs_migration())

    def test_migration_refuses_to_overwrite_an_existing_yaml(self):
        self.write_legacy(self.LEGACY)
        self.write("config.yaml", "manage: false\n")
        self.assertFalse(lib.needs_migration())
        with self.assertRaises(FileExistsError):
            lib.migrate_config()

    def test_json_path_given_explicitly_is_read_as_json(self):
        with mock.patch.dict(os.environ, {"AT_WS_CONFIG": str(self.dir / "settings.json")}):
            (self.dir / "settings.json").write_text(json.dumps(self.LEGACY), encoding="utf-8")
            self.assertEqual(lib.read_config(), self.LEGACY)

    def test_default_paths_under_home(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AT_WS_CONFIG", None)
            with mock.patch.dict(os.environ, {"HOME": str(self.dir)}):
                folder = self.dir / ".config" / "ai-workspace"
                folder.mkdir(parents=True)
                (folder / "settings.json").write_text(json.dumps(self.LEGACY), encoding="utf-8")
                self.assertEqual(lib.config_path(), folder / "config.yaml")
                self.assertEqual(lib.legacy_path(), folder / "settings.json")
                self.assertEqual(lib.read_config(), self.LEGACY)
                self.assertTrue(lib.needs_migration())
                self.assertEqual(lib.migrate_config(), folder / "config.yaml")


class StringsTest(unittest.TestCase):
    def test_cli_strings_exist_in_pt_br(self):
        for key in ("cli.version", "cli.unknown_command", "cli.backlog.item",
                    "cli.hooks.usage", "cli.harness.usage", "cli.hooks.registered"):
            self.assertIn(key, _STRINGS)


if __name__ == "__main__":
    unittest.main()
