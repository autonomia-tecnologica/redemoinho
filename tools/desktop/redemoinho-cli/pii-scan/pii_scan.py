#!/usr/bin/env python3
"""Varre repos git atrás de dado pessoal e relata arquivo:linha por categoria.

Varre a árvore (`git grep`, só arquivos rastreados) e o histórico (`git log -p`,
mensagens e autores de todos os refs). Nunca imprime o valor achado: a saída
traz só onde (caminho, linha ou commit), a categoria e o tipo de ocorrência.

Os padrões não vêm do código. Ficam num JSON fora do git: `--config`, ou a
variável `PII_SCAN_CONFIG`, ou `~/.config/pii-scan/patterns.json`. Sem esse arquivo,
os detectores embutidos continuam valendo (é o caso da CI e de um clone novo). O modelo
com valores fictícios é `config.example.json`.

Categoria `sops`, fixa no código (vale mesmo sem config): nenhum artefato de sops/age sai,
nem cifrado. Cobre valores `ENC[...]`, o bloco `sops:`, chaves `AGE-SECRET-KEY-...` e nomes
de arquivo (`*.enc.yaml`, `.sops.yaml`, `*.age`), na árvore e no histórico. Chave pública
(`age1...`) não é segredo e não casa: o repo publica o recipient de destino do backup. Citar
a ferramenta em prosa não casa; só o artefato.

Categoria `imagem`, fixa no código: arquivo jpg/png/gif/webp na árvore ou no histórico.
Imagem não é lida por regex; ela só sinaliza para revisão manual (aviso por padrão, barra
com `--strict`; a `allow` tira caminhos).

Detectores embutidos (CPF e CNPJ com dígito verificador; RG, CEP, telefone, e-mail, chave PIX
e placa): valem sem nenhum valor da pessoa. CPF e CNPJ válidos bloqueiam; os demais são aviso
(saem com 0) até `--strict`. A config liga ou desliga cada um pela chave `builtin`.

Falso positivo: `.pii-scan-allow.json`, na raiz do repo varrido, lista exceções presas à linha exata
(sha256 dela), ao arquivo e à categoria, com motivo (sec-202). Vale para conteúdo na árvore e no
histórico, inclusive sops; nome de arquivo, mensagem e autor não têm exceção. Para registrar:
`pii_scan.py --except [commit:]arquivo:linha --category C --reason "..."`.

Saída: 0 sem ocorrência que bloqueie, 1 com ocorrência que bloqueia, 2 erro de uso ou de configuração.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pii_exceptions import ALLOW_FILE, ConfigError, add_exception, line_hash, load_exceptions  # noqa: E402

DEFAULT_CONFIG = Path.home() / ".config" / "pii-scan" / "patterns.json"
ENV_CONFIG = "PII_SCAN_CONFIG"
RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"
SOPS_CATEGORY = "sops"
IMAGE_CATEGORY = "imagem"
# ERE-compatível (git grep -E) e Python ao mesmo tempo: sem classes POSIX nem \s.
# O texto do padrão não casa com ele mesmo (barra antes do colchete; chave partida em duas).
SOPS_CONTENT = (
    r"ENC\[(AES256_GCM|[A-Z0-9_]+,data:)",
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
IMAGE_EXT_RX = re.compile(r"\.(jpe?g|png|gif|webp)$", re.IGNORECASE)


def sops_patterns() -> list["Pattern"]:
    return [Pattern(SOPS_CATEGORY, p, regex=True) for p in SOPS_CONTENT]


TREE_MATCH = re.compile(r"(?P<path>[^\0]*)\0(?P<line>[0-9]+)\0(?P<text>[^\n]*)\n")


@lru_cache(maxsize=None)
def _compile(text: str, flags: int) -> re.Pattern[str]:
    return re.compile(text, flags)


@dataclass(frozen=True)
class Pattern:
    category: str
    text: str  # texto literal ou regex; nunca é impresso
    regex: bool
    builtin: bool = False  # embedded detector: read in Python, not through git grep
    check: Callable[[str], bool] | None = None  # check digit: called on each regex match
    flags: int = re.IGNORECASE
    aviso: bool = False  # reported, but it does not block unless --strict

    def compiled(self) -> re.Pattern[str]:
        return _compile(self.text if self.regex else re.escape(self.text), self.flags)

    def hits(self, text: str) -> bool:
        rx = self.compiled()
        if self.check is None:
            return rx.search(text) is not None
        return any(self.check(m.group(0)) for m in rx.finditer(text))


@dataclass(frozen=True)
class Finding:
    kind: str  # arvore | historico | mensagem | autor | caminho | caminho-hist
    where: str  # caminho:linha ou commit abreviado
    category: str
    aviso: bool = False


# Embedded detectors. Each one is a Python regex (tight boundaries, because git grep -E has
# no lookaround) plus an optional check-digit function. Only CPF and CNPJ have a check digit;
# the others are warnings by default because a regex alone gives too many hits in docs.
def _digits(s: str) -> list[int]:
    return [int(c) for c in s if c in "0123456789"]


def cpf_ok(s: str) -> bool:
    """CPF: 11 digits, two mod-11 check digits; all-equal sequences are not valid."""
    d = _digits(s)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        dv = sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10
        if dv != d[n]:
            return False
    return True


CNPJ_W1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
CNPJ_W2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)


def cnpj_ok(s: str) -> bool:
    """CNPJ: 14 digits, two mod-11 check digits; all-equal sequences are not valid."""
    d = _digits(s)
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for n, weights in ((12, CNPJ_W1), (13, CNPJ_W2)):
        r = sum(d[i] * weights[i] for i in range(n)) % 11
        if (0 if r < 2 else 11 - r) != d[n]:
            return False
    return True


# (name, regex, check digit or None, flags)
BUILTINS = (
    ("cpf", r"(?<![0-9])[0-9]{3}\.?[0-9]{3}\.?[0-9]{3}-?[0-9]{2}(?![0-9])", cpf_ok, re.IGNORECASE),
    ("cnpj", r"(?<![0-9])[0-9]{2}\.?[0-9]{3}\.?[0-9]{3}/?[0-9]{4}-?[0-9]{2}(?![0-9])", cnpj_ok, re.IGNORECASE),
    ("rg", r"(?<![0-9])[0-9]{1,2}\.[0-9]{3}\.[0-9]{3}-[0-9X](?![0-9A-Za-z])", None, re.IGNORECASE),
    ("cep", r"(?<![0-9])[0-9]{5}-[0-9]{3}(?![0-9])", None, re.IGNORECASE),
    ("telefone", r"(?<![0-9])(?:\+55 ?)?\(?[1-9][0-9]\)? ?9?[0-9]{4}-[0-9]{4}(?![0-9])", None, re.IGNORECASE),
    ("email", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", None, re.IGNORECASE),
    # PIX random key (UUID v4) only when the word "pix" is on the same line before it
    ("pix", r"\bpix\b[^\n]{0,60}?[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", None, re.IGNORECASE),
    # plate only after the word "placa" on the same line: bare plate-shaped tokens are everywhere
    ("placa", r"(?i:\bplaca\b)[^\n]{0,30}?(?<![A-Za-z0-9])(?:[A-Z]{3}-?[0-9]{4}|[A-Z]{3}[0-9][A-Z][0-9]{2})(?![A-Za-z0-9])", None, 0),
)
BUILTIN_NAMES = tuple(name for name, *_ in BUILTINS)
BUILTIN_BLOCKING = {"cpf", "cnpj"}  # the rest are avisos by default


def builtin_enabled(data: dict) -> set[str]:
    """Reads the `builtin` switches of the config (name -> true/false). Default: all on."""
    raw = data.get("builtin", {})
    if not isinstance(raw, dict):
        raise ConfigError("'builtin' deve ser um objeto nome -> true ou false")
    for name, on in raw.items():
        if name not in BUILTIN_NAMES:
            raise ConfigError(f"builtin: categoria desconhecida: {name}")
        if not isinstance(on, bool):
            raise ConfigError(f"builtin {name}: true ou false esperado")
    return {n for n in BUILTIN_NAMES if raw.get(n, True)}


def builtin_patterns(enabled: set[str]) -> list[Pattern]:
    return [
        Pattern(name, rx, regex=True, builtin=True, check=check, flags=flags,
                aviso=name not in BUILTIN_BLOCKING)
        for name, rx, check, flags in BUILTINS
        if name in enabled
    ]


def load_config(path: Path, missing_ok: bool = False) -> list[Pattern]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if missing_ok:
            # Sem config da pessoa: os detectores embutidos continuam valendo (CI e clone novo).
            return builtin_patterns(builtin_enabled({}))
        raise ConfigError(f"config ausente: {path} (modelo em tools/desktop/redemoinho-cli/pii-scan/config.example.json)")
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
    patterns.extend(builtin_patterns(builtin_enabled(data)))
    return patterns


def load_allow(path: Path, missing_ok: bool = False) -> dict[str, list[re.Pattern[str]]]:
    """Exceções por categoria (`"allow"`): literal ou regex removido da linha antes do casamento.

    Só vale para a categoria indicada. Ex.: o DNS do Tailscale (100.100.100.100) não é
    dado pessoal, mas casa a regex de `ip-tailnet`. Valida o mesmo arquivo que `load_config`.
    Sem config da pessoa (`missing_ok`), não há exceção: os embutidos rodam puros.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if missing_ok:
            return {}
        raise ConfigError(f"config ausente: {path} (modelo em tools/desktop/redemoinho-cli/pii-scan/config.example.json)")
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


