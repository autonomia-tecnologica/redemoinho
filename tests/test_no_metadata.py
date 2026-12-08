"""Freio: documento e comentário versionado não levam data nem frase de histórico.

Quem decidiu, quando e por quê é o commit. Este teste reprova, nos `.md` e nos
comentários de código versionados, data (ISO, dia/mês/ano, mês por extenso com ano)
e frases de histórico ("antes era", "migrado em", "decidido em"). Nome de pessoa
não tem padrão mecânico: fica para a revisão.

Não varre: `instance/repos/` (repos próprios da pessoa), `backlog/` (sessões
abertas), `MANIFESTO.md` (revisado pela pessoa), `node_modules/`, e testes e
fixtures de código (lá a data é dado de teste, não metadado).
Exceções pontuais ficam em `EXCEPTIONS`, cada uma com o motivo.
"""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_PREFIXES = ("instance/repos/", "backlog/")
SKIP_FILES = {"MANIFESTO.md"}
SKIP_PARTS = ("node_modules", "/tests/", "/fixtures/")
CODE_SUFFIXES = {
    ".py", ".sh", ".yml", ".yaml", ".conf", ".css", ".js", ".toml",
    ".service", ".timer", ".lua", ".java", ".kt", ".rasi",
}
COMMENT_START = re.compile(r"^\s*(#|//|/\*|\*)")

MONTHS = "janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
PATTERNS = {
    "data ISO": re.compile(r"(?<!\d)(?:19|20)\d\d-\d\d-\d\d(?!\d)"),
    "data dia/mês/ano": re.compile(r"(?<![\d/])\d{1,2}/\d{1,2}/(?:19|20)\d\d(?!\d)"),
    "mês e ano": re.compile(rf"\b(?:{MONTHS}) de (?:19|20)\d\d\b", re.IGNORECASE),
    "frase de histórico": re.compile(
        r"\b(?:antes era|migrad[oa] em|decidid[oa] em|criad[oa] em|feit[oa] em|removid[oa] em)\b",
        re.IGNORECASE,
    ),
}

# (arquivo, trecho da linha, motivo). Só a linha que contém o trecho é aceita.
EXCEPTIONS = (
    ("docs/harness/rules/sessions.md", "Exemplo: `2026-",
     "exemplo do formato de linha do log da sessão (timestamp ISO que o código gera)"),
    ("ansible/files/vps/host/apps/static/sw.js", 'const VERSION =',
     "versão do cache do service worker: valor funcional, o teste do app confere"),
    ("tools/desktop/atchi/atchi/core/tables_types.py", "is not a date",
     "exemplo de data inválida que o validador deve recusar"),
    ("docs/network/isometric.md", '"generated_at": "2026-',
     "exemplo de dado do modelo de rede; não é metadado de autoria"),
    ("docs/network/isometric.md", '"since": "2026-',
     "exemplo de dado do modelo de rede; não é metadado de autoria"),
    ("docs/network/isometric.md", '"reading": {"at": "2026-',
     "exemplo de dado do modelo de rede; não é metadado de autoria"),
)


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode()
    return [f for f in out.split("\0") if f]


def in_scope(rel: str) -> bool:
    if rel in SKIP_FILES or rel.startswith(SKIP_PREFIXES):
        return False
    path = "/" + rel
    if any(part in path for part in SKIP_PARTS):
        return False
    suffix = Path(rel).suffix
    if suffix == ".md":
        return True
    if suffix in CODE_SUFFIXES:
        return not Path(rel).name.startswith("test_")
    return False


def excepted(rel: str, line: str) -> bool:
    return any(rel == f and snippet in line for f, snippet, _ in EXCEPTIONS)


def violations() -> list[str]:
    found = []
    for rel in tracked_files():
        if not in_scope(rel):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        is_doc = rel.endswith(".md")
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not is_doc and not COMMENT_START.match(line):
                continue
            if excepted(rel, line):
                continue
            for label, pattern in PATTERNS.items():
                if pattern.search(line):
                    found.append(f"{rel}:{number}: {label}: {line.strip()[:100]}")
    return found


class NoMetadata(unittest.TestCase):
    def test_docs_and_comments_carry_no_date_or_history(self):
        found = violations()
        self.assertEqual(found, [], "metadado de autoria/tempo (quem e quando é o commit):\n" + "\n".join(found))

    def test_exceptions_are_justified_and_alive(self):
        for rel, snippet, reason in EXCEPTIONS:
            self.assertTrue(reason.strip(), f"exceção sem motivo: {rel}")
            self.assertTrue((ROOT / rel).is_file(), f"exceção de arquivo que não existe: {rel}")
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(snippet, text, f"exceção sem uso, remova: {rel}: {snippet}")


if __name__ == "__main__":
    unittest.main()
