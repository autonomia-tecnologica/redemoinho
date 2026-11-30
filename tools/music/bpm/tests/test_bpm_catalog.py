"""Testes sem rede e sem ffmpeg: régua, deduplicação, seed, scan e playlist."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import bpm_catalog as bc  # noqa: E402

CFG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
CFG["max_retries"] = 3
CFG["deezer_interval_s"] = 0
RULE = dict(tolerance=3, target_min=155, target_max=170,
            thresholds={"great": 0.90, "good": 0.75, "ok": 0.55})


def grade(grids):
    return bc.grade_track(grids, **RULE)


def seg(n_at_160, n_off, off=170.0, n_none=0):
    """Synthetic segments: n_at_160 grids at 160, n_off grids at `off`, n_none without beats."""
    return [160.0] * n_at_160 + [off] * n_off + [None] * n_none


# --- a régua ------------------------------------------------------------------------

def test_great_at_90_percent():
    assert grade(seg(9, 1))["grade"] == "great"


def test_good_at_80_percent():
    r = grade(seg(8, 2))
    assert r["grade"] == "good" and r["in_range_share"] == 0.8


def test_ok_at_60_percent():
    assert grade(seg(6, 4))["grade"] == "ok"


def test_bad_below_55_percent():
    assert grade(seg(5, 5))["grade"] == "bad"


def test_bad_when_median_outside_window_even_if_steady():
    steady_slow = [140.0] * 10
    r = grade(steady_slow)
    assert r["grade"] == "bad" and r["in_range_share"] == 1.0


def test_segment_without_beats_counts_as_miss():
    # 9 steady of 10 segments is great; one of them without beats leaves 8 of 10: good.
    assert grade(seg(8, 0, n_none=2))["grade"] == "good"


def test_empty_track_is_bad():
    assert grade([])["grade"] == "bad"
    assert grade([None, None])["grade"] == "bad"


def test_median_is_the_reported_bpm():
    r = grade([158.0, 160.0, 162.0, 160.0, 161.0])
    assert r["median"] == 160.0


def test_segment_grids_match_bpm_scan_rule():
    beats = [i * 60.0 / 160.0 for i in range(int(60 * 160 / 60))]  # 160 BPM for 60 s
    segs = bc.segment_grids(beats, 60.0, 30.0)
    assert len(segs) == 2
    assert all(abs(s["grid"] - 160.0) < 0.5 for s in segs)
    quiet = bc.segment_grids([], 30.0, 30.0)
    assert quiet == [{"start": 0.0, "grid": None}]


# --- deduplicação ----------------------------------------------------------------------

def test_live_and_remix_share_key_with_studio_version():
    assert bc.track_key("Dark Funeral", "My Funeral (Live in Stockholm)") == \
        bc.track_key("Dark Funeral", "My Funeral")
    assert bc.track_key("Enslaved", "Ethica Odini (Remix)") == bc.track_key("Enslaved", "Ethica Odini")


def test_key_keeps_other_parentheses():
    assert bc.track_key("Taake", "Hordalands Doedskvad, Pt. 3") != \
        bc.track_key("Taake", "Hordalands Doedskvad, Pt. 4")


def test_add_candidates_keeps_most_popular_of_a_duplicate_key():
    cat = {}
    added = bc.add_candidates(cat, [
        {"id": 1, "artist": "Dark Funeral", "title": "My Funeral (Live in Stockholm)", "rank": 10},
        {"id": 2, "artist": "Dark Funeral", "title": "My Funeral", "rank": 99},
    ])
    assert added == 1 and list(cat) == ["2"]


def test_add_candidates_skips_known_id_and_known_key():
    cat = {}
    bc.add_candidates(cat, [{"id": 1, "artist": "A", "title": "T", "rank": 1}])
    assert bc.add_candidates(cat, [{"id": 1, "artist": "B", "title": "U", "rank": 1},
                                   {"id": 2, "artist": "A", "title": "T (Remix)", "rank": 1}]) == 0


def test_import_seed_turns_zero_bpm_into_none(tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({
        "10": {"artist": "Enslaved", "title": "Entroper", "bpm": 160.2, "dur": 381, "rank": 5},
        "11": {"artist": "Enslaved", "title": "Tales of Trees", "bpm": 0, "dur": 283, "rank": 4},
    }), encoding="utf-8")
    cat = {}
    assert bc.import_seed(cat, seed) == 2
    assert cat["10"]["deezer_bpm"] == 160.2 and cat["11"]["deezer_bpm"] is None
    assert bc.import_seed(cat, seed) == 0  # second import adds nothing


# --- o scan não refaz faixa classificada -------------------------------------------------

def make_catalog():
    return {
        "1": bc.new_entry("1", artist="A", title="Graded", deezer_bpm=160, rank=3),
        "2": bc.new_entry("2", artist="B", title="Failing", deezer_bpm=160, rank=2),
        "3": bc.new_entry("3", artist="C", title="Fresh", deezer_bpm=160, rank=1),
    }


def test_scan_skips_graded_and_downloads_only_fresh(tmp_path):
    cat = make_catalog()
    cat["1"].update(grade="great", status="scanned", audio_file="x")
    downloaded = []

    def download(e):
        downloaded.append(e["title"])
        return None  # every download fails here

    stats = bc.scan(cat, CFG, download=download, measure=lambda p: [])
    assert downloaded == ["Failing", "Fresh"]
    assert stats["skipped"] == 1 and stats["failed"] == 2


def test_scan_gives_up_after_max_retries():
    cat = make_catalog()
    cat["2"].update(status="download_failed", attempts=3)
    downloaded = []
    bc.scan(cat, CFG, download=lambda e: downloaded.append(e["title"]) or None,
            measure=lambda p: [])
    assert "Failing" not in downloaded and "Fresh" in downloaded


def test_scan_does_not_download_out_of_deezer_window():
    cat = make_catalog()
    cat["3"]["deezer_bpm"] = 120
    downloaded = []
    bc.scan(cat, CFG, download=lambda e: downloaded.append(e["title"]), measure=lambda p: [])
    assert "Fresh" not in downloaded


def test_scan_measures_local_audio_without_download(tmp_path):
    audio = tmp_path / "C - Fresh.opus"
    audio.write_bytes(b"x")
    cat = make_catalog()
    cat["1"].update(grade="great", status="scanned")
    cat["3"]["audio_file"] = str(audio)
    segs = [{"start": 30.0 * i, "grid": 160.0} for i in range(10)]
    downloaded = []
    stats = bc.scan(cat, CFG, download=lambda e: downloaded.append(e["title"]) or None,
                    measure=lambda p: segs)
    assert downloaded == ["Failing"]  # only the track without audio is downloaded
    assert cat["3"]["grade"] == "great" and stats["measured"] == 1


def test_prune_bad_deletes_audio_but_keeps_entry(tmp_path):
    audio = tmp_path / "bad.opus"
    audio.write_bytes(b"x")
    cat = {"9": bc.new_entry("9", artist="A", title="Bad")}
    cat["9"].update(grade="bad", audio_file=str(audio))
    assert bc.prune(cat) == 1
    assert not audio.exists() and "9" in cat and cat["9"]["audio_file"] is None


# --- Deezer: limite de taxa ----------------------------------------------------------------

def test_deezer_quota_error_is_retried():
    answers = [{"error": {"type": "QuotaException", "code": 4}}, {"id": 7}]
    sleeps = []
    out = bc.deezer_json("track/7", {}, CFG, opener=lambda url: answers.pop(0),
                         sleep=sleeps.append)
    assert out == {"id": 7} and any(s >= 5 for s in sleeps)


def test_deezer_other_error_raises():
    with pytest.raises(RuntimeError):
        bc.deezer_json("track/7", {}, CFG,
                       opener=lambda url: {"error": {"type": "DataException", "code": 800}},
                       sleep=lambda s: None)


# --- playlist ----------------------------------------------------------------------------

def track(i, artist, median, minutes, rank, grade="great"):
    return {"artist": artist, "title": f"t{i}", "median": median, "duration_s": minutes * 60,
            "rank": rank, "grade": grade}


def test_playlist_respects_window_and_popularity():
    tracks = [track(1, "A", 160, 4, 100), track(2, "B", 161, 4, 90), track(3, "C", 162, 4, 80)]
    picked, used = bc.build_playlist(tracks, grades=["great"], minutes=8, order="rank",
                                     max_per_artist=3, max_jump=6)
    assert [p["title"] for p in picked] == ["t1", "t2"] and used == 480


def test_playlist_skips_jumps_above_limit():
    tracks = [track(1, "A", 160, 3, 100), track(2, "B", 175, 3, 90), track(3, "C", 162, 3, 80)]
    picked, _ = bc.build_playlist(tracks, grades=["great"], minutes=60, order="rank",
                                  max_per_artist=3, max_jump=6)
    assert [p["title"] for p in picked] == ["t1", "t3"]


def test_playlist_caps_per_artist_and_filters_grade():
    tracks = [track(1, "A", 160, 3, 100), track(2, "A", 160, 3, 90),
              track(3, "A", 160, 3, 80, grade="ok"), track(4, "A", 160, 3, 70)]
    picked, _ = bc.build_playlist(tracks, grades=["great"], minutes=60, order="rank",
                                  max_per_artist=2, max_jump=6)
    assert [p["title"] for p in picked] == ["t1", "t2"]


def test_playlist_order_bpm_sorts_by_median():
    tracks = [track(1, "A", 162, 3, 100), track(2, "B", 158, 3, 90)]
    picked, _ = bc.build_playlist(tracks, grades=["great"], minutes=60, order="bpm",
                                  max_per_artist=3, max_jump=6)
    assert [p["title"] for p in picked] == ["t2", "t1"]


# --- conferência do download ----------------------------------------------------------

def test_check_download_accepts_matching_name():
    e = bc.new_entry("1", artist="Cradle of Filth", title="Lilith Immaculate", duration_s=372)
    assert bc.check_download(e, "Cradle Of Filth - Lilith Immaculate", 999.0) is None


def test_check_download_accepts_matching_duration_within_15s():
    e = bc.new_entry("1", artist="Cradle of Filth", title="Lilith Immaculate", duration_s=372)
    assert bc.check_download(e, "Outro nome", 380.0) is None


def test_check_download_rejects_wrong_track_and_says_why():
    e = bc.new_entry("1", artist="Cradle of Filth", title="Lilith Immaculate", duration_s=372)
    reason = bc.check_download(e, "Outro nome", 200.0)
    assert reason and "não bate" in reason


def test_check_download_rejects_unreadable_file():
    e = bc.new_entry("1", artist="A", title="T", duration_s=100)
    assert bc.check_download(e, "x", None)


# --- régua relida do config, sem medir de novo ---------------------------------------------

def test_regrade_uses_current_threshold_without_measuring():
    cfg = dict(CFG)
    # 8 de 11 segmentos (0.727): good com limiar 0.70, ok com 0.75
    segs = [{"start": 30.0 * i, "grid": 158.0 if i < 8 else 180.0} for i in range(11)]
    e = bc.new_entry("1", artist="A", title="T", duration_s=330)
    e["segments"] = segs
    cat = {"1": e}
    cfg["thresholds"] = {"great": 0.90, "good": 0.70, "ok": 0.55}
    bc.regrade(cat, cfg)
    assert e["grade"] == "good"
    cfg["thresholds"] = {"great": 0.90, "good": 0.75, "ok": 0.55}
    bc.regrade(cat, cfg)
    assert e["grade"] == "ok"


def test_playlist_fits_the_final_length_with_overlaps():
    # 300 s tracks, 600 s budget: raw sum fits two; with a 60 s overlap the second join
    # gives back 60 s, so two still fit (540 s) and the third (780 s) does not.
    tracks = [{"artist": f"A{i}", "title": "t", "median": 160.0, "grade": "great",
               "duration_s": 300.0, "rank": 100 - i} for i in range(5)]
    picked, used = bc.build_playlist(tracks, grades=["great"], minutes=10, order="rank",
                                     max_per_artist=3, max_jump=6, overlap_s=60.0)
    assert len(picked) == 2 and used == pytest.approx(540.0)
    picked, used = bc.build_playlist(tracks, grades=["great"], minutes=10, order="rank",
                                     max_per_artist=3, max_jump=6)
    assert len(picked) == 2 and used == pytest.approx(600.0)



# --- gênero, migração e janela do pedido (sem rede) ----------------------------------------

def test_config_artists_is_a_genre_dictionary():
    assert set(CFG["artists"]) == {"black-metal"}
    assert "Enslaved" in CFG["artists"]["black-metal"]
    assert CFG["migration_genre"] == "black-metal"


def test_migrate_genre_fills_only_entries_without_genre():
    cat = {"1": bc.new_entry("1", artist="A", title="T"),
           "2": bc.new_entry("2", artist="B", title="U", genre="doom")}
    assert bc.migrate_genre(cat, "black-metal") == 1
    assert cat["1"]["genre"] == "black-metal" and cat["2"]["genre"] == "doom"
    assert bc.migrate_genre(cat, "black-metal") == 0  # idempotent


def test_add_candidates_keeps_the_genre_of_the_search():
    cat = {}
    bc.add_candidates(cat, [{"id": 5, "artist": "Nile", "title": "Sarcophagus", "rank": 1,
                             "genre": "death"}])
    assert cat["5"]["genre"] == "death"


def test_genre_filter_and_empty_genre():
    cat = [bc.new_entry("1", artist="A", title="T", genre="black-metal"),
           bc.new_entry("2", artist="B", title="U", genre="doom")]
    assert [e["artist"] for e in bc.genre_filter(cat, "doom")] == ["B"]
    assert bc.genre_filter(cat, "jazz") == []
    assert len(bc.genre_filter(cat, None)) == 2


def test_search_plan_by_genre_and_by_artist():
    by_genre = {"black-metal": ["Enslaved", "Taake"], "doom": ["Candlemass"]}
    assert bc.search_plan(by_genre, genre="doom") == [("doom", "Candlemass")]
    assert bc.search_plan(by_genre, names=["Taake"]) == [("black-metal", "Taake")]
    assert len(bc.search_plan(by_genre)) == 3
    with pytest.raises(SystemExit):
        bc.search_plan(by_genre, names=["Sem Gênero"])
    with pytest.raises(SystemExit):
        bc.search_plan(by_genre, genre="jazz")


def test_scan_only_touches_the_requested_genre():
    cat = make_catalog()
    cat["1"]["genre"] = "doom"
    cat["2"]["genre"] = "black-metal"
    cat["3"]["genre"] = "black-metal"
    downloaded = []
    bc.scan(cat, CFG, download=lambda e: downloaded.append(e["title"]) or None,
            measure=lambda p: [], genre="black-metal")
    assert downloaded == ["Failing", "Fresh"] and cat["1"]["status"] == "candidate"


def test_window_cfg_overrides_only_the_given_bounds():
    w = bc.window_cfg(CFG, 170, 180)
    assert (w["target_min"], w["target_max"]) == (170, 180)
    assert (CFG["target_min"], CFG["target_max"]) == (155, 170)  # config untouched
    assert bc.window_cfg(CFG)["target_min"] == 155
    with pytest.raises(SystemExit):
        bc.window_cfg(CFG, 180, 170)


def test_window_changes_the_grade_without_measuring():
    segs = [{"start": 30.0 * i, "grid": 175.0} for i in range(10)]  # steady at 175
    e = bc.new_entry("1", artist="A", title="T", duration_s=300)
    e["segments"] = segs
    cat = {"1": e}
    bc.regrade(cat, CFG)
    assert e["grade"] == "bad"  # 175 is outside the config window 155..170
    bc.regrade(cat, bc.window_cfg(CFG, 170, 180))
    assert e["grade"] == "great"
