"""The one scene table: every scene declares all of its effects here.

The director never decides a scene effect on its own. It reads a `Scene` and applies it
under the closed curtain: camera layout, ink layer, board mode, curtain content, window
policy and whether the board must acknowledge the new state before the curtain opens.

Keep this module pure (no I/O, no clock): the director and the tests depend on it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scene:
    camera: str  # "full", "corner", "off" or "desktop"
    ink: bool  # the OBS Ink layer (the drawing over the camera)
    board: str  # what the board paints: "draw" or "media"
    content: str  # what the curtain shows while closed: "plain", "vignette" or "pause"
    window: str  # "board" (bring it home), "desktop" (take it away) or "keep"
    waits_board: bool = True  # False: open without waiting for a board ack

    def as_dict(self) -> dict:
        return {
            "camera": self.camera,
            "ink": self.ink,
            "board": self.board,
            "content": self.content,
            "window": self.window,
            "waits_board": self.waits_board,
        }


SCENES: dict[str, Scene] = {
    "camera": Scene("full", False, "draw", "plain", "board"),
    "draw": Scene("corner", True, "draw", "plain", "board"),
    "media": Scene("off", True, "media", "plain", "board"),
    "vignette": Scene("full", False, "draw", "vignette", "board"),
    "desktop": Scene("desktop", False, "draw", "plain", "desktop", waits_board=False),
    "pause": Scene("off", True, "draw", "pause", "keep"),
}

# A scene that does not need the board. When the board is gone, the director degrades to
# it instead of opening the curtain over stale ink.
SAFE = "camera"


def get(kind: str) -> Scene:
    try:
        return SCENES[kind]
    except KeyError as exc:
        raise ValueError(f"cena desconhecida: {kind}") from exc


def camera_layout(kind: str) -> str:
    return get(kind).camera


def content_for(kind: str) -> dict:
    return {"kind": get(kind).content}
