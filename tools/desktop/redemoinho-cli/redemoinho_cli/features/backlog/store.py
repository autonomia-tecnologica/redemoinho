"""The only writer of a space's backlog JSONL: `redemoinho backlog add|set|take|release|done`.

Several sessions (of any agent tool) work on the same backlog at once, so nobody edits the file by hand
while another may be writing. Every change here:

1. takes an exclusive `flock` on `<space session folder>/.backlog.lock` (0600, private folder 0700);
2. reads the file again under the lock, so it never writes over what another session just saved;
3. edits the text of one item (or appends a new one with the id from `Próximo id`, bumped in the same
   write, so two sessions never get the same id);
4. writes a temporary file next to it and renames it over the old one (no half-written backlog); if the
   file changed between the read and the rename (a hand edit), nothing is written and the caller retries;
5. appends one line to `<space session folder>/backlog.log`: `<UTC> <session> <action> <id> <detail>`.

A reservation (`Sessão: <slug>`) says which session works on the item; another session cannot take,
release or close it without `force`. The parser and the rules of the format are in `items.py`.
"""
import fcntl
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager

from redemoinho_cli.features.backlog import items as backlog
from redemoinho_cli.features.backlog import runner as core
from redemoinho_cli.features.backlog import spaces

LOCK_NAME = ".backlog.lock"
LOG_NAME = "backlog.log"
# Field order of a new item and of an inserted field (decisões em decisions/data/).
FIELDS = ("Descrição", "Categoria", "Tipo", "Pilar", "Prioridade", "Tamanho", "Status", "Sessão",
          "Épico", "Rótulos", "Depende de", "Caminhos", "Aceite", "Validação", "Suposições", "Decidido",
          "Falta decidir", "Estado")
SECTIONS = {"refinadas": "## Refinadas", "a refinar": "## A refinar"}


