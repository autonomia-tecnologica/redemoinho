#!/usr/bin/env python3
"""Rip DVD titles to x265 MKV, from a disc copy (VIDEO_TS folder or mounted ISO).

Everything that changes per disc lives in config.json (next to this script):

    rip_dvd.py <disc>                          rip every job of that disc
    rip_dvd.py <disc> --only 3 --only 4        only those DVD titles
    rip_dvd.py --source DIR --out DIR --title 1 --file "Show.mkv" --name "Artist - Show"
    rip_dvd.py --list                          discs known in config.json
    rip_dvd.py <disc> --dry-run                print the ffmpeg commands

Per dvd-rip/README.md the source is a COPY of the disc on the local disk,
never the optical drive. A job with `expected_seconds` is checked against the
output duration (min_duration_ratio) and retried up to `attempts` times.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "config.json"


def probe_streams(source, title):
    p = subprocess.run(["ffprobe", "-v", "error", "-f", "dvdvideo", "-title", str(title),
                        "-show_streams", "-of", "json", source], capture_output=True, text=True)
    try:
        return json.loads(p.stdout)["streams"]
    except (ValueError, KeyError):
        sys.exit(f"cannot read title {title} from {source}: {p.stderr.strip()[-300:] or 'no streams'}")


def duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float(p.stdout.strip())
    except ValueError:
        return 0.0


def build_command(source, title, dst, enc, name, artist, album, audio, subs):
    cmd = ["ffmpeg", "-hide_banner", "-v", "error", "-nostats", "-f", "dvdvideo",
           "-title", str(title), "-i", source, "-map", "0:v:0"]
    for index in audio + subs:
        cmd += ["-map", f"0:{index}"]
    cmd += ["-map_chapters", "0", "-vf", enc["deinterlace"],
            "-c:v", enc["video_codec"], "-preset", enc["preset"], "-crf", str(enc["crf"]),
            "-pix_fmt", enc["pix_fmt"], "-x265-params", "log-level=error",
            "-c:a", "copy", "-c:s", "copy", "-metadata", f"title={name}"]
    if artist:
        cmd += ["-metadata", f"artist={artist}"]
    if album:
        cmd += ["-metadata", f"album={album}"]
    return cmd + ["-y", str(dst)]


def rip_job(source, out, job, enc, artist, album, dry_run):
    dst = Path(out) / job.get("folder", "") / job["file"]
    expected = job.get("expected_seconds")
    for attempt in range(1, enc["attempts"] + 1):
        streams = probe_streams(source, job["title"])
        audio = [s["index"] for s in streams if s["codec_type"] == "audio"
                 and s["codec_name"] == enc["audio_codec_filter"]]
        subs = [s["index"] for s in streams if s["codec_type"] == "subtitle"]
        cmd = build_command(source, job["title"], dst, enc, job["name"], artist, album, audio, subs)
        if dry_run:
            print(" ".join(cmd))
            return True
        dst.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        result = subprocess.run(cmd, capture_output=True, text=True)
        seconds = duration(dst) if dst.exists() else 0.0
        ok = result.returncode == 0 and dst.exists() and (
            expected is None or seconds >= expected * enc["min_duration_ratio"])
        size = dst.stat().st_size / 1e6 if dst.exists() else 0
        print(f"title {job['title']} attempt {attempt}: {'ok' if ok else 'FAILED'} | "
              f"{seconds:.1f}s{f'/{expected:.1f}s' if expected else ''} | {size:.1f} MB | "
              f"{(time.time() - t0) / 60:.1f} min | audio={audio} subs={subs}", flush=True)
        if ok:
            return True
        if result.stderr.strip():
            print(result.stderr[-500:], flush=True)
        time.sleep(5)
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("disc", nargs="?", help="disc key in config.json")
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--list", action="store_true", help="list the discs in config.json")
    ap.add_argument("--source", help="VIDEO_TS folder or mounted ISO (overrides the config)")
    ap.add_argument("--out", help="output folder (overrides the config)")
    ap.add_argument("--only", type=int, action="append", help="rip only this DVD title (repeatable)")
    ap.add_argument("--title", type=int, help="ad-hoc job: DVD title")
    ap.add_argument("--file", help="ad-hoc job: output file name")
    ap.add_argument("--name", help="ad-hoc job: internal title (metadata)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8")) if args.config.exists() else {}
    enc = cfg.get("encode", {})
    if args.list:
        print("\n".join(cfg.get("discs", {})))
        return 0

    disc = cfg.get("discs", {}).get(args.disc, {}) if args.disc else {}
    if args.disc and not disc:
        sys.exit(f"unknown disc '{args.disc}'; known: {', '.join(cfg.get('discs', {})) or 'none'}")
    source, out = args.source or disc.get("source"), args.out or disc.get("out")
    if not source or not out:
        sys.exit("need a disc from config.json or --source and --out")
    jobs = disc.get("jobs", [])
    if args.title is not None:
        if not (args.file and args.name):
            sys.exit("--title needs --file and --name")
        jobs = [{"title": args.title, "folder": "", "file": args.file, "name": args.name}]
    if args.only:
        jobs = [j for j in jobs if j["title"] in args.only]
    if not jobs:
        sys.exit("no jobs to run")

    failed = [j["title"] for j in jobs
              if not rip_job(source, out, j, enc, disc.get("artist", ""), disc.get("album", ""), args.dry_run)]
    print("DONE" if not failed else f"FAILED titles: {failed}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
