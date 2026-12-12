"""Reviewed false positives of pii-scan (`.pii-scan-allow.json`, sec-202)."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ALLOW_FILE = ".pii-scan-allow.json"
ALLOW_KEYS = {"path", "category", "sha256", "reason"}


class ConfigError(Exception):
    """Erro de configuração. A mensagem nunca carrega o valor do padrão."""


def line_hash(text: str) -> str:
    return hashlib.sha256(text.rstrip("\r\n").encode("utf-8", errors="replace")).hexdigest()


def load_exceptions(repo: Path) -> set[tuple[str, str, str]]:
    """(path, category, line hash) of the reviewed false positives of the repo; broken refuses."""
    try:
        entries = json.loads((repo / ALLOW_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ConfigError(f"{ALLOW_FILE} ilegível ou JSON inválido")
    if not isinstance(entries, list) or not all(
            isinstance(e, dict) and set(e) == ALLOW_KEYS
            and all(isinstance(v, str) and v.strip() for v in e.values()) for e in entries):
        raise ConfigError(f"{ALLOW_FILE}: lista de objetos com path, category, sha256 e reason")
    return {(e["path"], e["category"], e["sha256"]) for e in entries}


def add_exception(repo: Path, where: str, category: str, reason: str) -> None:
    """Records the line at `[commit:]path:line` as a false positive; the value is never printed."""
    target, _, number = where.rpartition(":")
    commit, _, path = target.rpartition(":")
    if not path or not number.isdigit() or not reason.strip():
        raise ConfigError("use --except [commit:]arquivo:linha --category C --reason TEXTO")
    if commit:
        res = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"], capture_output=True)
        data = res.stdout if res.returncode == 0 else None
    else:
        data = (repo / path).read_bytes() if (repo / path).is_file() else None
    lines = [] if data is None else data.decode("utf-8", errors="replace").split("\n")
    if not 0 < int(number) <= len(lines):
        raise ConfigError(f"não achei a linha {where}")
    load_exceptions(repo)  # refuses to rewrite a broken file
    file = repo / ALLOW_FILE
    entries = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
    entries.append({"path": path, "category": category, "sha256": line_hash(lines[int(number) - 1]),
                    "reason": reason.strip()})
    file.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
