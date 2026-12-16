"""Parser for the backlog JSONL records (decisions in decisions/data/): pure, it never writes.

Format 1 is the old one (title, `Descrição`, `Categoria`, the optional fields). Format 2 is declared by a
`Formato: 2` line at the top and makes `Tipo` and `Pilar` mandatory too, with the tracker fields
(`Tamanho`, `Sessão`, `Rótulos`, `Épico`) checked when present. Writing the file is `store.py`.
"""
import re
import json
from pathlib import Path

# Item: `### 1. Título` (old format) or `#### 1. Título` (inside an area).
ITEM = re.compile(r"^#{3,4}\s+(\d+)\.\s*(.*?)\s*$")
# Area: `### Nome` without an id, only inside a recognized section. Exactly three hashes, so an
# item line (`### 1.` / `#### 1.`) never matches.
AREA = re.compile(r"^###\s+(\S.*?)\s*$")
# "a validar" is legacy: backlogs written before the section was dropped still carry it. Its items are
# closed (not listed, their ids count as done), so the panel never shows them and no backlog turns "sem formato".
SECTIONS = {"refinadas": "ready", "a refinar": "refine", "a validar": "validate"}
# Escala do backlog (decisões em decisions/data/): P0 blocks the current goal or is a safety/data risk,
# P1 is the plan's next step, P2 is improvement/debt without blocking, P3 is an idea/someday.
PRIORITIES = ("P0", "P1", "P2", "P3")
# When everything is urgent nothing is: `check` refuses more open P0 items than this (har-080).
URGENT_LIMIT = 5
DEFAULT_PRIORITY = "P2"
# Campo `Status` do backlog (decisões em decisions/data/): `ready`, `blocked: <motivo>` ou `done`.
# Quando presente e válido, vence a seção; ausente ou inválido, vale a seção (ver `status_raw`).
HARNESS_STATUS = ("ready", "blocked", "done")
# Tracker fields of format 2 (decisões em decisions/data/). Values are pt-BR labels of the file.
TYPES = ("bug", "feature", "chore", "arquitetura", "segurança", "doc")
PILLARS = ("segurança", "arquitetura", "harness", "documentação", "nenhum")
SIZES = ("P", "M", "G")
FORMAT = re.compile(r"^Formato:\s*(\d+)\s*$")
FIELD = re.compile(r"^-\s*([^:]{1,40}?):\s*(.*?)\s*$")
SESSION_SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
FREE = ("", "-", "—", "nenhum", "nenhuma", "livre")
CURRENT_FORMAT = 2


def _paths(text):
    """`Caminhos` as a list: backticks stripped, split on commas and whitespace, empties dropped."""
    return [p for p in re.split(r"[,\s]+", text.replace("`", "")) if p]


def _priority(text):
    """Explicit priority P0/P1/P2/P3 (case-insensitive); absent or invalid is P2."""
    value = text.strip().upper()
    return value if value in PRIORITIES else DEFAULT_PRIORITY


def _harness_status(text):
    """`Status` value -> (kind, reason). kind is one of HARNESS_STATUS, or None when invalid."""
    kind, _, reason = text.strip().partition(":")
    kind = kind.strip().lower()
    return (kind, reason.strip()) if kind in HARNESS_STATUS else (None, text.strip())


def _plain(text):
    """Field value without surrounding quotes and extra whitespace."""
    value = text.strip()
    if value.startswith('"'):
        value = value[1:].strip()
        if value.endswith('"'):
            value = value[:-1].strip()
    elif value.startswith("“"):
        value = value[1:].strip()
        if value.endswith("”"):
            value = value[:-1].strip()
    return value


# Fallback sources for an old item that predates the mandatory `- Descrição:` line, most specific first.
DESCRIPTION_FALLBACK = ("pedido", "escopo", "contexto", "aceite")
FALLBACK = {
    "pedido": re.compile(r"^-\s*Pedido(?:\s*\([^)]*\))?:\s*(.*?)\s*$"),
    "escopo": re.compile(r"^-\s*Escopo:\s*(.*?)\s*$"),
    "contexto": re.compile(r"^-\s*Contexto(?:\s*\([^)]*\))?:\s*(.*?)\s*$"),
    "aceite": re.compile(r"^-\s*(?:Aceite(?:\s*\([^)]*\))?|Conferir):\s*(.*?)\s*$"),
}


