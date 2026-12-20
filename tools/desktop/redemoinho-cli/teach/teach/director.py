"""Director: TV-style transitions. One thread, injectable clock and ports.

The visible state is `program`; what the person last asked for is `target` (the last key wins,
nothing queues). Phases: OPEN -> CLOSING -> CLOSED -> OPENING -> OPEN. Everything that changes
what is under the curtain (OBS camera item, board mode/media, ink) happens only in CLOSED.
Contract and timings: docs/tools/teach/script/transitions.md.

Kinds: camera (Ctrl+1, camera full), draw (Ctrl+2, board with a medium camera in the lower right
corner), media (Ctrl+3, media engine, no camera), vignette (Ctrl+4, alone, then back to the camera
by itself), desktop (Ctrl+5, the screen capture full frame: no camera, no ink layer, board window
put away) and pause (Ctrl+6).

The host (Shared in production, a fake in tests) provides:
  vignette_seconds() -> float
  apply_target(kind, media, clear_ink) -> int | None   state only, cheap; new board version or None
  set_camera(layout, ink)                              OBS I/O, called without the lock; "full",
                                                       "corner", "off" or "desktop", and the
                                                       ink layer from the scene table
  focus_board()                                        window I/O, called without the lock
  show_desktop()                                       window I/O, called without the lock: takes
                                                       the board off the captured monitor
"""

from __future__ import annotations

import threading
import time

from teach import scene as scene_table
from teach.log import log as _log

OPEN, CLOSING, CLOSED, OPENING = "open", "closing", "closed", "opening"

CLOSE_MS = 250
OPEN_MS = 350
OPEN_FROM_VIGNETTE_MS = 600
MIN_OPAQUE = 0.060  # shortest time fully closed before opening
BOARD_MARGIN = 0.100  # M: grace after the board acked the new version
CURTAIN_SLACK = 0.250  # curtain ack fallback: duration + this
BOARD_TIMEOUT = 0.700
RECOVER_MS = 2000  # the board reloads; after this it is considered gone

STYLE = "iris"


def _plain_log(message: str) -> None:
    _log(message)


def key_of(kind: str, media: str = "") -> tuple[str, str]:
    return (kind, media if kind == "media" else "")


def camera_layout(kind: str) -> str:
    """The scene table owns every effect, including the camera layout."""
    return scene_table.camera_layout(kind)


def content_for(kind: str) -> dict:
    return scene_table.content_for(kind)