class StoreError(Exception):
    """A refused change: `key` is the i18n key, `values` its arguments."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key, self.values = key, values


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _one_line(text, what):
    if "\n" in text or "\r" in text:
        raise StoreError("backlog.store.multiline", what=what)
    return text.strip()


TITLE = "Título"


def _field_name(name):
    match = next((f for f in FIELDS if f.lower() == name.strip().lower()), None)
    if match is None:
        raise StoreError("backlog.store.field", name=name, allowed=", ".join(FIELDS))
    return match


@contextmanager
def locked(space):
    """Exclusive lock of the space's backlog for one change."""
    problem = spaces.ensure_sessions(space)
    if problem:
        raise StoreError("backlog.store.folder", detail=problem)
    fd = os.open(space.sessions / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _mark(path):
    info = os.stat(path)
    return (info.st_mtime_ns, info.st_size, info.st_ino)


def _read(space):
    path = space.backlog
    if path.is_symlink() or not path.is_file():
        raise StoreError("backlog.store.missing", path=str(path))
    lines = (backlog.lines_from_jsonl(path) if path.suffix == ".jsonl"
             else path.read_text(encoding="utf-8").splitlines())
    return lines, _mark(path)


def _write(space, lines, mark):
    path = space.backlog
    mode = os.stat(path).st_mode & 0o777
    fd, tmp = tempfile.mkstemp(prefix=".BACKLOG.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            if path.suffix == ".jsonl":
                records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
                payload = backlog.jsonl_from_lines(lines, records)
            else:
                payload = "\n".join(lines)
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        if _mark(path) != mark:                      # edited by hand since the read: do not overwrite
            raise StoreError("backlog.store.changed")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _event(space, session, action, item, detail=""):
    line = f"{_now()} {session or '-'} {action} {item} {detail}".rstrip()
    core.append(space.sessions / LOG_NAME, line.replace("\n", " ") + "\n")


def _block(lines, item_id):
    found = backlog.blocks(lines).get(item_id)
    if found is None:
        raise StoreError("backlog.store.unknown", id=item_id)
    return found


def _field_at(lines, start, end, name):
    pattern = re.compile(r"^-\s*" + re.escape(name) + r"(?:\s*\([^)]*\))?:", re.I)
    return next((n for n in range(start + 1, end) if pattern.match(lines[n])), None)


def _set(lines, item_id, name, value):
    """Sets (or, with an empty value, removes) one field line of an item, in place."""
    start, end = _block(lines, item_id)
    at = _field_at(lines, start, end, name)
    if at is not None:
        if value:
            lines[at] = f"- {name}: {value}"
        else:
            del lines[at]
        return
    if not value:
        return
    last = max([n for n in range(start + 1, end) if lines[n].startswith("- ")] or [start])
    lines.insert(last + 1, f"- {name}: {value}")


def _retitle(lines, item_id, value):
    if not value:
        raise StoreError("backlog.store.title")
    start, _end = _block(lines, item_id)
    lines[start] = re.sub(r"^(#+\s*\d+\.\s*).*$", lambda m: m.group(1) + value, lines[start])


def _current(lines, item_id):
    doc = backlog.document_lines(lines)
    item = next((i for i in doc["items"] if i["id"] == item_id), None)
    if item is None:
        raise StoreError("backlog.store.unknown", id=item_id)
    return item


def _guard(item, session, force):
    owner = item.get("session", "")
    if owner and owner != session and not force:
        raise StoreError("backlog.store.taken", id=item["id"], session=owner)


def change(space, item_id, name, value, session="", force=False):
    """`set`: one field of one item, or its title. `Sessão` goes through `take`/`release`."""
    is_title = name.strip().lower() == TITLE.lower()
    name = TITLE if is_title else _field_name(name)
    value = _one_line(value, name)
    with locked(space):
        lines, mark = _read(space)
        item = _current(lines, item_id)
        _guard(item, session, force)
        if is_title:
            _retitle(lines, item_id, value)
        else:
            _set(lines, item_id, name, value)
        _write(space, lines, mark)
        _event(space, session, "set", item_id, f"{name}={value}")


def take(space, item_id, session, force=False):
    """Reserves the item for `session` (`Sessão: <slug>`); refused when another session holds it."""
    if not backlog.SESSION_SLUG.match(session or ""):
        raise StoreError("backlog.store.session")
    with locked(space):
        lines, mark = _read(space)
        _guard(_current(lines, item_id), session, force)
        _set(lines, item_id, "Sessão", session)
        _write(space, lines, mark)
        _event(space, session, "take", item_id)


def release(space, item_id, session, force=False):
    """Frees the item (removes `Sessão`)."""
    with locked(space):
        lines, mark = _read(space)
        _guard(_current(lines, item_id), session, force)
        _set(lines, item_id, "Sessão", "")
        _write(space, lines, mark)
        _event(space, session, "release", item_id)


def done(space, item_id, session="", force=False):
    """Closes the item: its block leaves the file (the history is the commit)."""
    with locked(space):
        lines, mark = _read(space)
        _guard(_current(lines, item_id), session, force)
        start, end = _block(lines, item_id)       # the block runs to the next heading, blanks included
        del lines[start:end]
        _write(space, lines, mark)
        _event(space, session, "done", item_id)


def _insert_at(lines, section, priority):
    """Line index where a new item goes: the end of `### <priority>` inside the section when the file
    groups by priority, else the end of the section (created at the end of the file when missing)."""
    head = SECTIONS[section]
    start = next((n for n, line in enumerate(lines) if line.strip().lower() == head.lower()), None)
    if start is None:
        lines.extend(["", head, ""])
        return len(lines)
    end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    group = next((n for n in range(start + 1, end) if lines[n].strip() == f"### {priority}"), None)
    if group is not None:
        end = next((n for n in range(group + 1, end) if re.match(r"^###\s+[^\d\s]", lines[n])), end)
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return end


def add(space, title, fields, section="refinadas", session=""):
    """Appends a new item with the next id; returns the id. `fields` maps field names to one-line values."""
    title = _one_line(title, "título")
    if not title:
        raise StoreError("backlog.store.title")
    if section not in SECTIONS:
        raise StoreError("backlog.store.section")
    clean = {_field_name(k): _one_line(v, k) for k, v in fields.items() if v is not None}
    with locked(space):
        lines, mark = _read(space)
        doc = backlog.document_lines(lines)
        at_next = next((n for n, line in enumerate(lines) if line.startswith("Próximo id:")), None)
        if doc is None or doc["next_id"] is None or at_next is None:
            raise StoreError("backlog.store.next_id")
        new_id = doc["next_id"]
        lines[at_next] = f"Próximo id: {new_id + 1}"
        hashes = "####" if any(line.startswith("#### ") for line in lines) else "###"
        block = [f"{hashes} {new_id}. {title}"]
        block += [f"- {name}: {clean[name]}" for name in FIELDS if clean.get(name)]
        where = _insert_at(lines, section, clean.get("Prioridade", backlog.DEFAULT_PRIORITY).upper())
        tail = [""] if where < len(lines) and lines[where].strip() else []
        lines[where:where] = ["", *block, *tail]
        _write(space, lines, mark)
        _event(space, session, "add", new_id, title)
    return new_id
