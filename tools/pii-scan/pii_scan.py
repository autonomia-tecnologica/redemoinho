#!/usr/bin/env python3
"""Varre repos git atrás de dado pessoal e relata arquivo:linha por categoria.

Varre a árvore (`git grep`, só arquivos rastreados) e o histórico (`git log -p`,
mensagens e autores de todos os refs). Nunca imprime o valor achado: a saída
traz só onde (caminho, linha ou commit), a categoria e o tipo de ocorrência.

Os padrões não vêm do código. Ficam num JSON fora do git: `--config`, ou a
variável `PII_SCAN_CONFIG`, ou `~/.config/pii-scan/patterns.json`. O modelo com
valores fictícios é `config.example.json`.

Categoria `sops`, fixa no código (vale mesmo sem config): nenhum artefato de sops/age sai,
nem cifrado. Cobre valores `ENC[...]`, o bloco `sops:`, recipients `age1...`, chaves
`AGE-SECRET-KEY-...`, e nomes de arquivo (`*.enc.yaml`, `.sops.yaml`, `*.age`), na árvore
e no histórico. Citar a ferramenta em prosa não casa; só o artefato.

Saída: 0 sem ocorrência, 1 com ocorrência, 2 erro de uso ou de configuração.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG = Path.home() / ".config" / "pii-scan" / "patterns.json"
ENV_CONFIG = "PII_SCAN_CONFIG"
RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"
SOPS_CATEGORY = "sops"
# ERE-compatível (git grep -E) e Python ao mesmo tempo: sem classes POSIX nem \s.
# O texto do padrão não casa com ele mesmo (barra antes do colchete; chave partida em duas).
SOPS_CONTENT = (
    r"ENC\[(AES256_GCM|[A-Z0-9_]+,data:)",
    r"age1[0-9a-z]{58}",
    r"AGE-SECRET-KEY-" + "1",
    r"-----BEGIN AGE ENCRYPTED " + "FILE-----",
    r"^sops:$",
)
SOPS_PATHS = (
    r"(^|/)\.sops\.ya?ml$",
    r"\.enc\.(ya?ml|json|env|ini|txt)$",
    r"(^|/)[^/]*secrets?\.enc",
    r"\.sops(\.|$)",
    r"\.age$",
)
SOPS_PATH_RX = [re.compile(p, re.IGNORECASE) for p in SOPS_PATHS]


def sops_patterns() -> list["Pattern"]:
    return [Pattern(SOPS_CATEGORY, p, regex=True) for p in SOPS_CONTENT]


TREE_MATCH = re.compile(r"(?P<path>[^\0]*)\0(?P<line>[0-9]+)\0(?P<text>[^\n]*)\n")


class ConfigError(Exception):
    """Erro de configuração. A mensagem nunca carrega o valor do padrão."""


@dataclass(frozen=True)
class Pattern:
    category: str
    text: str  # texto literal ou regex; nunca é impresso
    regex: bool

    def compiled(self) -> re.Pattern[str]:
        return re.compile(self.text if self.regex else re.escape(self.text), re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    kind: str  # arvore | historico | mensagem | autor
    where: str  # caminho:linha ou commit abreviado
    category: str


def load_config(path: Path) -> list[Pattern]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"config ausente: {path} (modelo em tools/pii-scan/config.example.json)")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ConfigError(f"config ilegível ou JSON inválido: {path}")
    cats = data.get("categories") if isinstance(data, dict) else None
    if not isinstance(cats, dict) or not cats:
        raise ConfigError("config sem 'categories' (objeto não vazio)")
    patterns: list[Pattern] = []
    for cat, entries in cats.items():
        if not isinstance(entries, list):
            raise ConfigError(f"categoria {cat}: lista esperada")
        for i, entry in enumerate(entries):
            if isinstance(entry, str) and entry and "\n" not in entry:
                patterns.append(Pattern(cat, entry, regex=False))
            elif isinstance(entry, dict) and isinstance(entry.get("regex"), str) and entry["regex"]:
                text = entry["regex"]
                if "\n" in text:
                    raise ConfigError(f"categoria {cat}, entrada {i}: regex com quebra de linha")
                try:
                    re.compile(text)
                except re.error:
                    raise ConfigError(f"categoria {cat}, entrada {i}: regex inválida")
                patterns.append(Pattern(cat, text, regex=True))
            else:
                raise ConfigError(f'categoria {cat}, entrada {i}: texto ou {{"regex": ...}} esperado')
    return patterns


def load_allow(path: Path) -> dict[str, list[re.Pattern[str]]]:
    """Exceções por categoria (`"allow"`): literal ou regex removido da linha antes do casamento.

    Só vale para a categoria indicada. Ex.: o DNS do Tailscale (100.100.100.100) não é
    dado pessoal, mas casa a regex de `ip-tailnet`. Valida o mesmo arquivo que `load_config`.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("allow", {}) if isinstance(data, dict) else {}
    if not isinstance(raw, dict):
        raise ConfigError("'allow' deve ser um objeto categoria -> lista")
    allows: dict[str, list[re.Pattern[str]]] = {}
    for cat, entries in raw.items():
        if not isinstance(entries, list):
            raise ConfigError(f"allow {cat}: lista esperada")
        rxs: list[re.Pattern[str]] = []
        for i, entry in enumerate(entries):
            if isinstance(entry, str) and entry and "\n" not in entry:
                rxs.append(re.compile(re.escape(entry), re.IGNORECASE))
            elif isinstance(entry, dict) and isinstance(entry.get("regex"), str) and entry["regex"] and "\n" not in entry["regex"]:
                try:
                    rxs.append(re.compile(entry["regex"], re.IGNORECASE))
                except re.error:
                    raise ConfigError(f"allow {cat}, entrada {i}: regex inválida")
            else:
                raise ConfigError(f'allow {cat}, entrada {i}: texto ou {{"regex": ...}} esperado')
        allows[cat] = rxs
    return allows


