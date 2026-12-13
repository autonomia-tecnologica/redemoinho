"""Director and Shared: TV-style transitions with a fake clock, OBS, board and curtain."""

import importlib.util
import sys
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "teach"
sys.path.insert(0, str(ROOT))

from teach import director as D  # noqa: E402
from teach import server  # noqa: E402
from teach.board_app import chromium_running  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Host:
    """Fake OBS + board state."""

    def __init__(self):
        self.version = 0
        self.mode = "draw"
        self.media = ""
        self.transition = 0
        self.camera = "full"
        self.item_calls = []  # every (item, layout) the OBS would get
        self.events = []
        self.recoveries = 0

    def vignette_seconds(self):
        return 4.0

    def apply_target(self, kind, media, clear):
        changed = False
        mode = "media" if kind == "media" else "draw"
        if mode != self.mode:
            self.mode, changed = mode, True
        if kind == "media" and media != self.media:
            self.media, changed = media, True
        if clear:
            self.transition += 1
            changed = True
        self.events.append(("board", kind, self.version + 1 if changed else None))
        if not changed:
            return None
        self.version += 1
        return self.version

    def set_camera(self, layout, ink=None):
        self.camera = layout
        self.item_calls.append(("Câmera", layout))
        self.events.append(("camera", layout, ink))

    def focus_board(self):
        self.events.append(("window", "board"))

    def show_desktop(self):
        self.events.append(("window", "desktop"))

    def recover_board(self):
        self.recoveries += 1
        self.events.append(("recover",))


def make():
    clock, host, logs = Clock(), Host(), []
    d = D.Director(host, clock=clock, log=logs.append)
    d.reset("camera")
    return d, clock, host, logs


def advance(d, clock, ms):
    clock.t += ms / 1000
    return d.step()


def to_closed(d, clock):
    d.step()
    if d.phase == D.CLOSED:  # was holding the vignette or the pause
        return d.curtain["seq"]
    assert d.phase == D.CLOSING
    seq = d.curtain["seq"]
    advance(d, clock, 250)
    d.ack_curtain(seq, "closed")
    d.step()
    return seq


def finish(d, clock, host=None):
    """Drive a transition to its end acking everything promptly."""
    to_closed(d, clock)
    d.step()
    if host is not None and host.version:
        d.ack_board(host.version)
    advance(d, clock, 0)
    advance(d, clock, 150)
    if d.phase == D.OPENING:
        d.ack_curtain(d.curtain["seq"], "open")
        advance(d, clock, 350)


def test_camera_and_board_change_only_when_closed():
    d, clock, host, _ = make()
    d.request("draw")
    assert d.phase == D.CLOSING and d.curtain["want"] == "closed"
    assert host.version == 0 and host.mode == "draw" and host.camera == "full"
    seq = d.curtain["seq"]
    advance(d, clock, 100)
    assert host.version == 0 and host.camera == "full" and host.transition == 0
    d.ack_curtain(seq, "closed")
    d.step()
    assert d.phase == D.CLOSED
    assert host.transition == 1 and host.camera == "corner"
    assert host.version == 1


def test_curtain_opens_only_after_board_ack_plus_margin():
    d, clock, host, _ = make()
    d.request("media", media="a.png")
    to_closed(d, clock)
    assert d.curtain["want"] == "closed" and host.version == 1
    advance(d, clock, 200)
    assert d.curtain["want"] == "closed"  # no ack yet
    d.ack_board(0)  # stale version does not count
    advance(d, clock, 10)
    assert d.curtain["want"] == "closed"
    d.ack_board(1)
    advance(d, clock, 50)  # under the 100 ms margin
    assert d.curtain["want"] == "closed"
    advance(d, clock, 60)
    assert d.curtain["want"] == "open" and d.phase == D.OPENING
    assert d.curtain["open_ms"] == 350


