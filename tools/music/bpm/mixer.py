"""Mix contínuo de uma playlist de BPM: cada faixa no andamento original, emendada na batida.

Nenhuma faixa é esticada no todo. Entre duas faixas há uma sobreposição de `overlap_bars`
compassos (a última parte da saída e a primeira da entrada), com crossfade de potência
igual. Nessas janelas, e só nelas, o andamento local de cada lado é levado a um andamento
comum (a média dos dois) com `rubberband` por mapa de tempo (`-M`): as batidas da janela
caem numa grade constante, com a batida de entrada sobre a batida de saída no ponto de
entrada. Fora da janela o áudio não muda.

As batidas vêm do `pace.py`. Quem chama passa o módulo `pace` já carregado e as faixas
escolhidas; este módulo não lê o catálogo.
"""
import shutil
import statistics
import subprocess
import tempfile
from pathlib import Path

import numpy as np


# --- pure rules -------------------------------------------------------------------

def nominal_bpm(medians):
    """Tempo de referência do mix (só para medir a sobreposição): mediana, arredondada."""
    return float(round(statistics.median(medians)))


def overlap_seconds(bpm, overlap_bars, beats_per_bar):
    """Length of the crossfade at `bpm`: bars x beats x period."""
    return overlap_bars * beats_per_bar * 60.0 / bpm


def intro_index(beats, intro_skip_s, beats_per_bar):
    """First downbeat (pace convention: beat index % beats_per_bar == 0) at or after intro_skip_s."""
    for k in range(0, len(beats), beats_per_bar):
        if beats[k] >= intro_skip_s:
            return k
    raise ValueError("nenhum downbeat depois do intro")


def outro_index(beats, duration_s, overlap_s, beats_per_bar):
    """Last downbeat whose overlap of overlap_s still ends inside the track."""
    best = None
    for k in range(0, len(beats), beats_per_bar):
        if beats[k] + overlap_s > duration_s:
            break
        best = k
    if best is None:
        raise ValueError("nenhum downbeat com sobreposição dentro da faixa")
    return best


def layout(tracks, overlap_s, intro_skip_s, beats_per_bar):
    """Where each track sits in the output. `tracks`: dicts with beats (s, track time) and duration.

    The out point `a` of track i (a downbeat) lands at output time P_i. The in point `s` of
    track i+1 (a downbeat after the intro) lands on P_i. Each track is trimmed to
    [s, a + overlap] (the first starts at 0, the last ends at its duration).
    Returns one row per track: start, end, delay (output s), fade_in, fade_out_at (track
    relative, or None for the last), out_point (output s, or None).
    """
    rows, prev_out = [], None
    last = len(tracks) - 1
    for i, t in enumerate(tracks):
        beats, dur = t["beats"], t["duration"]
        start = 0.0 if i == 0 else float(beats[intro_index(beats, intro_skip_s, beats_per_bar)])
        if i < last:
            a = float(beats[outro_index(beats, dur, overlap_s, beats_per_bar)])
            if a - start < overlap_s:
                raise ValueError(f"faixa {i + 1} curta demais para a sobreposição "
                                 f"({a - start:.1f} s entre entrada e saída)")
            end = a + overlap_s
            fade_out_at = a - start
        else:
            end, fade_out_at = dur, None
        delay = 0.0 if i == 0 else prev_out
        out_point = delay + (fade_out_at if fade_out_at is not None else 0.0)
        rows.append({
            "start": start, "end": end, "delay": delay, "fade_in": i > 0,
            "fade_out_at": fade_out_at,
            "out_point": out_point if fade_out_at is not None else None,
        })
        prev_out = out_point
    return rows


def output_duration(rows):
    return max(r["delay"] + (r["end"] - r["start"]) for r in rows)


def window_tempo(beats, lo, hi, fallback):
    """Median beat period (s) of the beats inside [lo, hi); the fallback if too few."""
    sel = beats[(beats >= lo) & (beats < hi)]
    if len(sel) < 5:
        return fallback
    return float(np.median(np.diff(sel)))


