"""The installed policy (`harness/`) and mechanism (`security/`): copy, overlay and source record."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base import paths
from redemoinho_cli.core.harness import drift
from redemoinho_cli.features.harness import common


# Installed next to the harness text: the gate and the helpers it imports, from this repository.
POLICY_SOURCES = (
    ("security", "gate.py", "gate.py"),
    ("security", "gate_common.py", "gate_common.py"),
    ("security", "gate_dispatch.py", "gate_dispatch.py"),
    ("security", "gate_security.py", "gate_security.py"),
    ("security", "gate_ask.py", "gate_ask.py"),
    ("security", "gate_render.py", "gate_render.py"),
    ("redemoinho_cli/base", "paths.py", "paths.py"),
    ("redemoinho_cli/base", "yaml_min.py", "yaml_min.py"),
    ("i18n", "pt-BR.json", "i18n/pt-BR.json"),
)


def install_policy_files(target):
    """Copy the gate (with its `gate_*` modules) and its helpers (paths, yaml_min, i18n) into an
    installed `security/`.

    Overwrites in place, so running it again leaves byte-identical files (idempotent). Returns the
    names that were actually present in this checkout, in declaration order.
    """
    target = Path(target)
    installed = []
    for folder, name, destination in POLICY_SOURCES:
        source = common.ROOT / folder / name
        if not source.is_file():
            continue
        target.mkdir(parents=True, exist_ok=True)
        (target / destination).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / destination)
        installed.append(destination)
    return installed


def text_sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def source_record(source, target, source_harness_text=None):
    """The lateral source.json: canonical source, its commit and the policy hash.

    Only `enforced.yaml` is installed now: the harness text is retired. The parameter keeps the
    signature stable for callers that already pass generated text."""
    source_policy = Path(source) / "enforced.yaml"
    return {
        "source": str(Path(source).resolve()),
        "commit": drift.git_commit(source),
        "source_sha256": drift.sha256_file(source_policy),
        "installed_sha256": drift.sha256_file(Path(target) / "enforced.yaml"),
        "generated": source_harness_text is not None,
    }


def harness_files(source):
    """Files of the installed policy: only `enforced.yaml`; the harness text is retired."""
    return ["enforced.yaml"] if (Path(source) / "enforced.yaml").is_file() else []


def security_files(source=None):
    """Mechanism artifacts copied into the installed `security/`, plus the rendered settings.json.

    `source` is accepted for symmetry with `harness_files`; the mechanism comes from this checkout,
    not from the canonical text source.
    """
    names = [destination for folder, name, destination in POLICY_SOURCES
             if (common.ROOT / folder / name).is_file()]
    names.append("settings.json")
    return list(dict.fromkeys(names))


def copy_harness(source, target):
    """Replace `target` with the policy (`enforced.yaml`) and install the mechanism next to it.

    The harness text (`HARNESS.md`, `CLAUDE.md`, `rules/`) is retired and never installed. Returns the
    render error text when settings.json could not be rendered, else None. Raises OSError when the
    policy is missing or the copy itself fails. Shared with `redemoinho harness update`."""
    source, target = Path(source), Path(target)
    security = target.parent / "security"
    policy = source / "enforced.yaml"
    if not policy.is_file():
        raise OSError(f"política ausente: {policy}")
    common.remove_path(target)
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(policy, target / "enforced.yaml")
    common.remove_path(security)
    install_policy_files(security)
    return _render_and_record(source, target, security)


# The overlay's own record: the files it installed in the copy (relative paths). Lives in state/
# (paths.state_dir()), next to update-previous.json. Only the names in it may be removed from the copy.
OVERLAY_RECORD = "harness-overlay.json"


# Never removed, whatever the record says: the installed declaration and the source record.
OVERLAY_KEEP = ("enforced.yaml", common.SOURCE_FILE)


def overlay_record_path():
    return paths.state_dir() / OVERLAY_RECORD


def read_overlay_record():
    """Names the overlay installed last time. No record yet: empty. Unreadable or malformed: OSError, so
    nothing is removed or rewritten over a record that cannot be read."""
    path = overlay_record_path()
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise OSError(f"registro do overlay ilegível: {path} ({error})") from error
    names = data.get("files") if isinstance(data, dict) else None
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise OSError(f"registro do overlay com formato inesperado: {path}")
    return set(names)


def write_overlay_record(names):
    """Replaces the record atomically (temporary file, then os.replace): a failure keeps the old one."""
    path = overlay_record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"files": sorted(names)}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# Text that the retired harness installed; it is removed on the next install or update.
RETIRED_HARNESS_TEXT = ("HARNESS.md", common.HISTORICAL_HARNESS, "CLAUDE.md", "ORIGEM.md",
                        "readme.md", "arch-format.md", "choke-point.md", "origin.md",
                        "session.example.json", "rules", "regras")


def _overlay_names(source):
    """Relative paths the overlay writes: only `enforced.yaml`, the policy the gate reads."""
    names = {"enforced.yaml"} if (Path(source) / "enforced.yaml").is_file() else set()
    return sorted(names)


def _removable(name):
    """A recorded name that may be removed: relative, inside the copy, and not one of OVERLAY_KEEP."""
    parts = Path(name).parts
    return (bool(parts) and not Path(name).is_absolute() and ".." not in parts
            and Path(name).name not in OVERLAY_KEEP)


def overlay_harness(source, target):
    """Refresh the installed policy (`redemoinho harness update`) and drop the retired text.

    Writes `enforced.yaml` over `target` and removes `HARNESS.md`, `CLAUDE.md`, `rules/` and the other
    text files from the old layout. `enforced.yaml`, `source.json` and files the person added stay.
    Returns the render error text or None. Raises OSError when the policy is missing or a copy fails."""
    source, target = Path(source), Path(target)
    security = target.parent / "security"
    if not (source / "enforced.yaml").is_file():
        raise OSError(f"fonte da política ausente: {source}")
    written = _overlay_names(source)
    previous = read_overlay_record()
    stale = set(previous - set(written)) | {name for name in RETIRED_HARNESS_TEXT if name not in written}
    write_overlay_record(previous | set(written) | stale)
    target.mkdir(parents=True, exist_ok=True)
    _write_over(source / "enforced.yaml", target / "enforced.yaml")
    for name in sorted(stale):
        if not _removable(name):
            continue
        path = target / name
        if path.is_dir() and not path.is_symlink():
            common.remove_path(path)
        elif path.is_file() or path.is_symlink():
            path.unlink()
    install_policy_files(security)
    warning = _render_and_record(source, target, security)
    write_overlay_record(set(written))
    return warning


def _write_over(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        os.chmod(destination, 0o644)
    shutil.copy2(source, destination)


def _write_text_over(text, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        os.chmod(destination, 0o644)   # HARNESS.md is installed read-only
    destination.write_text(text, encoding="utf-8")


def _render_and_record(source, target, security):
    """Renders settings.json from the installed policy, writes its source.json."""
    rendered = subprocess.run(
        [sys.executable, str(security / "gate.py"), "render",
         "--harness", str(target), "--out", str(security / "settings.json")],
        capture_output=True, text=True)
    warning = None
    if rendered.returncode != 0:
        warning = (rendered.stderr or "").strip() or str(rendered.returncode)
    (target / common.SOURCE_FILE).write_text(
        json.dumps(source_record(source, target), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    return warning
