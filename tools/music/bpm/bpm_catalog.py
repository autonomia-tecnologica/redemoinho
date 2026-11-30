#!/usr/bin/env python3
"""Catálogo de BPM por faixa: pré-filtro no Deezer e medição local por segmento.

O Deezer dá um BPM médio por faixa (`bpm`), que esconde trechos lentos. A
medição que vale é local: cada segmento de 30 s recebe o BPM de grade (o mesmo
número da coluna `grid` do `bpm_scan.py`), e a régua olha a variação dentro da
faixa. Tudo o que muda por caso mora em `config.json`.

    bpm_catalog.py search [--artist NOME ...]   top do Deezer por artista (candidatas)
    bpm_catalog.py scan [--prune-bad]           baixa com spotdl e mede as candidatas
    bpm_catalog.py report                       conta as faixas por grade
    bpm_catalog.py playlist --minutes 60 --grades great,good [--order rank|bpm] [--dry-run]
    bpm_catalog.py mix --minutes 60 --grades great,good [--overlap-bars N] [--dry-run]

Em todo comando o seed do Deezer é importado uma vez (só acrescenta o que falta)
e áudio já baixado que ainda não foi medido é medido, sem baixar nada.
"""
import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import mixer

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
DEEZER_API = "https://api.deezer.com"
GRADES = ("great", "good", "ok", "bad")
USER_AGENT = "bpm-catalog/1.0"
DEEZER_QUOTA_CODE = 4


# --- config and paths -----------------------------------------------------------

def load_config(path=CONFIG_PATH):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    base = Path(path).resolve().parent
    for key in ("catalog", "pace_path"):
        cfg[key] = resolve_path(base, cfg[key])
    for key in ("seed", "audio_dir"):
        cfg[key] = resolve_path(base, cfg[key])
    for key in ("output_dir", "work_dir"):
        cfg["mix"][key] = resolve_path(base, cfg["mix"][key])
    return cfg


def resolve_path(base, value):
    p = Path(value).expanduser()
    return p if p.is_absolute() else (base / p).resolve()


# --- names and keys -------------------------------------------------------------

def norm(text):
    """Lowercase ASCII letters and digits only: the comparison key for names."""
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


_VARIANT = re.compile(r"\s*[\(\[][^\)\]]*\b(live|remix)\b[^\)\]]*[\)\]]", re.IGNORECASE)


def strip_variant(title):
    """Drop '(Live ...)' and '(... Remix)' suffixes: they count as the same track."""
    return _VARIANT.sub("", title).strip()


def track_key(artist, title):
    """Dedupe key: artist + title without live/remix suffixes."""
    return f"{norm(artist)}|{norm(strip_variant(title))}"


# --- the grade rule (pure) --------------------------------------------------------

def grade_track(grids, *, tolerance, target_min, target_max, thresholds):
    """Grade a track from the per-segment grid BPMs (None = segment without beats).

    M is the median of the measured grids. The share is the fraction of ALL
    segments with |grid - M| <= tolerance (a segment with no grid counts as miss).
    A median outside [target_min, target_max] is bad whatever the share is.
    """
    total = len(grids)
    vals = [g for g in grids if g is not None]
    if not vals or total == 0:
        return {"median": None, "in_range_share": 0.0, "grade": "bad"}
    m = statistics.median(vals)
    share = sum(1 for g in vals if abs(g - m) <= tolerance) / total
    if not (target_min <= m <= target_max):
        grade = "bad"
    elif share >= thresholds["great"]:
        grade = "great"
    elif share >= thresholds["good"]:
        grade = "good"
    elif share >= thresholds["ok"]:
        grade = "ok"
    else:
        grade = "bad"
    return {"median": round(m, 2), "in_range_share": round(share, 4), "grade": grade}


def grade_from_cfg(grids, cfg):
    return grade_track(grids, tolerance=cfg["tolerance_bpm"], target_min=cfg["target_min"],
                       target_max=cfg["target_max"], thresholds=cfg["thresholds"])


def segment_grids(beats, duration, segment_s):
    """Per-segment grid BPM, same rule as `bpm_scan.py` (segments with < 3 beats: None)."""
    beats = [float(b) for b in beats]
    out = []
    for k in range(math.ceil(duration / segment_s)):
        a = k * segment_s
        b = min(duration, a + segment_s)
        sel = [t for t in beats if a <= t < b]
        if len(sel) < 3:
            out.append({"start": a, "grid": None})
            continue
        iv = [y - x for x, y in zip(sel, sel[1:])]
        out.append({"start": a, "grid": round(60.0 / statistics.median(iv), 2)})
    return out


