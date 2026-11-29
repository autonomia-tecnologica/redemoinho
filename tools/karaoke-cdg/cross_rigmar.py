#!/usr/bin/env python3
"""Cross the complete mml ranking with the Rigmar collection (and the
per-song archive.org items), writing the manifest of songs to fetch.

The rule is strict: a song enters only when artist + title match the ranking
after accent/case/punctuation folding. A Rigmar file whose title does not
match is NOT included; the collection is never imported wholesale.

    python3 -I cross_rigmar.py                 # writes Dados/biblioteca/rigmar-ranking.tsv
    python3 -I cross_rigmar.py --curated-only # only songs marked `curated`
    python3 -I cross_rigmar.py --out /tmp/x.tsv

Inputs (in Biblioteca/Música/Karaokê/, see README.md for provenance):
  Karaokê/rar-contents-list.txt -- real inventory of the 13 RAR volumes (the
                                 source of truth: 87.855 .cdg files)
  Karaokê/rigmar_raw.csv        -- Rigmar "Raw CSV.csv" (song book; lists 242
                                 ranking songs that have no file in the RAR)
  Karaokê/ia/*.json             -- archive.org metadata for the per-song items

The RAR inventory is preferred: a song is included only when a real `.cdg`
exists. The `.mp3`/`.mp2`/`.cdg` names are the ones the extractor will see.

The matcher is the product's own (`~/Codes/ultrastar-chart-generator`), the same
one the converter uses, so the manifest and the CDG reader agree on keys.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = Path.home() / "Codes/home/Biblioteca/Música/Biblioteca"
INPUT_DIR = Path.home() / "Codes/home/Biblioteca/Música/Karaokê"
DEFAULT_OUT = Path("/home/fulano/Músicas/Dados/biblioteca/rigmar-ranking.tsv")
DEFAULT_USC_DIR = Path.home() / "Codes/ultrastar-chart-generator"

ITEMS = {
    "hm": "modern.json",
    "sunfly": "sunfly.json",
    "mp3cdg": "mp3cdg.json",
}

COLUMNS = [
    "decade", "rank", "side", "curated", "artist", "title", "year",
    "sources", "rigmar_artist", "rigmar_title", "rigmar_file",
    "rigmar_variants", "item_file",
]

# 7-Zip listing line: date time attr size compressed name
_RAR_LINE = re.compile(
    r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \S+\s+(\d+)\s+(\d+)\s+(.*)$")


def load_matcher(usc_dir: Path):
    """Import split_song_name/strip_label/match_key from the product."""
    sys.path.insert(0, str(usc_dir))
    from src.batch.locate import split_song_name, strip_label  # noqa: E402
    from src.batch.songlist import match_key  # noqa: E402
    return split_song_name, strip_label, match_key


def ranking_songs(data_dir: Path):
    """Every song of every decade ranking (the library's ranking.json), with its curation flag."""
    path = data_dir / "ranking.json"
    if not path.exists():
        raise SystemExit(f"no ranking.json in {data_dir}")
    for song in json.loads(path.read_text(encoding="utf-8")).get("songs", []):
        yield {
            "decade": str(song.get("decade")),
            "rank": song.get("rank"),
            "side": song.get("side"),
            "curated": bool(song.get("curated")),
            "artist": song.get("artist") or "",
            "title": song.get("title") or "",
            "year": song.get("year"),
        }


def rigmar_index(path: Path, split_song_name, strip_label, key):
    """key -> list of (artist, raw title, exact file) from the RAR inventory
    (preferred) or, failing that, the CSV song book."""
    index = {}
    if path.suffix.lower() == ".txt":
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = _RAR_LINE.match(line)
            if not match:
                continue
            name = match.group(3)
            if not name.lower().endswith(".cdg"):
                continue
            artist, title = split_song_name(name)
            if not artist or not title:
                continue
            index.setdefault(key(artist, strip_label(title)), []).append(
                (artist, title, name))
        return index
    raw = path.read_bytes().decode("cp1252")
    for row in csv.reader(raw.splitlines()):
        if len(row) < 2 or not row[0].strip() or not row[1].strip():
            continue
        artist, title = row[0].strip(), row[1].strip()
        index.setdefault(key(artist, strip_label(title)), []).append(
            (artist, title, f"{artist} - {title}.cdg"))
    return index


def item_index(ia_dir: Path, split_song_name, strip_label, key):
    """tag -> key -> (exact archive path, size)."""
    indexes = {}
    for tag, name in ITEMS.items():
        path = ia_dir / name
        if not path.exists():
            print(f"[WARNING] missing {path}", file=sys.stderr)
            continue
        found = {}
        for entry in json.loads(path.read_text(encoding="utf-8")).get("files", []):
            path = entry.get("name", "")
            if not path.lower().endswith(".cdg"):
                continue
            artist, title = split_song_name(path)
            if not artist or not title:
                continue
            found.setdefault(key(artist, strip_label(title)),
                             (path, int(entry.get("size") or 0)))
        indexes[tag] = found
    return indexes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--rigmar", type=Path,
                        default=INPUT_DIR / "rar-contents-list.txt",
                        help="RAR inventory (preferred) or the CSV song book")
    parser.add_argument("--rigmar-csv", type=Path,
                        default=INPUT_DIR / "rigmar_raw.csv",
                        help="CSV used when --rigmar is missing")
    parser.add_argument("--ia-dir", type=Path,
                        default=INPUT_DIR / "ia")
    parser.add_argument("--usc-dir", type=Path,
                        default=Path(os.environ.get("USC_DIR", DEFAULT_USC_DIR)))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--curated-only", action="store_true")
    args = parser.parse_args(argv)
    out = args.out or DEFAULT_OUT

    split_song_name, strip_label, match_key = load_matcher(args.usc_dir)

    def key(artist: str, title: str) -> str:
        return f"{match_key(artist)}|{match_key(title)}"

    source = args.rigmar if args.rigmar.exists() else args.rigmar_csv
    print(f"rigmar source: {source}", file=sys.stderr)
    rigmar = rigmar_index(source, split_song_name, strip_label, key)
    items = item_index(args.ia_dir, split_song_name, strip_label, key)

    rows, total, curated_total = [], 0, 0
    hits, hits_curated = {}, {}

    for song in ranking_songs(args.data_dir):
        if args.curated_only and not song["curated"]:
            continue
        total += 1
        curated_total += song["curated"]
        k = key(song["artist"], song["title"])
        sources, variants, item_file = [], [], ""
        if k in rigmar:
            sources.append("rigmar")
            variants = sorted(rigmar[k])
        for tag, found in items.items():
            if k in found:
                sources.append(tag)
                item_file = item_file or found[k][0]
        if not sources:
            continue
        rows.append({
            **song,
            "sources": ",".join(sources),
            "rigmar_artist": variants[0][0] if variants else "",
            "rigmar_title": variants[0][1] if variants else "",
            "rigmar_file": variants[0][2] if variants else "",
            "rigmar_variants": len(variants),
            "item_file": item_file,
        })
        for source in sources:
            hits[source] = hits.get(source, 0) + 1
            if song["curated"]:
                hits_curated[source] = hits_curated.get(source, 0) + 1

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    print(f"ranking: {total} songs ({curated_total} curated)")
    for source in ["rigmar", *ITEMS]:
        print(f"  {source}: {hits.get(source, 0)} "
              f"({hits_curated.get(source, 0)} curated)")
    print(f"manifest: {len(rows)} songs "
          f"({sum(r['curated'] for r in rows)} curated) -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
