"""Tasks of one repository: read `a lista de pendencias`, summarize and render it.

The parser is `src/backlog.py`; this module only chooses the file, orders the items and formats the
output shown by `workspace tasks` and by the Herdr popup.
"""
import json
import os
from pathlib import Path

import backlog
from i18n import t

BACKLOG_NAME = "a lista de pendencias"
ALTERNATE = Path("tools") / "ai-workspace" / BACKLOG_NAME


class TaskError(RuntimeError):
    """The repository has no readable a lista de pendencias."""


def _candidates(root):
    yield Path(root) / BACKLOG_NAME
    yield Path(root) / ALTERNATE


def backlog_path(repo):
    """a lista de pendencias of `repo`, searching the repo root and the workspace subdirectory.

    A path inside the repo (for example `src/`) is accepted: the search walks up to the git root.
    Outside a git checkout only the given directory is checked, so an unrelated file above it is
    never mistaken for this repository's backlog.
    """
    start = Path(os.path.expanduser(str(repo))).resolve()
    git_root = None
    for root in (start, *start.parents):
        if (root / ".git").exists():
            git_root = root
            break
        if root == root.parent:
            break
    roots = []
    if git_root is None:
        roots = [start]
    else:
        for root in (start, *start.parents):
            roots.append(root)
            if root == git_root:
                break
    for root in roots:
        for candidate in _candidates(root):
            if candidate.is_file():
                return candidate
    raise TaskError(t("tasks.missing", path=str(start / BACKLOG_NAME)))


def document(repo):
    """Parsed backlog document of `repo` (see `backlog.document`)."""
    path = backlog_path(repo)
    doc = backlog.document(path)
    if doc is None:
        raise TaskError(t("tasks.missing", path=str(path)))
    return doc


def items(repo):
    """Open items of `repo`, in file order; never re-parses the format."""
    return document(repo)["items"]


def summary(items):
    """Count of open items and the id of the next one in dependency/priority order."""
    ordered = backlog.ordered(items)
    return {"count": len(items), "next": ordered[0]["id"] if ordered else None}


def _status(item):
    if item.get("status") == "blocked" and item.get("status_reason"):
        return t("tasks.list.blocked_status", reason=item["status_reason"])
    return t(f"tasks.list.status.{item.get('status', 'ready')}")


def render_text(items):
    """Plain list, one line per item, in `backlog.ordered` order."""
    lines = []
    for item in backlog.ordered(items):
        lines.append(t("tasks.list.item", id=item["id"], priority=item.get("priority", ""),
                       status=_status(item), title=item.get("title", "")))
    return "\n".join(lines)


def render_json(items):
    """JSON array of the same items, for `workspace tasks --json` and the popup."""
    return json.dumps(backlog.ordered(items), ensure_ascii=False, indent=2)
