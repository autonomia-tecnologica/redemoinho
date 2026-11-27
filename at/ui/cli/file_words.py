"""The words about files and the artifact: `license`, `search`, `install`."""

from __future__ import annotations

from at.core import files, install, licenses, paths, search
from at.i18n import tr
from at.ui.ask import OK, REFUSED
from at.ui.cli import jsonout, tree
from at.ui.cli.common import reject as _reject

# ----------------------------------------------------------------- the backup ---

def _license(rest: list[str], texts: bool = False) -> int:
    """`at-cli license` — what this artifact carries from outside, and its terms.

    The word is the notices' only door: the artifact is ONE file, so there is no
    folder beside it for a third party's licence to sit in, and what the licence
    demands has to come out of the artifact itself. What comes out by default is
    the summary — what the AT is licensed as, and one line per component —,
    because the vendors' texts are tens of kilobytes of legalese and nobody
    asking what the binary carries is asking to read them; `--include-texts` is
    how whoever needs them reaches them, and the help says the flag, like every
    other flag of the product.

    Nothing here is about the Working Folder, so there is no permission and no
    folder to read: the same place `version` and `help` answer from.
    """
    for flag in rest:
        if flag == "--include-texts":
            texts = True
            continue
        return _reject("license")
    print(licenses.report(paths.ARTIFACT, texts=texts))
    return OK


def _search(rest: list[str]) -> int:
    """`at-cli search <termo>` — the live search over files and tables (B-21).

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
    """`at-cli install` and `at-cli uninstall` — the file, where commands are found.

    What the word takes is `--bin <directory>`, and that is the whole of it:
    the artifact is not fetched and not copied, and a new one arrives by the
    file in the folder being replaced, which the link follows (§3).

    Both artifacts answer through the same core (`core/install.py`), because
    where a command is found is one rule and not one per artifact — and the two
    are two installs all the same: neither installs the other, which is the
    same cut §3 makes between `at-cli` and `at-deploy`.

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
    except files.ReadOnly as error:
        # The link and the record are both writes, and the read-only switch is
        # the one writer's rule — the same answer every engine gives (§3).
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED
