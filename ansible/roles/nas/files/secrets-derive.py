#!/usr/bin/env python3
"""Create the app secrets that are missing and derive every file that carries one (sec-208).

Runs on the NAS (ansible `script`), fed by a spec with no secret value: paths, owners and formats.
The value is born here, lives in <secrets_dir>/<svc>/<credential> (dir 0700, file 0600, hex) and goes
to the derived files here; it never reaches the controller, argv or the output. Nothing is ever
regenerated: a present secret is kept, a missing one is created, and a derived file is rewritten
only when its content, mode or owner differ. `check` reports without writing.

Spec (JSON, argv[1]): {secrets_dir, uid, gid, check, legacy_dir, caddy_dir, caddy_gid,
  credentials: [{name, svc, cred, bytes, user, caddy_file, caddy_format, app_dest, app_owner}]}
Output (JSON): {generated, moved, changed, missing} with names only.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import sys
import urllib.parse
from pathlib import Path

HEX = re.compile(r"^[0-9a-f]{32,128}$")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class SecretError(Exception):
    """A spec or a stored secret is invalid; the message never carries a value."""


def write_if_changed(path: Path, data: bytes, mode: int, uid: int, gid: int, check: bool) -> bool:
    """Atomic write; True when the file would change (content, mode or owner)."""
    try:
        st = path.stat()
        same = path.read_bytes() == data and (st.st_mode & 0o777) == mode and st.st_uid == uid and st.st_gid == gid
    except FileNotFoundError:
        same = False
    if same:
        return False
    if not check:
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.unlink(missing_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chown(tmp, uid, gid)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    return True


def ensure_dir(path: Path, mode: int, uid: int, gid: int, check: bool) -> None:
    if check:
        return
    path.mkdir(parents=True, exist_ok=True)
    os.chown(path, uid, gid)
    os.chmod(path, mode)


def derive_caddy(entry: dict, password: str) -> bytes:
    user, fmt = entry["user"], entry["caddy_format"]
    if fmt == "basic":
        return b"Basic " + base64.b64encode(f"{user}:{password}".encode())
    if fmt == "form_body":
        quote = urllib.parse.quote
        return f"username={quote(user, safe='')}&password={quote(password, safe='')}".encode()
    if fmt == "json_body":
        return json.dumps({"Username": user, "Pw": password}, separators=(",", ":")).encode()
    raise SecretError(f"{entry['name']}: caddy_format desconhecido")


def validate(spec: dict) -> None:
    for entry in spec["credentials"]:
        for key in ("name", "svc", "cred"):
            if not NAME.match(str(entry.get(key, ""))):
                raise SecretError(f"credencial com `{key}` inválido: {entry.get(key)!r}")
        if entry.get("caddy_file") and not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", entry["caddy_file"]):
            raise SecretError(f"{entry['name']}: caddy_file inválido")
        if entry.get("app_dest") and (".." in Path(entry["app_dest"]).parts or entry["app_dest"].startswith("/")):
            raise SecretError(f"{entry['name']}: app_dest precisa ser relativo ao HOME, sem `..`")


def run(spec: dict) -> dict:
    validate(spec)
    check, uid, gid = bool(spec.get("check")), int(spec["uid"]), int(spec["gid"])
    root, legacy = Path(spec["secrets_dir"]), Path(spec["legacy_dir"]) if spec.get("legacy_dir") else None
    out = {"generated": [], "moved": [], "changed": [], "missing": []}
    ensure_dir(root, 0o700, uid, gid, check)
    wants_caddy = any(e.get("caddy_file") for e in spec["credentials"])
    if wants_caddy:
        caddy = Path(spec["caddy_dir"])
        ensure_dir(caddy.parent, 0o755, uid, gid, check)
        ensure_dir(caddy, 0o750, uid, int(spec["caddy_gid"]), check)
    for entry in spec["credentials"]:
        name, folder = entry["name"], root / entry["svc"]
        path = folder / entry["cred"]
        ensure_dir(folder, 0o700, uid, gid, check)
        old = legacy / name if legacy else None
        source = path
        if not path.exists():
            if old is not None and old.is_file():
                out["moved"].append(name)
                if check:
                    source = old
                else:
                    os.replace(old, path)
            else:
                out["generated"].append(name)
                if check:
                    out["missing"].append(name)
                    continue
                write_if_changed(path, secrets.token_hex(int(entry.get("bytes", 16))).encode(), 0o600, uid, gid, False)
        if not check:
            os.chmod(path, 0o600)
            os.chown(path, uid, gid)
        password = source.read_text(encoding="utf-8").strip()
        if not HEX.match(password):
            raise SecretError(f"{name}: o segredo em {entry['svc']}/{entry['cred']} está fora do formato hex")
        if entry.get("caddy_file") and write_if_changed(
                Path(spec["caddy_dir"]) / entry["caddy_file"], derive_caddy(entry, password),
                0o640, uid, int(spec["caddy_gid"]), check):
            out["changed"].append(f"caddy:{entry['caddy_file']}")
        if entry.get("app_dest"):
            dest = Path(spec["home"]) / entry["app_dest"]
            ensure_dir(dest.parent, 0o700, uid, gid, check)
            if write_if_changed(dest, password.encode(), 0o400, int(entry["app_owner"]), gid, check):
                out["changed"].append(f"app:{entry['app_dest']}")
    if legacy and legacy.is_dir() and not check and not any(legacy.iterdir()):
        legacy.rmdir()
    return out


def main() -> int:
    try:
        print(json.dumps(run(json.loads(sys.argv[1])), sort_keys=True))
    except (SecretError, KeyError, ValueError, OSError) as error:
        print(f"secrets-derive: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
