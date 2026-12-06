#!/usr/bin/env python3
"""Copia a extração de decisões para o estado versionado, normalizando a fonte.

A extração nasce em `backlog/estrutura-450/` (área privada da sessão). Este
script lê os `.jsonl`, normaliza `source.file` para caminho relativo ao repo
(`harness/regras/` -> `docs/harness/regras/`), normaliza `source.lines` de linha
única (`22`) para faixa (`22-22`) e descarta nó cuja fonte não está no git
(NOTAS-DO-DONO.md e ROADMAP.md são locais do dono, fora do público). O resultado
mora em `docs/decisoes/data/`, versionado.

Uso:
  python3 tools/decisoes/importar.py                 # backlog/estrutura-450 -> docs/decisoes/data
  python3 tools/decisoes/importar.py --src DIR --dest DIR --only reg,raiz
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SRC = ROOT / "backlog" / "estrutura-450"
DEFAULT_DEST = ROOT / "docs" / "decisoes" / "data"


def tracked(files: set[str]) -> set[str]:
    """Dos caminhos relativos, os que o git versiona na raiz do repo."""
    if not files:
        return set()
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", *sorted(files)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode == 0:
        return set(files)
    # `ls-files --error-unmatch` para no primeiro ausente; confere um a um.
    kept = set()
    for rel in files:
        check = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", rel],
            cwd=ROOT, capture_output=True, text=True,
        )
        if check.returncode == 0:
            kept.add(rel)
    return kept


def normalize(row: dict) -> dict | None:
    source = row.get("source")
    if not isinstance(source, dict):
        return row
    rel = str(source.get("file", ""))
    if rel.startswith("harness/"):
        rel = "docs/" + rel
    source["file"] = rel
    lines = str(source.get("lines", ""))
    if lines.isdigit():
        source["lines"] = f"{lines}-{lines}"
    return row


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Normaliza a extração para o estado versionado.")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC)
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    parser.add_argument("--only", help="lista de prefixos separada por vírgula (sem .jsonl)")
    args = parser.parse_args(argv)

    wanted = set(args.only.split(",")) if args.only else None
    args.dest.mkdir(parents=True, exist_ok=True)
    total = dropped = kept = 0
    for path in sorted(args.src.glob("*.jsonl")):
        if wanted is not None and path.stem not in wanted:
            continue
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        seen = {(row.get("source") or {}).get("file", "") for row in rows}
        seen = {("docs/" + rel if rel.startswith("harness/") else rel) for rel in seen}
        alive = tracked(seen)
        out = []
        for row in rows:
            row = normalize(row)
            rel = (row.get("source") or {}).get("file", "")
            if rel not in alive:
                dropped += 1
                continue
            out.append(row)
        body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in out)
        (args.dest / path.name).write_text(body, encoding="utf-8")
        total += len(out)
        kept += 1
        print(f"{path.name}: {len(out)} nós (de {len(rows)})")
    print(f"{kept} arquivos, {total} nós, {dropped} descartados (fonte fora do git)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
