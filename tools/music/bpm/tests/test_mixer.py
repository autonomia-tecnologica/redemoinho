"""Testes do mix sem rede e sem ffmpeg: janelas, mapa de tempo, alinhamento, tracklist.

Os sinais são sintéticos de BPM conhecido (trem de cliques), lidos pelo detector do pace.py.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import bpm_catalog as bc  # noqa: E402
import mixer  # noqa: E402

CFG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
MC = CFG["mix"]
SR = 22050
PERIOD = 60.0 / 160.0


def pace():
    return bc.load_pace(bc.resolve_path(HERE, CFG["pace_path"]))


def click_train(bpm, seconds):
    """Impulsos curtos de 2 kHz a cada batida: o que o detector de kick enxerga."""
    x = np.zeros(int(seconds * SR))
    t_click = np.arange(0.0, 0.5, 1.0 / SR)
    burst = np.sin(2 * np.pi * 2000.0 * t_click) * np.exp(-t_click * 120.0)
    for t in np.arange(0.0, seconds - 0.1, 60.0 / bpm):
        i = int(t * SR)
        x[i:i + len(burst)] += burst[: len(x) - i]
    return x


def grid(period, start, duration):
    return np.arange(start, duration, period)


def entry(artist, title, median):
    return {"artist": artist, "title": title, "median": median, "audio_file": "/x.opus",
            "duration_s": 300, "rank": 1}


def track(start, duration, period=PERIOD):
    return {"beats": grid(period, start, duration), "duration": duration}


# --- tempo de referência e sobreposição -----------------------------------------------

def test_nominal_bpm_is_rounded_median():
    assert mixer.nominal_bpm([163.8, 164.72, 169.98, 165.01, 160.97, 164.94]) == 165.0


def test_overlap_is_bars_times_beats_times_period():
    assert mixer.overlap_seconds(160.0, 4, 4) == pytest.approx(6.0)


def test_no_global_stretch_helpers_remain():
    # cada faixa toca no andamento original: não há fator de esticamento global
    assert not hasattr(mixer, "time_ratio") and not hasattr(mixer, "plan_stretches")


# --- downbeat, janelas e alinhamento --------------------------------------------------

def test_intro_index_is_first_downbeat_after_skip():
    beats = grid(PERIOD, 0.0, 60.0)
    k = mixer.intro_index(beats, 2.0, 4)
    assert k % 4 == 0 and beats[k] >= 2.0


def test_outro_index_is_last_downbeat_that_fits_the_overlap():
    beats = grid(PERIOD, 0.0, 200.0)
    overlap = 16 * PERIOD
    k = mixer.outro_index(beats, 200.0, overlap, 4)
    assert k % 4 == 0 and beats[k] + overlap <= 200.0 < beats[k + 4] + overlap


def test_layout_lands_incoming_downbeat_on_outgoing_out_point():
    overlap = 16 * PERIOD
    tracks = [track(0.1, 200.0), track(0.9, 200.0), track(0.3, 200.0)]
    rows = mixer.layout(tracks, overlap, 2.0, 4)
    for i in range(1, len(rows)):
        assert rows[i]["delay"] == pytest.approx(rows[i - 1]["out_point"], abs=1e-9)
        assert rows[i]["start"] >= 2.0
    for i, r in enumerate(rows[:-1]):
        assert r["end"] - (r["start"] + r["fade_out_at"]) == pytest.approx(overlap, abs=1e-9)


def test_layout_refuses_track_shorter_than_overlap():
    overlap = 16 * PERIOD
    short = {"beats": grid(PERIOD, 0.0, 10.0), "duration": 10.0}
    with pytest.raises(ValueError):
        mixer.layout([track(0.1, 200.0), short, track(0.0, 200.0)], overlap, 2.0, 4)


def test_output_duration_is_sum_minus_overlaps():
    overlap = 16 * PERIOD
    tracks = [track(0.1, 200.0), track(0.9, 200.0)]
    rows = mixer.layout(tracks, overlap, 2.0, 4)
    expect = sum(r["end"] - r["start"] for r in rows) - overlap
    assert mixer.output_duration(rows) == pytest.approx(expect, abs=1e-9)


def test_window_tempo_uses_only_beats_inside_the_window():
    beats = np.concatenate([grid(0.4, 0.0, 10.0), grid(0.3, 10.0, 20.0)])
    assert mixer.window_tempo(beats, 0.0, 9.0, 0.5) == pytest.approx(0.4)
    assert mixer.window_tempo(beats, 50.0, 60.0, 0.5) == 0.5  # no beats: fallback


def test_transition_plan_common_tempo_is_mean_of_both_sides():
    overlap = 16 * PERIOD
    fast, slow = 0.36, 0.38  # 166.7 and 157.9 BPM on each side of the transition
    beats_a = grid(fast, 0.1, 200.0)
    beats_b = grid(slow, 0.9, 200.0)
    tracks = [{"beats": beats_a, "duration": 200.0}, {"beats": beats_b, "duration": 200.0}]
    rows = mixer.layout(tracks, overlap, 2.0, 4)
    plans = mixer.transition_plan([beats_a, beats_b], rows, overlap, PERIOD)
    p = plans[0]
    assert p["t_out"] == pytest.approx(fast, abs=1e-6)
    assert p["t_in"] == pytest.approx(slow, abs=1e-6)
    assert p["t_common"] == pytest.approx((fast + slow) / 2.0)


def test_track_windows_are_the_out_window_and_the_in_window():
    plans = [{"a": 100.0, "s": 2.0, "t_out": 0.36, "t_in": 0.36, "t_common": 0.36},
             {"a": 200.0, "s": 50.0, "t_out": 0.37, "t_in": 0.37, "t_common": 0.37}]
    w0 = mixer.track_windows(0, 3, plans, 6.0)
    w1 = mixer.track_windows(1, 3, plans, 6.0)
    w2 = mixer.track_windows(2, 3, plans, 6.0)
    assert len(w0) == 1 and w0[0][0] == 100.0 and w0[0][2] == 106.0
    assert len(w1) == 2 and w1[0][0] == 200.0 and w1[1][0] == 2.0
    assert len(w2) == 1 and w2[0][0] == 50.0


# --- mapa de tempo: grade constante só dentro da janela ----------------------------------

def test_grid_keys_put_window_beats_on_the_common_grid():
    common = PERIOD
    drifting = grid(common * 1.01, 0.0, 200.0)  # 1 % slower than the common grid
    keys = mixer.grid_keys(drifting, 200.0, [(50.0, 40.0, 70.0, common)])
    ins = np.array([k[0] for k in keys])
    outs = np.array([k[1] for k in keys])
    assert np.all(np.diff(ins) > 0) and np.all(np.diff(outs) > 0)
    sel = drifting[(drifting >= 40.0) & (drifting < 70.0)]
    mapped = mixer.map_beats(sel, keys)
    k = np.round((mapped - 50.0) / common)
    assert np.max(np.abs(mapped - (50.0 + k * common))) < 1e-6


def test_grid_keys_are_identity_outside_the_windows():
    beats = grid(PERIOD * 1.01, 0.0, 200.0)
    keys = mixer.grid_keys(beats, 200.0, [(50.0, 40.0, 70.0, PERIOD)])
    far = np.array([5.0, 100.0, 180.0])
    assert np.allclose(mixer.map_beats(far, keys), far)


def test_grid_keys_none_without_beats_in_window():
    assert mixer.grid_keys(grid(0.4, 0.0, 50.0), 50.0, [(90.0, 80.0, 99.0, 0.4)]) is None


def test_write_timemap_frames_stay_inside_the_input(tmp_path):
    p = mixer.write_timemap([(0.0, 0.0), (1.0, 1.25), (2.0, 2.0)], tmp_path / "m.map",
                            44100, total_frames=88199)
    lines = p.read_text().split("\n")
    assert lines[0] == "0 0" and lines[1] == "44100 55125" and lines[2] == "88198 88198"


def test_transition_drift_measures_inside_overlap_only():
    overlap = 16 * PERIOD
    a_beats = grid(PERIOD, 0.1, 200.0)
    b_beats = grid(PERIOD, 0.9, 200.0)
    tracks = [{"beats": a_beats, "duration": 200.0}, {"beats": b_beats, "duration": 200.0}]
    rows = mixer.layout(tracks, overlap, 2.0, 4)
    d = mixer.transition_drift(tracks, rows, overlap, [PERIOD])[0]
    assert d["pairs"] >= 14
    assert d["median_ms"] == pytest.approx(0.0, abs=1e-6)


# --- sinais sintéticos e detector ----------------------------------------------------------

def test_detector_finds_known_tempo_on_synthetic_clicks():
    p = pace()
    beats = p.detect_beats(click_train(160.0, 40.0))
    iv = np.diff(beats)
    assert len(beats) > 50
    assert 60.0 / np.median(iv) == pytest.approx(160.0, rel=0.01)


# --- grafo do ffmpeg e tracklist -----------------------------------------------------------

def test_filter_graph_has_one_chain_per_track_and_amix():
    overlap = 16 * PERIOD
    rows = mixer.layout([track(0.1, 200.0), track(0.9, 200.0), track(0.3, 200.0)],
                        overlap, 2.0, 4)
    graph = mixer.filter_graph(rows, overlap, MC["loudness"], 44100)
    assert graph.count("loudnorm=I=-16") == 3
    assert graph.count("afade=t=in") == 2 and graph.count("afade=t=out") == 2
    assert "amix=inputs=3" in graph and graph.endswith("[out]")
    assert f"adelay=delays={rows[1]['delay'] * 1000:.3f}" in graph


def test_tracklist_shows_original_bpm_and_local_adjustment():
    overlap = 16 * PERIOD
    tracks = [{"entry": entry("Dissection", "Beyond", 163.8), "beats": grid(PERIOD, 0.1, 200.0),
               "duration": 200.0},
              {"entry": entry("Watain", "All", 164.94), "beats": grid(PERIOD, 0.9, 200.0),
               "duration": 200.0}]
    rows = mixer.layout(tracks, overlap, 2.0, 4)
    plans = mixer.transition_plan([t["beats"] for t in tracks], rows, overlap, PERIOD)
    lines = mixer.tracklist_lines(tracks, rows, plans, overlap, "teste")
    assert any(l.split()[0] == "0:00" and "163.80" in l and "Dissection - Beyond" in l
               for l in lines)
    assert any("Watain - All" in l and "164.94" in l for l in lines)
    trans = [l for l in lines if "saída" in l]
    assert len(trans) == 1 and "entrada" in trans[0] and "%" in trans[0]
    assert lines[-1].startswith("# duração do mix:")


def test_fmt_time():
    assert mixer.fmt_time(0) == "0:00"
    assert mixer.fmt_time(59.6) == "1:00"
    assert mixer.fmt_time(3525) == "58:45"


# --- medição do desvio no mp3 renderizado (sem rede, sem ffmpeg) -----------------------------

def test_pair_deviation_reads_the_gap_between_the_two_kicks():
    # out kicks on the grid, in kicks 12 ms late: the gap between the two peaks is the deviation
    grid_out = {k: k * PERIOD for k in range(10)}
    grid_in = {k: k * PERIOD + 0.012 for k in range(10)}
    peaks = np.concatenate([np.array(list(grid_out.values())), np.array(list(grid_in.values()))])
    devs = mixer.pair_deviation(grid_out, grid_in, peaks, PERIOD)
    stats = mixer.drift_summary(devs)
    assert stats["pairs"] == 10
    assert stats["entry_ms"] == pytest.approx(12.0, abs=1e-6)
    assert stats["median_ms"] == pytest.approx(12.0, abs=1e-6)
    assert stats["max_ms"] == pytest.approx(12.0, abs=1e-6)


def test_pair_deviation_uses_no_reference_without_a_peak_or_a_beat():
    refs = {0: 0.0, 1: PERIOD}
    # no peak within half a period of the second reference: that index is left out
    devs = mixer.pair_deviation(refs, refs, np.array([0.0]), PERIOD)
    assert set(devs) == {0}
    assert mixer.drift_summary({}) == {"pairs": 0, "entry_ms": None, "median_ms": None,
                                       "p95_ms": None, "max_ms": None}


def synthetic_offset_stats(d_ms, seconds=12.0):
    """Two click trains, the second d_ms late, read the way measure_mp3 reads a window."""
    pc = pace()
    x = np.zeros(int(seconds * SR))
    t_click = np.arange(0.0, 0.5, 1.0 / SR)
    burst = np.sin(2 * np.pi * 2000.0 * t_click) * np.exp(-t_click * 120.0)
    grid_out = np.arange(0.5, seconds - 1.0, PERIOD)
    for t in np.concatenate([grid_out, grid_out + d_ms / 1000.0]):
        i = int(t * SR)
        x[i:i + len(burst)] += burst[: len(x) - i]
    env, hop, _ = pc.rms_envelope(x, win_s=mixer.MP3_WIN_S, hop_s=mixer.MP3_HOP_S)
    peaks = mixer.onset_peaks(env, hop / pc.SR, 0.0)
    out_refs = {k: float(t) for k, t in enumerate(grid_out)}
    in_refs = {k: float(t) + d_ms / 1000.0 for k, t in enumerate(grid_out)}
    return mixer.drift_summary(mixer.pair_deviation(out_refs, in_refs, peaks, PERIOD))


def test_measure_on_synthetic_clicks_matches_the_known_offset():
    for d_ms in (12.0, 30.0):
        stats = synthetic_offset_stats(d_ms)
        assert stats["pairs"] >= 20
        assert stats["median_ms"] == pytest.approx(d_ms, abs=2.0)
        assert stats["max_ms"] == pytest.approx(d_ms, abs=2.0)


def test_measure_on_synthetic_clicks_reads_zero_when_aligned():
    stats = synthetic_offset_stats(0.0)
    assert stats["pairs"] >= 20
    assert stats["max_ms"] == pytest.approx(0.0, abs=1.0)


def test_grid_refs_only_counts_the_part_the_mix_plays():
    beats = np.array([0.0, 0.375, 0.75, 1.125, 1.5])
    # track plays [0.375, 1.5) and starts at output 10.0
    refs = mixer.grid_refs(beats, 0.375, 1.5, 10.0, 9.0, 12.0, 10.0, PERIOD)
    assert refs == {0: pytest.approx(10.0), 1: pytest.approx(10.0 + PERIOD),
                    2: pytest.approx(10.0 + 2 * PERIOD)}
