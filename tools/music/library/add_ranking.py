#!/usr/bin/env python3
"""Adds the top of ranking.json (per decade) to biblioteca.json as audio-pending entries.

Each new song gets its folder under `/home/fulano/Músicas/Biblioteca/<Artist - Title>/` and an
entry in `biblioteca.json` with country, genre and ranking data. The audio comes next from
`tools/music/download-spotdl.py` (it downloads whatever has no audio yet).

Library standard: a song only enters with audio + cover + genre. Genre is set here; the cover
comes embedded from the download (`--separar-capas`); songs missing either are reported.

Usage:
    python3 add_ranking.py                 # dry run: counts, per decade
    python3 add_ranking.py --per-decade 500 --apply
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from genres import LIBRARY_JSON, RANKING_JSON, classify  # noqa: E402

LIBRARY_ROOT = Path("/home/fulano/Músicas/Biblioteca")
BUCKET = "topo do ranking"


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\(.*?\)|\[.*?\]", "", text)
    text = re.sub(r"\b(feat|ft|featuring|with)\b.*$", "", text)
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    return text[4:] if text.startswith("the ") else text


def safe_name(name: str) -> str:
    name = re.sub(r"[/\\:*?\"<>|]+", "-", name)
    name = re.sub(r"[\x00-\x1f]", "", name)
    return name.strip().strip(".").strip()


def new_entry(song: dict, genre: str) -> dict:
    artist, title = song["artist"].strip(), song["title"].strip()
    mb = song.get("mb") or {}
    country = song.get("country") or ""
    return {
        "pasta": safe_name(f"{artist} - {title}"),
        "artista": artist,
        "titulo": title,
        "ano": song.get("year"),
        "pais": country,
        "paises": song.get("countries") or ([country] if country else []),
        "lado": song.get("side") or "",
        "genero": genre,
        "idioma": "Português" if country == "BR" else "",
        "origem_ultrastar": "",
        "ranking": {
            "no_mml": True, "fora_do_mml": False, "bucket": BUCKET,
            "decada": f"Anos {song['decade']}", "rank": song["rank"],
            "decada_rank": song["decade_rank"], "curada": bool(song.get("curated")),
            "score": song.get("score"), "match": "ranking",
            "mb_release_group": mb.get("release_group"), "mb_recording": mb.get("recording"),
        },
        "karaoke": {"existe": False},
        "capa": {"existe": False, "arquivo": "", "fonte": "", "url": ""},
        "ultrastar": {"existe": False, "arquivo": "", "linhas": 0},
        "letra": {"existe": False, "arquivo": "", "formato": "", "sincronizada": False,
                  "origem": None},
        "audio_original": {"existe": False, "arquivo": "", "formato": "",
                           "nota": "ainda não baixado"},
        "cdg": {"existe": False, "arquivo": ""},
        "faixas": {k: {"existe": False, "arquivo": "", "origem": None, "gravacao_original": None}
                   for k in ("completo", "instrumental", "vocals")},
        "completude": {"completa": False, "faltando": ["audio", "capa_alta", "ultrastar", "letra"]},
        "links": {},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-decade", type=int, default=500)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    data = json.loads(LIBRARY_JSON.read_text(encoding="utf-8"))
    musicas = data["musicas"]
    have_rec = {m["ranking"].get("mb_recording") for m in musicas} - {None, ""}
    have_name = {(norm(m["artista"]), norm(m["titulo"])) for m in musicas}
    have_folder = {m["pasta"].lower() for m in musicas}

    songs = json.loads(RANKING_JSON.read_text(encoding="utf-8"))["songs"]
    top = sorted((s for s in songs if (s.get("decade_rank") or 10**9) <= args.per_decade),
                 key=lambda s: (s["decade"], s["decade_rank"]))
    added: collections.Counter[int] = collections.Counter()
    genres: collections.Counter[str] = collections.Counter()
    entries = []
    for s in top:
        rec = (s.get("mb") or {}).get("recording")
        key = (norm(s["artist"]), norm(s["title"]))
        if (rec and rec in have_rec) or key in have_name:
            continue
        genre = classify((s.get("mb") or {}).get("tags"), s.get("country") or "", "",
                         s.get("country") == "BR")
        entry = new_entry(s, genre)
        if entry["pasta"].lower() in have_folder:
            continue
        have_folder.add(entry["pasta"].lower())
        have_name.add(key)
        entries.append(entry)
        added[s["decade"]] += 1
        genres[genre] += 1

    print(f"top {args.per_decade}/decade: {len(top)}; new: {len(entries)}")
    for decade in sorted(added):
        print(f"  {decade}: {added[decade]}")
    for genre, n in genres.most_common():
        print(f"  {n:5d}  {genre}")
    if not args.apply:
        print("dry run (use --apply)")
        return

    for entry in entries:
        (LIBRARY_ROOT / entry["pasta"]).mkdir(parents=True, exist_ok=True)
    musicas.extend(entries)
    data["total"] = len(musicas)
    tmp = LIBRARY_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(LIBRARY_JSON)
    print(f"applied: {len(entries)} entries and folders created")


if __name__ == "__main__":
    main()
