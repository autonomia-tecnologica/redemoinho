"""Testes sem root da regra polkit do redemoinho vm (`ansible/files/trusted-device/etc/polkit-1/rules.d/`).

A regra é texto lido pelo polkit; aqui conferimos que ela cobre só o helper do redemoinho vm para o
grupo wheel, sem virar permissão ampla para qualquer pkexec.
"""
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RULE = ROOT / "ansible" / "files" / "trusted-device" / "etc" / "polkit-1" / "rules.d" / "49-redemoinho-vm.rules"


class PolkitRule(unittest.TestCase):
    def setUp(self):
        self.text = RULE.read_text(encoding="utf-8")

    def test_arquivo_no_lugar_certo(self):
        self.assertTrue(RULE.is_file(), RULE)
        self.assertEqual(RULE.suffix, ".rules")

    def test_uma_so_regra(self):
        self.assertEqual(len(re.findall(r"polkit\.addRule\(", self.text)), 1)

    def test_acao_do_pkexec_e_programa_exato(self):
        self.assertIn('action.id === "org.freedesktop.policykit.exec"', self.text)
        programs = re.findall(r'action\.lookup\("program"\)\s*===?\s*"([^"]*)"', self.text)
        self.assertEqual(programs, ["/usr/local/bin/redemoinho-vm-net"])

    def test_alvo_root(self):
        self.assertRegex(self.text, r'action\.lookup\("user"\)\s*===?\s*"root"')

    def test_grupo_wheel(self):
        self.assertIn('subject.isInGroup("wheel")', self.text)

    def test_nao_libera_qualquer_programa(self):
        self.assertEqual(self.text.count('action.lookup("program")'), 1)
        self.assertNotIn('"*"', self.text)
        self.assertEqual(self.text.count("polkit.Result.YES"), 1)

    def test_chaves_e_parenteses_equilibrados(self):
        self.assertEqual(self.text.count("{"), self.text.count("}"))
        self.assertEqual(self.text.count("("), self.text.count(")"))


if __name__ == "__main__":
    unittest.main()
