#!/usr/bin/env python3
"""Extract only the manifest songs from a downloaded Rigmar volume.

The manifest is `rigmar-ranking.tsv` (made by cross_rigmar.py): the songs of
the complete ranking that exist in the collection. This script never extracts
the collection wholesale -- a file enters only when its artist+title matches a
manifest key with the product's own matcher.

    python3 -I extract_rigmar.py --list-only ARQUIVO.7z
    python3 -I extract_rigmar.py --out /home/fulano/.../rigmar-cdg ARQUIVO.7z
    python3 -I extract_rigmar.py --out DIR --cdg-only ARQUIVO.rar

An archive.org `fileN.7z` contains `.rar` parts; they are unpacked first into
`--work` (default: next to --out). A `.rar` volume is used directly. `7z` must
be able to read RAR5 (checked with `7z i`); `unrar` is not installed.

WARNING: untested against a real part12/part13 until the download arrives.
Run --list-only first and compare the "found" count with the manifest.
"""
from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_MANIFEST = Path("/home/fulano/Músicas/Dados/biblioteca/rigmar-ranking.tsv")
DEFAULT_USC_DIR = Path.home() / "Codes/ultrastar-chart-generator"
AUDIO_EXTS = {".mp3", ".mp2", ".flac", ".wav", ".m4a", ".ogg"}


def load_matcher(usc_dir: Path):
    sys.path.insert(0, str(usc_dir))
    from src.batch.locate import split_song_name, strip_label  # noqa: E402
    from src.batch.songlist import match_key  # noqa: E402
    return split_song_name, strip_label, match_key


def manifest_keys(path: Path, strip_label, key):
    """Unique artist+title keys of the manifest songs available in Rigmar."""
    keys = set()
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if "rigmar" not in row["sources"].split(","):
                continue
            artist, title = row["rigmar_artist"], row["rigmar_title"]
            if not artist or not title:
                continue
            keys.add(key(artist, strip_label(title)))
    return keys


def seven_zip(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["7z", *map(str, args)], capture_output=True,
                          text=True, errors="replace")


def archive_entries(path: Path):
    """Names inside a 7z/RAR, in archive order (7z -slt).

    A middle volume of a multi-volume RAR exits non-zero because the first
    file continues from a missing earlier volume, but the later files are
    listed fine. This is expected when starting at part12.
    """
    proc = seven_zip("l", "-slt", "-ba", path)
    names = [line[7:].strip() for line in proc.stdout.splitlines()
             if line.startswith("Path = ")]
    if not names and proc.returncode != 0:
        raise RuntimeError(f"7z cannot list {path}:\n{proc.stderr or proc.stdout}")
    if proc.returncode != 0:
        print(f"[WARN] {path.name}: partial listing (first file continues "
              f"from a missing volume)", file=sys.stderr)
    return names


def is_rar(name: str) -> bool:
    return name.lower().endswith(".rar")


def unpack_containers(archives, work: Path):
    """Turn fileN.7z containers into the .rar volumes inside them."""
    volumes = []
    for archive in archives:
        archive = Path(archive)
        if archive.suffix.lower() == ".rar":
            volumes.append(archive)
            continue
        entries = archive_entries(archive)
        rars = [n for n in entries if is_rar(n)]
        if not rars:
            print(f"[WARN] {archive.name}: no .rar inside, treating as volume",
                  file=sys.stderr)
            volumes.append(archive)
            continue
        dest = work / archive.stem
        dest.mkdir(parents=True, exist_ok=True)
        print(f"unpacking {archive.name} -> {dest}", file=sys.stderr)
        proc = seven_zip("x", "-y", f"-o{dest}", archive, *rars)
        if proc.returncode != 0:
            raise RuntimeError(f"7z cannot unpack {archive}:\n"
                               f"{proc.stderr or proc.stdout}")
        volumes.extend(dest / r for r in rars)
    return volumes


def select(entries, keys, split_song_name, strip_label, key, with_audio: bool):
    """Archive paths whose artist+title is in the manifest."""
    wanted = []
    for name in entries:
        suffix = Path(name).suffix.lower()
        if suffix != ".cdg" and not (with_audio and suffix in AUDIO_EXTS):
            continue
        artist, title = split_song_name(name)
        if not artist or not title:
            continue
        if key(artist, strip_label(title)) in keys:
            wanted.append(name)
    return wanted


def extract(volume: Path, names, out: Path) -> None:
    if not names:
        return
    out.mkdir(parents=True, exist_ok=True)
    listing = out / f".lista-{volume.name}.txt"
    listing.write_text("\n".join(names) + "\n", encoding="utf-8")
    print(f"extracting {len(names)} files from {volume.name}", file=sys.stderr)
    proc = seven_zip("x", "-y", f"-o{out}", volume, f"@{listing}")
    extracted = sum(1 for name in names if (out / name).exists())
    listing.unlink(missing_ok=True)
    if proc.returncode != 0:
        # Expected at the volume boundary: one file continues from a missing
        # earlier volume. The rest is extracted fine.
        if not extracted:
            raise RuntimeError(f"7z cannot extract {volume}:\n"
                               f"{proc.stderr or proc.stdout}")
        print(f"[WARN] {volume.name}: {extracted}/{len(names)} extracted; "
              f"the rest is the boundary file", file=sys.stderr)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path,
                        help="downloaded fileN.7z or partNN.rar")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--usc-dir", type=Path, default=DEFAULT_USC_DIR)
    parser.add_argument("--out", type=Path, default=None,
                        help="folder for the selected files")
    parser.add_argument("--work", type=Path, default=None,
                        help="where fileN.7z is unpacked (default: OUT/.work)")
    parser.add_argument("--cdg-only", action="store_true",
                        help="do not extract the paired audio")
    parser.add_argument("--list-only", action="store_true",
                        help="only count the matches, extract nothing")
    args = parser.parse_args(argv)

    split_song_name, strip_label, match_key = load_matcher(args.usc_dir)

    def key(artist: str, title: str) -> str:
        return f"{match_key(artist)}|{match_key(title)}"

    keys = manifest_keys(args.manifest, strip_label, key)
    print(f"manifest: {len(keys)} unique Rigmar keys", file=sys.stderr)
    out = args.out or Path("rigmar-cdg")
    work = args.work or out / ".work"

    found = set()
    for archive in args.archives:
        if archive.suffix.lower() == ".rar":
            volumes = [archive]
        else:
            volumes = unpack_containers([archive], work)
        for volume in volumes:
            entries = archive_entries(volume)
            names = select(entries, keys, split_song_name, strip_label, key,
                           not args.cdg_only)
            cds = [n for n in names if n.lower().endswith(".cdg")]
            found.update(Path(n).stem for n in cds)
            print(f"{volume.name}: {len(cds)} CDG, {len(names) - len(cds)} audio",
                  file=sys.stderr)
            if not args.list_only:
                pending = [n for n in names if not (out / n).exists()]
                extract(volume, pending, out)
    print(f"found {len(found)} CDG for {len(keys)} unique manifest songs",
          file=sys.stderr)
    if len(found) < len(keys):
        print("[WARN] missing songs are in other volumes (or failed to match)",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
