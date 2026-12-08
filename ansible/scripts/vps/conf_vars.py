#!/usr/bin/env python3
"""Print one value of `instance/redemoinho.conf` for the legacy VPS `deploy.sh`.

The conf format has one owner, `tools/desktop/redemoinho-cli/src/values_cmd.py`; this wrapper reuses that
reader instead of keeping a second parser. The instance root follows the CLI (`REDEMOINHO_ROOT` +
`deploy.root`), so the legacy script and `redemoinho deploy` read the same file.

Usage:
    conf_vars.py KEY            # scalar as text (list as compact JSON)
    conf_vars.py --json KEY     # any value as JSON

Exit 1 names the missing key (never a value), so `deploy.sh` can fail closed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "tools" / "desktop" / "redemoinho-cli" / "src"
sys.path.insert(0, str(SRC))

import values_cmd  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = False
    if args[:1] == ["--json"]:
        as_json, args = True, args[1:]
    if len(args) != 1 or not args[0]:
        print("uso: conf_vars.py [--json] CHAVE", file=sys.stderr)
        return 2
    key = args[0]
    try:
        _, values = values_cmd.load_document(values_cmd.instance_root())
    except ValueError:
        print(f"conf_vars: não consegui ler {values_cmd.FILE_NAME}", file=sys.stderr)
        return 1
    if key not in values or values[key] in (None, ""):
        print(f"conf_vars: falta `{key}` em {values_cmd.FILE_NAME}", file=sys.stderr)
        return 1
    value = values[key]
    if as_json:
        print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    elif isinstance(value, (dict, list)):
        print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    else:
        print(str(value))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