def _literal_groups(
    patterns: list[Pattern],
) -> tuple[list[tuple[str, bool, re.Pattern[str]]], list[Pattern]]:
    """Agrupa os literais por categoria num só regex; devolve os demais padrões à parte.

    O histórico é o caminho mais caro: sem agrupar, cada linha rodava uma busca por padrão (313
    no config da pessoa). Com um regex por categoria, são poucas buscas por linha, e a saída
    continua por categoria. Regex, sops e embutidos (que têm dígito verificador) ficam separados.
    """
    grouped: dict[tuple[str, bool], list[str]] = {}
    singles: list[Pattern] = []
    for p in patterns:
        if not p.builtin and not p.regex and p.check is None:
            grouped.setdefault((p.category, p.aviso), []).append(p.text)
        else:
            singles.append(p)
    groups = [
        (cat, aviso, re.compile("|".join(re.escape(text) for text in texts), re.IGNORECASE))
        for (cat, aviso), texts in grouped.items()
    ]
    return groups, singles


def _matches(
    text: str,
    groups: list[tuple[str, bool, re.Pattern[str]]],
    singles: list[Pattern],
    allows: dict[str, list[re.Pattern[str]]],
) -> list[tuple[str, bool]]:
    """Categorias/severidade que casam no texto, sem imprimir o valor."""
    found: list[tuple[str, bool]] = []
    for cat, aviso, rx in groups:
        if rx.search(_without_allowed(text, cat, allows)):
            found.append((cat, aviso))
    for pattern in singles:
        if pattern.hits(_without_allowed(text, pattern.category, allows)):
            found.append((pattern.category, pattern.aviso))
    return found


