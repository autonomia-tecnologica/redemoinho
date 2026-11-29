#!/usr/bin/env python3
"""Rename subtitle files so every one ends with the same language suffix.

Subtitles hardcodes `.pt-BR` for Brazilian Portuguese; the Streaming TV client does
not list subtitles tagged that way. This renames `Name.pt-BR.srt` to
`Name.srt` (or `Name.<to-suffix>.srt`; also `.hi` / `.forced` variants), never
overwriting a file. Subtitles still reads the untagged file: it detects the language
from the content and `language_equals` (`por:por-BR`) counts it as pt-BR.

Defaults come from config.json; command-line arguments override them.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_config():
    path = os.path.join(HERE, "config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def find_renames(root, from_suffix, to_suffix, extension):
    pattern = re.compile(
        r"^(?P<base>.+)\." + re.escape(from_suffix) + r"(?P<tail>(\.hi|\.forced)?)\." + re.escape(extension) + r"$",
        re.IGNORECASE,
    )
    for folder, _, files in os.walk(root):
        for name in files:
            m = pattern.match(name)
            if m:
                lang = f".{to_suffix}" if to_suffix else ""
                new = f"{m['base']}{lang}{m['tail']}.{extension}"
                yield os.path.join(folder, name), os.path.join(folder, new)


def main():
    cfg = load_config()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", action="append", help="folder to scan (repeatable)")
    p.add_argument("--file", help="rename just this subtitle file (Subtitles post-processing passes {{subtitles}})")
    p.add_argument("--from-suffix", default=cfg.get("from_suffix"))
    p.add_argument("--to-suffix", default=cfg.get("to_suffix"))
    p.add_argument("--extension", default=cfg.get("extension", "srt"))
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()

    roots = a.root or cfg.get("roots", [])
    if not (a.file or roots) or not a.from_suffix or a.to_suffix is None:
        p.error("roots (or --file), from-suffix and to-suffix are required (argument or config.json); "
                "to-suffix may be empty to drop the language tag")

    renamed = skipped = 0
    if a.file:
        # Single-file mode: scan only the folder, keep the match to this exact file.
        folder, name = os.path.split(os.path.abspath(a.file))
        pairs = [(o, n) for o, n in find_renames(folder, a.from_suffix, a.to_suffix, a.extension)
                 if os.path.basename(o) == name and os.path.dirname(o) == folder]
        sources = [("", pairs)]
    else:
        sources = [(root, find_renames(root, a.from_suffix, a.to_suffix, a.extension)) for root in roots]
    for _, found in sources:
        for old, new in found:
            if os.path.exists(new):
                print(f"skip (target exists): {new}")
                skipped += 1
                continue
            print(f"{'would rename' if a.dry_run else 'rename'}: {old} -> {new}")
            if not a.dry_run:
                os.rename(old, new)
            renamed += 1
    print(f"done: {renamed} renamed, {skipped} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