def test_keys_in_a_row_make_one_close_one_open_with_the_last_target():
    d, clock, host, logs = make()
    d.request("draw")
    d.request("media", media="a.png")
    d.request("camera")
    d.request("draw")
    d.step()
    closes = d.curtain["seq"] - 1  # reset made seq 1
    assert closes == 1  # a single close command for all four keys
    to_closed(d, clock)
    d.step()
    d.ack_board(host.version)
    advance(d, clock, 200)
    assert d.curtain["want"] == "open"
    assert host.mode == "draw" and host.camera == "corner"
    assert d.program["kind"] == "draw"
    d.ack_curtain(d.curtain["seq"], "open")
    d.step()
    assert d.phase == D.OPEN
    assert len([m for m in logs if m.startswith("transition")]) == 1


def test_target_changed_while_waiting_board_repeats_swap_without_opening():
    d, clock, host, _ = make()
    d.request("media", media="a.png")
    to_closed(d, clock)
    first_open_seq = d.curtain["seq"]
    d.request("draw")
    d.ack_board(1)
    advance(d, clock, 50)
    assert d.curtain["want"] == "closed" and d.curtain["seq"] == first_open_seq
    assert host.mode == "draw" and host.version == 2
    d.ack_board(2)
    advance(d, clock, 200)
    assert d.curtain["want"] == "open"


def test_same_key_in_force_does_nothing():
    d, clock, host, _ = make()
    seq = d.curtain["seq"]
    d.request("camera")
    d.step()
    assert d.phase == D.OPEN and d.curtain["seq"] == seq and host.item_calls == []


def test_pause_round_trip_keeps_ink_and_does_not_swap_board():
    d, clock, host, _ = make()
    d.request("draw")
    finish(d, clock, host)
    assert d.phase == D.OPEN
    ink, version = host.transition, host.version
    d.request("pause")
    to_closed(d, clock)
    advance(d, clock, 500)
    assert d.phase == D.CLOSED and d.curtain["want"] == "closed"
    assert d.curtain["content"]["kind"] == "pause"
    assert host.transition == ink and host.version == version
    d.request("draw")
    d.step()
    advance(d, clock, 200)
    assert d.curtain["want"] == "open"
    assert host.transition == ink and host.version == version
    # leaving the pause for something else clears the ink
    d.ack_curtain(d.curtain["seq"], "open")
    d.step()
    d.request("pause")
    to_closed(d, clock)
    advance(d, clock, 50)
    d.request("media", media="a.png")
    d.step()
    assert host.transition == ink + 1


def test_vignette_expiry_goes_to_camera_opening_slowly():
    d, clock, host, logs = make()
    d.request("draw")
    finish(d, clock, host)
    d.request("vignette")
    to_closed(d, clock)
    d.ack_board(host.version)
    advance(d, clock, 200)
    assert d.phase == D.CLOSED and d.program["kind"] == "vignette"
    assert d.curtain["want"] == "closed" and d.curtain["content"] == {"kind": "vignette"}
    assert host.camera == "full"  # camera is live under the vignette
    advance(d, clock, 3000)
    assert d.program["kind"] == "vignette"
    advance(d, clock, 1100)  # past the 4 s deadline
    d.ack_board(host.version)
    advance(d, clock, 200)
    assert d.program["kind"] == "camera"
    assert d.curtain["want"] == "open" and d.curtain["open_ms"] == D.OPEN_FROM_VIGNETTE_MS
    assert d.curtain["content"]["kind"] == "plain"


def test_camera_layout_per_kind():
    assert D.camera_layout("camera") == "full"
    assert D.camera_layout("vignette") == "full"
    assert D.camera_layout("draw") == "corner"
    assert D.camera_layout("media") == "off"
    assert D.camera_layout("pause") == "off"
    assert D.camera_layout("desktop") == "desktop"
    d, clock, host, _ = make()
    for kind, layout in [("draw", "corner"), ("media", "off"), ("camera", "full")]:
        d.request(kind, media="a.png" if kind == "media" else "")
        finish(d, clock, host)
        assert host.camera == layout, kind


def test_draw_during_vignette_skips_the_camera():
    d, clock, host, _ = make()
    d.request("vignette")
    to_closed(d, clock)
    d.ack_board(host.version)
    advance(d, clock, 200)
    assert d.phase == D.CLOSED and d.program["kind"] == "vignette"
    host.events.clear()
    d.request("draw")
    d.step()
    d.ack_board(host.version)
    advance(d, clock, 200)
    assert d.program["kind"] == "draw"
    assert d.curtain["want"] == "open" and d.curtain["open_ms"] == 350
    kinds = [e[1] for e in host.events if e[0] == "board"]
    assert kinds == ["draw"]  # never through the camera
    assert host.camera == "corner"


