#!/usr/bin/env python3
"""apply-env: project OS env vars declared in env/manifest.yaml onto live targets.

The dotfiles repo is the single source of truth for OS-level environment:
plain values live in the manifest, secrets live encrypted in secrets.enc.yaml
(sops + age) and are referenced as "@<key>". This engine resolves the manifest
and writes/merges into each declared target (e.g. ~/.claude/settings.json,
~/.config/environment.d/*.conf). It is idempotent: re-running is a no-op once
the targets already match the manifest.

Targets implemented:
  settings_json:  merge `vars` into a JSON document at `merge_into`, drop
                   keys listed in `remove`, preserve everything else.
  environmentd:  own a whole ~/.config/environment.d/*.conf file; prune
                   legacy files listed in `prune_legacy`.
  env_file:      own a whole KEY=VALUE file (e.g. a consumer `.env`) at
                   `file`; writes dotenv-safe lines from `vars`.
  flags_file:    own a whole literal-lines file (e.g. an app's CLI flags
                   file) at `path`; content comes verbatim from `lines`.

A value written as "${NAME}" is read from the environment of this process (not a
secret; a missing variable stops the run with the name, never the value).

Usage:
  apply-env.py [--show] [--dry-run] [--target NAME]

Exit code 0 on success. English output (code convention).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "env" / "manifest.yaml"
_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class EngineError(Exception):
    """Fatal engine error with a user-facing message."""


def log(msg: str) -> None:
    print(msg)


def expand(path: str) -> Path:
    """Expand ~ and env vars in a manifest path, relative to CWD."""
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


def mask(value: str) -> str:
    """Mask a secret for display: keep a short prefix, hide the rest."""
    if value is None:
        return "<null>"
    if len(value) <= 8:
        return "*" * len(value)
    return value[:6] + "…" + "(len " + str(len(value)) + ")"


def load_secrets(manifest: dict) -> dict:
    """Decrypt the sops-encrypted secrets file once and return a plain dict."""
    secrets_rel = manifest.get("secrets_file", "secrets.enc.yaml")
    secrets_path = (REPO_ROOT / secrets_rel).resolve()
    if not secrets_path.is_file():
        raise EngineError(f"secrets file not found: {secrets_path}")
    if shutil.which("sops") is None:
        raise EngineError(
            "`sops` not found on PATH. Install it first: sudo pacman -S --needed age sops"
        )
    proc = subprocess.run(
        ["sops", "-d", str(secrets_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise EngineError(f"failed to decrypt {secrets_path}:\n{detail}")
    return yaml.safe_load(proc.stdout) or {}


def resolve_values(raw_vars: dict, secrets: dict) -> dict[str, tuple[object, bool]]:
    """Map var name -> (value, is_secret). '@key' pulls the value from secrets.

    A plain value keeps the type the manifest gave it, so a settings_json
    target can carry real JSON (bool, list, number) instead of the string
    "True" / "['x']". Text targets coerce to text in their own renderer.
    Secrets are always text.
    """
    resolved: dict[str, tuple[object, bool]] = {}
    for name, raw in raw_vars.items():
        if isinstance(raw, str) and raw.startswith("@"):
            key = raw[1:]
            if key not in secrets:
                raise EngineError(f"secret key not found in secrets file: @{key}")
            resolved[name] = (str(secrets[key]), True)
        elif isinstance(raw, str) and _ENV_REF.fullmatch(raw):
            env_name = _ENV_REF.fullmatch(raw).group(1)
            value = os.environ.get(env_name, "")
            if not value:
                raise EngineError(
                    f"environment variable {env_name} is not set for '{name}' "
                    "(export it before running apply-env; see env/manifest.yaml)"
                )
            resolved[name] = (value, False)
        else:
            resolved[name] = (raw, False)
    return resolved


# --------------------------------------------------------------------------- #
# Target handlers
# --------------------------------------------------------------------------- #

def atomic_write(path: Path, content: str) -> None:
    """Write content atomically (temp file + rename), creating parents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def render_settings_json(target: dict, resolved: dict) -> str:
    """Return the full JSON document to write for a settings_json target."""
    path = expand(target["path"])
    merge_into: list[str] = target.get("merge_into", [])
    remove: list[str] = target.get("remove", [])

    if path.is_file():
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise EngineError(f"invalid JSON in {path}: {exc}") from exc
    else:
        doc = {}

    # Navigate/create the subtree at merge_into.
    node = doc
    for key in merge_into:
        if not isinstance(node, dict):
            raise EngineError(f"{path}: '{key}' of merge_into is not a JSON object")
        if key not in node:
            node[key] = {}
        node = node[key]
    if not isinstance(node, dict):
        raise EngineError(f"{path}: merge target is not a JSON object")

    for name, (value, _is_secret) in resolved.items():
        node[name] = value
    for stale in remove:
        node.pop(stale, None)

    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def render_environmentd(target: dict, resolved: dict) -> str:
    """Return the KEY=VALUE content for an environmentd target."""
    lines = [f"{name}={value}" for name, (value, _is_secret) in sorted(resolved.items())]
    return "\n".join(lines) + ("\n" if lines else "")


