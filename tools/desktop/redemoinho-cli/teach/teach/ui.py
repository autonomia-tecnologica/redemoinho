"""Terminal look of `redemoinho teach`: the same colors as the `redemoinho` CLI.

The palette belongs to `redemoinho_cli` (decision arch-301: one owner of color
escapes), so this module imports them instead of copying. Under `redemoinho teach` the import is a
plain one; the standalone `python -m teach` (also how the background server starts) adds the CLI
folder of the checkout to `sys.path`. Without the CLI (or without a color terminal) everything
prints as plain text.
Texts live in `i18n/pt-BR.json`; the code only knows keys.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALE = "pt-BR"


def _load_cli():
    """The colors module of the redemoinho CLI, or None when it is not around."""
    try:
        from redemoinho_cli.base import colors

        return colors
    except ImportError:
        pass
    # standalone run (`python -m teach`): the CLI package sits in the folder above this extension
    candidate = ROOT.parent
    if (candidate / "redemoinho_cli").is_dir():
        sys.path.insert(0, str(candidate))
        try:
            from redemoinho_cli.base import colors

            return colors
        except ImportError:
            sys.path.remove(str(candidate))
    return None


_colors = _load_cli()


def _strings() -> dict[str, str]:
    try:
        data = json.loads((ROOT / "i18n" / f"{LOCALE}.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}


_STRINGS = _strings()


def t(key: str, **values) -> str:
    """The text for `key` (the key itself when missing), with `{name}` filled in."""
    template = _STRINGS.get(key, key)
    try:
        return template.format(**values) if values else template
    except (KeyError, IndexError, ValueError):
        return template


def theme(stream=None):
    """A `Theme` for the stream, or a colorless stand-in when the CLI is not around."""
    stream = sys.stdout if stream is None else stream
    if _colors is not None:
        return _colors.Theme(stream)

    class Plain:
        depth = 0
        name = "dark"

        def paint(self, _style: str, text: str) -> str:
            return text

        def style(self, _name: str) -> str:
            return ""

    return Plain()


def paint(style: str, text: str, stream=None) -> str:
    return theme(stream).paint(style, text)


def interactive(stream=None) -> bool:
    stream = sys.stdout if stream is None else stream
    return bool(hasattr(stream, "isatty") and stream.isatty())


# --- lines -------------------------------------------------------------------------------------

def heading(text: str) -> str:
    return paint("heading", text)


def command(text: str) -> str:
    return paint("command", text)


def muted(text: str) -> str:
    return paint("muted", text)


def row(label: str, value: str, width: int = 14, style: str = "text") -> str:
    """`label  value` with the label muted and aligned, for summaries."""
    return f"  {paint('muted', label.ljust(width))}{paint(style, value)}"


def ok(text: str) -> str:
    return f"{paint('ok', '✓')} {text}"


def warn(text: str) -> str:
    return f"{paint('warn', '!', sys.stderr)} {text}"


def fail(text: str) -> str:
    return f"{paint('error', '✗', sys.stderr)} {paint('error', text, sys.stderr)}"


def say(text: str = "") -> None:
    print(text)


def say_warn(text: str) -> None:
    print(warn(text), file=sys.stderr)


def say_error(text: str) -> None:
    print(fail(text), file=sys.stderr)
