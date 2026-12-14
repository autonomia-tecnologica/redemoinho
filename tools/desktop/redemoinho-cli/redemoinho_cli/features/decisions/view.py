"""What the decision review shows, as data and plain words.

The screen (`tui/app.py`) and `--plain` (`command.py`) both use these functions, so the
same review state has the same words in both. Nothing here reads a file.
"""
from redemoinho_cli.features.decisions import records as core
from redemoinho_cli.features.decisions import layers
from redemoinho_cli.base.i18n import t

SHORT = 92


def _short(text, size=SHORT):
    text = " ".join((text or "").split())
    return text if len(text) <= size else text[: size - 1] + "…"


def kind_word(kind):
    return t(f"decisions.kind.{kind}")


def kind_hint(kind):
    """What the kind means in one short phrase; the tree, not the kind, is the real structure."""
    return t(f"decisions.kind_hint.{kind}")


def strength_word(strength):
    return t("decisions.strength.none") if strength is None else t(f"decisions.strength.{strength}")


def status_word(status):
    return t(f"decisions.status.{status}")


def verdict_word(verdict):
    return t(f"decisions.verdict.{verdict}")


# The review state and the CLI scheme style that paints it (`redemoinho_cli/base/colors.py`):
# pending is new and not read yet (the brand accent), stale was reviewed and changed afterwards
# (orange warning), rejected carries the person's note (red error) and approved is a quiet green.
VERDICT_STYLE = {core.PENDING: "brand", core.STALE: "warn", core.REJECTED: "error",
                 core.APPROVED: "ok"}
QUIET = {core.APPROVED}   # drawn without bold, so the eye goes to what still needs a look


def verdict_color(verdict):
    return VERDICT_STYLE.get(verdict, "muted")


def verdict_bold(verdict):
    return verdict not in QUIET


def state_word(decision):
    """The verdict word, telling apart a decision edited after the person rejected it."""
    if decision.verdict == core.STALE and decision.rejected_by_person:
        return t("decisions.verdict.stale_rejected")
    word = verdict_word(decision.verdict)
    if decision.endorsed and decision.verdict != core.APPROVED:
        word += " · " + t("decisions.endorsed")
    return word


def rejection_note(decision):
    """The person's note when the last review is a rejection, else None."""
    if decision.rejected_by_person and decision.review.note:
        return decision.review.note
    return None


def percentage(counts):
    """How much of the state already has a verdict: approved plus rejected over the total."""
    total = counts["total"]
    evaluated = counts["approved"] + counts["rejected"]
    return round(100 * evaluated / total) if total else 0


def counts_line(counts):
    return (t("decisions.counts", **counts) + " · "
            + t("decisions.header.percent", percent=percentage(counts)))


def filter_word(filter_name):
    return t(f"decisions.filter.{filter_name}")


def document_line(decisions):
    counts = core.counts(decisions)
    ids = {decision.id for decision in decisions}
    roots = sum(1 for decision in decisions if decision.parent not in ids)
    return (t("decisions.documents.line", **counts)
            + " · " + t("decisions.header.percent", percent=percentage(counts))
            + " · " + t("decisions.header.roots", count=roots))


def level_word(decision):
    """The level of one line: root principle (or AI root principle), general rule or law."""
    part, level = layers.layer(decision)
    return t(f"decisions.level.{level}.{part}")


def layer_title(key):
    """The layer heading, with the AI part named as separate from the project."""
    part, level = key
    return t("decisions.layer.title", part=t(f"decisions.part.{part}"),
             level=t(f"decisions.layer.{level}.{part}"))


def layer_line(group):
    """How many lines of the layer still need a look, then the full counts."""
    counts = core.counts(group)
    return (t("decisions.layer.progress", todo=counts["todo"], total=counts["total"])
            + " · " + t("decisions.header.percent", percent=percentage(counts)))


def weak_parent_line(decision, decisions):
    """A warning when the line above is not approved: pending, changed or rejected."""
    parent = layers.weak_parent(decision, decisions)
    if parent is None:
        return None
    return t("decisions.parent.weak", verdict=state_word(parent).lower())


def context_line(node):
    return t("decisions.context.line", level=level_word(node), text=" ".join(node.text.split()),
             verdict=state_word(node))


def chain_line(node, current=False):
    """One step of the chain from the root principle to a decision, with its whole text."""
    mark = "▶ " if current else ("└ " if node.parent else "")
    return (f"{mark}{level_word(node)} [{state_word(node)}]: "
            + " ".join(node.text.split()))


