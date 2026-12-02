"""Testes do manifesto de extração da identidade.

Rodar: python3 -m unittest discover -s brand/lib/tests -p 'test_*.py'
"""
from __future__ import annotations

import json
import pathlib
import shlex
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MANIFEST_PATH = ROOT / "brand" / "manifest.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


class ManifestTests(unittest.TestCase):
    def test_version_and_status(self):
        self.assertEqual(MANIFEST["version"], 0)
        self.assertEqual(MANIFEST["status"], "seed")

    def test_support_is_sway_on_arch_base(self):
        support = MANIFEST["support"]
        self.assertEqual(support["desktop"], "sway")
        self.assertEqual(support["distros"], ["arch"])
        self.assertEqual(set(support["compatible"]), {"endeavouros", "manjaro"})
        self.assertTrue(set(support["distros"]).isdisjoint(support["compatible"]))
        self.assertIn("gnome", support["out_of_scope"])
        self.assertIn("kde", support["out_of_scope"])
        self.assertIn("x11", support["out_of_scope"])
        self.assertIn("windows", support["out_of_scope"])
        self.assertIn("macos", support["out_of_scope"])
        self.assertEqual(set(support["ports"]), {"android", "web"})
        self.assertIn("191", support["android_launcher"])
        self.assertIn("Sway", support["android_launcher"])

    def test_future_has_the_emulators_but_not_as_support(self):
        future = {entry["id"] for entry in MANIFEST["future"]}
        self.assertIn("emulators", future)
        self.assertNotIn("emulators", MANIFEST["support"]["ports"])

    def test_source_of_truth_exists(self):
        for rel in MANIFEST["source_of_truth"]:
            with self.subTest(rel=rel):
                self.assertTrue((ROOT / rel).is_file(), rel)

    def test_includes_exist_are_unique_and_inside_brand(self):
        seen = set()
        for entry in MANIFEST["includes"]:
            path = ROOT / entry["path"]
            with self.subTest(path=entry["path"]):
                self.assertTrue(path.exists(), entry["path"])
                brand = (ROOT / "brand").resolve()
                docs = (ROOT / "docs" / "brand").resolve()
                resolved = path.resolve()
                self.assertTrue(
                    resolved.is_relative_to(brand) or resolved.is_relative_to(docs),
                    entry["path"],
                )
                self.assertNotIn(entry["path"], seen)
                seen.add(entry["path"])

    def test_generated_and_cache_are_excluded(self):
        excluded = {entry["path"] for entry in MANIFEST["excludes"]}
        self.assertIn("brand/dist", excluded)
        self.assertIn("brand/__pycache__", excluded)

    def test_excludes_are_inside_brand(self):
        for entry in MANIFEST["excludes"]:
            with self.subTest(path=entry["path"]):
                self.assertTrue(entry["path"].startswith("brand/"))
                self.assertTrue((ROOT / entry["path"]).resolve().is_relative_to((ROOT / "brand").resolve()))

    def test_consumers_exist_in_the_monorepo(self):
        for entry in MANIFEST["consumers"]:
            with self.subTest(path=entry["path"]):
                self.assertTrue((ROOT / entry["path"]).exists(), entry["path"])

    def test_blockers_are_unique_and_cover_the_open_decisions(self):
        ids = [entry["id"] for entry in MANIFEST["blockers"]]
        self.assertEqual(len(ids), len(set(ids)))
        for expected in ("license", "consumer-tests", "launcher", "android"):
            self.assertIn(expected, ids)

    def test_commands_are_deterministic_and_userland(self):
        commands = MANIFEST["commands"]
        for name, command in commands.items():
            with self.subTest(name=name):
                self.assertNotIn("sudo", command)
                self.assertNotIn("pkexec", command)
                self.assertNotIn("doas", command)
        for name in ("generate", "check", "test", "install_icons"):
            self.assertTrue(commands[name].startswith("make -C brand "), name)
        icon_theme = shlex.split(commands["icon_theme"])
        self.assertEqual(icon_theme[:2], ["python3", "brand/desktop/make_icon_theme.py"])
        self.assertTrue((ROOT / "brand/desktop/make_icon_theme.py").is_file())

    def test_new_documents_are_included(self):
        included = {entry["path"] for entry in MANIFEST["includes"]}
        for rel in (
            "docs/brand/RULES.md",
            "docs/brand/AGENTS.md",
            "docs/brand/ICONS.md",
            "brand/manifest.json",
            "brand/desktop",
            "docs/brand/desktop/symbolic.md",
            "brand/desktop/upstream",
            "brand/services/own",
            "brand/services/upstream",
            "docs/brand/services.md",
            "brand/lib/svg_raster.py",
            "brand/services/service_preview.py",
            "brand/android",
            "brand/desktop/make_icon_theme.py",
            "brand/Makefile",
        ):
            self.assertIn(rel, included)


if __name__ == "__main__":
    unittest.main()
