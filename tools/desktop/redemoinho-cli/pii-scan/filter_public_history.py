#!/usr/bin/env python3
"""filter_public_history.py: rehearse the public history rewrite with git filter-repo.

The script never runs in the original checkout: it takes a disposable clone, a JSON file with
the sensitive values read from the instance (kept outside the repo), and rewrites the clone with
`git filter-repo`. It removes the personal paths fixed by the audit, maps every author/committer
identity to the project identity and replaces the given text in the files and commit messages.
The old->new commit map is copied outside the repo. It prints only counts, never a value.

Values file (JSON, outside the repository):

    {
      "authors": [{"name": "...", "email": "..."}],
      "replace": [{"find": "...", "replace": "..."}],
      "messages": [{"find": "...", "replace": "..."}]
    }

`authors` is also used to scrub the names and e-mails out of the commit messages. `replace`
covers the personal paths and any other text that must not survive. Items of `messages` are
optional extra replacements for commit messages.

Usage:
    python3 tools/desktop/redemoinho-cli/pii-scan/filter_public_history.py CLONE --values VALUES.json --map-out MAP

The script refuses a values file inside the clone, a dirty clone or a missing git-filter-repo.
It does not push, does not touch the remote and does not run in the original checkout.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# O `.zshrc` saiu desta lista: ele é versionado em `dotfiles/home/.zshrc` e publicado
# sanitizado (`$HOME` no lugar do nome de usuário). O que resta aqui é dado que continua
# fora do público.
REMOVE_PATHS = (
    "tools/photo-to-ascii/sample.jpg",
    "tools/photo-to-ascii/sample-ascii.png",
    "tools/photo-to-ascii/sample-ascii.pdf",
    "tools/ai-workspace/docs/image.png",
    "dotfiles/home/.config/nvim/ltex/dictionary.pt-BR.txt",
    "dotfiles/home/.config/nvim/ltex/hiddenFalsePositives.pt-BR.txt",
)

GENERIC_NAME = "redemoinho"
GENERIC_EMAIL = "redemoinho@users.noreply.github.com"


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)


def fail(message: str) -> int:
    print(f"filter_public_history: {message}", file=sys.stderr)
    return 2


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return run(["git", *args], repo)


def is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def load_values(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    authors = data.get("authors", [])
    replace = data.get("replace", [])
    messages = data.get("messages", [])
    if not isinstance(authors, list) or not isinstance(replace, list) or not isinstance(messages, list):
        return None
    for item in authors:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("email"), str):
            return None
    for item in (*replace, *messages):
        if not isinstance(item, dict) or not isinstance(item.get("find"), str) or not isinstance(item.get("replace"), str):
            return None
    return {"authors": authors, "replace": replace, "messages": messages}


def identities(repo: Path) -> list[dict[str, str]]:
    output = git(repo, "log", "--all", "--format=%an%x00%ae%x00%cn%x00%ce").stdout
    found: dict[tuple[str, str], None] = {}
    for line in output.splitlines():
        parts = line.split("\x00")
        for name, email in zip(parts[0::2], parts[1::2]):
            found[(name, email)] = None
    return [{"name": name, "email": email} for name, email in sorted(found)]


def write_mailmap(path: Path, authors: list[dict[str, str]]) -> None:
    lines = [
        f"{GENERIC_NAME} <{GENERIC_EMAIL}> {item['name']} <{item['email']}>"
        for item in authors
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_replacements(path: Path, items: list[dict[str, str]]) -> None:
    path.write_text(
        "\n".join(f"literal:{item['find']}==>{item['replace']}" for item in items) + "\n",
        encoding="utf-8",
    )


def replacement_items(
    values: dict[str, Any], authors: list[dict[str, str]] | None = None,
    include_messages: bool = False,
) -> list[dict[str, str]]:
    items = list(values["replace"])
    # Toda identidade do clone (não só a do JSON) sai do conteúdo e das mensagens: o mailmap já
    # anonimiza os metadados, e o mesmo nome/e-mail pode aparecer no texto de um commit.
    for author in authors or values["authors"]:
        items.append({"find": author["name"], "replace": GENERIC_NAME})
        items.append({"find": author["email"], "replace": GENERIC_EMAIL})
    if include_messages:
        items.extend(values["messages"])
    return [
        item for item in items
        if item["find"] and item["find"] != item["replace"]
    ]


def check_clean(repo: Path) -> bool:
    return git(repo, "status", "--porcelain").stdout.strip() == ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clone", type=Path, help="clone descartável onde a reescrita roda")
    parser.add_argument("--values", type=Path, required=True, help="JSON com os valores sensíveis, fora do repo")
    parser.add_argument("--map-out", type=Path, required=True, help="destino do mapa commit antigo->novo, fora do repo")
    parser.add_argument("--no-remove", action="store_true", help="não remover os caminhos fixos (diagnóstico)")
    args = parser.parse_args()

    repo = args.clone
    if not (repo / ".git").exists():
        return fail("o clone não é um repositório git")
    if is_inside(args.values, repo):
        return fail("o arquivo de valores não pode ficar dentro do clone")
    if is_inside(args.map_out, repo):
        return fail("o mapa de commits não pode ficar dentro do clone")
    if shutil.which("git-filter-repo") is None and not (Path.home() / ".local/bin/git-filter-repo").exists():
        return fail("git-filter-repo não encontrado")
    if not check_clean(repo):
        return fail("o clone tem mudança não commitada; use um clone descartável limpo")
    values = load_values(args.values)
    if values is None:
        return fail("arquivo de valores inválido")

    authors = identities(repo)
    if not authors:
        return fail("o clone não tem commit")
    before = git(repo, "rev-list", "--count", "--all").stdout.strip()

    with tempfile.TemporaryDirectory(prefix="filter-public-history-") as tmp:
        temp = Path(tmp)
        mailmap = temp / "mailmap"
        replace = temp / "replace-text"
        messages = temp / "replace-messages"
        write_mailmap(mailmap, authors)
        write_replacements(replace, replacement_items(values, authors))
        write_replacements(messages, replacement_items(values, authors, include_messages=True))

        cmd = [
            "git-filter-repo",
            "--force",
            "--mailmap", str(mailmap),
            "--replace-text", str(replace),
            "--replace-message", str(messages),
        ]
        if not args.no_remove:
            for path in REMOVE_PATHS:
                cmd.extend(["--path", path])
            cmd.append("--invert-paths")

        result = run(cmd, repo)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            return fail("git filter-repo falhou: " + (detail[-1] if detail else "sem detalhe"))

    after = git(repo, "rev-list", "--count", "--all").stdout.strip()

    commit_map = repo / ".git" / "filter-repo" / "commit-map"
    if not commit_map.is_file():
        return fail("git filter-repo não gerou o mapa de commits")
    args.map_out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(commit_map, args.map_out)
    args.map_out.chmod(0o600)

    text = git(repo, "log", "--all", "--format=%an%n%ae%n%cn%n%ce%n%B").stdout
    leaked = [
        item["find"]
        for item in replacement_items(values, authors, include_messages=True)
        if item["find"] and item["find"] not in (GENERIC_NAME, GENERIC_EMAIL)
        and item["find"] in text
    ]
    objects = git(repo, "rev-list", "--objects", "--all").stdout
    present = [path for path in REMOVE_PATHS if path in objects]

    print(f"commits: {before} -> {after}")
    print(f"mapa: {args.map_out}")
    print(f"identidades anonimizadas: {len(authors)}")
    print(f"textos remanescentes: {len(leaked)}")
    print(f"caminhos removidos ainda presentes: {len(present)}")
    if leaked or present:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