class Director:
    def __init__(self, host, *, clock=time.monotonic, log=_plain_log, cond=None):
        self.host = host
        self.clock = clock
        self.log = log
        self.cond = cond or threading.Condition(threading.RLock())
        self.phase = OPEN
        self.program = {"kind": "camera", "media": ""}
        self.target = {"kind": "camera", "media": ""}
        self.applied = key_of("camera")
        self.before_pause: tuple[str, str] | None = None
        self.curtain = {
            "seq": 0,
            "want": "open",
            "content": content_for("camera"),
            "close_ms": CLOSE_MS,
            "open_ms": OPEN_MS,
            "style": STYLE,
        }
        self.board_ack = 0
        self._board_ack_at = 0.0
        self._ack_closed_seq = -1
        self._ack_open_seq = -1
        self._camera: str | None = None
        self._ink: bool | None = None
        self._holding = False
        self._origin = "camera"
        self._vignette_deadline: float | None = None
        self._close_deadline = 0.0
        self._open_deadline = 0.0
        self._closed_at = 0.0
        self._wait: dict | None = None
        self._rec: dict | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._board_retry = False
        self._board_degraded = False

    # ---- public: requests and acks (never block, never do I/O) --------

    def reset(self, kind: str = "camera") -> None:
        """Start of a session: everything open on `kind`, no I/O (the host set the scene)."""
        with self.cond:
            self.phase = OPEN
            self.program = {"kind": kind, "media": ""}
            self.target = {"kind": kind, "media": ""}
            self.applied = key_of(kind)
            self.before_pause = None
            self._holding = False
            self._vignette_deadline = None
            self._wait = None
            self._rec = None
            self._board_retry = False
            self._board_degraded = False
            self._camera = camera_layout(kind)  # the host set the scene
            self._ink = scene_table.get(kind).ink
            self._bump("open", content_for(kind), OPEN_MS)
            self.cond.notify_all()

    def request(self, kind: str, *, media: str = "") -> None:
        with self.cond:
            now = self.clock()
            new = {"kind": kind, "media": media if kind == "media" else ""}
            content = content_for(kind)
            if key_of(kind, new["media"]) == key_of(self.target["kind"], self.target["media"]):
                # The same key is normally a no-op. It is the manual retry when the board
                # missed the last state: the person presses the key again and the director
                # reloads the board instead of leaving the curtain closed forever.
                if not (self._board_retry or self._board_degraded):
                    return
                self._board_retry = False
                self._board_degraded = False
            self.target = new
            if self.phase in (OPEN, OPENING):
                self._begin_record(now)
                self.phase = CLOSING
                self._bump("closed", content, OPEN_MS)
                self._close_deadline = now + (CLOSE_MS / 1000) + CURTAIN_SLACK
            elif self.phase == CLOSING:
                self._set_content(content, now)
            else:  # CLOSED
                if self._holding:
                    self._begin_record(now)
                    self._holding = False
                    self._vignette_deadline = None
                    self._closed_at = now
                    self._wait = {"version": None, "deadline": None, "ready_at": None}
                self._set_content(content, now)
            self.cond.notify_all()

    def ack_board(self, version: int) -> None:
        with self.cond:
            if int(version) > self.board_ack:
                self.board_ack = int(version)
                self._board_ack_at = self.clock()
                if self._board_retry or self._board_degraded:
                    self.log(f"board recovered at version {int(version)}")
                    self._board_retry = False
                    self._board_degraded = False
            self.cond.notify_all()

    def ack_curtain(self, seq: int, state: str) -> None:
        with self.cond:
            if state == "closed":
                self._ack_closed_seq = max(self._ack_closed_seq, int(seq))
            elif state == "open":
                self._ack_open_seq = max(self._ack_open_seq, int(seq))
            self.cond.notify_all()

    def snapshot(self) -> tuple[dict, dict]:
        with self.cond:
            program = dict(self.program)
            curtain = dict(self.curtain)
            curtain["content"] = dict(curtain["content"])
            return program, curtain

    # ---- thread ------------------------------------------------------

    def start(self) -> None:
        with self.cond:
            if self._thread is not None and self._thread.is_alive():
                return
            self._running = True
            self._thread = threading.Thread(target=self._run, name="director", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self.cond:
            self._running = False
            self.cond.notify_all()

    def _run(self) -> None:
        with self.cond:
            while self._running:
                try:
                    deadline = self._step_locked(self.clock())
                except Exception as exc:  # never kill the director
                    self.log(f"director failed: {type(exc).__name__}: {exc}")
                    deadline = None
                timeout = 0.5
                if deadline is not None:
                    timeout = min(timeout, max(0.0, deadline - self.clock()))
                self.cond.wait(timeout)

    # ---- state machine ------------------------------------------------

    def step(self) -> float | None:
        """Advance as far as possible; returns the next deadline (clock time) or None."""
        with self.cond:
            return self._step_locked(self.clock())

    def _step_locked(self, now: float) -> float | None:
        for _ in range(32):
            if not self._advance(now):
                break
            now = self.clock()
        return self._next_deadline()

    def _advance(self, now: float) -> bool:
        if self.phase == CLOSING:
            if self._ack_closed_seq >= self.curtain["seq"]:
                self._closed(now, fallback=False)
                return True
            if now >= self._close_deadline:
                self._closed(now, fallback=True)
                return True
            return False
        if self.phase == CLOSED:
            if self._holding:
                if self._vignette_deadline is not None and now >= self._vignette_deadline:
                    self._vignette_deadline = None
                    self._expire_vignette(now)
                    return True
                return False
            return self._advance_closed(now)
        if self.phase == OPENING:
            if self._ack_open_seq >= self.curtain["seq"]:
                self._opened(now, fallback=False)
                return True
            if now >= self._open_deadline:
                self._opened(now, fallback=True)
                return True
        return False

    def _advance_closed(self, now: float) -> bool:
        if self.applied != key_of(self.target["kind"], self.target["media"]):
            self._swap(now)
            return True
        wait = self._wait
        if wait is None:
            wait = self._wait = {"version": None, "deadline": None, "ready_at": None}
        if wait["ready_at"] is None:
            if wait["version"] is None or self.board_ack >= wait["version"]:
                margin = BOARD_MARGIN if wait["version"] is not None else 0.0
                acked_at = self._board_ack_at if wait["version"] is not None else now
                wait["ready_at"] = max(acked_at + margin, self._closed_at + MIN_OPAQUE)
                if self._rec is not None and wait["version"] is not None:
                    self._rec["board_ms"] = (acked_at - self._rec["swap_at"]) * 1000
            elif now >= wait["deadline"]:
                # The board did not acknowledge the new state. Do not open the curtain over
                # the old ink: reload the board and give it one more chance.
                if not self._board_retry:
                    self._board_retry = True
                    if self._rec is not None:
                        self._rec["board_fallback"] = True
                    self.log(f"board ack timeout version={wait['version']}; recovering board")
                    recover = getattr(self.host, "recover_board", None)
                    try:
                        if recover is not None:
                            recover()
                    except Exception as exc:  # the recovery itself must never kill the director
                        self.log(f"board recovery failed: {type(exc).__name__}: {exc}")
                    wait["deadline"] = now + (RECOVER_MS / 1000)
                    return True
                # The board is gone. Keep the class going on the safe scene (camera, no
                # board) instead of freezing on the curtain or showing stale content.
                if not self._board_degraded:
                    self._board_degraded = True
                    if self._rec is not None:
                        self._rec["board_ms"] = (now - self._rec["swap_at"]) * 1000
                        self._rec["degraded"] = True
                    self.log(f"board offline at version {wait['version']}; safe scene {scene_table.SAFE}")
                    self.target = {"kind": scene_table.SAFE, "media": ""}
                    self._swap(now)
                    return True
                wait["ready_at"] = max(now, self._closed_at + MIN_OPAQUE)
                if self._rec is not None:
                    self._rec["board_ms"] = (now - self._rec["swap_at"]) * 1000
            return True if wait["ready_at"] is not None else False
        if now >= wait["ready_at"]:
            self._finalize(now)
            return True
        return False

    def _closed(self, now: float, *, fallback: bool) -> None:
        self.phase = CLOSED
        self._closed_at = now
        self._holding = False
        self._wait = {"version": None, "deadline": None, "ready_at": None}
        if self._rec is not None:
            self._rec["close_ms"] = (now - self._rec["t0"]) * 1000
            self._rec["close_fallback"] = fallback

    def _swap(self, now: float) -> None:
        """Change what is under the closed curtain: camera, board mode/media, ink."""
        target = dict(self.target)
        kind, media = target["kind"], target["media"]
        spec = scene_table.get(kind)
        prev = self.applied
        new_key = key_of(kind, media)
        clear = True
        if kind == "pause":
            clear = False
            if prev[0] != "pause":
                self.before_pause = prev
        elif prev[0] == "pause" and self.before_pause == new_key:
            clear = False
            self.before_pause = None
        else:
            self.before_pause = None
        version = self.host.apply_target(kind, media, clear)
        self.applied = new_key
        self.program = {"kind": kind, "media": media}
        camera = camera_layout(kind)
        # OBS and window I/O must not hold the lock: requests and acks keep flowing
        self.cond.release()
        try:
            try:
                ensure = getattr(self.host, "ensure_program", None)
                if ensure is not None:
                    ensure()
            except Exception as exc:
                self.log(f"OBS program scene check failed: {type(exc).__name__}: {exc}")
            try:
                if camera != self._camera or spec.ink != self._ink:
                    self.host.set_camera(camera, spec.ink)
                    self._camera = camera
                    self._ink = spec.ink
            except Exception as exc:
                self.log(f"OBS camera failed: {type(exc).__name__}: {exc}")
            # pause leaves the windows alone: going back from it finds them as they were
            try:
                if spec.window == "desktop":
                    self.host.show_desktop()
                elif spec.window == "board":
                    self.host.focus_board()
            except Exception:
                pass
        finally:
            self.cond.acquire()
        done = self.clock()
        self._wait = {
            "version": version,
            "deadline": done + BOARD_TIMEOUT,
            "ready_at": None,
        }
        if not spec.waits_board or self._board_degraded:
            # the desktop puts the board off screen; a degraded board is already gone
            self._wait = {"version": None, "deadline": None, "ready_at": done + BOARD_MARGIN}
        if self._rec is not None:
            self._rec["swap_at"] = done

    def _finalize(self, now: float) -> None:
        target = self.target
        kind = target["kind"]
        self._wait = None
        if kind in ("vignette", "pause"):
            self._holding = True
            self._vignette_deadline = (
                now + self.host.vignette_seconds() if kind == "vignette" else None
            )
            self._end_record(now, hold=True)
            return
        open_ms = OPEN_FROM_VIGNETTE_MS if (self._origin == "vignette" and kind == "camera") else OPEN_MS
        self._bump("open", content_for(kind), open_ms)
        self.phase = OPENING
        self._open_deadline = now + open_ms / 1000 + CURTAIN_SLACK
        if self._rec is not None:
            self._rec["open_at"] = now

    def _opened(self, now: float, *, fallback: bool) -> None:
        self.phase = OPEN
        if self._rec is not None:
            self._rec["open_fallback"] = fallback
        self._end_record(now, hold=False)

    def _expire_vignette(self, now: float) -> None:
        """The vignette ran out: go to the camera, opening slowly out of the vignette."""
        self.target = {"kind": "camera", "media": ""}
        self._begin_record(now)
        self._holding = False
        self._closed_at = now
        self._wait = {"version": None, "deadline": None, "ready_at": None}
        self._set_content(content_for("camera"), now)

    # ---- curtain command, log -----------------------------------------

    def _bump(self, want: str, content: dict, open_ms: int) -> None:
        self.curtain["seq"] += 1
        self.curtain["want"] = want
        self.curtain["content"] = content
        self.curtain["open_ms"] = open_ms
        self.cond.notify_all()  # wake the long-polling curtain: the director thread has no other waker

    def _set_content(self, content: dict, now: float) -> None:
        """Change only the content of a closed (or closing) curtain; seq rises."""
        if content == self.curtain["content"] and self.curtain["want"] == "closed":
            return
        self._bump("closed", content, self.curtain["open_ms"])
        if self.phase == CLOSING:
            self._close_deadline = now + (CLOSE_MS / 1000) + CURTAIN_SLACK

    def _begin_record(self, now: float) -> None:
        if self._rec is None:
            self._origin = self.program["kind"]
            self._rec = {"t0": now, "from": self.program["kind"]}
            self._board_retry = False
            self._board_degraded = False

    def _end_record(self, now: float, *, hold: bool) -> None:
        rec, self._rec = self._rec, None
        if rec is None:
            return
        fallbacks = [
            name
            for name, flag in (
                ("curtain close", rec.get("close_fallback")),
                ("board ack", rec.get("board_fallback")),
                ("board offline", rec.get("degraded")),
                ("curtain open", rec.get("open_fallback")),
            )
            if flag
        ]
        parts = [f"close {rec.get('close_ms', 0):.0f} ms"]
        if "board_ms" in rec:
            parts.append(f"board {rec['board_ms']:.0f} ms")
        if hold:
            parts.append("stays closed")
        elif "open_at" in rec:
            parts.append(f"open {(now - rec['open_at']) * 1000:.0f} ms")
        parts.append(f"total {(now - rec['t0']) * 1000:.0f} ms")
        if fallbacks:
            parts.append("FALLBACK: " + ", ".join(fallbacks))
        self.log(f"transition {rec['from']} -> {self.program['kind']}: " + ", ".join(parts))

    def _next_deadline(self) -> float | None:
        if self.phase == CLOSING:
            return self._close_deadline
        if self.phase == OPENING:
            return self._open_deadline
        if self.phase == CLOSED:
            if self._holding:
                return self._vignette_deadline
            wait = self._wait
            if wait is None:
                return None
            if wait["ready_at"] is not None:
                return wait["ready_at"]
            return wait["deadline"]
        return None
