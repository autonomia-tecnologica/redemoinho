#!/usr/bin/env python3
"""Apoio do `redemoinho emulation`: caminho, checksum do manifesto e user-data.

Só stdlib. Não importa `brand/`, `dotfiles/` nem outra camada: lê os arquivos
por caminho, como dado. O `build.sh` chama este módulo por linha de comando.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

PACKAGE_NAME = re.compile(r"^[a-z0-9][a-z0-9@._+-]*$")
HASH = re.compile(r"\b[0-9a-fA-F]{64}\b")
PACKAGES_MARKER = "@PACKAGES@"


def fail(message: str) -> int:
    """Mensagem de erro no stderr, no formato dos scripts do repo."""
    print(f"redemoinho emulation: erro: {message}", file=sys.stderr)
    return 1


def resolve(path: str) -> Path:
    """Caminho absoluto com `~` expandido e symlink resolvido."""
    return Path(os.path.expanduser(path)).resolve()


def check_dest(path: str, root: str, home: str) -> int:
    """Recusa destino que encosta no repo, na home ou na raiz do sistema.

    O `--force` apaga o destino, então o destino não pode ser ancestral nem
    descendente do repo (ou da home): seria apagar código ou dado da pessoa.
    """
    dest = resolve(path)
    repo = resolve(root)
    home_dir = resolve(home)
    if dest == Path(dest.anchor):
        return fail(f"destino não pode ser a raiz do sistema: {dest}")
    if dest == home_dir:
        return fail(f"destino não pode ser a própria home: {dest}")
    if dest == repo or repo in dest.parents:
        return fail(f"destino dentro do repo: {dest} (o artefato mora fora do checkout)")
    if dest in repo.parents:
        return fail(f"destino contém o repo: {dest} (use --force apagaria o checkout)")
    if dest in home_dir.parents:
        return fail(f"destino contém a home: {dest}")
    print(dest)
    return 0


def sha256_file(path: Path) -> str:
    """SHA-256 do arquivo, lido em blocos para não carregar 600 MB na RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_digest(manifest: Path, filename: str) -> str:
    """Digest do manifesto que corresponde ao arquivo baixado.

    Aceita `hash  nome` (formato do `.SHA256` do Arch) e
    `SHA256 (nome) = hash` (formato do openssl), escolhendo a linha que cita o
    nome do arquivo; sem correspondência, usa a primeira linha com 64 hex.
    """
    text = manifest.read_text(encoding="utf-8", errors="replace")
    entries = []
    for line in text.splitlines():
        match = HASH.search(line)
        if match:
            entries.append((match.group(0).lower(), line))
    if not entries:
        raise ValueError(f"manifesto sem digest SHA-256: {manifest}")
    for digest, line in entries:
        if filename in line:
            return digest
    return entries[0][0]


def verify(path: str, manifest: str) -> int:
    """Confere o SHA-256 do arquivo contra o manifesto."""
    image = Path(path)
    manifest_file = Path(manifest)
    if not image.is_file():
        return fail(f"imagem não encontrada: {image}")
    if not manifest_file.is_file():
        return fail(f"manifesto de checksum não encontrado: {manifest_file}")
    try:
        expected = manifest_digest(manifest_file, image.name)
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    actual = sha256_file(image)
    if actual != expected:
        return fail(
            f"checksum não confere para {image.name}: esperado {expected}, obtido {actual}"
        )
    print(f"checksum ok: {image.name} {actual}")
    return 0


def read_packages(path: Path) -> list[str]:
    """Linhas úteis de `dotfiles/pkg/arch-base.txt`, sem comentário nem vazio."""
    packages = []
    for line in path.read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if not PACKAGE_NAME.match(name):
            raise ValueError(f"nome de pacote inválido em {path}: {name!r}")
        packages.append(name)
    return packages


def render_user_data(template: str, packages_file: str, out: str) -> int:
    """Troca `@PACKAGES@` pela lista YAML de pacotes e grava o user-data."""
    template_path = Path(template)
    output_path = Path(out)
    try:
        packages = read_packages(Path(packages_file))
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    if not packages:
        return fail(f"lista de pacotes vazia: {packages_file}")
    text = template_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if PACKAGES_MARKER not in lines:
        return fail(f"{template_path} sem a linha {PACKAGES_MARKER}")
    block = [f"  - {name}" for name in packages]
    for index, line in enumerate(lines):
        if line == PACKAGES_MARKER:
            lines[index : index + 1] = block
            break
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(len(packages))
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="lib.py",
        description="Apoio do redemoinho emulation (stdlib).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    abspath = sub.add_parser("abspath", help="imprime o caminho absoluto")
    abspath.add_argument("--path", required=True)

    dest = sub.add_parser("check-dest", help="recusa destino que encosta no repo/home")
    dest.add_argument("--path", required=True)
    dest.add_argument("--root", required=True)
    dest.add_argument("--home", required=True)

    verify_cmd = sub.add_parser("verify", help="confere o SHA-256 contra o manifesto")
    verify_cmd.add_argument("--file", required=True)
    verify_cmd.add_argument("--manifest", required=True)

    render = sub.add_parser("render-user-data", help="gera o user-data do cloud-init")
    render.add_argument("--template", required=True)
    render.add_argument("--packages", required=True)
    render.add_argument("--out", required=True)

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.command == "abspath":
        print(resolve(args.path))
        return 0
    if args.command == "check-dest":
        return check_dest(args.path, args.root, args.home)
    if args.command == "verify":
        return verify(args.file, args.manifest)
    if args.command == "render-user-data":
        return render_user_data(args.template, args.packages, args.out)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
