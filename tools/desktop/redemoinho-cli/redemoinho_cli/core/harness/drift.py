"""Compares the installed policy with source.json and the canonical source.

`features.doctor.command` reports it and `features.harness.update` acts on it.

Stdlib only. All end-user text comes from i18n/pt-BR.json (`doctor.*` keys).
"""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from redemoinho_cli.base import paths
from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.config import store

SOURCE_FILE = "source.json"


def harness_dir():
    """The installed harness directory: AT_HARNESS_DIR overrides it, as in lib.py.

    Without that override it is `<layout root>/harness` (`paths.layout_root()`), also when
    AT_WS_INSTALL_DIR points at the clone (`.../app`).
    """
    return paths.harness_dir()


def sha256_file(path):
    path = Path(path)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit(path):
    """HEAD of the git worktree containing path, or None when it is not a git repository."""
    git = shutil.which("git")
    if not git:
        return None
    try:
        result = subprocess.run([git, "-C", str(path), "rev-parse", "HEAD"],
                                capture_output=True, text=True)
    except OSError:
        return None
    return (result.stdout.strip() or None) if result.returncode == 0 else None


def read_record(installed):
    """The source.json next to the installed policy, or an error string."""
    path = Path(installed) / SOURCE_FILE
    if not path.is_file():
        return None, t("doctor.source_json_missing", path=str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return None, t("doctor.source_json_invalid", path=str(path), error=str(error))
    if not isinstance(data, dict) or not isinstance(data.get("source"), str):
        return None, t("doctor.source_json_invalid", path=str(path), error="missing source")
    return data, None


def check(installed=None):
    """List of (level, message) from comparing the installed harness with source.json.

    level is "fail" (the doctor rejects the state), "drift" (the installed state changed) or
    "note" (informational, does not change the exit code).
    """
    if not store.harness_managed():
        return [("note", t("doctor.not_managed"))]
    installed = Path(installed) if installed is not None else harness_dir()
    issues = []
    record, error = read_record(installed)
    if error:
        return [("fail", error)]
    installed_policy = installed / "enforced.yaml"
    current_installed = sha256_file(installed_policy)
    expected_installed = record.get("installed_sha256")
    if current_installed is None:
        issues.append(("fail", t("doctor.installed_missing", path=str(installed_policy))))
    elif expected_installed != current_installed:
        issues.append(("drift", t("doctor.installed_edited")))

    source = Path(record["source"]).expanduser()
    if source.is_dir():
        current_source = sha256_file(source / "enforced.yaml")
        if current_source is not None and current_source != record.get("source_sha256"):
            issues.append(("drift", t("doctor.canonical_changed")))
        expected_commit = record.get("commit")
        current_commit = git_commit(source)
        if expected_commit != current_commit:
            issues.append(("drift", t("doctor.commit_changed",
                                      expected=expected_commit or "?", current=current_commit or "?")))
    else:
        issues.append(("note", t("doctor.source_missing", path=str(source))))
    return issues
