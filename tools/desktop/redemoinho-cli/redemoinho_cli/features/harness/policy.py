"""The installed policy (`harness/`) and mechanism (`security/`): copy, overlay and source record."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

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
    ("security", "gate_context.py", "gate_context.py"),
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

    Only the policy is installed; no text file is copied. Returns the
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


def overlay_harness(source, target):
    """Refresh the installed policy (`redemoinho harness update`) by replacing the managed copy."""
    return copy_harness(source, target)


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