def _git(repo: Path, *args: str) -> list[str]:
    return ["git", "-C", str(repo), *args]


def is_git_repo(repo: Path) -> bool:
    res = subprocess.run(_git(repo, "rev-parse", "--git-dir"), capture_output=True)
    return res.returncode == 0


def scan_tree(repo: Path, patterns: list[Pattern], allows: dict | None = None,
              exceptions: set | None = None) -> set[Finding]:
    """git grep por categoria e modo (-F literal, -E regex); padrões vão em arquivo, não em argv."""
    found: set[Finding] = set()
    allows = allows or {}
    groups: dict[tuple[str, bool], list[Pattern]] = {}
    for p in patterns:
        if not p.builtin:
            groups.setdefault((p.category, p.regex), []).append(p)
    with tempfile.TemporaryDirectory(prefix="pii-scan-") as tmp:
        for n, ((cat, is_regex), group) in enumerate(groups.items()):
            pat_file = Path(tmp) / f"p{n}"
            pat_file.write_text("\n".join(p.text for p in group) + "\n", encoding="utf-8")
            mode = "-E" if is_regex else "-F"
            res = subprocess.run(
                _git(repo, "grep", "-I", "-i", "-n", "-z", mode, "-f", str(pat_file)),
                capture_output=True,
            )
            if res.returncode > 1:
                raise RuntimeError(f"git grep falhou no repo {repo}")
            out = res.stdout.decode("utf-8", errors="replace")
            cat_pats = [p for p in patterns if p.category == cat and not p.builtin]
            for m in TREE_MATCH.finditer(out):
                if allows.get(cat) and not any(p.hits(_without_allowed(m["text"], cat, allows)) for p in cat_pats):
                    continue
                if (m["path"], cat, line_hash(m["text"])) in (exceptions or ()):
                    continue
                found.add(Finding("arvore", f"{m['path']}:{m['line']}", cat, group[0].aviso))
    return found


