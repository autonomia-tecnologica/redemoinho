"""`run` — the one road a table action takes to the engine.
"""

from __future__ import annotations

from atchi import nlu
from atchi.core import boot, tables
from atchi.data import schema
from atchi.i18n import tr
from atchi.ui.ask_base import OK, USAGE, _sets, rejected
from atchi.ui.ask_listing import _listing, _viewing


def execute(
    proposal: nlu.Proposal,
) -> tuple[int, str, dict | None, tuple[list[str], list[list[str]]] | None, list[str] | None]:
    """Run the proposal through the table engine, and answer with its words.

    The row a person named is spelled the way `run` already reads one: `list` and
    `view` take it among the arguments, and the rest as the leftover. The VIA is
    the interpreter's and not the surface's: the box in the WebApp and the word
    in the terminal reach the same answering layer, and §4 named the road `nlu`.
    """
    args = [] if proposal.row is None else [str(proposal.row)]
    return run(
        proposal.table,
        proposal.action,
        args,
        (proposal.values, args),
        ranges=proposal.ranges,
        full_table=proposal.full_table,
    )


def run(
    table: str,
    action: str,
    args: list[str],
    given: tuple[dict, list[str]] | None = None,
    ranges: dict[str, str] | None = None,
    *,
    full_table: bool = True,
) -> tuple[int, str, dict | None, tuple[list[str], list[list[str]]] | None, list[str] | None]:
    """One table action, from the words of a surface or from a proposal.

    The ANSWER comes back as text, never printed: where it goes is the surface's,
    and the words are the engine's in both. The ROW comes back beside it because
    the page's route answers with the RECORD it just wrote — a read, and a word
    the arguments were rejected for, answer `None`.
    """
    return _acted(table, action, args, given, ranges, full_table)


def _acted(
    table: str,
    action: str,
    args: list[str],
    given: tuple[dict, list[str]] | None = None,
    ranges: dict[str, str] | None = None,
    full_table: bool = True,
) -> tuple[int, str, dict | None, tuple[list[str], list[list[str]]] | None, list[str] | None]:
    """The action itself — what `run` does before it answers."""
    if action == "list":
        values = given[0] if given is not None else {}
        code, answer, table_rows, bullets = _listing(table, args, values, ranges or {}, full_table)
        return code, answer, None, table_rows, bullets
    if action == "view":
        # THE ROW TRAVELS BACK for a `view` (20/10/2026): the card a
        # conversation draws is the very record the `cli` prints, and the
        # second element is still the engine's own listing of it, unchanged.
        code, answer, found = _viewing(table, args)
        if code != OK:
            return code, answer, None, None, None
        return code, answer, found, None, None
    values, leftovers = given if given is not None else _sets(args)
    return _written(table, action, values, leftovers)


def _written(
    table: str, action: str, values: dict, leftovers: list[str]
) -> tuple[int, str, dict | None, tuple[list[str], list[list[str]]] | None, list[str] | None]:
    """The four writes of the engine's six — `create`, `cancel`, `delete`, `edit` —
    each with the arguments it takes, or the word rejected.

    A primeira escrita cria a Pasta de Trabalho (`App/` e `Arquivos/`): o boot é
    desta porta, não do processo que só leu.
    """
    boot.ensure_working_folder()
    if action == "create":
        if leftovers:
            return USAGE, rejected(action), None, None, None
        row = tables.create(table, values)
        return OK, tr("table.created", id=tables.format_id(table, row["id"])), row, None, None
    if action == "cancel":
        if len(leftovers) != 1:
            return USAGE, rejected(action), None, None, None
        # The reason is the argument the CLOSING owns, and it is read outside the
        # field coercion: a table does not have to declare a field for it. When
        # one does declare a field of that name, the field wins — the engine sets
        # it like any other, and the same text answers the closing.
        reason = values.get("reason", "")
        if not schema.field(table, "reason"):
            values.pop("reason", None)
        row = tables.cancel(table, leftovers[0], reason, values)
        return OK, tr("table.cancelled", id=tables.format_id(table, row["id"])), row, None, None
    if action == "delete":
        if len(leftovers) != 1 or values:
            return USAGE, rejected(action), None, None, None
        row = tables.delete(table, leftovers[0])
        return OK, tr("table.deleted", id=tables.format_id(table, row["id"])), row, None, None
    # edit
    if len(leftovers) != 1:
        return USAGE, rejected(action), None, None, None
    row = tables.edit(table, leftovers[0], values)
    return OK, tr("table.edited", id=tables.format_id(table, row["id"])), row, None, None