def _without_allowed(text: str, cat: str, allows: dict[str, list[re.Pattern[str]]]) -> str:
    """Tira da linha as exceções da categoria; o que sobrar é o que o padrão precisa casar."""
    if cat == SOPS_CATEGORY:  # sops é incondicional: nem `allow` do config afrouxa
        return text
    for rx in allows.get(cat, ()):
        text = rx.sub("", text)
    return text


def _git(repo: Path, *args: str) -> list[str]:
    return ["git", "-C", str(repo), *args]


def is_git_repo(repo: Path) -> bool:
    res = subprocess.run(_git(repo, "rev-parse", "--git-dir"), capture_output=True)
    return res.returncode == 0


def scan_tree(repo: Path, patterns: list[Pattern], allows: dict | None = None) -> set[Finding]:
    """git grep por categoria e modo (-F literal, -E regex); padrões vão em arquivo, não em argv."""
    found: set[Finding] = set()
    allows = allows or {}
    rules = _compiled(patterns)
    groups: dict[tuple[str, bool], list[str]] = {}
    for p in patterns:
        groups.setdefault((p.category, p.regex), []).append(p.text)
    with tempfile.TemporaryDirectory(prefix="pii-scan-") as tmp:
        for n, ((cat, is_regex), texts) in enumerate(groups.items()):
            pat_file = Path(tmp) / f"p{n}"
            pat_file.write_text("\n".join(texts) + "\n", encoding="utf-8")
            mode = "-E" if is_regex else "-F"
            res = subprocess.run(
                _git(repo, "grep", "-I", "-i", "-n", "-z", mode, "-f", str(pat_file)),
                capture_output=True,
            )
            if res.returncode > 1:
                raise RuntimeError(f"git grep falhou no repo {repo}")
            out = res.stdout.decode("utf-8", errors="replace")
            for m in TREE_MATCH.finditer(out):
                if allows.get(cat) and not any(
                    rx.search(_without_allowed(m["text"], cat, allows)) for c, rx in rules if c == cat
                ):
                    continue
                found.add(Finding("arvore", f"{m['path']}:{m['line']}", cat))
    return found


def _compiled(patterns: list[Pattern]) -> list[tuple[str, re.Pattern[str]]]:
    return [(p.category, p.compiled()) for p in patterns]


def scan_history(repo: Path, patterns: list[Pattern], allows: dict | None = None) -> set[Finding]:
    """Linhas acrescentadas em qualquer commit de qualquer ref, com commit:caminho:linha."""
    found: set[Finding] = set()
    allows = allows or {}
    rules = _compiled(patterns)
    proc = subprocess.Popen(
        _git(repo, "log", "--all", "-p", "-U0", "--no-color", "--no-ext-diff",
             "--format=%x1e%H", "--"),
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace",
    )
    assert proc.stdout is not None
    sha, path, newline, in_hunk = "", None, 0, False
    for raw in proc.stdout:
        line = raw.rstrip("\n")
        if line.startswith(RECORD_SEP):
            sha, path, in_hunk = line[1:8], None, False
        elif line.startswith("diff --git "):
            path, in_hunk = None, False
        elif not in_hunk and line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            in_hunk = True
            m = re.search(r"\+([0-9]+)", line)
            newline = int(m.group(1)) if m else 0
        elif in_hunk and line.startswith("+"):
            if path is not None:
                for cat, rx in rules:
                    if rx.search(_without_allowed(line[1:], cat, allows)):
                        found.add(Finding("historico", f"{sha}:{path}:{newline}", cat))
            newline += 1
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"git log falhou no repo {repo}")
    return found


