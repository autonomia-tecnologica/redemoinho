"""Canonical decisions and the person's review ledger.

The decisions live in `docs/decisions/data/*.jsonl`, read through the package's own validator
(`decisions_validate.py`), so the screen and the validation never disagree about a record.
The review is a separate, append-only ledger at `docs/decisions/reviews.jsonl`: one JSON object per
line, never inside `data/` (that folder is parsed as decisions). The last line for a decision wins,
and a review carries the fingerprint of the record it saw: when the decision text changes, the old
review becomes stale and the screen asks for a new look.

Each line is data only:

    {"decision": "arq-001", "verdict": "approved", "note": null, "fingerprint": "..."}

This module owns reading both files and appending a review; the screen and the command line only
call it. Stdlib only; the validator is a sibling module imported normally.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

import decisions_validate
from i18n import t

REPO_ROOT = Path(__file__).resolve().parents[4]
DATA_DIR = REPO_ROOT / "docs" / "decisions" / "data"
REVIEWS = REPO_ROOT / "docs" / "decisions" / "reviews.jsonl"

APPROVED = "approved"
REJECTED = "rejected"
PENDING = "pending"
STALE = "stale"
VERDICTS = (APPROVED, REJECTED)
FILTERS = (PENDING, APPROVED, REJECTED, "all")
NOTE_MAX = 2000
# The installed HARNESS.md is generated from the active harness scope: principles, rules and
# constraints that were decided. The file is a compact index (id plus the decision excerpt), not a
# second source of rules; the canonical text stays in the JSONL.
HARNESS_SCOPE = "harness"
HARNESS_KINDS = ("principle", "rule", "constraint")
DIGEST_MAX_BYTES = 25_000

# What the person reviewed: the meaning of the decision. The parent and the scope are its place in
# the tree and in the domain files, not its meaning, so moving a node under another parent or into
# another file keeps the review. `LEGACY_FINGERPRINT_FIELDS` is the older hash, which also covered
# the parent and the scope; it is read only to migrate the ledger.
FINGERPRINT_FIELDS = ("id", "topic", "kind", "status", "strength", "text", "enforced_by",
                      "contradicts_hint")
LEGACY_FINGERPRINT_FIELDS = ("id", "topic", "scope", "kind", "status", "strength", "text",
                             "parent", "enforced_by", "contradicts_hint")


class ReviewError(Exception):
    """A review file or action the screen refuses; `key` is an i18n key with its values."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key = key
        self.values = values


@dataclass
class Review:
    verdict: str
    note: str | None
    fingerprint: str


@dataclass
class Decision:
    id: str
    topic: str
    scope: str
    kind: str
    status: str
    strength: str | None
    text: str
    quote: str | None
    source: dict
    parent: str | None
    enforced_by: str | None
    contradicts_hint: str | None
    file: str
    line: int
    fingerprint: str
    review: Review | None = None

    @property
    def verdict(self):
        """The review state: approved, rejected, pending or stale when the record changed."""
        if self.review is None:
            return PENDING
        return self.review.verdict if self.review.fingerprint == self.fingerprint else STALE

    @property
    def rejected_by_person(self):
        """The last review is a rejection, even when the text changed afterwards.

        A rejected decision stays in the state, inert: it is never a rule for an agent until the
        person approves it again, so a rewrite alone does not bring it back."""
        return self.review is not None and self.review.verdict == REJECTED

    @property
    def source_label(self):
        return f"{self.source.get('file', '')}:{self.source.get('lines', '')}"


def _hash(record, fields):
    payload = {name: record.get(name) for name in fields}
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint(record):
    """Stable hash of the decision: editing its text (or meaning) makes an old review stale.

    A new parent or another domain file is not a new meaning: the review stays valid."""
    return _hash(record, FINGERPRINT_FIELDS)


def legacy_fingerprint(record):
    """The older hash, which also covered `parent` and `scope`; used only by the migration."""
    return _hash(record, LEGACY_FINGERPRINT_FIELDS)


def migrate_review_rows(rows, versions):
    """Rewrite the legacy fingerprint of each ledger row as the current one, nothing else.

    `rows` are the ledger lines as dicts, in order; `versions` maps an id to every version of that
    record ever seen (from the history). A row whose fingerprint matches the legacy hash of one of
    those versions gets the current hash of that same version, so the review keeps guarding the
    text the person saw. The decision, the verdict, the note and the order never change, no row is
    added or dropped, and a row with no matching version keeps its old fingerprint (it stays
    stale). Returns the new rows and how many were rewritten."""
    out, changed = [], 0
    for row in rows:
        row = dict(row)
        for version in versions.get(row["decision"], ()):
            if legacy_fingerprint(version) == row["fingerprint"]:
                new = fingerprint(version)
                if new != row["fingerprint"]:
                    row["fingerprint"] = new
                    changed += 1
                break
        out.append(row)
    return out, changed


