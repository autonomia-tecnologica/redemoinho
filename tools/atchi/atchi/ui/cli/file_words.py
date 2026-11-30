"""The words about files and the artifact: the eight file acts, `license`,
`search`, `install`."""

from __future__ import annotations

import sys

from atchi import files
from atchi.core import install, io, licenses, paths, search
from atchi.i18n import tr
from atchi.ui.ask import OK, REFUSED
from atchi.ui.cli import jsonout, tree
from atchi.ui.cli.common import reject as _reject


def _license(rest: list[str], texts: bool = False) -> int:
    """`atchi license` — what this artifact carries from outside, and its terms.

    The word is the notices' only door: the artifact is ONE file, so there is no
    folder beside it for a third party's licence to sit in, and what the licence
    demands has to come out of the artifact itself. What comes out by default is
    the summary — what the Atchi is licensed as, and one line per component —,
    because the vendors' texts are tens of kilobytes of legalese and nobody
    asking what the binary carries is asking to read them; `--include-texts` is
    how whoever needs them reaches them, and the help says the flag, like every
    other flag of the product.

    Nothing here reads the Working Folder: same place `version` and `help`
    answer from.
    """
    for flag in rest:
        if flag == "--include-texts":
            texts = True
            continue
        return _reject("license")
    print(licenses.report(paths.ARTIFACT, texts=texts))
    return OK


def _search(rest: list[str]) -> int:
    """`atchi search <termo>` — the live search over files and tables (B-21).

    The term is ONE argument (a phrase the shell split in two is two phrases),
    and `--json` carries the hits as data under `hits`. Nothing is written, so a
    search that finds nothing is not a failure: it answers and exits `0`.
    """
    if len(rest) != 1 or not rest[0].strip():
        return _reject("search")
    term = rest[0].strip()
    hits = search.search(term)
    jsonout.attach("hits", hits)
    if not hits:
        print(tr("cli.search.none", term=term))
        return OK
    for hit in hits:
        if hit["kind"] == search.FILE:
            key = "cli.search.file.name" if hit["field"] == search.NAME else "cli.search.file.content"
            print(tr(key, where=hit["where"], line=hit["line"], snippet=hit["snippet"]))
        else:
            print(tr("cli.search.row", table=hit["where"], id=hit["id"],
                     field=hit["field"], snippet=hit["snippet"]))
    return OK


def _installed(word: str, rest: list[str]) -> int:
    """`atchi install` and `atchi uninstall` — the file, where commands are found.

    What the word takes is `--bin <directory>`, and that is the whole of it:
    the artifact is not fetched and not copied, and a new one arrives by the
    file in the folder being replaced, which the link follows (§3).

    The install answers through the same core (`core/install.py`), because
    where a command is found is one rule and not one per artifact.

    A `uninstall` that found nothing to take back is not a failure: what the
    person asked for is the state, and the state is already it.
    """
    flag, ok = install.parse(rest)
    if not ok:
        return _reject(word)
    try:
        if word == "install":
            outcome = install.act(paths.ARTIFACT, paths.artifact_file(),
                                  tree.completion(), bin_flag=flag)
            return OK if outcome in (install.DONE, install.ALREADY) else REFUSED
        outcome = install.undo(paths.ARTIFACT, paths.artifact_file(), bin_flag=flag)
        return OK if outcome in (install.REMOVED, install.NOTHING) else REFUSED
    except io.ReadOnly as error:
        # The link and the record are both writes, and the read-only switch is
        # the one writer's rule — the same answer every engine gives (§3).
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED


# ------------------------------------------------------------------ files ---


class _Usage(Exception):
    """An argument the file word did not take."""


def _scan(rest: list[str], *, values: tuple[str, ...] = (),
          switches: tuple[str, ...] = ()) -> tuple[dict[str, str | bool], list[str]]:
    """Separa opções e posicionais; uma opção desconhecida é uso errado."""
    options: dict[str, str | bool] = {}
    positional: list[str] = []
    index = 0
    while index < len(rest):
        token = rest[index]
        if token.startswith("-") and token != "-":
            name, equal, inline = token.partition("=")
            if name in switches and not equal:
                options[name] = True
            elif name in values:
                if equal:
                    options[name] = inline
                else:
                    if index + 1 >= len(rest):
                        raise _Usage
                    options[name] = rest[index + 1]
                    index += 1
            else:
                raise _Usage
        else:
            positional.append(token)
        index += 1
    return options, positional


def _file(word: str, rest: list[str]) -> int:
    """Os oito atos de `Arquivos/`, com um objeto JSON por execução sob `--json`."""
    try:
        if word == "list":
            return _file_list(rest)
        if word == "find":
            return _file_find(rest)
        if word == "read":
            return _file_read(rest)
        if word == "write":
            return _file_write(rest)
        if word == "move":
            return _file_move(rest)
        if word == "copy":
            return _file_copy(rest)
        if word == "delete":
            return _file_delete(rest)
        return _file_mkdir(rest)
    except _Usage:
        return _reject(word)
    except files.Refused as error:
        print(error)
        return REFUSED
    except io.ReadOnly as error:
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED


def _file_list(rest: list[str]) -> int:
    options, positional = _scan(rest, switches=("-r", "--recursive", "--all"))
    if len(positional) > 1:
        raise _Usage
    path = positional[0] if positional else ""
    entries = files.list_entries(
        path,
        recursive=bool(options.get("-r") or options.get("--recursive")),
        show_all=bool(options.get("--all")),
    )
    jsonout.attach("entries", entries)
    jsonout.attach("path", files.root.display(path))
    if not entries:
        print(tr("files.empty"))
        return OK
    for entry in entries:
        print(entry)
    return OK


def _file_find(rest: list[str]) -> int:
    options, positional = _scan(rest)
    del options
    if not positional or len(positional) > 2:
        raise _Usage
    pattern = positional[0]
    path = positional[1] if len(positional) == 2 else ""
    matches = files.find(pattern, path)
    jsonout.attach("matches", matches)
    jsonout.attach("path", files.root.display(path))
    jsonout.attach("pattern", pattern)
    if not matches:
        print(tr("files.empty"))
        return OK
    for match in matches:
        print(match)
    return OK


def _file_read(rest: list[str]) -> int:
    options, positional = _scan(rest, values=("--max-bytes",))
    if len(positional) != 1:
        raise _Usage
    raw = options.get("--max-bytes")
    limit = None
    if raw is not None:
        try:
            limit = int(str(raw))
        except ValueError as error:
            raise _Usage from error
        if limit <= 0:
            raise _Usage
    answer = files.read(positional[0], max_bytes=limit)
    jsonout.attach("path", answer["path"])
    jsonout.attach("text", answer["text"])
    jsonout.attach("bytes", answer["bytes"])
    sys.stdout.write(answer["text"])
    if not answer["text"].endswith("\n"):
        sys.stdout.write("\n")
    return OK


def _file_write(rest: list[str]) -> int:
    options, positional = _scan(
        rest, values=("--text",), switches=("--append", "--force", "--parents")
    )
    if len(positional) != 1:
        raise _Usage
    text = options.get("--text")
    if text is None:
        text = sys.stdin.read()
    answer = files.write(
        positional[0],
        str(text),
        append=bool(options.get("--append")),
        force=bool(options.get("--force")),
        parents=bool(options.get("--parents")),
    )
    for key in ("path", "bytes", "append"):
        jsonout.attach(key, answer[key])
    key = "files.appended" if answer["append"] else "files.written"
    print(tr(key, path=answer["path"], bytes=answer["bytes"]))
    return OK


def _file_move(rest: list[str]) -> int:
    options, positional = _scan(rest, switches=("--force", "--parents"))
    if len(positional) != 2:
        raise _Usage
    answer = files.move(
        positional[0], positional[1],
        force=bool(options.get("--force")),
        parents=bool(options.get("--parents")),
    )
    jsonout.attach("source", answer["source"])
    jsonout.attach("destination", answer["destination"])
    print(tr("files.moved", source=answer["source"],
             destination=answer["destination"]))
    return OK


def _file_copy(rest: list[str]) -> int:
    options, positional = _scan(
        rest, switches=("-r", "--recursive", "--force", "--parents")
    )
    if len(positional) != 2:
        raise _Usage
    answer = files.copy(
        positional[0], positional[1],
        recursive=bool(options.get("-r") or options.get("--recursive")),
        force=bool(options.get("--force")),
        parents=bool(options.get("--parents")),
    )
    jsonout.attach("source", answer["source"])
    jsonout.attach("destination", answer["destination"])
    jsonout.attach("recursive", answer["recursive"])
    print(tr("files.copied", source=answer["source"],
             destination=answer["destination"]))
    return OK


def _file_delete(rest: list[str]) -> int:
    options, positional = _scan(rest, switches=("-r", "--recursive", "--force"))
    if len(positional) != 1:
        raise _Usage
    answer = files.delete(
        positional[0],
        recursive=bool(options.get("-r") or options.get("--recursive")),
        force=bool(options.get("--force")),
    )
    jsonout.attach("path", answer["path"])
    print(tr("files.deleted", path=answer["path"]))
    return OK


def _file_mkdir(rest: list[str]) -> int:
    options, positional = _scan(rest, switches=("--parents",))
    if len(positional) != 1:
        raise _Usage
    answer = files.mkdir(positional[0], parents=bool(options.get("--parents")))
    jsonout.attach("path", answer["path"])
    print(tr("files.made", path=answer["path"]))
    return OK