def scan_paths(repo: Path, history: bool = True) -> set[Finding]:
    """Nome de arquivo de sops/age, na árvore (git ls-files) e em qualquer revisão."""
    found: set[Finding] = set()
    res = subprocess.run(_git(repo, "ls-files", "-z"), capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"git ls-files falhou no repo {repo}")
    for p in res.stdout.decode("utf-8", errors="replace").split("\0"):
        if p and any(rx.search(p) for rx in SOPS_PATH_RX):
            found.add(Finding("caminho", p, SOPS_CATEGORY))
    if not history:
        return found
    res = subprocess.run(
        _git(repo, "log", "--all", "--name-only", "--no-renames", "--format=%x1e%h", "--"),
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git log falhou no repo {repo}")
    sha = ""
    for line in res.stdout.decode("utf-8", errors="replace").splitlines():
        if line.startswith(RECORD_SEP):
            sha = line[1:]
        elif line and any(rx.search(line) for rx in SOPS_PATH_RX):
            found.add(Finding("caminho-hist", f"{sha}:{line}", SOPS_CATEGORY))
    return found


def scan_meta(repo: Path, patterns: list[Pattern], allows: dict | None = None) -> set[Finding]:
    """Mensagens de commit e nomes/e-mails de autor e committer."""
    found: set[Finding] = set()
    allows = allows or {}
    rules = _compiled(patterns)
    res = subprocess.run(
        _git(repo, "log", "--all", "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e", "--"),
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git log falhou no repo {repo}")
    for rec in res.stdout.decode("utf-8", errors="replace").split(RECORD_SEP):
        rec = rec.strip("\n")
        if not rec:
            continue
        parts = rec.split(FIELD_SEP, 5)
        if len(parts) != 6:
            continue
        sha = parts[0][:8]
        for field in parts[1:5]:
            for cat, rx in rules:
                if rx.search(_without_allowed(field, cat, allows)):
                    found.add(Finding("autor", sha, cat))
        for cat, rx in rules:
            if rx.search(_without_allowed(parts[5], cat, allows)):
                found.add(Finding("mensagem", sha, cat))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Varre repos git atrás de dado pessoal; nunca imprime o valor.")
    ap.add_argument("repos", nargs="*", default=["."], help="repos a varrer (padrão: pasta atual)")
    ap.add_argument("--config", type=Path, help=f"JSON de padrões (padrão: ${ENV_CONFIG} ou {DEFAULT_CONFIG})")
    ap.add_argument("--no-history", action="store_true", help="só a árvore, sem histórico nem mensagens")
    args = ap.parse_args(argv)

    cfg = args.config or Path(os.environ.get(ENV_CONFIG) or DEFAULT_CONFIG)
    try:
        patterns = load_config(cfg) + sops_patterns()
        allows = load_allow(cfg)
    except ConfigError as exc:
        print(f"pii-scan: {exc}", file=sys.stderr)
        return 2

    total = 0
    for name in args.repos:
        repo = Path(name)
        if not is_git_repo(repo):
            print(f"pii-scan: não é repo git: {name}", file=sys.stderr)
            return 2
        try:
            findings = scan_tree(repo, patterns, allows)
            findings |= scan_paths(repo, history=not args.no_history)
            if not args.no_history:
                findings |= scan_history(repo, patterns, allows)
                findings |= scan_meta(repo, patterns, allows)
        except RuntimeError as exc:
            print(f"pii-scan: {exc}", file=sys.stderr)
            return 2
        print(f"== {repo}")
        counts: Counter[str] = Counter()
        for f in sorted(findings, key=lambda x: (x.kind, x.where, x.category)):
            print(f"{f.kind:<9} {f.where}  [{f.category}]")
            counts[f.category] += 1
        if counts:
            print("   " + ", ".join(f"{c}: {n}" for c, n in sorted(counts.items())))
        else:
            print("   sem ocorrência")
        total += len(findings)

    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