def transition_plan(beats_list, rows, overlap_s, nominal_period):
    """Per transition: the periods of both sides in their windows and the common period.

    Transition i joins the out point of track i (window [a, a + overlap)) with the in point
    of track i + 1 (window [s, s + overlap)). The common period is the mean of the two.
    """
    plans = []
    for i in range(len(rows) - 1):
        a = rows[i]["start"] + rows[i]["fade_out_at"]
        s = rows[i + 1]["start"]
        t_out = window_tempo(beats_list[i], a, a + overlap_s, nominal_period)
        t_in = window_tempo(beats_list[i + 1], s, s + overlap_s, nominal_period)
        plans.append({"a": a, "s": s, "t_out": t_out, "t_in": t_in,
                      "t_common": (t_out + t_in) / 2.0})
    return plans


def track_windows(i, n, plans, overlap_s):
    """Timemap windows of track i: (anchor, w0, w1, period). Half a beat of margin before the anchor."""
    wins = []
    if i < n - 1:
        p = plans[i]
        wins.append((p["a"], p["a"] - 0.5 * p["t_common"], p["a"] + overlap_s, p["t_common"]))
    if i > 0:
        p = plans[i - 1]
        wins.append((p["s"], p["s"] - 0.5 * p["t_common"], p["s"] + overlap_s, p["t_common"]))
    return wins


def grid_keys(beats, duration, windows):
    """Keys of the time map: (in_s, out_s), identity outside the windows.

    Each window is mapped from its beats to its grid: a beat at track time t with grid
    index k is moved to anchor + k * period. Windows are fixed at their edges.
    """
    keys = [(0.0, 0.0)]
    for anchor, w0, w1, period in sorted(windows, key=lambda w: w[1]):
        w0 = max(w0, keys[-1][0] + 1e-3)
        w1 = min(w1, duration - 1e-3)
        if w1 <= w0:
            continue
        sel = beats[(beats >= w0) & (beats < w1)]
        grid = {}
        for t in sel:
            k = int(round((t - anchor) / period))
            g = anchor + k * period
            if g <= w0 or g >= w1:
                continue
            grid.setdefault(k, (float(t), float(g)))
        pts = [grid[k] for k in sorted(grid)]
        if len(pts) < 3:
            continue
        cand = [(w0, w0)] + pts + [(w1, w1)]
        if any(b[0] <= a[0] or b[1] <= a[1] for a, b in zip(cand, cand[1:])):
            continue  # not monotone: the window keeps its own tempo
        keys.extend(cand)
    if len(keys) == 1:
        return None
    keys.append((duration, duration))
    return keys


def map_beats(beats, keys):
    """Beat times after the time map (piecewise linear through the keys)."""
    ins = np.array([k[0] for k in keys])
    outs = np.array([k[1] for k in keys])
    return np.interp(beats, ins, outs)