def scan_builtin_tree(repo: Path, patterns: list[Pattern], allows: dict | None = None,
                      exceptions: set | None = None) -> set[Finding]:
    """Detectores embutidos leem os arquivos rastreados em Python (precisam de verificador)."""
    found: set[Finding] = set()
    allows = allows or {}
    builtins = [p for p in patterns if p.builtin]
    if not builtins:
        return found
    res = subprocess.run(_git(repo, "ls-files", "-z"), capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"git ls-files falhou no repo {repo}")
    for rel in res.stdout.decode("utf-8", errors="replace").split("\0"):
        if not rel:
            continue
        try:
            data = (repo / rel).read_bytes()
        except OSError:
            continue  # removido do working tree ou submódulo, como o git grep
        if b"\0" in data[:8000]:
            continue  # binário, como o git grep -I
        for n, line in enumerate(data.decode("utf-8", errors="replace").split("\n"), 1):
            for p in builtins:
                if p.hits(_without_allowed(line, p.category, allows)) and (
                        (rel, p.category, line_hash(line)) not in (exceptions or ())):
                    found.add(Finding("arvore", f"{rel}:{n}", p.category, p.aviso))
    return found


def scan_history(repo: Path, patterns: list[Pattern], allows: dict | None = None,
                 revs: list[str] | None = None, exceptions: set | None = None) -> set[Finding]:
    """Linhas acrescentadas nos commits de `revs` (ou em todos), com commit:caminho:linha.

    `-m` faz os merges mostrarem o diff contra cada pai: sem ele, o conteúdo que só entra
    na resolução de um merge ficaria fora da varredura.
    """
    found: set[Finding] = set()
    allows = allows or {}
    groups, singles = _literal_groups(patterns)
    proc = subprocess.Popen(
        _git(repo, "log", *(revs if revs is not None else ["--all"]), "-p", "-m", "-U0",
             "--no-color", "--no-ext-diff", "--format=%x1e%H", "--"),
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
                for cat, aviso in _matches(line[1:], groups, singles, allows):
                    if (path, cat, line_hash(line[1:])) in (exceptions or ()):
                        continue
                    found.add(Finding("historico", f"{sha}:{path}:{newline}", cat, aviso))
            newline += 1
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"git log falhou no repo {repo}")
    return found


def _is_image(path: str, allows: dict) -> bool:
    return IMAGE_EXT_RX.search(_without_allowed(path, IMAGE_CATEGORY, allows)) is not None