def test_missing_board_ack_reloads_then_degrades_to_camera():
    d, clock, host, logs = make()
    d.request("media", media="a.png")
    d.step()
    advance(d, clock, 499)
    assert d.phase == D.CLOSING
    advance(d, clock, 2)  # close 250 + 250
    assert d.phase == D.CLOSED and host.version == 1
    advance(d, clock, 699)
    assert d.curtain["want"] == "closed"
    advance(d, clock, 2)  # board timeout 700 ms: try a reload, never open stale
    assert d.curtain["want"] == "closed"
    assert host.recoveries == 1
    assert any("recovering board" in m for m in logs)
    advance(d, clock, 1999)
    assert d.curtain["want"] == "closed" and d.program["kind"] == "media"
    advance(d, clock, 2)  # recovery exhausted: safe scene, camera full
    assert d.program["kind"] == "camera"
    assert host.camera == "full"
    assert d.curtain["want"] == "closed"
    advance(d, clock, 110)  # margin before opening
    assert d.curtain["want"] == "open"
    advance(d, clock, 350 + 250)
    assert d.phase == D.OPEN
    line = [m for m in logs if m.startswith("transition")]
    assert len(line) == 1
    assert "board offline" in line[0] and "board ack" in line[0]
    assert d._board_degraded is True
    # A new key starts a clean retry: the safe scene is not a permanent downgrade.
    d.request("draw")
    assert not d._board_degraded and not d._board_retry


def test_board_ack_after_recovery_clears_the_stale_flag():
    d, clock, host, logs = make()
    d.request("media", media="a.png")
    to_closed(d, clock)
    advance(d, clock, 700)
    assert d._board_retry and host.recoveries == 1
    d.ack_board(host.version)
    d.step()
    assert not d._board_retry and not d._board_degraded
    assert any("board recovered" in m for m in logs)
    advance(d, clock, 110)
    assert d.curtain["want"] == "open"


def test_never_disables_anything_but_the_camera_item():
    d, clock, host, _ = make()
    for kind in ["draw", "vignette", "pause", "desktop", "media", "camera", "draw"]:
        d.request(kind, media="a.png" if kind == "media" else "")
        to_closed(d, clock)
        advance(d, clock, 800)
        d.ack_board(host.version)
        advance(d, clock, 800)
        if d.phase == D.OPENING:
            d.ack_curtain(d.curtain["seq"], "open")
            d.step()
    assert host.item_calls and all(name == "Câmera" for name, _ in host.item_calls)


def test_min_opaque_before_opening():
    d, clock, host, _ = make()
    d.request("camera")  # same key: nothing
    d.request("draw")
    d.step()
    seq = d.curtain["seq"]
    d.ack_curtain(seq, "closed")
    d.step()
    d.ack_board(host.version)
    d.step()
    assert d.curtain["want"] == "closed"  # margin + min opaque still running
    advance(d, clock, 59)
    assert d.curtain["want"] == "closed"
    advance(d, clock, 50)
    assert d.curtain["want"] == "open"


def windows(host):
    return [e[1] for e in host.events if e[0] == "window"]


def test_desktop_never_forces_the_board_and_does_not_wait_for_it():
    d, clock, host, logs = make()
    d.request("desktop")
    d.step()
    d.ack_curtain(d.curtain["seq"], "closed")
    d.step()
    assert windows(host) == ["desktop"] and host.camera == "desktop"
    assert d.curtain["want"] == "closed" and d.curtain["content"] == {"kind": "plain"}
    advance(d, clock, 110)  # no board ack
    assert d.curtain["want"] == "open" and d.program["kind"] == "desktop"
    d.ack_curtain(d.curtain["seq"], "open")
    d.step()
    assert "FALLBACK" not in logs[-1]
    # pause leaves the windows alone, and going back keeps the board away
    host.events.clear()
    d.request("pause")
    finish(d, clock, host)
    assert windows(host) == []
    d.request("desktop")
    finish(d, clock, host)
    d.request("draw")
    finish(d, clock, host)
    assert windows(host) == ["desktop", "board"]


