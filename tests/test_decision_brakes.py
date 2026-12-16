"""Regras que eram decisão e viraram teste: arch-160 (travessão) e sec-023 (shell)."""
import ast
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EM_DASH = "\u2014"
TEXT_SUFFIXES = {".md", ".py", ".sh", ".json", ".yaml", ".yml", ".html", ".css", ".java"}
# Só encolhe: arquivo que ainda tem travessão, com o motivo.
DASH_EXCEPTIONS = {
    "docs/ansible/ansible.md": "dívida de texto",
    "docs/tools/pii-scan.md": "dívida de texto",
    "docs/tools/redemoinho-vm-guest.md": "dívida de texto",
    "docs/tools/redemoinho-vm.md": "dívida de texto",
    "docs/tools/web-helper.md": "dívida de texto",
    "tests/tools/desktop/redemoinho-cli/crossing/test_crossing.py": "o caractere é o dado do teste",
    "tests/tools/desktop/redemoinho-cli/deploy/vps/test_host_drift.py": "dívida de texto",
    "tools/desktop/redemoinho-cli/i18n/pt-BR.json": "dívida de texto",
    "tools/desktop/redemoinho-cli/redemoinho_cli/features/backlog/items.py": "lê célula antiga vazia",
    "tools/desktop/redemoinho-cli/vm/guest/install-arch.sh": "dívida de texto",
    "tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh": "dívida de texto",
}
OUTSIDE = ("decisions/", "backlog/", "tools/desktop/threat-model/catalog/")
SHELL_EXCEPTIONS = {
    "tests/tools/desktop/redemoinho-cli/deploy/vps/nft_lab.py": "laboratório local, comando fixo",
}


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [rel for rel in out.stdout.splitlines() if (ROOT / rel).is_file()]


def shell_calls(source):
    """Linhas com eval/exec embutido, os.system ou shell=True."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        named = isinstance(func, ast.Name) and func.id == "eval"
        system = (isinstance(func, ast.Attribute) and func.attr == "system"
                  and isinstance(func.value, ast.Name) and func.value.id == "os")
        shell = any(k.arg == "shell" and isinstance(k.value, ast.Constant) and k.value.value is True
                    for k in node.keywords)
        if named or system or shell:
            lines.append(node.lineno)
    return lines


class DecisionBrakes(unittest.TestCase):
    def test_no_em_dash(self):
        found = {rel for rel in tracked()
                 if Path(rel).suffix in TEXT_SUFFIXES and not rel.startswith(OUTSIDE)
                 and "/vendor/" not in rel
                 and EM_DASH in (ROOT / rel).read_text(encoding="utf-8", errors="ignore")}
        self.assertEqual(set(), found - set(DASH_EXCEPTIONS), "travessão novo: reescreva a frase")
        self.assertEqual(set(), set(DASH_EXCEPTIONS) - found, "exceção vencida: tire da lista")

    def test_no_shell_injection_door(self):
        found = {rel for rel in tracked() if rel.endswith(".py") and "/vendor/" not in rel
                 and shell_calls((ROOT / rel).read_text(encoding="utf-8"))}
        self.assertEqual(set(SHELL_EXCEPTIONS), found, "use lista de argumentos, sem shell=True nem eval")

    def test_the_detector_sees_each_form(self):
        self.assertEqual([1], shell_calls("subprocess.run(c, shell=True)"))
        self.assertEqual([1], shell_calls("os.system(c)"))
        self.assertEqual([1], shell_calls("eval(c)"))
        self.assertEqual([], shell_calls("ast.literal_eval(c)"))


if __name__ == "__main__":
    unittest.main()