def scan_paths(repo: Path, history: bool = True, allows: dict | None = None,
               revs: list[str] | None = None) -> set[Finding]:
    """Nome de arquivo de sops/age e de imagem, na árvore (git ls-files) e em revisões."""
    found: set[Finding] = set()
    allows = allows or {}
    if revs is None:
        res = subprocess.run(_git(repo, "ls-files", "-z"), capture_output=True)
        if res.returncode != 0:
            raise RuntimeError(f"git ls-files falhou no repo {repo}")
        for p in res.stdout.decode("utf-8", errors="replace").split("\0"):
            if not p:
                continue
            if any(rx.search(p) for rx in SOPS_PATH_RX):
                found.add(Finding("caminho", p, SOPS_CATEGORY))
            elif _is_image(p, allows):
                # Imagem não é lida por regex: fica como aviso para revisão; `--strict` barra.
                found.add(Finding("caminho", p, IMAGE_CATEGORY, aviso=True))
    if not history:
        return found
    res = subprocess.run(
        _git(repo, "log", *(revs if revs is not None else ["--all"]), "-m", "--name-only",
             "--no-renames", "--format=%x1e%h", "--"),
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git log falhou no repo {repo}")
    sha = ""
    # split("\n") and not splitlines(): splitlines() also breaks on the \x1e record separator
    for line in res.stdout.decode("utf-8", errors="replace").split("\n"):
        if line.startswith(RECORD_SEP):
            sha = line[1:]
        elif not line:
            continue
        elif any(rx.search(line) for rx in SOPS_PATH_RX):
            found.add(Finding("caminho-hist", f"{sha}:{line}", SOPS_CATEGORY))
        elif _is_image(line, allows):
            found.add(Finding("caminho-hist", f"{sha}:{line}", IMAGE_CATEGORY, aviso=True))
    return found


def scan_meta(repo: Path, patterns: list[Pattern], allows: dict | None = None,
              revs: list[str] | None = None) -> set[Finding]:
    """Mensagens de commit e nomes/e-mails de autor e committer."""
    found: set[Finding] = set()
    allows = allows or {}
    groups, singles = _literal_groups(patterns)
    res = subprocess.run(
        _git(repo, "log", *(revs if revs is not None else ["--all"]),
             "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e", "--"),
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
            for cat, aviso in _matches(field, groups, singles, allows):
                found.add(Finding("autor", sha, cat, aviso))
        for cat, aviso in _matches(parts[5], groups, singles, allows):
            found.add(Finding("mensagem", sha, cat, aviso))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Varre repos git atrás de dado pessoal; nunca imprime o valor.")
    ap.add_argument("repos", nargs="*", default=["."], help="repos a varrer (padrão: pasta atual)")
    ap.add_argument("--config", type=Path, help=f"JSON de padrões (padrão: ${ENV_CONFIG} ou {DEFAULT_CONFIG})")
    ap.add_argument("--no-history", action="store_true", help="só a árvore, sem histórico nem mensagens")
    ap.add_argument("--range", dest="revs",
                    help="escaneia só as linhas introduzidas pelas revisões do range (ex.: origin/main..HEAD)")
    ap.add_argument("--strict", action="store_true",
                    help="avisos (telefone, e-mail, rg, cep, pix, placa) também barram")
    ap.add_argument("--summary", action="store_true",
                    help="mostra só o que barra; avisos ficam na contagem")
    ap.add_argument("--except", dest="exception", metavar="[COMMIT:]ARQUIVO:LINHA",
                    help=f"registra um falso positivo em {ALLOW_FILE}")
    ap.add_argument("--category", help="categoria da exceção")
    ap.add_argument("--reason", help="por que é falso positivo")
    args = ap.parse_args(argv)
    if args.exception:
        try:
            if not args.category:
                raise ConfigError("falta --category")
            add_exception(Path(args.repos[0]), args.exception, args.category, args.reason or "")
        except ConfigError as exc:
            print(f"pii-scan: {exc}", file=sys.stderr)
            return 2
        print(f"exceção gravada em {ALLOW_FILE}; confira no diff")
        return 0
    revs = shlex.split(args.revs) if args.revs else None

    cfg = args.config or Path(os.environ.get(ENV_CONFIG) or DEFAULT_CONFIG)
    missing_ok = args.config is None and not os.environ.get(ENV_CONFIG)
    try:
        patterns = load_config(cfg, missing_ok=missing_ok) + sops_patterns()
        allows = load_allow(cfg, missing_ok=missing_ok)
    except ConfigError as exc:
        print(f"pii-scan: {exc}", file=sys.stderr)
        return 2
    if args.strict:
        patterns = [dataclasses.replace(p, aviso=False) for p in patterns]

    total = 0
    for name in args.repos:
        repo = Path(name)
        if not is_git_repo(repo):
            print(f"pii-scan: não é repo git: {name}", file=sys.stderr)
            return 2
        try:
            exceptions = load_exceptions(repo)
        except ConfigError as exc:
            print(f"pii-scan: {exc}", file=sys.stderr)
            return 2
        try:
            if revs is not None:
                findings = scan_paths(repo, history=True, allows=allows, revs=revs)
                findings |= scan_history(repo, patterns, allows, revs=revs, exceptions=exceptions)
                findings |= scan_meta(repo, patterns, allows, revs=revs)
            else:
                findings = scan_tree(repo, patterns, allows, exceptions)
                findings |= scan_builtin_tree(repo, patterns, allows, exceptions)
                findings |= scan_paths(repo, history=not args.no_history, allows=allows)
                if not args.no_history:
                    findings |= scan_history(repo, patterns, allows, exceptions=exceptions)
                    findings |= scan_meta(repo, patterns, allows)
            if args.strict:
                findings = {
                    dataclasses.replace(f, aviso=False) if f.category == IMAGE_CATEGORY else f
                    for f in findings
                }
        except RuntimeError as exc:
            print(f"pii-scan: {exc}", file=sys.stderr)
            return 2
        print(f"== {repo}")
        counts: Counter[str] = Counter()
        blocking = 0
        warnings = 0
        for f in sorted(findings, key=lambda x: (x.kind, x.where, x.category)):
            counts[f.category] += 1
            if f.aviso:
                warnings += 1
                if args.summary:
                    continue
            else:
                blocking += 1
            tag = " (aviso)" if f.aviso else ""
            print(f"{f.kind:<9} {f.where}  [{f.category}]{tag}")
        if counts:
            print("   " + ", ".join(f"{c}: {n}" for c, n in sorted(counts.items())))
            if args.summary and warnings:
                print(f"   {warnings} aviso(s) omitido(s); use make pii ou tire --summary para ver")
            if not blocking:
                print("   só aviso: não barra sem --strict")
        else:
            print("   sem ocorrência")
        total += blocking

    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
