"""Nenhum código monta comando para o shell interpretar: argumentos vão em lista."""
import ast
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCEPTIONS = {
    "tests/tools/desktop/redemoinho-cli/deploy/vps/nft_lab.py": "laboratório local, comando fixo",
}


def shell_calls(source):
    """Linhas com eval embutido, os.system ou shell=True."""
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


class ShellSafety(unittest.TestCase):
    def test_no_shell_injection_door(self):
        out = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True)
        found = {rel for rel in out.stdout.splitlines() if "/vendor/" not in rel and (ROOT / rel).is_file()
                 and shell_calls((ROOT / rel).read_text(encoding="utf-8"))}
        self.assertEqual(set(EXCEPTIONS), found, "use lista de argumentos, sem shell=True nem eval")

    def test_the_detector_sees_each_form(self):
        self.assertEqual([1], shell_calls("subprocess.run(c, shell=True)"))
        self.assertEqual([1], shell_calls("os.system(c)"))
        self.assertEqual([1], shell_calls("eval(c)"))
        self.assertEqual([], shell_calls("ast.literal_eval(c)"))


if __name__ == "__main__":
    unittest.main()
