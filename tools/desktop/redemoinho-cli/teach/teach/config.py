"""Configuration and paths for teach-helper."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # tools/desktop/redemoinho-cli/teach
REPO = ROOT.parents[3]  # the checkout; `instance/` (the person's own content) is inside it
CONFIG_PATH = ROOT / "config.json"
CACHE = Path.home() / ".cache" / "teach-helper"
STATE = CACHE / "server.json"
SERVER_LOG = CACHE / "server.log"
LESSON_FILE = CACHE / "lesson"  # slug of the lesson chosen by `redemoinho teach start <lesson>`


def load() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def expand(value: str) -> Path:
    return Path(value).expanduser()


def repo_path(value: str) -> Path:
    """Caminho absoluto ou relativo ao checkout (models/, scripts_dir/)."""
    path = Path(value)
    return path if path.is_absolute() else REPO / path


def models_dir(cfg: dict | None = None) -> Path:
    """Pasta central de modelos baixados (gitignorada)."""
    return repo_path((cfg or load()).get("models_dir", "models"))


def whisper_model(cfg: dict | None = None) -> Path:
    """Modelo do faster-whisper: pasta local, por padrão em models/."""
    return repo_path((cfg or load()).get("whisper_model", "models/faster-whisper-medium"))


def whisper_python(cfg: dict | None = None) -> str:
    """Intérprete com faster-whisper instalado (o do venv configurado)."""
    return (cfg or load()).get("whisper_python") or sys.executable


def pool_dir(cfg: dict | None = None) -> Path:
    return expand((cfg or load())["media_pool"])


def output_dir(cfg: dict | None = None) -> Path:
    return expand((cfg or load())["output_dir"])


def scripts_dir(cfg: dict | None = None) -> Path:
    value = (cfg or load())["scripts_dir"]
    path = Path(value)
    return path if path.is_absolute() else REPO / path


def lessons(cfg: dict | None = None) -> list[str]:
    """Slugs of the lessons, newest first. A lesson is a folder of scripts/ with a lesson.json;
    the script (script.md) and the study guide are optional, so a free-form video needs neither."""
    base = scripts_dir(cfg)
    if not base.exists():
        return []
    marks = {}
    for marker in ("lesson.json", "script.md"):
        for path in base.glob(f"*/{marker}"):
            marks[path.parent.name] = max(marks.get(path.parent.name, 0), path.stat().st_mtime)
    return sorted(marks, key=lambda name: marks[name], reverse=True)


def _plain(text: str) -> str:
    import re
    import unicodedata

    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def _by_title(name: str, available: list[str], cfg: dict | None) -> str | None:
    """The lesson whose title (or folder) matches `name`, ignoring case and accents."""
    wanted = _plain(name)
    base = scripts_dir(cfg)
    for slug in available:
        try:
            title = json.loads((base / slug / "lesson.json").read_text(encoding="utf-8")).get("title", "")
        except (OSError, json.JSONDecodeError):
            title = ""
        if wanted in (_plain(slug), _plain(title)):
            return slug
    return None


def lesson_titles(cfg: dict | None = None) -> list[tuple[str, str]]:
    """(folder, title) of each lesson, newest first; used by `redemoinho teach lessons` and completion."""
    base = scripts_dir(cfg)
    rows = []
    for slug in lessons(cfg):
        try:
            title = json.loads((base / slug / "lesson.json").read_text(encoding="utf-8")).get("title", "")
        except (OSError, json.JSONDecodeError):
            title = ""
        rows.append((slug, title or slug))
    return rows


def resolve_lesson(name: str | None = None, cfg: dict | None = None) -> str:
    """The lesson to work on: `name` if given (it must exist), else the last one started
    (if it still exists), else the newest one."""
    available = lessons(cfg)
    if name:
        if name not in available:
            name = _by_title(name, available, cfg) or name
        if name not in available:
            have = ", ".join(available) or "nenhuma"
            raise ValueError(f"lesson `{name}` não existe em scripts/; existem: {have}")
        return name
    if not name:
        try:
            last = LESSON_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            last = ""
        if last in available:
            return last
    if not available:
        raise ValueError("nenhuma lesson em scripts/; crie uma com `redemoinho teach lesson new <nome>`")
    return available[0]


def set_active_lesson(name: str | None) -> None:
    """Remember the chosen lesson (None forgets it: the newest lesson is used again)."""
    if name is None:
        LESSON_FILE.unlink(missing_ok=True)
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    LESSON_FILE.write_text(name + "\n", encoding="utf-8")


def record_dir(lesson: str, cfg: dict | None = None) -> Path:
    """Where the takes of a lesson go: <output_dir>/<lesson>/recordings/."""
    return output_dir(cfg) / lesson / "recordings"


def render_dir(lesson: str, cfg: dict | None = None) -> Path:
    """Where the polished videos of a lesson go: <output_dir>/<lesson>/renders/."""
    return output_dir(cfg) / lesson / "renders"


def latest_script() -> Path | None:
    base = scripts_dir()
    if not base.exists():
        return None
    try:
        chosen = LESSON_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        chosen = ""
    if chosen and (base / chosen / "script.md").is_file():
        return base / chosen / "script.md"
    if chosen and (base / chosen).is_dir():
        return None  # a lesson without roteiro: nothing to print or check
    candidates = sorted(
        base.glob("*/script.md"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


def ensure_dirs(cfg: dict | None = None) -> None:
    cfg = cfg or load()
    CACHE.mkdir(parents=True, exist_ok=True)
    pool_dir(cfg).mkdir(parents=True, exist_ok=True)
    output_dir(cfg).mkdir(parents=True, exist_ok=True)
    scripts_dir(cfg).mkdir(parents=True, exist_ok=True)


def read_state() -> dict | None:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_state(data: dict) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def clear_state() -> None:
    try:
        STATE.unlink()
    except FileNotFoundError:
        pass