def parse(path):
    """-> None if the file has no recognizable sections, else the list of open items (see document)."""
    doc = document(path)
    return None if doc is None else doc["items"]


def document(path):
    """-> None if the file has no recognizable sections, else {"items": [...], "gone": [int],
    "legacy": [int], "done": [int], "next_id": int|None}. Items: {"id", "title", "area": str
    (the `### Área` the item sits under, "" when none), "category": str ("" if missing),
    "description": str (one line; `Pedido`/`Escopo`/`Contexto`/`Aceite` or the
    title for an old item), "missing_category": bool, "missing_description": bool (no explicit
    `Descrição:` and no fallback source), "status": ready|refine|blocked, "status_reason": str
    ("" unless blocked), "deps": [int], "paths": [str], "priority": P0|P1|P2|P3, "accept": str,
    "blocked": bool, "cycle": bool, "unblocks": int, "typo": [int], "cross": [int]}. `status` comes
    from the item's `Status:` line (ready | blocked: <motivo>) when valid, else from its section.
    "status_raw" is set when the `Status:` value is invalid (diagnostics only).
    "gone": ids below "Próximo id" that the file no longer lists (taken as delivered; the skill shows
    them so a typo or a lost item is not mistaken for a delivery). "legacy": ids under the old
    "A validar" section (closed, not listed). "done": ids with `Status: done` (closed, not listed)."""
    try:
        target = Path(path)
        lines = (lines_from_jsonl(target) if target.suffix == ".jsonl"
                 else target.read_text(encoding="utf-8").splitlines())
    except (OSError, ValueError, TypeError):
        return None
    return document_lines(lines)


def lines_from_jsonl(path):
    """Decode one metadata record and zero or more task records into the parser's working view."""
    records = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if any(not isinstance(row, dict) for row in records):
        raise ValueError("invalid backlog record")
    meta = [row for row in records if row.get("record") == "meta"]
    if len(meta) != 1 or meta[0].get("schema") != 1 or not isinstance(meta[0].get("next_id"), int):
        raise ValueError("invalid backlog metadata")
    lines = ["Formato: 2", f"Próximo id: {meta[0]['next_id']}", "", "## Refinadas", ""]
    for section in ("refinadas", "a refinar"):
        if section == "a refinar":
            lines.extend(["", "## A refinar", ""])
        for row in records:
            if row.get("record") != "task" or row.get("section") != section:
                continue
            if not isinstance(row.get("id"), int) or not isinstance(row.get("title"), str):
                raise ValueError("invalid backlog task")
            lines.append(f"### {row['id']}. {row['title']}")
            fields = row.get("fields", {})
            if not isinstance(fields, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in fields.items()):
                raise ValueError("invalid backlog fields")
            lines.extend(f"- {name}: {value}" for name, value in fields.items())
            lines.append("")
    return lines


def jsonl_from_lines(lines, preserved=()):
    """Encode the parser working view as JSONL, one metadata row and one row per open task."""
    doc = document_lines(lines)
    if doc is None or doc.get("next_id") is None:
        raise ValueError("backlog has no next id")
    records = [{"record": "meta", "schema": 1, "next_id": doc["next_id"]}]
    for item in doc["items"]:
        records.append({"record": "task", "id": item["id"], "title": item["title"],
                        "section": "a refinar" if item["section"] == "refine" else "refinadas",
                        "fields": item["fields"]})
    records.extend(row for row in preserved if row.get("record") == "task" and row.get("section") == "outros")
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in records)