# ---- Shared (server side) ----------------------------------------------

def test_scene_table_is_the_only_place_with_scene_effects():
    from teach import scene

    assert set(scene.SCENES) == {"camera", "draw", "media", "vignette", "desktop", "pause"}
    assert scene.get("camera").camera == "full" and not scene.get("camera").ink
    assert scene.get("draw").camera == "corner" and scene.get("draw").ink
    assert scene.get("media").camera == "off" and scene.get("media").ink
    assert scene.get("vignette").camera == "full" and not scene.get("vignette").ink
    assert scene.get("desktop").window == "desktop" and not scene.get("desktop").waits_board
    assert scene.get("pause").window == "keep" and scene.get("pause").content == "pause"
    assert scene.SAFE in scene.SCENES


def test_state_carries_the_scene_descriptor_and_recovery_token():
    s = make_shared()
    state = s.state()
    assert state["scene"] == {
        "camera": "full", "ink": False, "board": "draw",
        "content": "plain", "window": "board", "waits_board": True,
    }
    assert state["recover"] == 0
    s.board.restart_if_dead = mock.Mock()
    s.recover_board()
    assert s.state()["recover"] == 1


def test_chromium_running_requires_the_exact_profile(tmp_path):
    board = tmp_path / "chromium"
    study = tmp_path / "chromium-study"
    proc = tmp_path / "proc"
    pid = proc / "123"
    pid.mkdir(parents=True)
    (pid / "cmdline").write_bytes(
        f"/usr/lib/chromium/chromium\0--user-data-dir={study}\0".encode()
    )
    assert not chromium_running(board, proc_root=proc)
    assert chromium_running(study, proc_root=proc)


SCENES = {"1": "Câmera", "2": "Desenho", "3": "Mídias", "4": "Vinheta", "5": "Desktop", "6": "Pausa"}


def make_shared():
    cfg = {"scenes": SCENES, "obs": {}, "media_extensions": [".png"], "media_pool": "/tmp/pool"}
    with mock.patch.object(server.Shared, "_load_media_state"):
        shared = server.Shared(cfg)
    shared.ensure_obs = mock.Mock()
    shared.focus_board = mock.Mock()
    shared.pool_items = mock.Mock(return_value=[])
    shared._persist_media = mock.Mock()
    return shared


def test_scene_returns_immediately_without_touching_obs():
    s = make_shared()
    started = time.monotonic()
    state = s.switch_scene("3")
    assert time.monotonic() - started < 0.1
    s.ensure_obs.assert_not_called()
    assert state["curtain"]["want"] == "closed"
    assert state["curtain"]["content"]["kind"] == "plain"
    assert state["mode"] == "draw" and state["transition"] == 0  # nothing moved yet


def test_state_contract_fields():
    s = make_shared()
    state = s.state()
    assert state["program"]["kind"] == "camera"
    assert set(state["curtain"]) == {"seq", "want", "content", "close_ms", "open_ms", "style"}
    assert state["curtain"]["style"] == "iris" and state["curtain"]["close_ms"] == 250
    assert state["mode"] in {"draw", "media"}


def test_vignette_scene_uses_vignette_content_and_never_cuts_obs():
    s = make_shared()
    state = s.switch_scene("4")
    assert state["curtain"]["content"] == {"kind": "vignette"}
    assert "cover" not in state
    s.ensure_obs.assert_not_called()


def test_board_version_and_transition_bump_when_applied():
    s = make_shared()
    assert s.apply_target("draw", "", True) == 1
    assert s.transition == 1
    assert s.apply_target("draw", "", False) is None
    assert s.apply_target("media", "a.png", False) == 2 and s.media == "a.png"
    assert s.state()["version"] == 2