def load_decisions(data_dir=None, root=None):
    """Every readable decision, in canonical file order. A malformed state raises `ReviewError`."""
    if data_dir is None:
        data_dir = DATA_DIR
    else:
        data_dir = Path(data_dir)
        if root is None:
            try:
                root = data_dir.resolve().parents[2]
            except IndexError:
                root = REPO_ROOT
    root = Path(REPO_ROOT if root is None else root)
    try:
        nodes, errors, _warnings = decisions_validate.load(data_dir, root)
    except OSError as error:
        raise ReviewError("decisions.error.read", path=str(data_dir), detail=str(error)) from None
    if errors:
        raise ReviewError("decisions.error.invalid", detail="; ".join(errors[:5]))
    out = []
    for node in nodes:
        file_name, _, line = node["_where"].partition(":")
        out.append(Decision(
            id=node["id"], topic=node["topic"], scope=node["scope"], kind=node["kind"],
            status=node["status"], strength=node["strength"], text=node["text"],
            quote=node["quote"], source=node["source"], parent=node["parent"],
            enforced_by=node["enforced_by"], contradicts_hint=node["contradicts_hint"],
            file=file_name, line=int(line or 0), fingerprint=fingerprint(node),
        ))
    return out


def _harness_order(decision):
    """Canonical file order first, then any other file that carries a harness-scope node."""
    if decision.file == "harness.jsonl":
        return 0
    if decision.file == "rules.jsonl":
        return 1
    return 2


def harness_decisions(decisions):
    """Active harness nodes that make up the generated HARNESS.md: decided principles and rules.

    The scope selects the node, so a harness decision stays in the digest even when it lives in
    another data file. The two canonical files come first, in their own order; facts and open
    questions never enter the digest."""
    selected = [decision for decision in in_force(decisions)
                if decision.scope == HARNESS_SCOPE and decision.status == "decided"
                and decision.kind in HARNESS_KINDS]
    return sorted(selected, key=_harness_order)


def in_force(decisions):
    """The decisions an agent may treat as rules: decided and not rejected by the person."""
    return [decision for decision in decisions
            if decision.status == "decided" and not decision.rejected_by_person]


def rejected_ids(reviews):
    """Ids whose last review is a rejection; every agent-facing view leaves them out."""
    return {identifier for identifier, review in reviews.items() if review.verdict == REJECTED}


def attach_reviews(decisions, reviews):
    for decision in decisions:
        decision.review = reviews.get(decision.id)
    return decisions


def load_reviewed(data_dir=None, root=None, reviews_path=None):
    """The decisions with their last review attached."""
    return attach_reviews(load_decisions(data_dir, root), load_reviews(reviews_path))


def _digest_excerpt(decision):
    """The compact line: the beginning of the decision text, with runs of whitespace collapsed."""
    return " ".join(str(decision.text).split())


def _truncate(text, limit):
    if limit <= 1:
        return "…"
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip() + "…"


def _digest_groups(decisions):
    """(topic, decisions) in first-appearance order; a topic keeps every node together."""
    groups = {}
    for decision in decisions:
        groups.setdefault(decision.topic, []).append(decision)
    return list(groups.items())


def _digest_text(decisions, limit=None):
    lines = [t("decisions.digest.title"), "", t("decisions.digest.notice"), ""]
    for topic, rows in _digest_groups(decisions):
        lines.append(f"## {topic}")
        for decision in rows:
            excerpt = _digest_excerpt(decision)
            if limit is not None and len(excerpt) > limit:
                excerpt = _truncate(excerpt, limit)
            lines.append(f"- `{decision.id}` {excerpt}".rstrip())
    return "\n".join(lines) + "\n"


def render_harness(decisions, max_bytes=DIGEST_MAX_BYTES):
    """Markdown digest of the harness scope, at most `max_bytes` of UTF-8.

    One topic heading and one line per node (id plus excerpt). When the excerpts do not fit, they
    are shortened evenly until the document fits; every node id stays in the digest. Raises
    `ReviewError` when even the ids do not fit the budget."""
    selected = harness_decisions(decisions)
    text = _digest_text(selected)
    if len(text.encode("utf-8")) <= max_bytes:
        return text
    longest = max((len(_digest_excerpt(decision)) for decision in selected), default=0)
    best = None
    low, high = 0, longest
    while low <= high:
        limit = (low + high) // 2
        candidate = _digest_text(selected, limit=limit)
        if len(candidate.encode("utf-8")) <= max_bytes:
            best = candidate
            low = limit + 1
        else:
            high = limit - 1
    if best is None or len(best.encode("utf-8")) > max_bytes:
        raise ReviewError("decisions.digest.too_large", max=max_bytes)
    return best