def document_lines(lines):
    """`document` for text already read (a list of lines); `store.py` parses under its lock."""
    items, section, area, cur, seen, next_id, fmt = [], None, "", None, False, None, 1
    listed, legacy, done = set(), [], []
    for number, line in enumerate(lines):
        if line.startswith("## "):
            section = SECTIONS.get(line[3:].strip().lower())
            seen = seen or section is not None
            area = ""
            cur = None
            continue
        m = ITEM.match(line)
        if m and section:
            if section == "validate":           # legacy: closed, so no item is built for it
                legacy.append(int(m.group(1)))
                cur = None
                continue
            cur = {"id": int(m.group(1)), "title": m.group(2), "status": section, "section": section,
                   "status_reason": "",
                   "deps": [], "paths": [], "priority": DEFAULT_PRIORITY, "accept": "",
                   "category": "", "area": area, "description": "", "_explicit": "", "_fallback": {},
                   "type": "", "pillar": "", "size": "", "session": "", "labels": [], "epic": None,
                   "fields": {}, "line": number}
            items.append(cur)
            listed.add(cur["id"])
        elif section and AREA.match(line):
            area = AREA.match(line).group(1)    # `### Área`: next items inherit it until reset
            cur = None
        elif cur is not None:
            _tracker(cur, line)
            s = re.match(r"^-\s*Status:\s*(.*)$", line)
            if s:
                kind, reason = _harness_status(s.group(1))
                if kind is None:
                    cur["status_raw"] = reason  # invalid value kept for diagnostics only; section applies
                elif kind == "done":
                    cur["done"] = True
                else:
                    cur["status"] = "blocked" if kind == "blocked" else "ready"
                    cur["status_reason"] = reason if kind == "blocked" else ""
            d = re.match(r"^-\s*Depende de:\s*(.*)$", line)
            if d:
                cur["deps"] = [int(n) for n in re.findall(r"\d+", d.group(1))]
            c = re.match(r"^-\s*Categoria:\s*(.*?)\s*$", line)
            if c:
                cur["category"] = c.group(1)
            de = re.match(r"^-\s*Descrição:\s*(.*?)\s*$", line)
            if de:
                cur["_explicit"] = _plain(de.group(1))
            for key, pattern in FALLBACK.items():
                match = pattern.match(line)
                if match:
                    cur["_fallback"].setdefault(key, _plain(match.group(1)))
            p = re.match(r"^-\s*Caminhos:\s*(.*)$", line)
            if p:
                cur["paths"] = _paths(p.group(1))
            pr = re.match(r"^-\s*Prioridade:\s*(.*)$", line)
            if pr:
                raw = pr.group(1).strip()
                cur["priority"] = _priority(raw)
                if raw and raw.upper() not in PRIORITIES:
                    cur["priority_raw"] = raw      # invalid value kept for diagnostics only
            a = re.match(r"^-\s*(?:Aceite(?:\s*\([^)]*\))?|Conferir):\s*(.*)$", line)
            if a:
                cur["accept"] = a.group(1).strip()
        nxt = re.match(r"^Próximo id:\s*(\d+)", line)
        if nxt:
            next_id = int(nxt.group(1))
        version = FORMAT.match(line)
        if version and section is None:
            fmt = int(version.group(1))
    if not seen:
        return None
    done = [i["id"] for i in items if i.get("done")]     # `done` leaves the file; not an open item
    items = [i for i in items if not i.get("done")]
    for item in items:
        explicit = item.pop("_explicit", "")
        sources = item.pop("_fallback", {})
        fallback = next((sources[key] for key in DESCRIPTION_FALLBACK if sources.get(key)), "")
        item["missing_category"] = not item.get("category", "").strip()
        item["missing_description"] = not explicit and not fallback
        item["description"] = explicit or fallback or item.get("title", "")
    resolve(items, next_id)
    present = listed | set(legacy) | set(done)
    gone = [n for n in range(1, next_id or 0) if n not in present]
    return {"items": items, "gone": gone, "legacy": legacy, "done": done, "next_id": next_id,
            "format": fmt}


