"""A review's diff as data (diff.py): what `git diff` wrote, split by file and grouped for reading.

`parse` splits the unified diff into files, in the order the review lists its paths. `records` reads the
change of a JSONL file record by record (one JSON object per line, with an `id`), so a rule shows as "this
text became that text" and not as two long lines of JSON. Nothing is left out: a file that cannot be
read that way keeps its lines, and what git wrote before the first file (an error, for one) stays in
`Diff.loose`. Pure: no git, no file, no terminal.
"""
import json
import re
from dataclasses import dataclass, field

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_PREFIX = re.compile(r"^[a-z]/")
PROSE_SPACES = 4    # a text with at least this many spaces is a sentence, not a name or a path


@dataclass
class File:
    path: str = ""
    old: str = ""                                # the former name of a renamed file
    state: str = "changed"                       # changed, new, removed, renamed
    notes: list = field(default_factory=list)    # mode change, binary file
    hunks: list = field(default_factory=list)    # [(first line, [lines with their sign])]

    def lines(self, sign):
        return [line[1:] for _, body in self.hunks for line in body if line[:1] == sign]

    @property
    def added(self):
        return len(self.lines("+"))

    @property
    def removed(self):
        return len(self.lines("-"))


@dataclass
class Diff:
    files: list = field(default_factory=list)
    loose: list = field(default_factory=list)


def visible(text):
    """`text` with every invisible character (escape, direction mark) spelled out, so the content of a file
    neither controls the terminal nor hides from the person who reviews it."""
    return "".join(c if c.isprintable() or c == "\n" else "    " if c == "\t" else
                   c.encode("unicode_escape").decode("ascii") for c in text)


def _name(text):
    text = text.strip().strip('"')
    return "" if text == "/dev/null" else _PREFIX.sub("", text)


def _header_name(line):
    """The file of a `diff --git a/x b/x` line, also when the name has spaces (both halves are equal)."""
    both = line[len("diff --git "):]
    half = len(both) // 2
    first, second = _name(both[:half]), _name(both[half + 1:])
    return second if first == second else _name(both.rsplit(" ", 1)[-1])


def parse(raw, paths=()):
    """`Diff` of the unified diff `raw`; the files follow the order of `paths`, then git's."""
    diff, current, body = Diff(), None, None
    for line in visible(raw).split("\n"):
        if line.startswith("diff --git "):
            current, body = File(path=_header_name(line)), None
            diff.files.append(current)
        elif current is None:
            if line.strip():
                diff.loose.append(line)
        elif _HUNK.match(line):
            found = _HUNK.match(line)
            body = []
            current.hunks.append((int(found[1]), body))
        elif body is not None:
            if line:                              # git never writes an empty line inside a hunk
                body.append(line)
        else:
            _header(current, line)
    diff.files.sort(key=lambda f: _rank(f.path, paths))
    return diff


def _header(current, line):
    if line.startswith("--- "):
        current.old = _name(line[4:])
    elif line.startswith("+++ "):
        current.path = _name(line[4:]) or current.old
    elif line.startswith("new file"):
        current.state = "new"
    elif line.startswith("deleted file"):
        current.state = "removed"
    elif line.startswith("rename from "):
        current.state, current.old = "renamed", line[12:].strip('"')
    elif line.startswith("rename to "):
        current.path = line[10:].strip('"')
    elif line and not line.startswith(("index ", "similarity index ")):
        current.notes.append(line)


def _rank(path, paths):
    for i, listed in enumerate(paths):
        listed = listed.rstrip("/")
        if listed == "." or path == listed or path.startswith(listed + "/"):
            return i
    return len(paths)


def _once(pairs):
    """A JSON object as a dict; a repeated key is refused, because one of the two values would be hidden."""
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("repeated key")
    return dict(pairs)


def _by_id(lines):
    """{id: record}, or None when a line is not a JSON object with its own unique `id`."""
    found = {}
    for line in lines:
        try:
            record = json.loads(line, object_pairs_hook=_once)
        except ValueError:
            return None
        if not isinstance(record, dict) or not isinstance(record.get("id"), str) or record["id"] in found:
            return None
        found[record["id"]] = record
    return found


def _word(value):
    return visible(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def _position(record):
    """The line numbers of a record (`source.lines`), which change when a neighbour comes or goes."""
    source = record.get("source")
    return source.get("lines") if isinstance(source, dict) else None


def _without_position(record):
    if _position(record) is None:
        return record
    return {**record, "source": {k: v for k, v in record["source"].items() if k != "lines"}}


def _field(name, before, after):
    """(name, old, new, prose): the words of each side, None where the field does not exist."""
    values = [record[name] for record in (before, after) if name in record]
    old, new = (_word(record[name]) if name in record else None for record in (before, after))
    prose = all(isinstance(v, str) for v in values) and any(v.count(" ") >= PROSE_SPACES for v in values)
    return name, old, new, prose


@dataclass
class Record:
    """One JSON object of a JSONL file: its `state` (new, removed, changed), the `fields` that differ, the
    ones with `prose` (a text the person reads) first, and `moved`: its line number changed."""
    id: str
    state: str
    fields: list
    moved: bool = False


def records(file):
    """The change of a JSONL file as `Record`s, or None when the file is not JSONL with ids: the caller then
    shows the lines. A line number that changed is `moved`, not a field."""
    if not file.path.endswith(".jsonl"):
        return None
    old, new = _by_id(file.lines("-")), _by_id(file.lines("+"))
    if old is None or new is None:
        return None
    out = []
    for key in dict.fromkeys([*new, *old]):
        before, after = old.get(key, {}), new.get(key, {})
        state = "new" if key not in old else "removed" if key not in new else "changed"
        moved = state == "changed" and _position(before) != _position(after)
        if moved and None not in (_position(before), _position(after)):
            before, after = _without_position(before), _without_position(after)
        fields = [_field(name, before, after) for name in dict.fromkeys([*after, *before]) if name != "id"]
        out.append(Record(visible(key), state, sorted((f for f in fields if f[1] != f[2]), key=lambda f: not f[3]),
                          moved))
    return out
