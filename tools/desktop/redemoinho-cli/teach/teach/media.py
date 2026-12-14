"""Media engine: the slides of Ctrl+3.

A slide is one thing on the board, of one kind:

- `image`: a file of the pool (png, jpg, webp, gif, svg).
- `video`: a file of the pool (mp4, webm, mov, m4v).
- `anim`: a built-in web animation (the generic 3D stage), named `anim:<id>`.

The order is fixed: animations first, then the pool in alphabetical order. The person moves
between slides by hand; nothing advances by itself. The vignette is not a slide: it lives in the
curtain (Ctrl+4).
"""

from __future__ import annotations

import urllib.parse
from pathlib import Path

VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}

ANIMATIONS = (
    {
        "name": "anim:hand",
        "label": "embaralhar na mão",
        "file": "stage.html",
        "preset": "cards-hand",
        "stage": "hand",
    },
    {
        "name": "anim:table",
        "label": "embaralhar na mesa",
        "file": "stage.html",
        "preset": "cards-table",
        "stage": "table",
    },
    {
        "name": "anim:carmen",
        "label": "semente no Carmenitas",
        "file": "stage.html",
        "preset": "carmen-seed",
        "stage": "carmen",
    },
)


def find(name: str) -> dict | None:
    for item in ANIMATIONS:
        if item["name"] == name:
            return item
    return None


def is_animation(name: str) -> bool:
    return find(name) is not None


def kind_of(path: Path) -> str:
    return "video" if path.suffix.lower() in VIDEO_EXT else "image"


def url_for(name: str) -> str:
    animation = find(name)
    if animation:
        query = urllib.parse.urlencode(
            {"preset": animation["preset"], "stage": animation["stage"]}
        )
        return f"/anim/{animation['file']}?{query}"
    return "/media/" + urllib.parse.quote(name)


def slides(pool: Path, extensions: set[str]) -> list[dict]:
    """All slides, in order: animations, then the pool files sorted by path."""
    items = [
        {
            "name": item["name"],
            "label": item["label"],
            "url": url_for(item["name"]),
            "kind": "anim",
            "size": 0,
            "mtime": 0,
        }
        for item in ANIMATIONS
    ]
    for path in sorted(pool.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in extensions:
            continue
        rel = path.relative_to(pool).as_posix()
        items.append(
            {
                "name": rel,
                "url": url_for(rel),
                "kind": kind_of(path),
                "size": path.stat().st_size,
                "mtime": int(path.stat().st_mtime),
            }
        )
    return items
