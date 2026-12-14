"""Import extracted decisions into versioned state and normalize their sources.

The extraction is created in the session's private backlog area. This module
reads `.jsonl` files, normalizes `source.file` to a repository-relative path,
converts a single source line (`22`) to a range (`22-22`), and drops nodes whose
source is not tracked by git. The result is versioned under
`decisions/data/`.

The caller passes the source folder, the destination folder and the repository
root, so this module holds no script paths of its own.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

# Extraction prefix -> active domain file. The active state has four domains (architecture,
# security, harness and brand). Folder and service rules live in code, tests and the folder docs,
# so their old extraction prefixes are not imported.
OUTPUT_NAMES = {
    "arq": "architecture",
    "dec": "architecture",
    "doc": "architecture",
    "har": "harness",
    "raiz": "architecture",
    "reg": "harness",
    "sec": "security",
}
ACTIVE_DOMAINS = {"architecture", "brand", "harness", "security"}


def tracked(files: set[str], root) -> set[str]:
    """Return paths tracked by git from a set of repository-relative paths."""
    if not files:
        return set()
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", *sorted(files)],
        cwd=Path(root), capture_output=True, text=True,
    )
    if result.returncode == 0:
        return set(files)
    # `ls-files --error-unmatch` stops at the first missing path, so check each path.
    kept = set()
    for rel in files:
        check = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", rel],
            cwd=Path(root), capture_output=True, text=True,
        )
        if check.returncode == 0:
            kept.add(rel)
    return kept


def normalize(row: dict) -> dict:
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


def import_decisions(src, dest, root, only=None):
    """Normalize `src/*.jsonl` into `dest`, keeping only git-tracked sources.

    `only` is an optional set of file prefixes (without `.jsonl`). Returns the
    per-file counts and the totals the command prints.
    """
    src = Path(src)
    dest = Path(dest)
    root = Path(root)
    wanted = set(only) if only else None
    dest.mkdir(parents=True, exist_ok=True)
    total = dropped = kept = 0
    per_file = []
    bodies: dict[str, list[str]] = {}
    for path in sorted(src.glob("*.jsonl")):
        output_name = OUTPUT_NAMES.get(path.stem, path.stem)
        if output_name not in ACTIVE_DOMAINS:
            continue
        if wanted is not None and path.stem not in wanted and output_name not in wanted:
            continue
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        seen = {(row.get("source") or {}).get("file", "") for row in rows}
        seen = {("docs/" + rel if rel.startswith("harness/") else rel) for rel in seen}
        alive = tracked(seen, root)
        out = []
        for row in rows:
            row = normalize(row)
            rel = (row.get("source") or {}).get("file", "")
            if rel not in alive:
                dropped += 1
                continue
            out.append(row)
        # Two extractions may land in the same domain: collect first, write each file once.
        bodies.setdefault(output_name, []).extend(
            json.dumps(row, ensure_ascii=False) + "\n" for row in out)
        total += len(out)
        per_file.append((path.name, len(out), len(rows)))
    for output_name, lines in bodies.items():
        (dest / f"{output_name}.jsonl").write_text("".join(lines), encoding="utf-8")
        kept += 1
    return {"files": kept, "nodes": total, "dropped": dropped, "per_file": per_file}
