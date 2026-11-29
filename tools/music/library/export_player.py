#!/usr/bin/env python3
"""Exports the library to a folder/pendrive for the car player (Musicolet on the Aikon Core G2).

Standard: a song only goes out with audio + cover + genre (`Biblioteca/Música/README.md`).
Layout of the destination:

    <dest>/Músicas/<Genre>/<Artist - Title>.opus   (genre tag written, cover embedded)
    <dest>/Playlists/<Genre>.m3u8                   (relative paths, one per genre)

Audio is copied with `ffmpeg -c copy` (no re-encode); the originals are never touched.
Re-running skips files already there.

Needs mutagen: run with ~/.local/share/music-venv/bin/python (uv venv + uv pip install mutagen).

Usage:
    ~/.local/share/music-venv/bin/python export_player.py --dest /run/media/desktop/PENDRIVE            # dry run
    ~/.local/share/music-venv/bin/python export_player.py --dest /run/media/desktop/PENDRIVE --apply
    ~/.local/share/music-venv/bin/python export_player.py --dest ... --max-gb 22 --apply              # stop at the card size
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutagen.oggopus import OggOpus  # noqa: E402  (needs ~/.local/share/music-venv)
from genres import GENRES, LIBRARY_JSON, RANKING_JSON, classify  # noqa: E402

LIBRARY_ROOT = Path("/home/fulano/Músicas/Biblioteca")


def has_cover(path: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=codec_type",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return "video" in out


def genre_of(entry: dict, tags_by_recording: dict) -> str:
    ranking = entry.get("ranking") or {}
    if ranking.get("bucket") == "topo do ranking":
        return entry["genero"]
    tags = tags_by_recording.get(ranking.get("mb_recording") or "")
    return classify(tags, entry.get("pais") or "", entry.get("genero") or "",
                    entry.get("idioma") == "Português")


def safe(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", text).strip().strip(".")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--max-gb", type=float, default=0)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    tags_by_rec = {}
    for s in json.loads(RANKING_JSON.read_text(encoding="utf-8"))["songs"]:
        mb = s.get("mb") or {}
        if mb.get("recording"):
            tags_by_rec[mb["recording"]] = mb.get("tags")
    entries = json.loads(LIBRARY_JSON.read_text(encoding="utf-8"))["musicas"]

    ready, missing = [], collections.defaultdict(list)
    for m in entries:
        audio = LIBRARY_ROOT / m["pasta"] / f"{m['pasta']}.opus"
        if not audio.exists():
            continue  # not downloaded yet: not a library song, not worth reporting
        if not has_cover(audio):
            missing["cover"].append(m["pasta"])
            continue
        genre = genre_of(m, tags_by_rec)
        if genre not in GENRES:
            missing["genre"].append(m["pasta"])
            continue
        ready.append((m, audio, genre))
        if args.limit and len(ready) >= args.limit:
            break

    total = sum(a.stat().st_size for _, a, _ in ready)
    print(f"ready: {len(ready)} songs, {total / 1e9:.1f} GB")
    for key, names in missing.items():
        print(f"missing {key}: {len(names)}")
    by_genre = collections.Counter(g for _, _, g in ready)
    for genre in GENRES:
        print(f"  {by_genre[genre]:5d}  {genre}")
    if not args.apply:
        print("dry run (use --apply)")
        return

    music, playlists = args.dest / "Músicas", args.dest / "Playlists"
    playlists.mkdir(parents=True, exist_ok=True)
    lines: dict[str, list[str]] = collections.defaultdict(list)
    used = 0
    for m, audio, genre in ready:
        if args.max_gb and used + audio.stat().st_size > args.max_gb * 1e9:
            print(f"stopped at {args.max_gb} GB")
            break
        folder = music / safe(genre)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{safe(m['pasta'])}.opus"
        if not target.exists():
            tmp = target.with_suffix(".tmp.opus")
            try:
                shutil.copyfile(audio, tmp)
                tagged = OggOpus(tmp)
                tagged["genre"] = [genre]
                tagged.save()  # the embedded cover (METADATA_BLOCK_PICTURE) is kept
                tmp.replace(target)
            except Exception as exc:  # noqa: BLE001
                print(f"error {m['pasta']}: {exc}")
                tmp.unlink(missing_ok=True)
                continue
        used += target.stat().st_size
        lines[genre].append(f"../Músicas/{safe(genre)}/{target.name}")
    for genre, paths in lines.items():
        (playlists / f"{safe(genre)}.m3u8").write_text(
            "#EXTM3U\n" + "\n".join(sorted(paths)) + "\n", encoding="utf-8")
    print(f"exported: {sum(len(v) for v in lines.values())} songs, {used / 1e9:.1f} GB")


if __name__ == "__main__":
    main()
