"""`policy_files.overlay_harness` installs only the policy and removes the retired harness text.

Every test runs under a temporary HOME and a temporary state dir, so nothing touches the installed
copy, the real state or the network.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))

from redemoinho_cli.features.harness import policy as policy_files  # noqa: E402


def tree(folder):
    """relative path -> bytes of every file under `folder` (empty when it does not exist)."""
    folder = Path(folder)
    if not folder.is_dir():
        return {}
    return {path.relative_to(folder).as_posix(): path.read_bytes()
            for path in sorted(folder.rglob("*")) if path.is_file()}


class OverlayHarnessTests(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.home = base / "home"
        self.state = base / "state"
        self.source = base / "canonical" / "harness"
        self.target = base / "local" / "share" / "ai-workspace" / "harness"
        self.home.mkdir()
        self.source.mkdir(parents=True)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "WS_STATE": str(self.state)})
        patch.start()
        self.addCleanup(patch.stop)
        self.write_source({"enforced.yaml": "versao: 1\nitens: []\n"})

    def write_source(self, files):
        """Replaces the canonical source with exactly `files` (relative path -> text)."""
        for path in sorted(self.source.rglob("*"), reverse=True):
            if path.is_file():
                path.unlink()
        for name, text in files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def record(self):
        return json.loads((self.state / "harness-overlay.json").read_text(encoding="utf-8"))["files"]

    def overlay(self):
        return policy_files.overlay_harness(self.source, self.target)

    def test_record_lists_only_the_policy(self):
        self.overlay()
        self.assertEqual(self.record(), ["enforced.yaml"])
        self.assertTrue((self.state / "harness-overlay.json").is_file())
        self.assertFalse((self.state / "harness-overlay.json.tmp").exists())
        self.assertTrue((self.target / "source.json").is_file())

    def test_retired_harness_text_is_removed(self):
        (self.target / "rules").mkdir(parents=True)
        (self.target / "HARNESS.md").write_text("# velho\n", encoding="utf-8")
        (self.target / "CLAUDE.md").write_text("# velho\n", encoding="utf-8")
        (self.target / "rules" / "agents.md").write_text("velho\n", encoding="utf-8")
        (self.target / "estranho.md").write_text("da pessoa\n", encoding="utf-8")

        self.overlay()

        self.assertFalse((self.target / "HARNESS.md").exists())
        self.assertFalse((self.target / "CLAUDE.md").exists())
        self.assertFalse((self.target / "rules").exists())
        self.assertEqual((self.target / "estranho.md").read_text(encoding="utf-8"), "da pessoa\n")
        self.assertTrue((self.target / "enforced.yaml").is_file())

    def test_policy_change_is_applied(self):
        self.overlay()
        self.write_source({"enforced.yaml": "versao: 1\nitens:\n  - id: F03\n"})

        self.overlay()

        self.assertIn("F03", (self.target / "enforced.yaml").read_text(encoding="utf-8"))
        self.assertEqual(self.record(), ["enforced.yaml"])

    def test_second_apply_changes_nothing(self):
        self.overlay()
        first_copy = tree(self.target)
        first_record = (self.state / "harness-overlay.json").read_bytes()

        self.overlay()
        self.overlay()

        self.assertEqual(tree(self.target), first_copy)
        self.assertEqual((self.state / "harness-overlay.json").read_bytes(), first_record)

    def test_unreadable_record_stops_before_touching_the_copy(self):
        self.overlay()
        (self.state / "harness-overlay.json").write_text("{nao e json", encoding="utf-8")
        before = tree(self.target)

        with self.assertRaises(OSError):
            self.overlay()

        self.assertEqual(tree(self.target), before)
        self.assertEqual((self.state / "harness-overlay.json").read_text(encoding="utf-8"), "{nao e json")

    def test_missing_source_is_an_error_and_removes_nothing(self):
        self.overlay()
        before = tree(self.target)
        with self.assertRaises(OSError):
            policy_files.overlay_harness(self.source.parent / "inexistente", self.target)
        self.assertEqual(tree(self.target), before)


if __name__ == "__main__":
    unittest.main()