def decision_line(decision, depth=0, children=0, pending_below=0, in_filter=True,
                  decisions=None):
    """The row: the text first, then the level, the state and, discreet at the end, the id."""
    branch = "▸ " if children else "· "
    title = "  " * depth + branch + " ".join(decision.text.split())
    detail = t("decisions.decisions.line", level=level_word(decision),
               verdict=state_word(decision))
    weak = weak_parent_line(decision, decisions) if decisions is not None else None
    if weak:
        detail += " · " + weak
    note = rejection_note(decision)
    if note:
        detail += " · " + t("decisions.review.note", note=" ".join(note.split()))
    if pending_below:
        detail += " · " + t("decisions.decisions.pending_below", count=pending_below)
    if not in_filter:
        detail += " · " + t("decisions.decisions.context")
    detail += " · " + decision.id
    return title, detail


def _child_line(child):
    return t("decisions.field.child", id=child.id, verdict=verdict_word(child.verdict),
             text=_short(child.text, 70))


def detail_pairs(decision, by_id=None, children=None, pending_below=None, similar=None):
    """Every field of a decision, in the screen and in the detail text, as (label, value)."""
    by_id = by_id or {}
    children = children or {}
    parent = by_id.get(decision.parent)
    if parent is None:
        parent_value = t("decisions.field.root")
    else:
        parent_value = _child_line(parent)
    kids = children.get(decision.id, [])
    children_value = ("\n".join(_child_line(child) for child in kids)
                      if kids else t("decisions.field.leaf"))
    pairs = [
        (t("decisions.field.id"), decision.id),
        (t("decisions.field.topic"), decision.topic),
        (t("decisions.field.scope"), decision.scope),
        (t("decisions.field.kind"), f"{kind_word(decision.kind)} · {kind_hint(decision.kind)}"),
        (t("decisions.field.status"), status_word(decision.status)),
        (t("decisions.field.strength"), strength_word(decision.strength)),
        (t("decisions.field.text"), decision.text),
        (t("decisions.field.quote"), decision.quote or t("decisions.empty_value")),
        (t("decisions.field.source"), decision.source_label),
        (t("decisions.field.parent"), parent_value),
        (t("decisions.field.children"), children_value),
    ]
    if pending_below is not None:
        pairs.append((t("decisions.field.pending_below"),
                      t("decisions.field.pending_below.value", count=pending_below)))
    pairs += [
        (t("decisions.field.enforced"), decision.enforced_by or t("decisions.empty_value")),
        (t("decisions.field.hint"), decision.contradicts_hint or t("decisions.empty_value")),
    ]
    if decision.review is not None:
        value = state_word(decision)
        if decision.review.note:
            value += " · " + t("decisions.review.note", note=decision.review.note)
        pairs.append((t("decisions.field.review"), value))
    else:
        pairs.append((t("decisions.field.review"), state_word(decision)))
    if similar:
        pairs.append((t("decisions.field.similar"),
                      "\n".join(f"{other} ({score:.2f})" for other, score in similar)))
    return pairs


def detail_text(decision):
    return "\n".join(f"{label}: {value}" for label, value in detail_pairs(decision))


def _paint(theme, style, text):
    return theme.paint(style, text) if theme is not None else text


def plain(decisions, filter_name="pending", theme=None):
    """The review as text, in the screen's order: layer by layer, from the root principles down.

    Each line shows its text, level and state; above a line, as context, the lines it comes from
    (only when they change from the previous line). `theme` is the CLI `Theme`; it paints the review
    state and the rejection note, and with no color (pipe, NO_COLOR, TERM=dumb) the text is the
    same as without it."""
    out = [t("decisions.plain.title"), counts_line(core.counts(decisions)),
           t("decisions.plain.filter", filter=filter_word(filter_name)), ""]
    if not core.filter_decisions(decisions, filter_name):
        out.append(t("decisions.plain.empty", filter=filter_word(filter_name)))
        return "\n".join(out)
    for key, group in layers.present(decisions):
        rows = layers.rows(decisions, key, filter_name)
        if not rows:
            continue
        out.append(f"{layer_title(key)}: {layer_line(group)}")
        shown_context = None
        for decision, depth, in_filter in rows:
            above = [node for node in layers.context(decision, decisions)
                     if layers.layer(node) != key]
            if depth == 0 and above and [node.id for node in above] != shown_context:
                for node in above:
                    out.append("  " + _paint(theme, verdict_color(node.verdict),
                                             context_line(node)))
            if depth == 0:
                shown_context = [node.id for node in above]
            verdict = _paint(theme, verdict_color(decision.verdict), state_word(decision))
            line = t("decisions.plain.item", verdict=verdict, level=level_word(decision),
                     text=" ".join(decision.text.split()), id=decision.id)
            weak = weak_parent_line(decision, decisions)
            if weak:
                line += " · " + _paint(theme, "warn", weak)
            if not in_filter:
                line += " · " + t("decisions.decisions.context")
            out.append("    " + "  " * depth + line)
            if decision.review is not None and decision.review.note:
                note = t("decisions.plain.note", note=decision.review.note)
                if rejection_note(decision):
                    note = _paint(theme, "error", note)
                out.append("    " + "  " * depth + note)
        out.append("")
    return "\n".join(out).rstrip()
