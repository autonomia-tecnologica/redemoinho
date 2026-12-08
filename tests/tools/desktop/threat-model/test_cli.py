"""The command line wires pins, import and validation, with exit codes the CI can read."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import I18N, MODEL, STATE, STIX, TOOL, deps_text, sha256

import cli


def run(*argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue() + err.getvalue()


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        data = STIX.read_bytes()
        src = self.base / "src"
        src.mkdir()
        (src / "minimal-attack.json").write_bytes(data)
        self.deps = self.base / "deps.txt"
        self.deps.write_text(deps_text(sha256(data)), encoding="utf-8")
        self.catalog = self.base / "catalog"
        code, _ = run("--deps", str(self.deps), "import", "--source", str(src),
                      "--out", str(self.catalog))
        self.assertEqual(code, 0)
        # The fixture catalog stands in for the enterprise domain of this run.
        (self.catalog / "minimal-attack").rename(self.catalog / "enterprise-attack")
        self.model = self.base / "model"
        shutil.copytree(MODEL, self.model)
        self.example = self.model / "enterprise-attack" / "T9001.yaml"
        self.src = src

    def tearDown(self):
        self.tmp.cleanup()

    def validate(self, *extra: str) -> tuple[int, str]:
        return run("--deps", str(self.deps), "validate", "--catalog", str(self.catalog),
                   "--model", str(self.model), "--sources", str(TOOL / "state-sources.yaml"),
                   *extra)

    def test_import_check_is_clean_after_import(self):
        (self.catalog / "enterprise-attack").rename(self.catalog / "minimal-attack")
        code, out = run("--deps", str(self.deps), "import", "--source", str(self.src),
                        "--out", str(self.catalog), "--check")
        self.assertEqual((code, out), (0, ""))

    def test_validate_accepts_the_example(self):
        self.assertEqual(self.validate(), (0, "ok: inventário de estado e modelo válidos\n"))

    def test_validate_flags_unknown_state_source(self):
        text = self.example.read_text(encoding="utf-8")
        self.example.write_text(text.replace("id: cloudflare-dns", "id: no-such-source"), "utf-8")
        code, out = self.validate()
        self.assertEqual(code, 1)
        self.assertIn("fonte de estado desconhecida: no-such-source", out)

    def test_validate_flags_file_name(self):
        self.example.rename(self.example.with_name("T9009.yaml"))
        code, out = self.validate()
        self.assertEqual(code, 1)
        self.assertIn("T9001.yaml", out)

    def test_validate_complete_requires_triage_of_every_entry(self):
        self.assertEqual(self.validate("--complete")[0], 0)
        text = self.example.read_text(encoding="utf-8")
        self.example.write_text(text.replace("applicability: uncontrollable",
                                             "applicability: pending"), encoding="utf-8")
        text = self.example.read_text(encoding="utf-8")
        cut = text.index("  - id: T9001.001")
        self.example.write_text(text[:cut], encoding="utf-8")
        code, out = self.validate("--complete")
        self.assertEqual(code, 1)
        self.assertIn("T9001.001 sem triagem", out)

    def test_triage_counts(self):
        code, out = run("--deps", str(self.deps), "triage", "--catalog", str(self.catalog),
                        "--model", str(self.model))
        self.assertEqual((code, out), (0, "enterprise-attack: 2 entradas "
                                          "(applicable: 1, uncontrollable: 1)\n"))

    def test_evaluate_outputs_json_per_technique(self):
        code, out = run("--deps", str(self.deps), "evaluate", "--root", str(STATE),
                        "--sources", str(TOOL / "state-sources.yaml"),
                        "--catalog", str(self.catalog), "--model", str(self.model))
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        entry = payload["domains"]["enterprise-attack"]["entries"]["T9001"]
        self.assertIn("defined", entry)
        self.assertIn("mitigation_evidence", entry)
        self.assertIn("gaps", entry)
        self.assertNotIn("mitigated", entry)

    def test_report_renders_from_state_and_translations(self):
        code, out = run("--deps", str(self.deps), "report", "--root", str(STATE),
                        "--sources", str(TOOL / "state-sources.yaml"),
                        "--catalog", str(self.catalog), "--model", str(self.model),
                        "--i18n", str(I18N))
        self.assertEqual(code, 0, out)
        self.assertIn("Modelo de ameaça", out)
        self.assertIn("Acesso inicial de teste", out)

    def test_report_without_translation_exits_1(self):
        translations = self.base / "i18n.yaml"
        translations.write_text("domains: {}\ntactics: {}\nentries: {}\n", encoding="utf-8")
        code, out = run("--deps", str(self.deps), "report", "--root", str(STATE),
                        "--sources", str(TOOL / "state-sources.yaml"),
                        "--catalog", str(self.catalog), "--model", str(self.model),
                        "--i18n", str(translations))
        self.assertEqual(code, 1)
        self.assertIn("sem tradução", out)

    def test_bad_deps_file_exits_1(self):
        self.deps.write_text("x\n", encoding="utf-8")
        code, out = run("--deps", str(self.deps), "validate")
        self.assertEqual(code, 1)
        self.assertIn("erro:", out)


if __name__ == "__main__":
    unittest.main()
