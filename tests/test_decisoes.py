"""Freio do estado de decisões: o JSONL versionado precisa validar.

O estado mora em `docs/decisoes/data/` e o validador em `tools/decisoes/validar.py`.
O teste roda o validador num processo separado (stdlib, sem import entre camadas) e
confere que a extração não ficou vazia nem perdeu arquivo.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "decisoes" / "data"
VALIDAR = ROOT / "tools" / "decisoes" / "validar.py"


class DecisoesEstado(unittest.TestCase):
    def test_estado_valida(self):
        self.assertTrue(VALIDAR.is_file(), "tools/decisoes/validar.py ausente")
        result = subprocess.run(
            [sys.executable, "-I", str(VALIDAR), "--check", str(DATA)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_estado_nao_ficou_vazio(self):
        files = sorted(DATA.glob("*.jsonl"))
        self.assertTrue(files, "docs/decisoes/data/ sem .jsonl")
        nodes = 0
        for path in files:
            lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertTrue(lines, f"{path.name} vazio")
            for line in lines:
                json.loads(line)
            nodes += len(lines)
        self.assertGreaterEqual(nodes, 1000, "extração menor que o esperado; confira importar.py")

    def test_contrato_documentado(self):
        self.assertTrue((ROOT / "docs" / "decisoes" / "SCHEMA.md").is_file())
        self.assertTrue((ROOT / "docs" / "decisoes" / "README.md").is_file())


if __name__ == "__main__":
    unittest.main()
