"""Texts shown to the end user live in i18n/<locale>.json, never in code.

pt-BR is the only locale; another one is added by dropping a new file in i18n/ and changing LOCALE.
"""
import json
from pathlib import Path

LOCALE = "pt-BR"
_BASE = Path(__file__).resolve().parents[2]         # CLI root (tools/desktop/redemoinho-cli)
_STRINGS = json.loads((_BASE / "i18n" / f"{LOCALE}.json").read_text(encoding="utf-8"))


def t(key, **kw):
    return _STRINGS[key].format(**kw) if kw else _STRINGS[key]


if __name__ == "__main__":
    import sys
    print(t(sys.argv[1], **dict(a.split("=", 1) for a in sys.argv[2:])))
