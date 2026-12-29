#!/usr/bin/env python3
"""Derive the Authelia pbkdf2-sha512 digest of an OIDC client secret, only when it is missing or stale.

Usage: authelia_digest.py SRC DST

SRC holds the plain secret (one line, the trailing newline is ignored); DST receives
`$pbkdf2-sha512$<iterations>$<salt>$<hash>` in Authelia's adapted base64, mode 0400. The secret never
goes to argv, the environment or the output: only the two paths do. DST is rewritten only when it is
absent or does not verify against SRC, so a rerun changes nothing. Prints `changed` or `ok`.
Standard library only; the roles run it with `ansible.builtin.script`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import sys

ITERATIONS = 310000
SCHEME = "pbkdf2-sha512"


def ab64_encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode().rstrip("=").replace("+", ".")


def ab64_decode(text: str) -> bytes:
    return base64.b64decode(text.replace(".", "+") + "=" * (-len(text) % 4))


def verifies(digest: str, secret: bytes) -> bool:
    parts = digest.strip().split("$")
    if len(parts) != 5 or parts[1] != SCHEME or not parts[2].isdigit():
        return False
    try:
        salt, expected = ab64_decode(parts[3]), ab64_decode(parts[4])
    except ValueError:
        return False
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha512", secret, salt, int(parts[2])), expected)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: authelia_digest.py SRC DST", file=sys.stderr)
        return 2
    src, dst = argv
    secret = open(src, "rb").read().rstrip(b"\n")
    if not secret:
        print(f"{src}: segredo vazio", file=sys.stderr)
        return 1
    try:
        current = open(dst, encoding="utf-8").read()
    except OSError:
        current = ""
    if current and verifies(current, secret):
        print("ok")
        return 0
    salt = os.urandom(16)
    value = hashlib.pbkdf2_hmac("sha512", secret, salt, ITERATIONS)
    tmp = dst + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o400)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(f"${SCHEME}${ITERATIONS}${ab64_encode(salt)}${ab64_encode(value)}\n")
    os.chmod(tmp, 0o400)
    os.replace(tmp, dst)
    print("changed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