def write_timemap(keys, path, rate, total_frames):
    """rubberband -M file: one `source_frame target_frame` line per key, inside the input."""
    lines = []
    for a, b in keys:
        fa = min(round(a * rate), total_frames - 1)
        fb = min(round(b * rate), total_frames - 1)
        lines.append(f"{fa} {fb}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def transition_drift(tracks, rows, overlap_s, periods):
    """Deviation of each transition on the re-detected beats, inside the overlap only.

    The out track's beats in [a - q, a + overlap) and the in track's beats in
    [s - q, s + overlap) (q = a quarter period) are offset from their anchors and each
    outgoing beat is paired with the nearest incoming one. A pair counts only when it is
    closer than half a period. The first pair is the entry point. No extrapolation.
    """
    out = []
    for i in range(len(tracks) - 1):
        a = rows[i]["start"] + rows[i]["fade_out_at"]
        s = rows[i + 1]["start"]
        per = periods[i]
        q = per / 4.0
        bo, bi = tracks[i]["beats"], tracks[i + 1]["beats"]
        go = bo[(bo >= a - q) & (bo < a + overlap_s)] - a
        gi = np.sort(bi[(bi >= s - q) & (bi < s + overlap_s)] - s)
        if len(go) == 0 or len(gi) == 0:
            out.append({"pairs": 0, "entry_ms": None, "median_ms": None,
                        "p95_ms": None, "max_ms": None})
            continue
        j = np.clip(np.searchsorted(gi, go), 1, max(len(gi) - 1, 1))
        near = np.minimum(np.abs(go - gi[j - 1]), np.abs(go - gi[j]))
        d = near[near < per / 2] * 1000.0
        ent = float(abs(go[np.argmin(np.abs(go))] - gi[np.argmin(np.abs(gi))]) * 1000.0)
        out.append({
            "pairs": int(len(d)),
            "entry_ms": ent,
            "median_ms": float(np.median(d)) if len(d) else None,
            "p95_ms": float(np.percentile(d, 95)) if len(d) else None,
            "max_ms": float(d.max()) if len(d) else None,
        })
    return out


def click_envelope(path, pace):
    """Envelope of the kick band (pace's click band) of a WAV, and its step in seconds."""
    duration = probe_duration(path)
    raw = pace.decode_mono(path, 0.0, duration)
    click = pace.bandpass_fft(raw, lo=pace.CLICK_LO, hi=pace.CLICK_HI, soft=100.0)
    del raw
    env, hop, _ = pace.rms_envelope(click)
    return np.asarray(env, dtype=np.float64), hop / pace.SR


def onset_offsets(env, dt, grid, half):
    """Time of the envelope peak near each grid point, minus the grid point (s).

    Looks only within `half` seconds of each point: no tempo model, no extrapolation.
    """
    out = []
    for g in grid:
        lo = int(round((g - half) / dt))
        hi = int(round((g + half) / dt))
        if lo < 0 or hi >= len(env):
            continue
        j = int(np.argmax(env[lo:hi + 1]))
        out.append((lo + j) * dt - g)
    return np.array(out)


def kick_drift(tracks, plans, envs, overlap_s):
    """Deviation of each transition from the kick peaks (no tempo model), inside the overlap.

    For transition i the grid is the common one: out grid a + k * t_common and in grid
    s + k * t_common, k = 0 .. the beats of the window. The kick of each track is the envelope
    peak nearest its grid point. The deviation of pair k is |peak offset out - peak offset in|;
    k = 0 is the entry point.
    """
    res = []
    for i, p in enumerate(plans):
        tc = p["t_common"]
        k = np.arange(0, int(overlap_s / tc - 0.5))
        env_o, dt_o = envs[i]
        env_i, dt_i = envs[i + 1]
        off_o = onset_offsets(env_o, dt_o, p["a"] + k * tc, 0.3 * tc)
        off_i = onset_offsets(env_i, dt_i, p["s"] + k * tc, 0.3 * tc)
        n = min(len(off_o), len(off_i))
        if n == 0:
            res.append({"pairs": 0, "entry_ms": None, "median_ms": None,
                        "p95_ms": None, "max_ms": None})
            continue
        d = np.abs(off_o[:n] - off_i[:n]) * 1000.0
        res.append({"pairs": int(n), "entry_ms": float(d[0]),
                    "median_ms": float(np.median(d)),
                    "p95_ms": float(np.percentile(d, 95)), "max_ms": float(d.max())})
    return res


MP3_WIN_S = 0.004   # envelope window for the rendered-mp3 check (pace's is 10 ms)
MP3_HOP_S = 0.001


def onset_peaks(env, dt, t0, rel=0.2):
    """Local maxima of an envelope (time = t0 + i * dt) that reach `rel` of its peak."""
    env = np.asarray(env, dtype=np.float64)
    if len(env) < 3:
        return np.zeros(0)
    mid = env[1:-1]
    m = (mid > env[:-2]) & (mid >= env[2:]) & (mid >= rel * env.max())
    return t0 + (np.nonzero(m)[0] + 1) * dt


def grid_refs(beats, start, end, delay, lo, hi, anchor, period):
    """Real beats of one side inside the output window [lo, hi), as {grid index: output time}.

    Only the part of the track that the mix plays counts (start <= t < end). A track beat t
    lands at output time delay + (t - start). The grid index counts periods from `anchor`.
    No beat is created: a side with no beat at an index simply has no reference there.
    """
    refs = {}
    for t in np.asarray(beats, dtype=np.float64):
        if not (start <= t < end):
            continue
        o = delay + (t - start)
        if lo <= o < hi:
            refs.setdefault(int(round((o - anchor) / period)), float(o))
    return refs


def nearest_peak(peaks, t, period):
    """The detected peak nearest to t, if it is closer than half a period; else None."""
    if len(peaks) == 0:
        return None
    j = int(np.argmin(np.abs(peaks - t)))
    return float(peaks[j]) if abs(peaks[j] - t) < period / 2 else None


def pair_deviation(out_refs, in_refs, peaks, period):
    """Deviation (s) between the outgoing and incoming kick of each grid index, on rendered audio.

    `out_refs` and `in_refs` are {k: output time} of the real beats of each side; `peaks` are
    the onsets detected in the rendered window (output time). For each k the nearest peak to
    each side's beat is taken. When the two sides sit on different peaks, the gap between
    them is the deviation. When they share a peak the gap is 0: two kicks closer than the
    peak width are not separated by the detector, so small deviations read low.
    Returns {k: deviation in s} for the ks where both sides found a peak.
    """
    peaks = np.sort(np.asarray(peaks, dtype=np.float64))
    res = {}
    for k in set(out_refs) & set(in_refs):
        po = nearest_peak(peaks, out_refs[k], period)
        pi = nearest_peak(peaks, in_refs[k], period)
        if po is not None and pi is not None:
            res[k] = abs(po - pi)
    return res


def drift_summary(devs):
    """Stats in ms of a {k: deviation s} map: pairs, entry (k = 0), median, p95, max."""
    if not devs:
        return {"pairs": 0, "entry_ms": None, "median_ms": None, "p95_ms": None, "max_ms": None}
    d = np.array([devs[k] for k in sorted(devs)]) * 1000.0
    return {"pairs": int(len(d)),
            "entry_ms": float(devs[0] * 1000.0) if 0 in devs else None,
            "median_ms": float(np.median(d)),
            "p95_ms": float(np.percentile(d, 95)),
            "max_ms": float(d.max())}


def filter_graph(rows, overlap_s, loudness, sample_rate):
    """One ffmpeg filter_complex: per track loudnorm, trim, fades, delay; then amix."""
    parts, labels = [], []
    for i, r in enumerate(rows):
        f = [
            f"loudnorm=I={loudness['I']}:TP={loudness['TP']}:LRA={loudness['LRA']}",
            f"aresample={sample_rate}",
            f"atrim=start={r['start']:.6f}:end={r['end']:.6f}",
            "asetpts=PTS-STARTPTS",
        ]
        if r["fade_in"]:
            f.append(f"afade=t=in:st=0:d={overlap_s:.6f}:curve=qsin")
        if r["fade_out_at"] is not None:
            f.append(f"afade=t=out:st={r['fade_out_at']:.6f}:d={overlap_s:.6f}:curve=qsin")
        f.append(f"adelay=delays={r['delay'] * 1000:.3f}:all=1")
        parts.append(f"[{i}:a]" + ",".join(f) + f"[a{i}]")
        labels.append(f"[a{i}]")
    n = len(rows)
    parts.append("".join(labels) +
                 f"amix=inputs={n}:duration=longest:dropout_transition=0:normalize=0[out]")
    return ";".join(parts)


def fmt_time(seconds):
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def tracklist_lines(tracks, rows, plans, overlap_s, name):
    """Tracklist: start in the mix and original BPM per track; local tempo per transition."""
    out = [f"# {name}: {len(tracks)} faixas, sobreposição {overlap_s:.1f} s, "
           f"andamento original em cada faixa",
           f"# {'início':>8s}  {'BPM':>7s}  artista - título"]
    for t, r in zip(tracks, rows):
        e = t["entry"]
        out.append(f"{fmt_time(r['delay']):>8s}  {e['median']:7.2f}  {e['artist']} - {e['title']}")
    out.append("# transições (BPM ajustado só na janela de sobreposição):")
    for i, p in enumerate(plans, 1):
        bo, bi, bc = 60.0 / p["t_out"], 60.0 / p["t_in"], 60.0 / p["t_common"]
        out.append(f"#  {i:>2d}  saída {bo:7.2f} ({(bc / bo - 1) * 100:+.2f}%) -> "
                   f"comum {bc:7.2f} <- entrada {bi:7.2f} ({(bc / bi - 1) * 100:+.2f}%)")
    out.append(f"# duração do mix: {fmt_time(output_duration(rows))}")
    return out


# --- audio steps (ffmpeg, rubberband, pace) -------------------------------------------

def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def decode_track(src, dst, sample_rate):
    """Float32 stereo WAV at the mix rate, at the original speed."""
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-vn",
                    "-ac", "2", "-ar", str(sample_rate), "-c:a", "pcm_f32le", str(dst)],
                   check=True)
    return dst