def harness_digest(data_dir=None, root=None, reviews_path=None):
    """The generated HARNESS.md from the active state, without the decisions the person rejected."""
    return render_harness(load_reviewed(data_dir, root, reviews_path))


def render_context(decisions, domains=None):
    """The state an agent reads: every decision in force, grouped by domain file and topic.

    `domains` keeps only the given files (with or without `.jsonl`). Rejected decisions never
    appear; the count of what was left out is in the heading so the omission is visible."""
    wanted = {name if name.endswith(".jsonl") else name + ".jsonl" for name in domains or ()}
    chosen = [decision for decision in decisions if not wanted or decision.file in wanted]
    active = in_force(chosen)
    lines = [t("decisions.context.title"), "",
             t("decisions.context.notice", left_out=len(chosen) - len(active)), ""]
    for file_name, group in groups(active):
        lines.append(f"## {file_name}")
        for topic, rows in _digest_groups(group):
            lines.append(f"### {topic}")
            for decision in rows:
                lines.append(f"- `{decision.id}` ({kind_label(decision)}) "
                             f"{_digest_excerpt(decision)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def kind_label(decision):
    return t(f"decisions.kind.{decision.kind}")


def load_reviews(path=None):
    """The last review of each decision. A malformed line refuses the whole file, saying where."""
    path = Path(REVIEWS if path is None else path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise ReviewError("decisions.error.read", path=str(path), detail=str(error)) from None
    reviews = {}
    allowed = {"decision", "verdict", "note", "fingerprint"}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as error:
            raise ReviewError("decisions.error.review_line", path=str(path), line=number,
                              detail=str(error)) from None
        if not isinstance(row, dict):
            raise ReviewError("decisions.error.review_line", path=str(path), line=number,
                              detail="not an object")
        unknown = sorted(set(row) - allowed)
        missing = sorted(allowed - set(row))
        if unknown or missing:
            detail = f"unknown={unknown} missing={missing}"
            raise ReviewError("decisions.error.review_line", path=str(path), line=number,
                              detail=detail)
        if (not isinstance(row["decision"], str) or row["verdict"] not in VERDICTS
                or not isinstance(row["fingerprint"], str)
                or (row["note"] is not None and not isinstance(row["note"], str))):
            raise ReviewError("decisions.error.review_line", path=str(path), line=number,
                              detail="invalid field")
        reviews[row["decision"]] = Review(row["verdict"], row["note"], row["fingerprint"])
    return reviews


def record_review(path, decision, verdict, note=""):
    """Append one review line and return it. Rejecting requires a note; nothing is rewritten."""
    if verdict not in VERDICTS:
        raise ReviewError("decisions.error.verdict", verdict=verdict)
    note = (note or "").strip()
    if verdict == REJECTED and not note:
        raise ReviewError("decisions.error.note_required")
    if len(note) > NOTE_MAX:
        raise ReviewError("decisions.error.note_long", max=NOTE_MAX)
    review = Review(verdict, note or None, decision.fingerprint)
    row = {"decision": decision.id, "verdict": review.verdict, "note": review.note,
           "fingerprint": review.fingerprint}
    path = Path(REVIEWS if path is None else path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as error:
        raise ReviewError("decisions.error.write", path=str(path), detail=str(error)) from None
    return review


def needs_review(decision):
    return decision.verdict in (PENDING, STALE)


def similar_hints(decisions, threshold=0.5):
    """Ids of decisions on the same topic whose text is close, keyed by id.

    The review screen uses it to warn before a second reading of the same idea.
    """
    rows = [{"id": decision.id, "topic": decision.topic, "text": decision.text}
            for decision in decisions]
    hints = {}
    for first, second, score in decisions_validate.duplicate_pairs(rows, threshold):
        hints.setdefault(first["id"], []).append((second["id"], score))
        hints.setdefault(second["id"], []).append((first["id"], score))
    return hints


def file_matches(decision, wanted):
    return decision.file == wanted or decision.file.endswith(wanted)


def matches(decision, filter_name):
    verdict = decision.verdict
    if filter_name == "all":
        return True
    if filter_name == PENDING:
        return verdict in (PENDING, STALE)
    return verdict == filter_name


def filter_decisions(decisions, filter_name):
    return [decision for decision in decisions if matches(decision, filter_name)]


def counts(decisions):
    """Review numbers for the header: total, pending, approved, rejected, stale and to review."""
    verdicts = [decision.verdict for decision in decisions]
    return {
        "total": len(verdicts),
        "pending": verdicts.count(PENDING),
        "approved": verdicts.count(APPROVED),
        "rejected": verdicts.count(REJECTED),
        "stale": verdicts.count(STALE),
        "todo": verdicts.count(PENDING) + verdicts.count(STALE),
    }


def groups(decisions):
    """(file, decisions) in canonical order, one group per data file that has a decision."""
    out = {}
    for decision in decisions:
        out.setdefault(decision.file, []).append(decision)
    return list(out.items())


def tree_maps(decisions):
    """The parent tree of a set of decisions: `(by_id, children)`.

    A decision whose parent is not in the set is a root.
    """
    by_id = {decision.id: decision for decision in decisions}
    children = {}
    for decision in decisions:
        if decision.parent in by_id:
            children.setdefault(decision.parent, []).append(decision)
    return by_id, children


def ancestors(decision, by_id):
    """The parent chain from the root down to the decision's parent."""
    out, seen, parent = [], set(), decision.parent
    while parent in by_id and parent not in seen:
        seen.add(parent)
        node = by_id[parent]
        out.append(node)
        parent = node.parent
    return list(reversed(out))


def subtree_pending(decisions):
    """How many decisions in each node's subtree still need review, keyed by id."""
    ids = {decision.id for decision in decisions}
    children = {}
    for decision in decisions:
        if decision.parent in ids:
            children.setdefault(decision.parent, []).append(decision)

    memo = {}

    def count(identifier):
        total = 0
        for child in children.get(identifier, []):
            total += (1 if needs_review(child) else 0) + count(child.id)
        memo[identifier] = total
        return total

    for decision in decisions:
        if decision.id not in memo:
            count(decision.id)
    return memo


def grouped_rows(decisions, filter_name, extra_ids=()):
    """`tree_rows` reordered by topic, as `(decision, depth, in_filter)`.

    All decisions of one topic stay together, in file order, so a review runs one context at a
    time. The depth is counted only inside the topic, so a parent from another topic does not
    indent the group. `extra_ids` works the same as in `tree_rows`.
    """
    rows = tree_rows(decisions, filter_name, extra_ids)
    kept = {decision.id: shown for decision, _depth, shown in rows}
    topics = []
    for decision in decisions:
        if decision.topic not in topics:
            topics.append(decision.topic)

    grouped = []
    for topic in topics:
        group = [decision for decision in decisions if decision.topic == topic and decision.id in kept]
        if not group:
            continue
        ids = {decision.id for decision in group}
        by_id = {decision.id: decision for decision in group}
        for decision in group:
            depth = 0
            parent = decision.parent
            seen = set()
            while parent in ids and parent not in seen:
                seen.add(parent)
                depth += 1
                parent = by_id[parent].parent
            grouped.append((decision, depth, kept[decision.id]))
    return grouped


def tree_rows(decisions, filter_name, extra_ids=()):
    """Depth-first rows of the parent tree under a filter, as `(decision, depth, in_filter)`.

    A decision is visible when `matches` says so; an ancestor that does not match is kept as
    context so a visible child stays attached to its parent. `extra_ids` keeps the node the detail
    is showing (and its ancestors) in the list even when the filter would hide it. Roots and
    children keep file order.
    """
    by_id, children = tree_maps(decisions)
    visible = {decision.id for decision in decisions if matches(decision, filter_name)}
    keep = set(visible) | set(extra_ids)
    for decision in decisions:
        if decision.id in keep:
            for parent in ancestors(decision, by_id):
                keep.add(parent.id)

    rows = []

    def walk(decision, depth):
        if decision.id not in keep:
            return
        rows.append((decision, depth, decision.id in visible))
        for child in children.get(decision.id, []):
            walk(child, depth + 1)

    for decision in decisions:
        if decision.parent not in by_id:
            walk(decision, 0)
    return rows


def data_files(data_dir=None):
    data_dir = Path(DATA_DIR if data_dir is None else data_dir)
    return sorted(data_dir.glob("*.jsonl"))


def fingerprint_of_files(paths):
    """Change marker for the screen's self-refresh: name, mtime and size of each file."""
    marks = []
    for path in paths:
        try:
            info = Path(path).stat()
        except OSError:
            continue
        marks.append((str(path), info.st_mtime_ns, info.st_size))
    return tuple(marks)
