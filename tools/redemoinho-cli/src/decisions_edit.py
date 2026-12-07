"""Field-level editing of one decision in the canonical JSONL.

The person edits a field in the review screen and approves it; the file is written only after the
whole state passes the validator, and the old line comes back when it does not.
"""
import json
from pathlib import Path

import decisions as core
from i18n import t

SHORT = 90
LONG = {"text"}
READ_ONLY = {"id", "source", "children", "review"}
ROWS = (
    ("id", "decisions.field.id"),
    ("text", "decisions.field.text"),
    ("topic", "decisions.field.topic"),
    ("kind", "decisions.field.kind"),
    ("strength", "decisions.field.strength"),
    ("status", "decisions.field.status"),
    ("scope", "decisions.field.scope"),
    ("quote", "decisions.field.quote"),
    ("parent", "decisions.field.parent"),
    ("enforced_by", "decisions.field.enforced"),
    ("contradicts_hint", "decisions.field.hint"),
    ("source", "decisions.field.source"),
    ("children", "decisions.field.children"),
    ("review", "decisions.field.review"),
)


def short(value, size=SHORT):
    text = " ".join(str(value or "").split())
    return text if len(text) <= size else text[: size - 1] + "…"


def field_value(decision, name, children=None):
    children = children or {}
    if name == "source":
        return decision.source_label
    if name == "children":
        kids = children.get(decision.id, [])
        return ("\n".join(f"{child.id} · {child.verdict}" for child in kids)
                or t("decisions.field.leaf"))
    if name == "review":
        if decision.review is None:
            return decision.verdict
        return t(f"decisions.verdict.{decision.verdict}")
    value = getattr(decision, name)
    return "" if value is None else str(value)


def rows(decision, children=None):
    """(field, label, short value, editable) for every selectable field of the detail."""
    return [(name, t(label), short(field_value(decision, name, children)), name not in READ_ONLY)
            for name, label in ROWS]


def parse(name, text):
    value = text.strip()
    if name in {"strength", "quote", "parent", "enforced_by", "contradicts_hint"}:
        return value or None
    return value


def apply_field(data_dir, decision, name, text):
    """Write one field of the record and validate the whole state; restore the line on error."""
    if name in READ_ONLY:
        raise core.ReviewError("decisions.edit.read_only", field=name)
    path = Path(data_dir if data_dir is not None else core.DATA_DIR) / decision.file
    lines = path.read_text(encoding="utf-8").splitlines()
    index = decision.line - 1
    old = lines[index]
    record = json.loads(old)
    record[name] = parse(name, text)
    lines[index] = json.dumps(record, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        core.load_decisions(data_dir)
    except core.ReviewError:
        lines[index] = old
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        raise
