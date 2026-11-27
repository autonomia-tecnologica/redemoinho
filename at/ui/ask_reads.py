"""The door's read of the assist: `assist_preview`, the dry run that proposes and never runs.
"""

from __future__ import annotations

from at import i18n
from at.core import assist, jev, tables
from at.i18n import tr
from at.ui.ask_base import OK, REFUSED


def assist_preview(text: str, *, language: str | None = None, main_key: str | None = None) -> tuple[int, str]:
    """`assist "<frase>"` — what Jev would propose for `text`, without ever
    running it (TASK-180, /3).

    **The act is a READ, the way `scan` and `reminder_due` already are.**
    Nothing of the folder changes for having asked, so there is no actor, no
    via, and no line or version to leave — what this door owns is the
    SENTENCE, so the `cli` and any surface that comes after it read the same
    one.

    `main_key` is handed in rather than read here: the Vault's credential is
    opened by `at.core.assist`, and a surface that read the vault itself
    would be a second door into it.
    """
    found = assist.preview(text, language=language or i18n.active_code(), main_key=main_key)
    if found is None:
        return REFUSED, tr("assist.preview.none")
    return OK, tr(
        "assist.preview.line",
        action=_jev_label(found.action, is_action=True),
        action_confidence=f"{found.action_confidence:.2f}",
        table=_jev_label(found.table, is_action=False),
        table_confidence=f"{found.table_confidence:.2f}",
        tier=tr(f"assist.preview.tier.{found.tier}"),
    )


def _jev_label(canonical: str, *, is_action: bool) -> str:
    """One of Jev's two answers, in the engine's own words — `jev.NONE` reads
    the same dash a proposal's empty fields already do."""
    if canonical == jev.NONE:
        return tr("table.word.none")
    return tr(f"table.action.{canonical}") if is_action else tables.table_name(canonical)
