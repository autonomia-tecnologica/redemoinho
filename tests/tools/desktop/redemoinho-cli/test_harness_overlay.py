"""`policy_files.overlay_harness` replaces the managed policy copy.

Every test runs under a temporary HOME and a temporary state dir, so nothing touches the installed
copy, the real state or the network.
"""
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
        self.target = base / "local" / "share" / "forced-harness" / "harness"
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

    def overlay(self):
        return policy_files.overlay_harness(self.source, self.target)

    def test_only_the_policy_and_source_record_are_installed(self):
        self.overlay()
        self.assertEqual(set(tree(self.target)), {"enforced.yaml", "source.json"})

    def test_old_files_in_the_managed_copy_are_replaced(self):
        (self.target / "rules").mkdir(parents=True)
        (self.target / "HARNESS.md").write_text("# velho\n", encoding="utf-8")
        (self.target / "CLAUDE.md").write_text("# velho\n", encoding="utf-8")
        (self.target / "rules" / "agents.md").write_text("velho\n", encoding="utf-8")

        self.overlay()

        self.assertEqual(set(tree(self.target)), {"enforced.yaml", "source.json"})

    def test_policy_change_is_applied(self):
        self.overlay()
        self.write_source({"enforced.yaml": "versao: 1\nitens:\n  - id: F03\n"})

        self.overlay()

        self.assertIn("F03", (self.target / "enforced.yaml").read_text(encoding="utf-8"))

    def test_second_apply_changes_nothing(self):
        self.overlay()
        first_copy = tree(self.target)

        self.overlay()
        self.overlay()

        self.assertEqual(tree(self.target), first_copy)

    def test_missing_source_is_an_error_and_removes_nothing(self):
        self.overlay()
        before = tree(self.target)
        with self.assertRaises(OSError):
            policy_files.overlay_harness(self.source.parent / "inexistente", self.target)
        self.assertEqual(tree(self.target), before)


if __name__ == "__main__":
    unittest.main()
