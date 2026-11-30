"""What was typed, read as the field's type — §4's types and the refusals of each."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from atchi.core.tables_base import (
    _DAY_SHAPE,
    _INSTANT_SHAPE,
    _WHEN,
    TableError,
    enum_values,
    label,
    number_of,
    utc,
)


def _day(table: str, name: str, raw: Any) -> str:
    """A calendar day, with no time and no zone, resolved by the writer (§4).

    "Today" is your today: the day is read from the machine at the moment it is
    written, and it is stored as the text a person reads back.
    """
    text = raw.strip() if isinstance(raw, str) else ""
    # LIMPAR É UM PEDIDO, e não um erro: um campo de dia que não é obrigatório
    # (`required`/`required_when` os quais `_require` recusa) precisa poder
    # voltar a vazio. Só a STRING vazia limpa; `None` continua sendo um valor
    # que não é dia.
    if isinstance(raw, str) and not text:
        return ""
    if text == "today":
        return _WHEN["today"]()
    if not _DAY_SHAPE.match(text):
        raise TableError(
            "error.not_a_day", field=label(table, name), value=raw
        )
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        # The shape is right and the day is not — `2026-02-30` is not a date.
        raise TableError(
            "error.not_a_day", field=label(table, name), value=raw
        ) from None


def _instant(table: str, name: str, raw: Any) -> str:
    """A point in time: UTC, with milliseconds, whatever the machine's zone (§4).

    A value that carries its offset is taken as it stands; one that does not is
    read in the machine's zone, because that is what a person typing a clock
    time means. What is refused is the guess: a bare day is a day, not midnight
    somewhere, and it comes back as a refusal instead of becoming one.
    """
    text = raw.strip() if isinstance(raw, str) else ""
    if text == "now":
        return _WHEN["now"]()
    if not _INSTANT_SHAPE.match(text):
        raise TableError(
            "error.not_an_instant", field=label(table, name), value=raw
        )
    try:
        return utc(datetime.fromisoformat(text))
    except ValueError:
        raise TableError(
            "error.not_an_instant", field=label(table, name), value=raw
        ) from None


def _value(table: str, name: str, field: dict, raw: Any) -> Any:
    kind = field.get("type")
    if kind == "day":
        return _day(table, name, raw)
    if kind == "instant":
        return _instant(table, name, raw)
    if not isinstance(raw, str):
        return raw
    return _typed_text(table, name, field, raw)


def _typed_text(table: str, name: str, field: dict, raw: str) -> Any:
    """A typed string read as a list, a reference, a ceilinged text, a closed
    vocabulary word or a scalar — in that order."""
    if field.get("type") == "list":
        items = [item.strip() for item in raw.split(",") if item.strip()]
        return [_scalar(item) for item in items]
    if field.get("ref"):
        return _reference_value(field, raw)
    ceiling = field.get("max_length")
    if isinstance(ceiling, int) and len(raw) > ceiling:
        raise TableError("error.too_long", field=label(table, name), max=ceiling)
    if field.get("enum"):
        if raw not in enum_values(table, name):
            raise TableError("error.not_in_enum", value=raw, field=label(table, name))
        return raw
    return _scalar(raw)


def _scalar(raw: str) -> Any:
    text = raw.strip()
    if text.isdigit():
        return int(text)
    if text in ("true", "false"):
        return text == "true"
    return raw


def _reference_value(field: dict, raw: str) -> Any:
    targets = field.get("ref") or []
    number = number_of(targets[0], raw) if len(targets) == 1 else None
    if number is None and raw.isdigit():
        number = int(raw)
    if number is None:
        return raw
    # A field that points at ONE table stores the bare number — the declaration
    # already says which table it is, and repeating it in every row is noise. A
    # field that may point at MORE THAN ONE stores the pair, so the row says
    # which table it meant without the declaration at hand.
    return [targets[0], number] if len(targets) > 1 else number