_DOTENV_SAFE = re.compile(r"^[A-Za-z0-9_.:/@%+=,\-]+$")


def _dotenv_value(value: object) -> str:
    """Quote a value for dotenv when it holds characters (spaces, quotes,
    hashes, ...) that naive loaders would misparse; deterministic/idempotent."""
    value = str(value)
    if value == "" or _DOTENV_SAFE.fullmatch(value) is None:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def render_env_file(target: dict, resolved: dict) -> str:
    """Return the dotenv KEY=VALUE content for an env_file target."""
    lines = [
        f"{name}={_dotenv_value(value)}"
        for name, (value, _is_secret) in sorted(resolved.items())
    ]
    return "\n".join(lines) + ("\n" if lines else "")


def render_flags_file(target: dict, resolved: dict) -> str:
    """Return the whole content for a flags_file target.

    Not KEY=VALUE: some tools read a plain list of CLI flags (one per line, `#`
    comments allowed). The manifest is the only author, so the file never
    drifts from what is committed.
    """
    lines = [str(line) for line in target.get("lines", [])]
    return "\n".join(lines) + ("\n" if lines else "")


def prune_legacy_files(target: dict) -> list[Path]:
    """Resolve files listed in prune_legacy that exist, to be removed."""
    if "file" not in target:
        return []
    own = expand(target["file"])
    removed: list[Path] = []
    for name in target.get("prune_legacy", []):
        candidate = own.parent / name
        if candidate.is_file() and candidate.resolve() != own.resolve():
            removed.append(candidate)
    return removed


def run_target(handler, target: dict, resolved: dict, dry_run: bool) -> None:
    path = expand(target["path"]) if "path" in target else expand(target["file"])
    content = handler(target, resolved)
    legacy = prune_legacy_files(target)

    existing = path.read_text(encoding="utf-8") if path.is_file() else None
    if existing == content and not legacy:
        log(f"  [ok]   {path}  (unchanged)")
        return

    if existing != content:
        action = "write" if existing is None else "overwrite"
        if dry_run:
            log(f"  [dry]  {action} {path}")
        else:
            atomic_write(path, content)
            log(f"  [done] {action} {path}")

    for stale in legacy:
        if dry_run:
            log(f"  [dry]  remove {stale}")
        else:
            stale.unlink()
            log(f"  [done] remove {stale}")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

HANDLERS = {
    "settings_json": render_settings_json,
    "environmentd": render_environmentd,
    "env_file": render_env_file,
    "flags_file": render_flags_file,
}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Apply env manifest to OS targets.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="path to manifest.yaml")
    parser.add_argument("--target", help="apply only this target (by name)")
    parser.add_argument("--dry-run", action="store_true", help="show planned changes without writing")
    parser.add_argument("--show", action="store_true", help="print resolved vars (secrets masked) and exit")
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest).resolve()
    if not manifest_path.is_file():
        raise EngineError(f"manifest not found: {manifest_path}")
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}

    targets = manifest.get("targets", [])
    if args.target:
        targets = [t for t in targets if t.get("name") == args.target]
        if not targets:
            raise EngineError(f"no target named '{args.target}' in {manifest_path}")

    secrets = load_secrets(manifest)

    if args.show:
        for t in targets:
            resolved = resolve_values(t.get("vars", {}), secrets)
            print(f"#{t.get('name')}  ({t.get('type')} → {t.get('path') or t.get('file')})")
            for name, (value, is_secret) in resolved.items():
                shown = mask(value) if is_secret else value
                print(f"  {name}={shown}")
        return 0

    for t in targets:
        ttype = t.get("type")
        if ttype not in HANDLERS:
            raise EngineError(f"unknown target type '{ttype}' for '{t.get('name')}'")
        print(f"# {t.get('name')}  ({ttype})")
        resolved = resolve_values(t.get("vars", {}), secrets)
        run_target(HANDLERS[ttype], t, resolved, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except EngineError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
