#!/usr/bin/env python3
"""Point each chart at its split audio: #INSTRUMENTAL and #VOCALS.

A song folder is changed only when it holds both `{name}.instrumental.opus`
and `{name}.vocals.opus`. In its chart (`{name}.txt`):

- `#AUDIO` and `#MP3` lines are removed;
- `#INSTRUMENTAL:` and `#VOCALS:` name the two files (added, or replaced if
  already there). They take the place of the first removed audio line;
- the rest of the chart (BOM, line endings, body) is kept byte for byte.

Before the first change, the original chart is copied to
`{name}.txt.bak-<date>`. An existing backup is never overwritten. A second run
changes nothing, so it is safe to repeat.

Usage:
    python3 split_tracks.py                 # dry run: lists what would change
    python3 split_tracks.py --apply         # rewrites the charts (with backup)
    python3 split_tracks.py --root DIR      # another library root (e.g. a test copy)
"""
import argparse
import datetime
import os
import re
import shutil
from pathlib import Path

DEST = Path("/home/fulano/Músicas/Biblioteca")
BOM = b"\xef\xbb\xbf"
TAG = re.compile(rb"^#(AUDIO|MP3|INSTRUMENTAL|VOCALS)\s*:", re.I)
REFERENCE = re.compile(rb"^#(INSTRUMENTAL|VOCALS)\s*:\s*(.*?)\s*$", re.I)


def body(line: bytes) -> bytes:
    return line[len(BOM):] if line.startswith(BOM) else line


def header_end(lines):
    """Index of the first line after the header (first non-# line with text)."""
    for i, ln in enumerate(lines):
        if not body(ln).startswith(b"#") and ln.strip():
            return i
    return len(lines)


def rewrite(raw: bytes, instrumental: str, vocals: str) -> bytes:
    has_bom = raw.startswith(BOM)
    text = raw[len(BOM):] if has_bom else raw
    lines = text.splitlines(keepends=True)
    end = header_end(lines)
    newline = b"\r\n" if lines and lines[0].endswith(b"\r\n") else b"\n"
    new_tags = [f"#INSTRUMENTAL:{instrumental}".encode("utf-8") + newline,
                f"#VOCALS:{vocals}".encode("utf-8") + newline]

    kept, insert_at = [], None
    for i, ln in enumerate(lines):
        if i < end and TAG.match(ln):
            if insert_at is None:
                insert_at = len(kept)
            continue
        kept.append(ln)
    if insert_at is None:
        # no audio tags at all: add the new ones right after the header
        insert_at = end
    out = b"".join(kept[:insert_at] + new_tags + kept[insert_at:])
    return BOM + out if has_bom else out


def split_pair(folder: Path):
    name = folder.name
    instrumental = folder / f"{name}.instrumental.opus"
    vocals = folder / f"{name}.vocals.opus"
    if not (instrumental.is_file() and vocals.is_file()):
        return None
    chart = folder / f"{name}.txt"
    if not chart.is_file():
        charts = sorted(folder.glob("*.txt"))
        if not charts:
            return None
        chart = charts[0]
    return chart, instrumental.name, vocals.name


def backup_path(chart: Path, stamp: str) -> Path:
    bak = chart.with_name(f"{chart.name}.bak-{stamp}")
    n = 2
    while bak.exists():
        bak = chart.with_name(f"{chart.name}.bak-{stamp}-{n}")
        n += 1
    return bak


def dangling_references(root: Path):
    """Charts whose #INSTRUMENTAL/#VOCALS name a file that is not in the folder."""
    charts, refs = 0, 0
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")):
        for txt in folder.glob("*.txt"):
            bad = 0
            for ln in txt.read_bytes().splitlines():
                m = REFERENCE.match(body(ln))
                if m and m.group(2):
                    target = m.group(2).decode("utf-8", "replace")
                    if not (folder / target).is_file():
                        bad += 1
            if bad:
                charts += 1
                refs += bad
    return charts, refs


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--apply", action="store_true", help="rewrite the charts")
    parser.add_argument("--root", type=Path, default=DEST, help="library root")
    args = parser.parse_args()
    root = args.root
    stamp = datetime.date.today().isoformat()

    pairs = 0
    to_rewrite = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")):
        found = split_pair(folder)
        if not found:
            continue
        pairs += 1
        chart, instr_name, voc_name = found
        raw = chart.read_bytes()
        novo = rewrite(raw, instr_name, voc_name)
        if novo != raw:
            to_rewrite.append((chart, novo))

    print(f"{root}: {pairs} folder(s) with instrumental and vocals; "
          f"{len(to_rewrite)} chart(s) to rewrite")
    for chart, novo in to_rewrite:
        print(f"  {chart.parent.name}")
        if args.apply:
            bak = backup_path(chart, stamp)
            shutil.copy2(chart, bak)
            chart.write_bytes(novo)
            print(f"    backup: {bak.name}")

    charts, refs = dangling_references(root)
    print(f"charts with #INSTRUMENTAL/#VOCALS pointing to a missing file: "
          f"{charts} chart(s), {refs} reference(s)")
    if not args.apply:
        print("nothing was changed; run with --apply.")
    else:
        print(f"done: {len(to_rewrite)} chart(s) rewritten.")


if __name__ == "__main__":
    main()