def apply_timemap(src, dst, mapfile):
    """rubberband with a time map at overall ratio 1: only the mapped windows move."""
    subprocess.run(["rubberband", "-q", "--ignore-clipping", "-t1", "-M", str(mapfile),
                    str(src), str(dst)], check=True)
    return dst


def track_beats(path, pace):
    """Beat times (s) of a WAV, read the way `bpm_catalog.measure_file` reads them."""
    duration = probe_duration(path)
    raw = pace.decode_mono(path, 0.0, duration)
    click = pace.bandpass_fft(raw, lo=pace.CLICK_LO, hi=pace.CLICK_HI, soft=100.0)
    del raw
    return np.asarray(pace.detect_beats(click), dtype=np.float64), duration


def measure_mp3(mp3, rows, tracks, plans, overlap_s, pace):
    """Deviation of each transition on the RENDERED mp3, inside its overlap window only.

    Transition i: the entry point P (output time) is where track i+1 starts. The window is
    [P - T/2, P + overlap) with T the common period; the real beats of both sides in that
    window are indexed from P in periods. The mp3 is decoded around the window (T/2 of
    margin) and its kick band envelope gives the onset peaks (local maxima, no tempo model:
    `pace.detect_beats` returns a tempo-integrated grid, which would read 0 by construction).
    Each side's beat is paired with the nearest peak. No grid is extrapolated: a side's beat
    only counts if the track has it.
    """
    res = []
    for i, p in enumerate(plans):
        T = p["t_common"]
        P = rows[i + 1]["delay"]
        lo, hi = P - 0.5 * T, P + overlap_s
        out_refs = grid_refs(tracks[i]["beats"], rows[i]["start"], rows[i]["end"],
                             rows[i]["delay"], lo, hi, P, T)
        in_refs = grid_refs(tracks[i + 1]["beats"], rows[i + 1]["start"], rows[i + 1]["end"],
                            rows[i + 1]["delay"], lo, hi, P, T)
        d0 = max(0.0, lo - 0.5 * T)
        d1 = hi + 0.5 * T
        raw = pace.decode_mono(mp3, d0, d1 - d0)
        click = pace.bandpass_fft(raw, lo=pace.CLICK_LO, hi=pace.CLICK_HI, soft=100.0)
        del raw
        env, hop, _ = pace.rms_envelope(click, win_s=MP3_WIN_S, hop_s=MP3_HOP_S)
        del click
        peaks = onset_peaks(env, hop / pace.SR, d0)
        res.append(drift_summary(pair_deviation(out_refs, in_refs, peaks, T)))
    return res


