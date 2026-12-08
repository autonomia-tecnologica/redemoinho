"""Tests for bw_normalize: personal rules come from rules.json, never from the code."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "bitwarden-helper"
sys.path.insert(0, str(HERE))
import bw_normalize as bn  # noqa: E402

# placeholders that may legitimately appear in the public files
ALLOWED_CPF = {"111.111.111-11", "000.000.000-00"}


class RulesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def rules(self, **over):
        data = {
            "merge": [
                {"keep_name": "Svc", "keep_user": "a@x.org",
                 "drop_name": "auth.svc.org", "drop_user": "a@x.org"}
            ],
            "delete_users": ["dead@x.org"],
            "delete_users_conditional": ["some name"],
            "cpf_digits": "11111111111",
            "revert": {"111.111.111-11": "(11) 91234-5678"},
        }
        data.update(over)
        path = self.tmp / "rules.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_rules_loaded_from_json(self):
        bn.carrega_regras(self.rules())
        self.assertEqual(bn.FUNDIR, [("Svc", "a@x.org", "auth.svc.org", "a@x.org")])
        self.assertEqual(bn.APAGAR, ["dead@x.org"])
        self.assertEqual(bn.APAGAR_CONDICIONAL, ["some name"])
        self.assertEqual(bn.CPF_DIGITOS, "11111111111")
        self.assertEqual(bn.CPF_CANONICO, "111.111.111-11")

    def test_only_declared_cpf_is_formatted(self):
        bn.carrega_regras(self.rules())
        self.assertEqual(bn.cpf_canonico("11111111111"), "111.111.111-11")
        # eleven digits that are not the declared CPF pass through untouched
        self.assertEqual(bn.cpf_canonico("11111111112"), "11111111112")

    def test_missing_rules_file_does_not_crash(self):
        bn.carrega_regras(str(self.tmp / "missing.json"))  # warns on stderr, keeps state

    def test_empty_cpf_means_nothing_is_formatted(self):
        bn.carrega_regras(self.rules(cpf_digits=""))
        self.assertEqual(bn.CPF_CANONICO, "")
        self.assertEqual(bn.cpf_canonico("11111111111"), "11111111111")

    def test_names_from_tsv(self):
        tsv = self.tmp / "names.tsv"
        tsv.write_text("# c\nexample.org\tExample Service\n", encoding="utf-8")
        self.assertEqual(bn.carrega_nomes(str(tsv)), {"example.org": "Example Service"})

    def test_example_is_valid_and_public_files_hold_no_personal_data(self):
        json.loads((HERE / "rules.example.json").read_text(encoding="utf-8"))
        for path in HERE.iterdir():
            if path.suffix in {".py", ".json", ".md", ".tsv"}:
                text = path.read_text(encoding="utf-8")
                found = set(re.findall(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", text)) - ALLOWED_CPF
                self.assertFalse(found, f"{path.name} has a CPF-shaped value")
                self.assertNotIn("gmail.com", text, path.name)


if __name__ == "__main__":
    unittest.main()
