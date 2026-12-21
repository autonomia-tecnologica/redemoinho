#!/usr/bin/env python3
"""Merge the optional media Authelia fragments into the core configuration.

The core and the fragments are text, not parsed YAML: the core has Authelia template expressions
(``{{ env ... }}`` / ``{{ secret ... }}``) that are not valid YAML on their own. The merge is
therefore text-based, but it is idempotent and does not depend on a comment marker:

* an access rule is identified by its first domain (``books.``, ``streaming.``...);
* a client is identified by its ``client_id``;
* items already present in the core are skipped, so a core that already carries the media rules
  and the Photos client is left untouched (the old marker-based merge failed there);
* missing rules go before the wildcard rule of ``access_control``; missing clients go at the end
  of the ``identity_providers.oidc.clients`` list.

A core without the wildcard or without the clients list is a real structural problem: the script
fails closed with a clear message instead of guessing an insertion point.

Usage:
    merge_extras.py CORE ACCESS_CONTROL_FRAGMENT OIDC_CLIENTS_FRAGMENT
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ITEM = re.compile(r"^(?P<indent>\s*)-\s+")
DOMAIN_KEY = re.compile(r"^\s*-\s*domain:\s*$")
CLIENT_ID = re.compile(r"^\s*-\s*client_id:\s*['\"]?(?P<id>[A-Za-z0-9_.-]+)")


class MergeError(Exception):
    """The core does not have the insertion point the fragment needs."""


def _fragment_items(path: Path, key: str) -> list[tuple[int, list[str]]]:
    """[(indent, lines)] of the top-level ``key:`` sequence items in a small YAML fragment."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((n for n, line in enumerate(lines) if line.strip() == f"{key}:"), None)
    if start is None:
        raise MergeError(f"{path}: falta a chave de topo {key!r}")
    items: list[tuple[int, list[str]]] = []
    current: list[str] = []
    indent = 0
    for line in lines[start + 1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            if current:
                current.append(line)
            continue
        lead = len(line) - len(line.lstrip(" "))
        if line.lstrip().startswith("- ") and (not current or lead == indent):
            if current:
                items.append((indent, _trim(current)))
            indent = lead
            current = [line]
        elif current:
            current.append(line)
        elif lead == 0 and not line.startswith(" "):
            break
    if current:
        items.append((indent, _trim(current)))
    return [item for item in items if item[1]]


def _trim(lines: list[str]) -> list[str]:
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def _domain(item: list[str]) -> str | None:
    """First domain of an access rule, as the host label used for presence detection."""
    for index, line in enumerate(item):
        match = DOMAIN_KEY.match(line)
        if not match:
            continue
        owner = len(line) - len(line.lstrip(" "))
        for following in item[index + 1:]:
            if not following.strip():
                continue
            indent = len(following) - len(following.lstrip(" "))
            if indent <= owner:
                break
            text = following.lstrip()
            if not text.startswith("- "):
                continue
            value = text[2:].strip()
            if len(value) >= 2 and value[0] in "'\"" and value[-1] == value[0]:
                value = value[1:-1]
            label = value.split(".", 1)[0]
            return f"{label}." if label else None
        return None
    return None


def _client_id(item: list[str]) -> str | None:
    for line in item:
        match = CLIENT_ID.match(line)
        if match:
            return match.group("id")
    return None


def _indent(items: list[tuple[int, list[str]]], target: int) -> list[str]:
    """Lines of the fragment items re-indented to `target`, in order."""
    out: list[str] = []
    for source, lines in items:
        for line in lines:
            if not line.strip():
                out.append("")
            else:
                out.append(" " * max(0, target - source) + line)
    return out


def _wildcard_line(lines: list[str]) -> int | None:
    """Line number of the `- domain:` item whose first domain is the `*` wildcard."""
    starts = [n for n, line in enumerate(lines) if DOMAIN_KEY.match(line)]
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        block = "\n".join(lines[start:end])
        if re.search(r"^\s*-\s*['\"]?\*\.", block, re.MULTILINE):
            return start
    return None


def _clients_block(lines: list[str]) -> tuple[int, int] | None:
    """(key line, insertion line) of `identity_providers.oidc.clients`, or None."""
    oidc = next((n for n, line in enumerate(lines) if line.strip() == "identity_providers:"), None)
    if oidc is None:
        return None
    clients = next(
        (n for n in range(oidc + 1, len(lines)) if lines[n].strip() == "clients:"),
        None,
    )
    if clients is None:
        return None
    indent = len(lines[clients]) - len(lines[clients].lstrip(" "))
    end = len(lines)
    for n in range(clients + 1, len(lines)):
        line = lines[n]
        if line.strip() and len(line) - len(line.lstrip(" ")) <= indent:
            end = n
            break
    return clients, end


def merge(core: str, access_fragment: str, clients_fragment: str) -> str:
    """Insert only the missing fragment items; an already-merged core comes back unchanged."""
    lines = core.splitlines()
    access = _fragment_items(Path(access_fragment), "rules")
    clients = _fragment_items(Path(clients_fragment), "clients")

    missing_access = [item for item in access if (_domain(item[1]) or "") not in "\n".join(lines)]
    # Match the real `client_id:` key, not any mention of the id in a comment.
    declared = set(re.findall(r"^\s*-?\s*client_id:\s*['\"]?([^'\"\s]+)", "\n".join(lines), re.MULTILINE))
    missing_clients = [item for item in clients if (_client_id(item[1]) or "") not in declared]

    if missing_access:
        at = _wildcard_line(lines)
        if at is None:
            raise MergeError(
                "não achei a regra curinga (`- domain:` com `*.`) em access_control; "
                "o núcleo precisa declará-la para o fragmento de mídia entrar antes dela"
            )
        target = len(lines[at]) - len(lines[at].lstrip(" "))
        block = _indent(missing_access, target)
        lines[at:at] = block

    if missing_clients:
        found = _clients_block(lines)
        if found is None:
            raise MergeError(
                "não achei `identity_providers.oidc.clients` no núcleo; "
                "o fragmento de clientes OIDC não tem onde entrar"
            )
        key_line, at = found
        key = lines[key_line]
        target = (len(key) - len(key.lstrip(" "))) + 2
        block = _indent(missing_clients, target)
        if at > 0 and lines[at - 1].strip():
            block = [""] + block
        lines[at:at] = block

    text = "\n".join(lines)
    if core.endswith("\n"):
        text += "\n"
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path)
    parser.add_argument("access", type=Path)
    parser.add_argument("clients", type=Path)
    args = parser.parse_args(argv)
    try:
        text = merge(
            args.core.read_text(encoding="utf-8"),
            str(args.access),
            str(args.clients),
        )
    except (MergeError, OSError) as exc:
        print(f"merge_extras: {exc}", file=sys.stderr)
        return 1
    args.core.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