def _tracker(cur, line):
    """Fills the generic field map (first occurrence wins, for `show`) and the format 2 tracker fields."""
    match = FIELD.match(line)
    if not match:
        return
    name, value = match.group(1).strip(), match.group(2)
    cur["fields"].setdefault(name, value)
    key = name.lower()
    if key == "tipo":
        cur["type"] = value.strip().lower()
    elif key == "pilar":
        cur["pillar"] = value.strip().lower()
    elif key == "tamanho":
        cur["size"] = value.strip().upper()
    elif key == "sessão":
        cur["session"] = "" if value.strip().lower() in FREE else value.strip()
    elif key == "rótulos":
        cur["labels"] = [w.strip() for w in value.split(",") if w.strip().lower() not in FREE]
    elif key == "épico":
        found = re.match(r"^\s*(\d+)\s*$", value)
        cur["epic"] = int(found.group(1)) if found else (None if value.strip().lower() in FREE else -1)


def issues(doc):
    """Every format problem of a parsed document, as (i18n key, values); empty when the file is in order.
    Format 1 checks what it always did; format 2 adds the tracker fields."""
    found = []
    ids = {i["id"] for i in doc["items"]}
    for item in doc["items"]:
        n = item["id"]
        if item.get("cycle"):
            found.append(("cli.backlog.issue.cycle", {"id": n}))
        if item.get("typo"):
            found.append(("cli.backlog.issue.typo", {"id": n, "deps": ", ".join(map(str, item["typo"]))}))
        if item.get("cross"):
            found.append(("cli.backlog.issue.cross", {"id": n, "deps": ", ".join(map(str, item["cross"]))}))
        if item.get("missing_category"):
            found.append(("cli.backlog.issue.missing_category", {"id": n}))
        if item.get("missing_description"):
            found.append(("cli.backlog.issue.missing_description", {"id": n}))
        if doc.get("format", 1) >= 2:
            found.extend(_tracker_issues(item, ids, doc.get("next_id")))
    urgent = [item["id"] for item in doc["items"] if item.get("priority") == "P0"]
    if len(urgent) > URGENT_LIMIT:
        found.append(("cli.backlog.issue.urgent", {"count": len(urgent), "limit": URGENT_LIMIT}))
    return found


def _tracker_issues(item, ids, next_id):
    n, out = item["id"], []
    if item["type"] not in TYPES:
        out.append(("cli.backlog.issue.type", {"id": n, "allowed": ", ".join(TYPES)}))
    if item["pillar"] not in PILLARS:
        out.append(("cli.backlog.issue.pillar", {"id": n, "allowed": ", ".join(PILLARS)}))
    if item["size"] and item["size"] not in SIZES:
        out.append(("cli.backlog.issue.size", {"id": n}))
    if item["session"] and not SESSION_SLUG.match(item["session"]):
        out.append(("cli.backlog.issue.session", {"id": n}))
    epic = item["epic"]
    if epic is not None and (epic < 0 or epic == n or (next_id is not None and epic >= next_id)):
        out.append(("cli.backlog.issue.epic", {"id": n}))
    return out


def blocks(lines):
    """{id: (start, end)} line ranges of every item block (header included, `end` exclusive), in any
    section; `store.py` edits the file through them."""
    out, current = {}, None
    for number, line in enumerate(lines):
        match = ITEM.match(line)
        if match or line.startswith("## ") or (AREA.match(line) and not match):
            if current is not None:
                out[current[0]] = (current[1], number)
                current = None
        if match:
            current = (int(match.group(1)), number)
    if current is not None:
        out[current[0]] = (current[1], len(lines))
    return out


PILLAR_RANK = {p: n for n, p in enumerate(PILLARS)}


def resolve(items, next_id):
    """Adds "blocked" (a listed id is still in the file), "cycle" (item is in a dependency
    cycle, self-dependency included; invalid and blocked), "unblocks" (open items that depend on
    it, directly or transitively), "typo" (ids >= next id) and "cross" (dependencies on an item of
    another category: invalid, categories never depend on each other)."""
    ids = {i["id"] for i in items}
    cat = {i["id"]: i["category"] for i in items}
    graph = {i["id"]: [d for d in i["deps"] if d in ids] for i in items}

    def reaches(start, goal):
        seen, stack = set(), list(graph[start])
        while stack:
            n = stack.pop()
            if n == goal:
                return True
            if n not in seen:
                seen.add(n)
                stack.extend(graph[n])
        return False

    for i in items:
        i["cycle"] = reaches(i["id"], i["id"])
        i["blocked"] = bool(graph[i["id"]]) or i["cycle"]
        i["unblocks"] = sum(1 for j in items if j["id"] != i["id"] and reaches(j["id"], i["id"]))
        i["typo"] = [d for d in i["deps"] if next_id is not None and d >= next_id]
        i["cross"] = [d for d in i["deps"] if d in cat and cat[d] != i["category"]]


