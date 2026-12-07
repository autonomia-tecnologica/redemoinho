"""What the decision review shows, as data and plain words.

The screen (`decisions_tui.py`) and `--plain` (`decisions_cmd.py`) both use these functions, so the
same review state has the same words in both. Nothing here reads a file.
"""
import decisions as core
from i18n import t

SHORT = 92


def _short(text, size=SHORT):
    text = " ".join((text or "").split())
    return text if len(text) <= size else text[: size - 1] + "…"


def kind_word(kind):
    return t(f"decisions.kind.{kind}")


def strength_word(strength):
    return t("decisions.strength.none") if strength is None else t(f"decisions.strength.{strength}")


def status_word(status):
    return t(f"decisions.status.{status}")


def verdict_word(verdict):
    return t(f"decisions.verdict.{verdict}")


def verdict_color(verdict):
    return {"approved": "ok", "rejected": "bad", "stale": "warn"}.get(verdict, "muted")


def counts_line(counts):
    return t("decisions.counts", **counts)


def filter_word(filter_name):
    return t(f"decisions.filter.{filter_name}")


def document_line(decisions):
    return t("decisions.documents.line", **core.counts(decisions))


def decision_line(decision):
    """The row title and detail: the id, the statement and, below, kind, topic and review state."""
    title = f"{decision.id} · {_short(decision.text)}"
    detail = t("decisions.decisions.line", kind=kind_word(decision.kind),
               strength=strength_word(decision.strength), topic=decision.topic,
               verdict=verdict_word(decision.verdict))
    return title, detail


def detail_pairs(decision):
    """Every field of a decision, in the screen and in the detail text, as (label, value)."""
    pairs = [
        (t("decisions.field.id"), decision.id),
        (t("decisions.field.topic"), decision.topic),
        (t("decisions.field.scope"), decision.scope),
        (t("decisions.field.kind"), kind_word(decision.kind)),
        (t("decisions.field.status"), status_word(decision.status)),
        (t("decisions.field.strength"), strength_word(decision.strength)),
        (t("decisions.field.text"), decision.text),
        (t("decisions.field.quote"), decision.quote or t("decisions.empty_value")),
        (t("decisions.field.source"), decision.source_label),
        (t("decisions.field.parent"), decision.parent or t("decisions.empty_value")),
        (t("decisions.field.enforced"), decision.enforced_by or t("decisions.empty_value")),
        (t("decisions.field.hint"), decision.contradicts_hint or t("decisions.empty_value")),
    ]
    if decision.review is not None:
        value = verdict_word(decision.verdict)
        if decision.review.note:
            value += " · " + t("decisions.review.note", note=decision.review.note)
        pairs.append((t("decisions.field.review"), value))
    else:
        pairs.append((t("decisions.field.review"), t("decisions.verdict.pending")))
    return pairs


def detail_text(decision):
    return "\n".join(f"{label}: {value}" for label, value in detail_pairs(decision))


def plain(decisions, filter_name="pending"):
    """The review as text: the counts, then the decisions of the filter grouped by data file."""
    out = [t("decisions.plain.title"), counts_line(core.counts(decisions)),
           t("decisions.plain.filter", filter=filter_word(filter_name)), ""]
    shown = core.filter_decisions(decisions, filter_name)
    if not shown:
        out.append(t("decisions.plain.empty", filter=filter_word(filter_name)))
        return "\n".join(out)
    for file_name, group in core.groups(shown):
        out.append(f"{file_name}: {document_line(group)}")
        for decision in group:
            out.append(t("decisions.plain.item", id=decision.id,
                         verdict=verdict_word(decision.verdict), kind=kind_word(decision.kind),
                         topic=decision.topic, text=_short(decision.text)))
            if decision.review is not None and decision.review.note:
                out.append(t("decisions.plain.note", note=decision.review.note))
        out.append("")
    return "\n".join(out).rstrip()