# --- catalog file -------------------------------------------------------------------

def load_catalog(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_catalog(path, catalog):
    """Atomic rewrite: a temporary file in the same folder, then os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_entry(deezer_id, *, artist, title, genre=None, album=None, isrc=None, deezer_bpm=None,
              rank=None, duration_s=None):
    return {
        "artist": artist, "title": title, "genre": genre, "album": album, "isrc": isrc,
        "deezer_bpm": deezer_bpm if deezer_bpm else None,
        "rank": rank, "duration_s": duration_s,
        "status": "candidate", "grade": None, "median": None, "in_range_share": None,
        "segments": None, "audio_file": None, "scanned_at": None, "attempts": 0,
        "reason": None,
    }


def add_candidates(catalog, tracks):
    """Add tracks ({id, artist, title, ...}) unless their id or key is already there.

    Within `tracks`, the most popular (highest rank) wins a duplicate key.
    Returns how many were added.
    """
    keys = {track_key(e["artist"], e["title"]) for e in catalog.values()}
    added = 0
    for t in sorted(tracks, key=lambda t: -(t.get("rank") or 0)):
        tid = str(t["id"])
        key = track_key(t["artist"], t["title"])
        if tid in catalog or key in keys:
            continue
        catalog[tid] = new_entry(tid, artist=t["artist"], title=t["title"],
                                 genre=t.get("genre"), album=t.get("album"), isrc=t.get("isrc"),
                                 deezer_bpm=t.get("deezer_bpm"), rank=t.get("rank"),
                                 duration_s=t.get("duration_s"))
        keys.add(key)
        added += 1
    return added


def migrate_genre(catalog, genre):
    """Entries without a genre get the migration genre (config `migration_genre`). Returns how many."""
    changed = 0
    for e in catalog.values():
        if not e.get("genre"):
            e["genre"] = genre
            changed += 1
    return changed


def genre_filter(entries, genre):
    """The entries of one genre, or all of them when genre is None."""
    return [e for e in entries if genre is None or e.get("genre") == genre]


def import_seed(catalog, seed_path):
    if not seed_path.exists():
        return 0
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    tracks = [{"id": k, "artist": v["artist"], "title": v["title"], "album": v.get("album"),
               "isrc": v.get("isrc"), "deezer_bpm": v.get("bpm"), "rank": v.get("rank"),
               "duration_s": v.get("dur")} for k, v in seed.items()]
    return add_candidates(catalog, tracks)


# --- local audio -------------------------------------------------------------------

def local_index(audio_dir):
    """norm(stem) -> path, for every audio file in audio_dir."""
    if not audio_dir.exists():
        return {}
    return {norm(p.stem): p for p in audio_dir.iterdir() if p.is_file()}


def find_local(entry, index):
    return index.get(norm(f"{entry['artist']} {entry['title']}"))


def attach_local(catalog, audio_dir):
    """Point ungraded entries at audio already on disk (no download)."""
    index = local_index(audio_dir)
    for e in catalog.values():
        if e.get("grade") or e.get("audio_file"):
            continue
        path = find_local(e, index)
        if path is not None:
            e["audio_file"] = str(path)


# --- measurement ---------------------------------------------------------------------

def load_pace(path):
    spec = importlib.util.spec_from_file_location("pace", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def measure_file(path, pace, cfg):
    """Segments of the whole file, read the way `bpm_scan.py` reads them."""
    duration = probe_duration(path)
    raw = pace.decode_mono(path, 0.0, duration)
    click = pace.bandpass_fft(raw, lo=pace.CLICK_LO, hi=pace.CLICK_HI, soft=100.0)
    del raw
    beats = pace.detect_beats(click)
    del click
    return segment_grids(beats, duration, cfg["segment_s"])


def measure_entry(entry, segments, cfg):
    grids = [s["grid"] for s in segments]
    entry.update(grade_from_cfg(grids, cfg))
    entry["segments"] = segments
    entry["status"] = "scanned"
    entry["scanned_at"] = now_iso()


def regrade(catalog, cfg):
    """Recompute grade from the stored segments with the current config. No audio read."""
    for e in catalog.values():
        if e.get("segments"):
            e.update(grade_from_cfg([s["grid"] for s in e["segments"]], cfg))


def window_cfg(cfg, target_min=None, target_max=None):
    """A copy of cfg with the request's target window (None keeps the config's)."""
    out = dict(cfg)
    if target_min is not None:
        out["target_min"] = target_min
    if target_max is not None:
        out["target_max"] = target_max
    if out["target_min"] > out["target_max"]:
        raise SystemExit(f"janela alvo vazia: {out['target_min']} > {out['target_max']}")
    return out


def measure_pending(catalog, cfg, measure):
    """Measure every entry that has audio on disk and no grade yet. Returns count."""
    done = 0
    for e in catalog.values():
        if e.get("grade") or not e.get("audio_file"):
            continue
        path = Path(e["audio_file"])
        if not path.exists():
            e["audio_file"] = None
            continue
        try:
            segments = measure(path)
        except Exception as exc:  # a broken file must not block every command
            print(f"medição falhou em {path.name}: {exc}", file=sys.stderr)
            continue
        measure_entry(e, segments, cfg)
        done += 1
    return done


# --- Deezer ---------------------------------------------------------------------------

def deezer_json(endpoint, params, cfg, opener=None, sleep=time.sleep, retries=5):
    """GET on the Deezer API. Quota error (code 4) waits and retries; others raise."""
    opener = opener or _http_json
    query = urllib.parse.urlencode(params)
    url = f"{DEEZER_API}/{endpoint}" + (f"?{query}" if query else "")
    for attempt in range(retries + 1):
        sleep(cfg["deezer_interval_s"])
        data = opener(url)
        err = data.get("error") if isinstance(data, dict) else None
        if not err:
            return data
        if err.get("code") == DEEZER_QUOTA_CODE and attempt < retries:
            sleep(5.0 * (attempt + 1))
            continue
        raise RuntimeError(f"Deezer {endpoint}: {err}")
    raise RuntimeError(f"Deezer {endpoint}: sem resposta")


def _http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def artist_top_tracks(name, cfg, opener=None, sleep=time.sleep):
    """Top 100 of the artist with the exact name (normalized), BPM from /track/{id}."""
    found = deezer_json("search/artist", {"q": name, "limit": 10}, cfg, opener, sleep)
    artist = next((a for a in found.get("data", []) if norm(a["name"]) == norm(name)), None)
    if artist is None:
        raise RuntimeError(f"Deezer: nenhum artista com o nome exato '{name}'")
    top = deezer_json(f"artist/{artist['id']}/top", {"limit": 100}, cfg, opener, sleep)
    # Dedupe before the per-track call, so each variant costs no request.
    pool = {}
    for t in top.get("data", []):
        key = track_key(name, t["title"])
        if key not in pool or (t.get("rank") or 0) > (pool[key].get("rank") or 0):
            pool[key] = t
    tracks = []
    for t in pool.values():
        detail = deezer_json(f"track/{t['id']}", {}, cfg, opener, sleep)
        tracks.append({"id": detail["id"], "artist": name,
                       "title": detail.get("title", t["title"]),
                       "album": (detail.get("album") or {}).get("title"),
                       "isrc": detail.get("isrc"), "deezer_bpm": detail.get("bpm"),
                       "rank": detail.get("rank"), "duration_s": detail.get("duration")})
    return tracks


# --- download and scan -----------------------------------------------------------------

DURATION_TOLERANCE_S = 15.0


def check_download(entry, stem, duration):
    """Does the file spotdl wrote belong to the requested track? None if yes, else the reason.

    Accepts when the normalized file name is artist + title, or when the duration
    is within DURATION_TOLERANCE_S of the Deezer duration.
    """
    if norm(stem) == norm(f"{entry['artist']} {entry['title']}"):
        return None
    want = entry.get("duration_s")
    if duration is not None and want and abs(duration - want) <= DURATION_TOLERANCE_S:
        return None
    return (f"arquivo '{stem}' ({duration:.0f} s) não bate com a faixa pedida "
            f"({entry['artist']} - {entry['title']}, {want} s)"
            if duration is not None else f"arquivo '{stem}' sem duração legível")


def spotdl_download(entry, cfg):
    """Download one track with spotdl into audio_dir. Returns the path, or None with entry['reason'] set.

    Only files spotdl created in this run count. The result is checked against
    the requested track (name, then duration); a mismatch is deleted.
    """
    binary = shutil.which(cfg["spotdl"]) or cfg["spotdl"]
    cfg["audio_dir"].mkdir(parents=True, exist_ok=True)
    before = set(cfg["audio_dir"].iterdir())
    out = str(cfg["audio_dir"] / "{artists} - {title}.{output-ext}")
    cmd = [binary, "download", f"{entry['artist']} - {entry['title']}",
           "--format", cfg["audio_format"], "--output", out, "--overwrite", "skip"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=cfg["download_timeout_s"])
    except subprocess.TimeoutExpired:
        entry["reason"] = "spotdl passou do tempo"
        return None
    if proc.returncode != 0:
        entry["reason"] = f"spotdl saiu com código {proc.returncode}"
        return None
    created = [p for p in cfg["audio_dir"].iterdir() if p.is_file() and p not in before]
    if len(created) != 1:
        entry["reason"] = f"spotdl gravou {len(created)} arquivos novos (esperado 1)"
        for p in created:
            p.unlink()
        return None
    path = created[0]
    try:
        duration = probe_duration(path)
    except (subprocess.CalledProcessError, ValueError):
        duration = None
    reason = check_download(entry, path.stem, duration)
    if reason:
        path.unlink()
        entry["reason"] = reason
        return None
    entry["reason"] = None
    return path


def scan(catalog, cfg, *, download, measure, prune_bad=False, on_change=None, genre=None):
    """Measure or download candidates in the Deezer window. Never redoes a graded track.

    `download(entry)` returns a path or None; `measure(path)` returns segments.
    `on_change()` runs after each track so an interrupted run keeps its progress.
    `genre` limits the run to the entries of that genre. Returns a dict of counters.
    """
    stats = {"measured": 0, "downloaded": 0, "failed": 0, "skipped": 0}
    order = sorted(genre_filter(catalog.values(), genre), key=lambda e: -(e.get("rank") or 0))
    for e in order:
        if e.get("grade"):
            stats["skipped"] += 1
            continue
        if e["status"] == "download_failed" and e["attempts"] >= cfg["max_retries"]:
            stats["skipped"] += 1
            continue
        bpm = e.get("deezer_bpm")
        if not bpm or not (cfg["deezer_min"] <= bpm <= cfg["deezer_max"]):
            continue
        path = Path(e["audio_file"]) if e.get("audio_file") else None
        if path is None or not path.exists():
            path = download(e)
            if path is None:
                e["attempts"] += 1
                e["status"] = "download_failed"
                e["reason"] = e.get("reason") or "download sem arquivo"
                stats["failed"] += 1
                if on_change:
                    on_change()
                continue
            e["audio_file"] = str(path)
            stats["downloaded"] += 1
        measure_entry(e, measure(path), cfg)
        stats["measured"] += 1
        if on_change:
            on_change()
    if prune_bad:
        prune({k: e for k, e in catalog.items() if genre is None or e.get("genre") == genre})
        if on_change:
            on_change()
    return stats


def prune(catalog):
    """Delete the audio of bad tracks. The entry stays, so it is never downloaded again."""
    removed = 0
    for e in catalog.values():
        if e.get("grade") == "bad" and e.get("audio_file"):
            path = Path(e["audio_file"])
            if path.exists():
                path.unlink()
            e["audio_file"] = None
            removed += 1
    return removed


# --- playlist (pure) ---------------------------------------------------------------------

def build_playlist(entries, *, grades, minutes, order, max_per_artist, max_jump, overlap_s=0.0):
    """Greedy pick by popularity inside the time window.

    The window is the FINAL length: with `overlap_s` (the crossfade of `mix`), every
    join after the first gives back one overlap. A track is taken if the final length
    still fits, its artist is under the cap and its median is within `max_jump` of the
    last one taken (in popularity order). With order "bpm" the picked tracks are then
    sorted by median. Returns (picked, final_length_s).
    """
    pool = [e for e in entries if e.get("grade") in grades and e.get("median") is not None
            and e.get("duration_s")]
    pool.sort(key=lambda e: -(e.get("rank") or 0))
    budget = minutes * 60.0
    picked, per_artist, raw, used = [], {}, 0.0, 0.0
    for e in pool:
        length = e["duration_s"]
        final = raw + length - len(picked) * overlap_s
        if final > budget:
            continue
        if per_artist.get(e["artist"], 0) >= max_per_artist:
            continue
        if picked and abs(e["median"] - picked[-1]["median"]) > max_jump:
            continue
        picked.append(e)
        per_artist[e["artist"]] = per_artist.get(e["artist"], 0) + 1
        raw += length
        used = final
    if order == "bpm":
        picked.sort(key=lambda e: e["median"])
    return picked, used


# --- commands ----------------------------------------------------------------------------

def open_catalog(cfg, measure, *, save=True, grade_cfg=None):
    """Load the catalog, import the seed, measure what is pending and save if anything changed.

    `grade_cfg` (a copy of cfg with a request's target window) regrades the entries
    in memory only, after the save: a request never changes the grades on disk.
    """
    catalog = load_catalog(cfg["catalog"])
    changed = import_seed(catalog, cfg["seed"]) > 0
    changed = migrate_genre(catalog, cfg["migration_genre"]) > 0 or changed
    before = {k: (v.get("audio_file"), v.get("grade")) for k, v in catalog.items()}
    attach_local(catalog, cfg["audio_dir"])
    measured = measure_pending(catalog, cfg, measure)
    before_grades = {k: v.get("grade") for k, v in catalog.items()}
    regrade(catalog, cfg)
    changed = changed or measured > 0 or before != {
        k: (v.get("audio_file"), v.get("grade")) for k, v in catalog.items()} or (
        before_grades != {k: v.get("grade") for k, v in catalog.items()})
    if save and changed:
        save_catalog(cfg["catalog"], catalog)
    if grade_cfg is not None:
        regrade(catalog, grade_cfg)
    return catalog


def search_plan(artists_by_genre, *, genre=None, names=None):
    """(genre, artist) pairs to search. Without names: the artists of `genre` (or of every genre).

    With names, each artist takes `genre` or, if none is given, the genre its name has in the config.
    """
    if names:
        pairs = []
        for name in names:
            g = genre or next((g for g, ns in artists_by_genre.items()
                               if any(norm(n) == norm(name) for n in ns)), None)
            if g is None:
                raise SystemExit(f"artista '{name}' não está em nenhum gênero do config; use --genre")
            pairs.append((g, name))
        return pairs
    if genre is not None:
        if genre not in artists_by_genre:
            raise SystemExit(f"gênero '{genre}' não está no config.json (artists)")
        return [(genre, n) for n in artists_by_genre[genre]]
    return [(g, n) for g, ns in artists_by_genre.items() for n in ns]


def cmd_search(args, cfg):
    pairs = search_plan(cfg["artists"], genre=args.genre, names=args.artist)
    pace_cache = {}
    catalog = open_catalog(cfg, lambda p: measure_with(p, cfg, pace_cache))
    total = 0
    for genre, name in pairs:
        try:
            tracks = artist_top_tracks(name, cfg)
        except RuntimeError as exc:
            print(f"{name}: {exc}", file=sys.stderr)
            continue
        for t in tracks:
            t["genre"] = genre
        added = add_candidates(catalog, tracks)
        total += added
        print(f"{name} ({genre}): {len(tracks)} faixas, {added} novas")
        save_catalog(cfg["catalog"], catalog)
    print(f"candidatas novas: {total}; no catálogo: {len(catalog)}")
    return 0


def measure_with(path, cfg, cache):
    if "pace" not in cache:
        cache["pace"] = load_pace(cfg["pace_path"])
    return measure_file(path, cache["pace"], cfg)


def cmd_scan(args, cfg):
    pace_cache = {}
    measure = lambda p: measure_with(p, cfg, pace_cache)  # noqa: E731
    catalog = open_catalog(cfg, measure)
    save = lambda: save_catalog(cfg["catalog"], catalog)  # noqa: E731
    stats = scan(catalog, cfg,
                 download=lambda e: spotdl_download(e, cfg),
                 measure=measure, prune_bad=args.prune_bad, on_change=save,
                 genre=args.genre)
    save()
    print(" ".join(f"{k}={v}" for k, v in stats.items()))
    return 0


def cmd_report(args, cfg):
    pace_cache = {}
    catalog = open_catalog(cfg, lambda p: measure_with(p, cfg, pace_cache),
                           grade_cfg=window_cfg(cfg, args.target_min, args.target_max))
    entries = genre_filter(catalog.values(), args.genre)
    counts = {g: 0 for g in GRADES}
    other = {}
    for e in entries:
        if e.get("grade"):
            counts[e["grade"]] += 1
        else:
            other[e["status"]] = other.get(e["status"], 0) + 1
    print(f"{'grade':<8s} {'n':>5s}")
    for g in GRADES:
        print(f"{g:<8s} {counts[g]:>5d}")
    print("sem medição: " + (", ".join(f"{k}={v}" for k, v in sorted(other.items())) or "nenhuma"))
    print()
    for g in GRADES:
        rows = sorted((e for e in entries if e.get("grade") == g),
                      key=lambda e: -(e.get("rank") or 0))
        for e in rows:
            print(f"{g:<6s} {e['artist']} - {e['title']}  mediana {e['median']}  "
                  f"share {e['in_range_share']:.2f}  deezer {e.get('deezer_bpm')}")
    return 0


def fmt_time(seconds):
    s = int(round(seconds))
    return f"{s // 60:d}:{s % 60:02d}"


def select_playlist(args, cfg, *, save):
    """The playlist rule of `playlist`, shared with `mix`. Returns (picked, used, minutes)."""
    p = cfg["playlist"]
    grades = (args.grades or ",".join(p["grades"])).split(",")
    bad = [g for g in grades if g not in GRADES]
    if bad:
        raise SystemExit(f"grade desconhecida: {', '.join(bad)}")
    pace_cache = {}
    catalog = open_catalog(cfg, lambda path: measure_with(path, cfg, pace_cache), save=save,
                           grade_cfg=window_cfg(cfg, args.target_min, args.target_max))
    minutes = args.minutes if args.minutes is not None else p["minutes"]
    entries = genre_filter(catalog.values(), args.genre)
    if args.genre is not None and not entries:
        print(f"gênero '{args.genre}' sem faixas no catálogo", file=sys.stderr)
    pool_medians = [e["median"] for e in entries
                    if e.get("grade") in grades and e.get("median") is not None]
    if not pool_medians:
        return [], 0.0, minutes
    mc = cfg["mix"]
    # the overlap the mix will use: its reference tempo is the median of the pool
    overlap_s = mixer.overlap_seconds(mixer.nominal_bpm(pool_medians),
                                      mc["overlap_bars"], mc["beats_per_bar"])
    picked, used = build_playlist(
        entries, grades=grades, minutes=minutes,
        order=args.order or p["order"],
        max_per_artist=args.max_per_artist or p["max_per_artist"],
        max_jump=args.max_jump if args.max_jump is not None else p["max_jump"],
        overlap_s=overlap_s)
    return picked, used, minutes


def cmd_playlist(args, cfg):
    picked, used, minutes = select_playlist(args, cfg, save=not args.dry_run)
    print(f"{'#':>3s} {'artista - título':<60s} {'BPM':>7s} {'grade':<6s} {'dur':>5s} {'rank':>7s}")
    for i, e in enumerate(picked, 1):
        name = f"{e['artist']} - {e['title']}"[:60]
        print(f"{i:>3d} {name:<60s} {e['median']:7.2f} {e['grade']:<6s} "
              f"{fmt_time(e['duration_s']):>5s} {e.get('rank') or 0:>7d}")
    if picked:
        meds = [e["median"] for e in picked]
        print(f"\n{len(picked)} faixas, {fmt_time(used)} de {minutes} min; "
              f"BPM mediano {min(meds):.2f}..{max(meds):.2f}")
    else:
        print("nenhuma faixa atende ao filtro")
    return 0


def cmd_mix(args, cfg):
    picked, used, minutes = select_playlist(args, cfg, save=not args.dry_run)
    if not picked:
        print("nenhuma faixa atende ao filtro")
        return 1
    mc = dict(cfg["mix"])
    if args.overlap_bars is not None:
        mc["overlap_bars"] = args.overlap_bars
    if args.keep_work:
        mc["keep_work"] = True
    out_dir = Path(args.output_dir).expanduser() if args.output_dir else mc["output_dir"]
    name = args.name or f"bpm-mix-{minutes:g}min"
    pace = load_pace(cfg["pace_path"])
    result = mixer.make_mix(picked, mc, pace, out_dir=out_dir, name=name,
                            dry_run=args.dry_run, log=print)
    if result:
        print(f"mix: {result['mp3']}")
        print(f"tracklist: {result['tracklist']}")
        print(f"duração final: {mixer.fmt_time(result['final_s'])} "
              f"(alvo {minutes:g} min), sobreposição {result['overlap_s']:.2f} s")
        for i, (d, k) in enumerate(zip(result["drift"], result["kicks"]), 1):
            if k["median_ms"] is None:
                print(f"transição {i}: sem batidas suficientes na janela")
                continue
            print(f"transição {i}: pico do kick entrada {k['entry_ms']:.1f} ms, "
                  f"janela {k['pairs']} batidas: mediana {k['median_ms']:.1f} ms, "
                  f"p95 {k['p95_ms']:.1f} ms, máx {k['max_ms']:.1f} ms | "
                  f"detector mediana {d['median_ms'] or 0:.1f} ms")
        if args.verify:
            print_verify(mixer.measure_mp3(result["mp3"], result["rows"], result["tracks"],
                                           result["plans"], result["overlap_s"], pace))
    return 0


def print_verify(stats):
    """Table of the rendered-mp3 deviation per transition (ms), from mixer.measure_mp3."""
    print("verificação no mp3 renderizado (desvio dentro da sobreposição):")
    print(f"{'trans.':>6s} {'pares':>5s} {'entrada':>8s} {'mediana':>8s} {'p95':>8s} {'máx':>8s}")
    for i, s in enumerate(stats, 1):
        if s["median_ms"] is None:
            print(f"{i:>6d} {0:>5d}  sem batidas dos dois lados na janela")
            continue
        entry = "-" if s["entry_ms"] is None else f"{s['entry_ms']:.1f}"
        print(f"{i:>6d} {s['pairs']:>5d} {entry:>8s} {s['median_ms']:8.1f} "
              f"{s['p95_ms']:8.1f} {s['max_ms']:8.1f}")
    meds = [s["median_ms"] for s in stats if s["median_ms"] is not None]
    maxs = [s["max_ms"] for s in stats if s["max_ms"] is not None]
    if meds:
        print(f"todas: mediana das medianas {statistics.median(meds):.1f} ms, "
              f"máximo {max(maxs):.1f} ms; acima de 30 ms: "
              f"{sum(1 for m in maxs if m > 30.0)} de {len(stats)} transições")


def _add_window_args(s):
    s.add_argument("--genre", help="só as faixas desse gênero (padrão: todas)")
    s.add_argument("--target-min", type=float,
                   help="janela alvo, mínimo do BPM mediano (padrão: config); só na nota deste comando")
    s.add_argument("--target-max", type=float,
                   help="janela alvo, máximo do BPM mediano (padrão: config); só na nota deste comando")


def _add_selection_args(s):
    s.add_argument("--minutes", type=float)
    s.add_argument("--grades", help="ex.: great,good (padrão: config)")
    _add_window_args(s)
    s.add_argument("--order", choices=("rank", "bpm"))
    s.add_argument("--max-per-artist", type=int)
    s.add_argument("--max-jump", type=float)
    s.add_argument("--dry-run", action="store_true",
                   help="não grava o bpm.json (importação e medição ficam só na memória)")


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(CONFIG_PATH), help="config.json da pasta")
    sub = ap.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="top do Deezer por artista (candidatas)")
    s.add_argument("--artist", action="append",
                   help="artista (repetível); padrão: os do gênero, ou de todos os gêneros do config")
    s.add_argument("--genre", help="gênero gravado nas candidatas (padrão: o do config do artista)")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("scan", help="baixa e mede as candidatas na faixa de BPM do Deezer")
    s.add_argument("--prune-bad", action="store_true",
                   help="apaga o áudio das faixas ruins (a entrada fica)")
    s.add_argument("--genre", help="só as faixas desse gênero (padrão: todas)")
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("report", help="conta as faixas por grade")
    _add_window_args(s)
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("playlist", help="monta a lista por popularidade dentro da janela")
    _add_selection_args(s)
    s.set_defaults(func=cmd_playlist)

    s = sub.add_parser("mix", help="une a playlist num áudio contínuo com BPM único")
    _add_selection_args(s)
    s.add_argument("--overlap-bars", type=int, help="compassos de sobreposição (padrão: config)")
    s.add_argument("--name", help="nome do MP3 e da tracklist (padrão: bpm-mix-<min>min)")
    s.add_argument("--output-dir", help="pasta de saída (padrão: config)")
    s.add_argument("--keep-work", action="store_true", help="mantém os WAVs temporários em /tmp")
    s.add_argument("--verify", action="store_true",
                   help="mede o desvio de cada transição no mp3 renderizado")
    s.set_defaults(func=cmd_mix)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    return args.func(args, cfg)


if __name__ == "__main__":
    sys.exit(main())
