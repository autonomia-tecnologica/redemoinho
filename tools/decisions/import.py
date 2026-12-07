#!/usr/bin/env python3
"""Import extracted decisions into versioned state and normalize their sources.

The extraction is created in the session's private backlog area. This script
reads `.jsonl` files, normalizes `source.file` to a repository-relative path,
converts a single source line (`22`) to a range (`22-22`), and drops nodes whose
source is not tracked by git. The result is versioned under
`docs/decisions/data/`.

Usage:
  python3 tools/decisions/import.py                 # private extraction -> docs/decisions/data
  python3 tools/decisions/import.py --src DIR --dest DIR --only rules,root
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SRC = ROOT / "backlog" / "estrutura-450"
DEFAULT_DEST = ROOT / "docs" / "decisions" / "data"
OUTPUT_NAMES = {
    "arq": "architecture",
    "cam": "layers",
    "cam3": "layer-3",
    "dec": "decisions",
    "doc": "documentation",
    "har": "harness",
    "raiz": "root",
    "reg": "rules",
    "sec": "security",
    "svc": "services",
}


def tracked(files: set[str]) -> set[str]:
    """Return paths tracked by git from a set of repository-relative paths."""
    if not files:
        return set()
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", *sorted(files)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode == 0:
        return set(files)
    # `ls-files --error-unmatch` stops at the first missing path, so check each path.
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
        output_name = OUTPUT_NAMES.get(path.stem, path.stem)
        if wanted is not None and path.stem not in wanted and output_name not in wanted:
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
        (args.dest / f"{output_name}.jsonl").write_text(body, encoding="utf-8")
        total += len(out)
        kept += 1
        print(f"{path.name}: {len(out)} nós (de {len(rows)})")
    print(f"{kept} arquivos, {total} nós, {dropped} descartados (fonte fora do git)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
