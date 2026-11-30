"""`--json`: the same run, said as data (TASK-131).

The flag is GLOBAL and it changes only what is PRINTED: `main` takes it out of
the words, in any position, and the dispatch runs exactly as it always did —
same prompts, same side effects, same exit codes (`0` ok · `1` refused · `2`
usage). What reaches stdout is ONE JSON object, UTF-8:

    {"ok": code == 0, "code": code, "message": "<the text it would have printed>"}

plus what the word knows as structure:

- a table's `list` carries `table` and a `view`
  or a write carries `record` — the shape is
  `atchi.data.payload`'s, and not a second one;
- `version` carries `version`;
- um comando de arquivo carrega os campos do ato — `entries`, `matches`,
  `path`, `text`, `bytes`, `source`, `destination`.

A `list` narrowed by a filter carries the rows the filter kept.

The text is captured from stdout while the word runs, so a prompt typed through
`input` lands in `message` too; the no-echo readers write to the terminal and do
not.
"""

from __future__ import annotations

import contextlib
import io
import json
from collections.abc import Callable

from atchi.data import payload
from atchi.ui import ask as door

FLAG = "--json"

# What the word being run handed over beside its text (`attach`); `None` outside
# a `--json` run, so the plain run pays nothing for it.
_extra: dict | None = None
# The real standard output, kept while the captured one is in place.
_real = None


def attach(key: str, value: object) -> None:
    """A structured fact the running word knows — kept only under `--json`."""
    if _extra is not None and value is not None:
        _extra[key] = value


def run(words: list[str], dispatch: Callable[[list[str]], int]) -> int:
    """Run `dispatch(words)` and print its outcome as one JSON object."""
    global _extra
    if not words:
        # No word, no data: the help is printed the same way as without the flag.
        return dispatch(words)
    _extra = {}
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = dispatch(words)
        extra = _extra
    finally:
        _extra = None
    message = out.getvalue().rstrip("\n")
    return _say(code, message, _structured(words, code, extra))


def _say(code: int, message: str, extra: dict) -> int:
    body = {"ok": code == 0, "code": code, "message": message, **extra}
    print(json.dumps(body, ensure_ascii=False), flush=True)
    return code


def _structured(words: list[str], code: int, extra: dict) -> dict:
    """What the word handed over, turned into the page's own shapes."""
    found: dict = {}
    if "version" in extra:
        found["version"] = extra["version"]
    if "hits" in extra:
        found["hits"] = extra["hits"]
    # A credencial do Jev responde origem e fingerprint — nunca o valor.
    for key in ("source", "fingerprint"):
        if key in extra:
            found[key] = extra[key]
    # Os campos de um ato sobre `Arquivos/`, cada um com o nome que o comando
    # declarou na ajuda.
    for key in ("entries", "matches", "pattern", "path", "text", "bytes",
                "destination", "recursive", "append"):
        if key in extra:
            found[key] = extra[key]
    table = words[0]
    action = words[1] if len(words) > 1 else "list"
    if "row" in extra:
        found["record"] = payload.record(table, extra["row"])
    elif code == 0 and "table" in extra and action == "list" and door.last_rows is not None:
        # The rows are the ones the listing KEPT, filter included: the shape is the
        # page's, the selection is the listing's own.
        found["table"] = payload.table_payload(
            table, show_all="--all" in words, rows=door.last_rows
        )
    return found