def groups(items):
    """-> [(name, [items])] in order of first appearance in the file, grouped by `area` when the
    item sits under one, else by `category`; items with neither (invalid format) go last under
    the empty name."""
    out = {}
    for i in items:
        out.setdefault(i.get("area") or i.get("category") or "", []).append(i)
    names = [c for c in out if c] + ([""] if "" in out else [])
    return [(c, out[c]) for c in names]


def _overlaps(a, b):
    """One path covers the other when equal or when it is a directory prefix of the other."""
    a, b = a.rstrip("/"), b.rstrip("/")
    if not a or not b:
        return a == b
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def disjoint(a, b):
    """True when no path in `a` overlaps a path in `b` (a prefix counts as overlap, e.g.
    `src/` and `src/x.py`). Empty sets are disjoint."""
    return not any(_overlaps(x, y) for x in set(a) for y in set(b))


def parallel_ids(items):
    """Ids of ready items whose paths are disjoint from at least one other ready item's paths.
    Items without `Caminhos` cannot be declared parallel-safe, so they are left out."""
    ready = [i for i in items if i["status"] == "ready" and not i.get("blocked") and not i.get("cycle")]
    return [i["id"] for i in ready
            if i["paths"] and any(j is not i and j["paths"] and disjoint(i["paths"], j["paths"])
                                  for j in ready)]


def _priority_rank(i):
    p = i.get("priority", DEFAULT_PRIORITY)
    return PRIORITIES.index(p) if p in PRIORITIES else PRIORITIES.index(DEFAULT_PRIORITY)


def ordered(items):
    """Priority-aware topological order: an item only comes after what it depends on; among the
    items whose dependencies are already placed, explicit priority (P0 before P1, P2 and P3), then the
    pillar (segurança, arquitetura, harness, documentação; an item without one after them), then
    `unblocks` (larger first), then file order choose the next one. So the order is stable within
    the same priority: the existing impact/file order is kept. Cycle members go at the end."""
    by_id = {i["id"]: i for i in items}
    pos = {i["id"]: n for n, i in enumerate(items)}
    waiting = {i["id"]: {d for d in i["deps"] if d in by_id and not by_id[d].get("cycle")}
               for i in items}
    active = [i for i in items if not i.get("cycle")]
    placed, out = set(), []
    while len(out) < len(active):
        candidates = [i for i in active if i["id"] not in placed and waiting[i["id"]] <= placed]
        if not candidates:                       # defensive: never loop on an unforeseen cycle
            candidates = [i for i in active if i["id"] not in placed]
        chosen = min(candidates, key=lambda i: (_priority_rank(i), PILLAR_RANK.get(i.get("pillar"), len(PILLARS)),
                                                -i.get("unblocks", 0), pos[i["id"]]))
        placed.add(chosen["id"])
        out.append(chosen)
    out.extend(i for i in items if i.get("cycle"))
    return out


def tree(items):
    """Display rows in dependency-tree order: -> [(item, parent_id|None, is_last, has_children)].
    The parent is the dependency that unblocks the item last; items without a usable parent
    (no deps, cycle, or a dependency that comes later) are roots. Cycle members stay last."""
    out = sorted(ordered(items), key=lambda i: bool(i.get("cycle")))
    pos = {i["id"]: n for n, i in enumerate(out)}
    parent, kids = {}, {}
    for i in out:
        cand = [d for d in i["deps"] if d in pos and pos[d] < pos[i["id"]]]
        p = max(cand, key=pos.get) if cand and not i["cycle"] else None
        parent[i["id"]] = p
        kids.setdefault(p, []).append(i["id"])
    return [(i, parent[i["id"]], kids[parent[i["id"]]][-1] == i["id"], i["id"] in kids) for i in out]
