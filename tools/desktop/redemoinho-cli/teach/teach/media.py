"""Media engine: the slides of Ctrl+3.

A slide is one thing on the board, of one kind:

- `image`: a file of the pool (png, jpg, webp, gif, svg).
- `video`: a file of the pool (mp4, webm, mov, m4v).
- `anim`: a web animation (the generic 3D stage), named `anim:<id>`. Besides the built-in
  `anim:hand` and `anim:table`, a lesson can declare its own stage in `lesson.json` and list
  `anim:<stage id>` in `assets`; its preset file lives in the lesson folder under
  `anim/presets/<preset>.js`.

The order is fixed: animations first, then the pool in alphabetical order. The person moves
between slides by hand; nothing advances by itself. The vignette is not a slide: it lives in the
curtain (Ctrl+4).
"""

from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")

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
)


def animations(lesson: dict | None = None) -> list[dict]:
    """Built-in animations plus the stages the active lesson declares in its own folder."""
    items = [dict(item) for item in ANIMATIONS]
    if not isinstance(lesson, dict):
        return items
    raw_stages = lesson.get("stages")
    stages = {}
    if isinstance(raw_stages, list):
        for stage in raw_stages:
            if isinstance(stage, dict) and isinstance(stage.get("id"), str):
                stages[stage["id"]] = stage
    raw_assets = lesson.get("assets")
    seen = {item["name"] for item in items}
    for asset in raw_assets if isinstance(raw_assets, list) else ():
        if not isinstance(asset, str) or not asset.startswith("anim:") or asset in seen:
            continue
        stage_id = asset[len("anim:") :]
        stage = stages.get(stage_id)
        if stage is None or not NAME_RE.fullmatch(stage_id):
            continue
        preset = stage.get("preset")
        if not isinstance(preset, str) or not NAME_RE.fullmatch(preset):
            continue
        items.append(
            {
                "name": asset,
                "label": str(stage.get("label") or stage_id),
                "file": "stage.html",
                "preset": preset,
                "stage": stage_id,
            }
        )
        seen.add(asset)
    return items


def find(name: str, lesson: dict | None = None) -> dict | None:
    for item in animations(lesson):
        if item["name"] == name:
            return item
    return None


def is_animation(name: str, lesson: dict | None = None) -> bool:
    return find(name, lesson) is not None


def kind_of(path: Path) -> str:
    return "video" if path.suffix.lower() in VIDEO_EXT else "image"


def url_for(name: str, lesson: dict | None = None) -> str:
    animation = find(name, lesson)
    if animation:
        query = urllib.parse.urlencode(
            {"preset": animation["preset"], "stage": animation["stage"]}
        )
        return f"/anim/{animation['file']}?{query}"
    return "/media/" + urllib.parse.quote(name)


def slides(pool: Path, extensions: set[str], lesson: dict | None = None) -> list[dict]:
    """All slides, in order: animations, then the pool files sorted by path."""
    items = [
        {
            "name": item["name"],
            "label": item["label"],
            "url": url_for(item["name"], lesson),
            "kind": "anim",
            "size": 0,
            "mtime": 0,
        }
        for item in animations(lesson)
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
