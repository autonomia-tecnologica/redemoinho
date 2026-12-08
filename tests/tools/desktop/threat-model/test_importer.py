"""STIX to catalog: compact, deterministic, pinned, with the ATT&CK notice and license."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import yaml
from helpers import STIX, TOOL, deps_text, sha256

from threatmodel import importer
from threatmodel.fetch import FetchError
from threatmodel.pins import parse_pins
from threatmodel.stix import StixError, build_catalog

DATA = STIX.read_bytes()
BUNDLE = json.loads(DATA)
TERMS = (TOOL / "attack-terms.txt").read_text(encoding="utf-8")


class BuildCatalog(unittest.TestCase):
    def setUp(self):
        self.catalog = build_catalog(BUNDLE, "v20.1")

    def test_tactics_follow_the_active_matrix_order(self):
        self.assertEqual([t["id"] for t in self.catalog["tactics"]], ["TA9002", "TA9001"])

    def test_drops_revoked_and_deprecated(self):
        ids = [t["id"] for t in self.catalog["techniques"]]
        self.assertEqual(ids, ["T9001", "T9001.001"])
        self.assertEqual([m["id"] for m in self.catalog["mitigations"]], ["M9001"])

    def test_technique_fields(self):
        parent, sub = self.catalog["techniques"]
        self.assertEqual(parent["tactics"], ["TA9001", "TA9002"])
        self.assertEqual(parent["platforms"], ["Containers", "Linux"])
        self.assertEqual(parent["mitigations"], ["M9001"])
        self.assertEqual(parent["detection_strategies"], ["DET9001"])
        self.assertEqual(parent["data_components"], ["DC9001"])
        self.assertNotIn("description", parent)
        self.assertEqual(sub["parent"], "T9001")
        self.assertEqual(sub["data_components"], [])

    def test_notice_comes_from_the_bundle(self):
        self.assertEqual(self.catalog["notice"], "Copyright fixture, The MITRE Corporation.")

    def test_refuses_other_version(self):
        with self.assertRaisesRegex(StixError, "difere"):
            build_catalog(BUNDLE, "v19.0")


class Import(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.source = base / "src"
        self.source.mkdir()
        (self.source / "minimal-attack.json").write_bytes(DATA)
        self.out = base / "catalog"
        self.pins = parse_pins(deps_text(sha256(DATA)))

    def tearDown(self):
        self.tmp.cleanup()

    def run_import(self, check=False):
        return importer.run(self.pins, self.source, self.out, TERMS, check)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in sorted((self.out / "minimal-attack").iterdir())}

    def test_layout_one_file_per_tactic(self):
        self.run_import()
        self.assertEqual(
            sorted(self.snapshot()),
            ["01-reconnaissance.yaml", "02-initial-access.yaml", "data-components.yaml",
             "detection-strategies.yaml", "index.yaml", "mitigations.yaml"],
        )
        path = self.out / "minimal-attack" / "02-initial-access.yaml"
        tactic = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual([t["id"] for t in tactic["techniques"]], ["T9001", "T9001.001"])
        self.assertEqual(tactic["source"]["sha256"], sha256(DATA))

    def test_every_file_carries_notice_and_license(self):
        self.run_import()
        for name, content in self.snapshot().items():
            data = yaml.safe_load(content)
            with self.subTest(name=name):
                self.assertEqual(data["notice"], "Copyright fixture, The MITRE Corporation.")
                self.assertIn("reproduce MITRE's copyright designation", data["license"])

    def test_same_input_same_bytes(self):
        self.run_import()
        first = self.snapshot()
        self.run_import()
        self.assertEqual(self.snapshot(), first)
        self.assertEqual(self.run_import(check=True), [])

    def test_check_reports_drift_and_stale_files(self):
        self.run_import()
        (self.out / "minimal-attack" / "index.yaml").write_text("x: 1\n")
        (self.out / "minimal-attack" / "99-old.yaml").write_text("x: 1\n")
        self.assertEqual(
            self.run_import(check=True),
            ["diverge: minimal-attack/99-old.yaml", "diverge: minimal-attack/index.yaml"],
        )

    def test_refuses_divergent_hash_and_shows_computed(self):
        (self.source / "minimal-attack.json").write_bytes(DATA + b"\n")
        with self.assertRaises(FetchError) as caught:
            self.run_import()
        self.assertIn(sha256(DATA + b"\n"), str(caught.exception))
        self.assertFalse(self.out.exists())

    def test_missing_bundle_points_to_fetch(self):
        (self.source / "minimal-attack.json").unlink()
        with self.assertRaisesRegex(FetchError, "threat-model-fetch"):
            self.run_import()


if __name__ == "__main__":
    unittest.main()
