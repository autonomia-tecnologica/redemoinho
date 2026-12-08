"""The versioned inventory and catalog agree with the repository and with the pin."""

from __future__ import annotations

import contextlib
import io
import unittest

import yaml
from helpers import REPO, TOOL

import cli
from threatmodel.fetch import SUMS, version_dir
from threatmodel.pins import load_pins
from threatmodel.sources import sources_problems

PINS = load_pins(REPO / "deps" / "pins" / "mitre-attack.txt")
INVENTORY = yaml.safe_load((TOOL / "state-sources.yaml").read_text(encoding="utf-8"))


class StateSources(unittest.TestCase):
    def test_inventory_is_valid_and_every_path_exists(self):
        self.assertEqual(sources_problems(INVENTORY, REPO), [])

    def test_cloudflare_gap_points_to_its_item(self):
        by_id = {item["id"]: item for item in INVENTORY["sources"]}
        self.assertEqual(by_id["cloudflare-dns"]["status"], "undefined")
        self.assertEqual(by_id["cloudflare-dns"]["backlog"], 416)

    def test_invalid_inventory(self):
        bad = {"sources": [
            {"id": "x", "description": "d", "status": "defined", "paths": ["nao/existe.yaml"]},
            {"id": "y", "description": "d", "status": "undefined", "paths": ["a"]},
            {"id": "Z z", "description": "", "status": "talvez"},
        ]}
        text = " ".join(sources_problems(bad, REPO))
        for expected in ("não existe no repo", "não tem caminho", "kebab-case", "status"):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)


class VersionedModel(unittest.TestCase):
    def test_model_files_are_valid_against_the_catalog(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["validate"])
        self.assertEqual(code, 0, out.getvalue() + err.getvalue())


class VersionedCatalog(unittest.TestCase):
    def test_catalog_comes_from_the_pinned_files(self):
        for pin in PINS:
            index = TOOL / "catalog" / pin.domain / "index.yaml"
            if not index.is_file():
                self.skipTest("catálogo ainda não importado")
            source = yaml.safe_load(index.read_text(encoding="utf-8"))["source"]
            with self.subTest(domain=pin.domain):
                self.assertEqual(source["version"], pin.version)
                self.assertEqual(source["sha256"], pin.sha256)
                self.assertEqual(source["url"], pin.url)

    def test_notice_keeps_the_year_required_by_the_license(self):
        index = TOOL / "catalog" / PINS[0].domain / "index.yaml"
        if not index.is_file():
            self.skipTest("catálogo ainda não importado")
        catalog = yaml.safe_load(index.read_text(encoding="utf-8"))
        self.assertRegex(catalog["notice"], r"(?:19|20)\d{2}")
        self.assertIn("MITRE", catalog["notice"])
        self.assertIn("copyright designation", catalog["license"])

    def test_downloaded_sums_agree_with_the_pin_when_present(self):
        sums = version_dir(REPO / "frameworks", PINS[0].version) / SUMS
        if not sums.is_file():
            self.skipTest("frameworks/ ausente (não versionado)")
        listed = dict(reversed(line.split()) for line in sums.read_text().splitlines() if line)
        for pin in PINS:
            with self.subTest(name=pin.name):
                self.assertEqual(listed.get(pin.name), pin.sha256)


if __name__ == "__main__":
    unittest.main()