def render(rows, tracks, overlap_s, loud, sample_rate, bitrate, out_mp3):
    graph = filter_graph(rows, overlap_s, loud, sample_rate)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for t in tracks:
        cmd += ["-i", str(t["path"])]
    cmd += ["-filter_complex", graph, "-map", "[out]",
            "-c:a", "libmp3lame", "-b:a", bitrate, str(out_mp3)]
    subprocess.run(cmd, check=True)


def make_mix(entries, mc, pace, *, out_dir, name, dry_run=False, log=print):
    """Render the mix. `mc` is the `mix` block of config.json (overrides already applied).

    Returns a dict with the rows, the per-transition tempo plan and the drift, or None on a
    dry run.
    """
    nominal = nominal_bpm([e["median"] for e in entries])
    overlap_s = overlap_seconds(nominal, mc["overlap_bars"], mc["beats_per_bar"])
    if dry_run:
        for e in entries:
            log(f"{e['median']:7.2f}  {e['artist']} - {e['title']}")
        log(f"sobreposição {overlap_s:.2f} s ({mc['overlap_bars']} compassos a {nominal:g} BPM)")
        return None
    if len(entries) < 2:
        raise SystemExit("menos de 2 faixas")

    work = Path(tempfile.mkdtemp(prefix="bpm-mix-", dir=mc["work_dir"]))
    try:
        # 1. decode at original speed and read the beats
        tracks = []
        for i, e in enumerate(entries, 1):
            wav = decode_track(e["audio_file"], work / f"{i:02d}.wav", mc["sample_rate"])
            beats, duration = track_beats(wav, pace)
            if len(beats) < mc["beats_per_bar"] * 2:
                raise SystemExit(f"poucas batidas em {e['artist']} - {e['title']}")
            tracks.append({"entry": e, "path": wav, "beats": beats, "duration": duration})
            log(f"lida {i}/{len(entries)}: {e['artist']} - {e['title']} ({len(beats)} batidas)")

        # 2. where the transitions sit, and the common tempo of each one
        rows = layout(tracks, overlap_s, mc["intro_skip_s"], mc["beats_per_bar"])
        period0 = 60.0 / nominal
        plans = transition_plan([t["beats"] for t in tracks], rows, overlap_s, period0)

        # 3. local tempo only inside the windows: the out window and the in window
        n = len(tracks)
        for i, t in enumerate(tracks):
            wins = track_windows(i, n, plans, overlap_s)
            if not wins:
                continue
            keys = grid_keys(t["beats"], t["duration"], wins)
            if keys is None:
                log(f"faixa {i + 1}: sem batidas suficientes na janela, sem correção")
                continue
            total_frames = round(t["duration"] * mc["sample_rate"])
            mapfile = write_timemap(keys, work / f"{i + 1:02d}.map", mc["sample_rate"],
                                    total_frames)
            fixed = work / f"{i + 1:02d}-fixed.wav"
            apply_timemap(t["path"], fixed, mapfile)
            beats2, dur2 = track_beats(fixed, pace)
            t.update(path=fixed, beats=beats2, duration=dur2)
            log(f"faixa {i + 1}: andamento local ajustado nas janelas ({len(keys)} pontos)")

        # 4. final layout on the corrected tracks, drift and render
        rows = layout(tracks, overlap_s, mc["intro_skip_s"], mc["beats_per_bar"])
        periods = [p["t_common"] for p in plans]
        drift = transition_drift(tracks, rows, overlap_s, periods)
        envs = [click_envelope(t["path"], pace) for t in tracks]
        kicks = kick_drift(tracks, plans, envs, overlap_s)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_mp3 = out_dir / f"{name}.mp3"
        render(rows, tracks, overlap_s, mc["loudness"], mc["sample_rate"],
               mc["mp3_bitrate"], out_mp3)
        tracklist = out_dir / f"{name}.tracklist.txt"
        tracklist.write_text("\n".join(tracklist_lines(tracks, rows, plans, overlap_s, name)) + "\n",
                             encoding="utf-8")
    finally:
        if mc.get("keep_work"):
            log(f"WAVs temporários mantidos em {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    return {"overlap_s": overlap_s, "rows": rows, "tracks": tracks, "plans": plans,
            "drift": drift, "kicks": kicks, "final_s": output_duration(rows),
            "mp3": out_mp3, "tracklist": tracklist}
