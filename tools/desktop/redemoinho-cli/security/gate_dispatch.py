"""Backlog and subagent dispatch gate (item F15).

A subagent call must cite an existing backlog item (`#N` or `item N`) with `Status: ready` and a
`Sessão:` of the session that dispatches it. Read-only search and planning (`Explore`/`Plan`/`web-fetch`)
are exempt, and without a `backlog/backlog.jsonl` above the working directory there is no item to require.
"""
import json
import os
import re
from pathlib import Path

from gate_common import (
    BACKLOG_NAME,
    READ_ONLY_SUBAGENTS,
    SESSION_ENV,
    SUBAGENT_ITEM_ID,
    SUBAGENT_TOOLS,
    find_item,
    load_rules,
)

# A citation is explicit: `#433` or `item 433`; a bare number would match years and paths.
ITEM_REF = re.compile(r"(?<![\w#])#(\d+)\b|\bitem\s+#?(\d+)\b", re.IGNORECASE)
ITEM_HEADING = re.compile(r"^#{3,4}\s+(\d+)\.\s")
STATUS_FIELD = re.compile(r"^\s*-\s*Status:\s*(.*)$", re.IGNORECASE)
SESSION_FIELD = re.compile(r"^\s*-\s*Sessão:\s*(.*)$", re.IGNORECASE)


def find_backlog(cwd):
    """BACKLOG.md of the git checkout above the working directory, or None.

    The git root is the boundary: without it a stray `BACKLOG.md` in a parent folder (for example
    `/tmp`) would gate a free folder. A folder without `.git` is accepted only when it holds the
    BACKLOG.md itself, which keeps the gate testable and covers a plain data folder."""
    try:
        current = Path(os.path.abspath(str(cwd or os.getcwd())))
    except (OSError, TypeError, ValueError):
        return None
    root = next((folder for folder in (current, *current.parents)
                 if (folder / ".git").exists()), None)
    if root is not None:
        candidate = root / BACKLOG_NAME
        return candidate if candidate.is_file() else None
    for folder in (current, *current.parents):
        candidate = folder / BACKLOG_NAME
        if candidate.is_file():
            return candidate
    return None


def read_backlog_items(path):
    """{id: {status, session}} from the task records needed by the dispatch gate."""
    records = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    items = {}
    for row in records:
        if not isinstance(row, dict) or row.get("record") != "task" or row.get("section") not in {"refinadas", "a refinar"}:
            continue
        fields = row.get("fields")
        if not isinstance(fields, dict) or not isinstance(row.get("id"), int):
            raise ValueError("invalid backlog task")
        default = "ready" if row["section"] == "refinadas" else "blocked: não refinado"
        items[row["id"]] = {"id": row["id"], "status": fields.get("Status", default),
                             "session": fields.get("Sessão", "")}
    return items


def cited_item_ids(prompt):
    """Backlog ids the prompt cites as `#433` or `item 433`, in order, without duplicates."""
    found = []
    for match in ITEM_REF.finditer(prompt if isinstance(prompt, str) else ""):
        value = match.group(1) or match.group(2)
        if value is not None:
            found.append(int(value))
    return list(dict.fromkeys(found))


def item_ready(record):
    """True only for `Status: ready`; `blocked`, `done` or a missing status do not dispatch."""
    return (record.get("status") or "").strip().lower().split(" ", 1)[0] == "ready"


def subagent_gate(directory):
    """F15 when it is an active hook; None when the harness forbids no dispatch gate."""
    item = find_item(load_rules(directory), SUBAGENT_ITEM_ID)
    if not isinstance(item, dict) or item.get("tipo") != "hook":
        return None
    return item


def subagent_tools(item):
    tools = [part.strip() for part in str(item.get("alvo") or "").split("|") if part.strip()]
    return tools or list(SUBAGENT_TOOLS)


def _subagent_message(text):
    return f"[gate] Despacho de subagente bloqueado: {text}"


def subagent_denial(data, directory):
    """Reason to deny a subagent dispatch, or None when it cites a ready item reserved for the
    session, when it is explicitly read-only (Explore/Plan/web-fetch), or when there is no backlog above cwd."""
    item = subagent_gate(directory)
    if item is None:
        return None
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return _subagent_message("a chamada veio sem `prompt`; cite o item (`#N` ou `item N`).")
    subagent_type = str(tool_input.get("subagent_type") or "").strip()
    if subagent_type in READ_ONLY_SUBAGENTS:
        return None
    prompt = tool_input.get("prompt")
    backlog = find_backlog(data.get("cwd"))
    if backlog is None:
        return None
    cited = cited_item_ids(prompt)
    if not cited:
        return _subagent_message(
            "o prompt não cita item do backlog. Cite `#N` ou `item N` de um item existente com "
            "`Status: ready` e reservado para esta sessão "
            "(`redemoinho backlog take N --session <session>`). Busca e leitura não precisam de item: "
            "use `subagent_type` `Explore`, `Plan` ou `web-fetch` (read-only).")
    items = read_backlog_items(backlog)
    session = os.environ.get(SESSION_ENV, "").strip()
    problems = []
    for item_id in cited:
        record = items.get(item_id)
        if record is None:
            problems.append(f"item #{item_id} não existe em {backlog}; crie-o no backlog antes de despachar")
            continue
        status = (record.get("status") or "").strip()
        if not item_ready(record):
            problems.append(f"item #{item_id} não está refinado (Status: {status or 'ausente'}); "
                            "só `Status: ready` despacha")
            continue
        owner = (record.get("session") or "").strip()
        if not owner:
            problems.append(f"item #{item_id} não está reservado; rode "
                            f"`redemoinho backlog take {item_id} --session <session>`")
            continue
        if session and owner != session:
            problems.append(f"item #{item_id} está reservado para a sessão {owner}, não para {session}; "
                            "libere e reserve para esta sessão")
            continue
        return None
    return _subagent_message("; ".join(problems) + ". Cite `#N` ou `item N` de um item refinado e reservado.")


__all__ = [
    "ITEM_HEADING", "ITEM_REF", "SESSION_FIELD", "STATUS_FIELD", "cited_item_ids", "find_backlog",
    "item_ready", "read_backlog_items", "subagent_denial", "subagent_gate", "subagent_tools",
]
