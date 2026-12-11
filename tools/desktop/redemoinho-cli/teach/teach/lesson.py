"""Active lesson state: `lesson.json` next to the latest script."""

from __future__ import annotations

import json
from pathlib import Path

from teach import config


def script_path() -> Path | None:
    return config.latest_script()


def lesson_path() -> Path | None:
    script = script_path()
    if script is None:
        return None
    path = script.parent / "lesson.json"
    return path if path.is_file() else None


def latest() -> dict | None:
    path = lesson_path()
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None