def test_acks_and_long_poll():
    s = make_shared()
    s.ack({"client": "board", "version": 3})
    assert s.director.board_ack == 3
    s.ack({"client": "curtain", "seq": 1, "state": "open"})
    state = s.state()
    got = {}

    def waiter():
        got["state"] = s.wait_state(state["version"], state["curtain"]["seq"], timeout=5)

    t = threading.Thread(target=waiter)
    t.start()
    time.sleep(0.1)
    s.switch_scene("3")
    t.join(2)
    assert not t.is_alive()
    assert got["state"]["curtain"]["want"] == "closed"
    started = time.monotonic()
    s.wait_state(None, None, timeout=5)
    assert time.monotonic() - started < 0.5


def test_keys_5_and_6_are_desktop_and_pause():
    s = make_shared()
    s.switch_scene("5")
    assert s.director.target["kind"] == "desktop"
    s.switch_scene("6")
    assert s.director.target["kind"] == "pause"


def test_desktop_takes_the_board_off_its_monitor_and_brings_it_back():
    s = make_shared()
    del s.focus_board  # the real one
    s.cfg.update(board={"title": "Lousa"}, window={"work_output": "DP-2"})
    s.sway = mock.Mock()
    s.show_desktop()
    sent = [c.args[0] for c in s.sway.call_args_list]
    assert '[title="Lousa"] move container to workspace teach-board' in sent
    assert not any("fullscreen enable" in c or c.endswith("] focus") for c in sent)
    s.sway.reset_mock()
    s.focus_board()
    sent = [c.args[0] for c in s.sway.call_args_list]
    assert sent == [
        '[title="Lousa"] move container to output DP-2',
        '[title="Lousa"] fullscreen enable',
        '[title="Lousa"] focus',
    ]


def test_desktop_layout_turns_camera_and_ink_off():
    obs = server.Obs.__new__(server.Obs)
    calls = {}
    obs.item_id = mock.Mock(return_value=1)
    obs.set_item_enabled = lambda scene, name, enabled: calls.__setitem__(name, enabled)
    obs.request = mock.Mock(return_value={"baseWidth": 1920, "baseHeight": 1080})
    obs.set_camera_layout("desktop")
    assert calls == {"Ink": False, "Câmera": False, "Desktop (ponteiro)": True}
    calls.clear()
    obs.set_camera_layout("off")
    assert calls["Desktop (ponteiro)"] is False


# ---- OBS collection layout ---------------------------------------------


def load_collection():
    spec = importlib.util.spec_from_file_location("make_scenes", ROOT / "obs" / "make_scenes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_collection()


def test_collection_layout():
    c = load_collection()
    by_name = {s["name"]: s for s in c["sources"]}
    pipewire = [s for s in c["sources"] if s["id"] == "pipewire-screen-capture-source"]
    assert {s["name"]: s["settings"]["ShowCursor"] for s in pipewire} == {
        "Tela (DP-2)": False, "Desktop (ponteiro)": True}
    assert c["current_program_scene"] == "Program"
    names = {n for n, s in by_name.items() if s["id"] == "scene"}
    assert names == {"Program", "Câmera", "Ink"}
    uuid_name = {s["uuid"]: s["name"] for s in c["sources"]}
    layers = [uuid_name[i["source_uuid"]] for i in by_name["Program"]["settings"]["items"]]
    assert layers == ["Tela (DP-2)", "Câmera", "Ink", "Desktop (ponteiro)", "Curtain"]
    hidden = [uuid_name[i["source_uuid"]] for i in by_name["Program"]["settings"]["items"] if not i["visible"]]
    assert hidden == ["Desktop (ponteiro)"]  # only Ctrl+5 turns it on
    assert [f["id"] for f in by_name["Ink"]["filters"]] == ["color_key_filter_v2"]
    assert by_name["Ink"]["filters"][0]["settings"]["key_color"] == 4278190080
    ink_items = [uuid_name[i["source_uuid"]] for i in by_name["Ink"]["settings"]["items"]]
    assert ink_items == ["Tela (DP-2)"]
    cam = [uuid_name[i["source_uuid"]] for i in by_name["Câmera"]["settings"]["items"]]
    assert cam == ["Câmera indisponível", "Câmera (HDMI)"]
    curtain = by_name["Curtain"]
    assert curtain["id"] == "browser_source"
    assert curtain["settings"]["width"] == 1920 and curtain["settings"]["height"] == 1080
    assert "rgba(0, 0, 0, 0)" in curtain["settings"]["css"]
