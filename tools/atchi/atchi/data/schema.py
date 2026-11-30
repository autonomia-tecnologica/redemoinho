"""The table declarations — `Tabelas/schema/<table>.json`.

One file per table. It says what the table is (`id`), where its rows live
(`store`), the field a person reads as a row's title (`primary`), and the fields
it declares. The declaration is the instance's, like the rows: nothing ships with
the product, and a new folder is born with no table at all.

**The store lives under `Tabelas/`.** `data/` is the internal alias that spells
that folder in a declaration — the name on disk follows the language and the
declaration does not. A path that leaves the folder, an absolute path, a
backslash or a NUL is not a store: it is a declaration the engine must not obey.

**A label is the person's word.** `name` and `label` may carry a literal the
declaration itself declared, or the key of a catalog entry. The matcher reads
both: a person names the table with the word the declaration gave it, not only
with its machine id.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from atchi.core import paths
from atchi.i18n import tr

SCHEMA_DIR = "schema"
SUFFIX = ".json"

# The ids that belonged to the product's own system tables. Their declarations
# may still be on disk, and the instance's `.jsonl` beside them is NEVER touched:
# they are simply not loaded as tables any more, and `schema list` says so.
LEGACY = ("actor", "role", "audit", "secret")

# What a declared id may be: lowercase, starting with a letter, and then letters,
# digits, `_` or `-`. It is the same shape a CLI word has.
ID = re.compile(r"^[a-z][a-z0-9_-]*$")

# The words the CLI already answers to. A table with one of them could never be
# reached: dispatch reads it first, and the help would show two doors under one
# spelling. `pedir` and `ajuda` are the other spellings the tree carries.
RESERVED = (
    "list", "find", "read", "write", "move", "copy", "delete", "mkdir",
    "schema", "jev", "ask", "assist", "search", "setting", "install",
    "uninstall", "license", "version", "help", "lang", "ajuda", "pedir",
)

# The field types the engine knows. An absent `type` is `text`, which is why it
# is listed: a declaration may write it out or leave it implicit.
TYPES = ("text", "markdown", "number", "day", "instant", "time", "list", "bool")


@dataclass(frozen=True)
class Entry:
    """One schema file as it was found on disk.

    `declared` is `None` when the file is not a JSON object; `legacy` is decided
    by the id OR by the file name, because an old file may have lost its `id`.
    """

    id: str
    file: str
    path: Path
    declared: dict | None
    legacy: bool


def directory() -> Path:
    """Where the declarations of THIS folder live."""
    return paths.data_dir() / SCHEMA_DIR


def inventory() -> list[Entry]:
    """Every schema file, including the legacy and the unreadable ones.

    This is the READ of the folder, and it is what `schema list` and
    `schema validate` walk. `tables` is the smaller answer: only what the engine
    may load.
    """
    root = directory()
    if not root.is_dir():
        return []
    found: list[Entry] = []
    for path in sorted(root.glob(f"*{SUFFIX}")):
        declared: dict | None = None
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            declared = loaded
        candidate = declared.get("id") if declared else None
        ident = candidate if isinstance(candidate, str) and candidate else path.stem
        found.append(
            Entry(
                id=ident,
                file=path.name,
                path=path,
                declared=declared,
                legacy=ident in LEGACY or path.stem in LEGACY,
            )
        )
    return found


@lru_cache(maxsize=None)
def tables() -> dict[str, dict]:
    """Every declared table the engine loads, keyed by its machine word.

    A malformed declaration is skipped rather than fatal: one broken file must
    not take the whole registry down and leave every surface blank. An old system
    table is skipped on purpose, and its rows are left where they are.
    """
    found: dict[str, dict] = {}
    for entry in inventory():
        if entry.legacy or entry.declared is None:
            continue
        found[entry.id] = entry.declared
    return found


def of(table: str) -> dict | None:
    return tables().get(table)


def declared() -> list[dict]:
    """Every table, in the panel order the schema declares.

    The order is a declaration, never the alphabet the filesystem happens to
    list — `order` is what the panel follows, and a table without one goes last,
    by name.
    """
    return sorted(
        tables().values(),
        key=lambda declared: (declared.get("order", 1000), declared.get("id", "")),
    )


def _resolve_store(relative: object) -> Path | None:
    """The one reading of a `store`, and the validation of the path it names.

    The declaration names the folder by its INTERNAL name — `data/tasks.jsonl` —
    and the resolution happens HERE, never in the declaration. The path must be
    relative, must start with the internal alias, must end in `.jsonl`, and must
    stay under the folder after `resolve` — the check that catches a `..` and a
    symlink that would leave it.
    """
    if not isinstance(relative, str) or not relative:
        return None
    if "\x00" in relative or "\\" in relative:
        return None
    path = Path(relative)
    if path.is_absolute():
        return None
    parts = path.parts
    if not parts or ".." in parts:
        return None
    if parts[0] != "data" or len(parts) < 2:
        return None
    if path.suffix != ".jsonl":
        return None
    root = paths.data_dir().resolve()
    candidate = root.joinpath(*parts[1:]).resolve()
    if candidate == root or not candidate.is_relative_to(root):
        return None
    return candidate


def store_path(table: str) -> Path | None:
    """Where the table's rows live, or `None` when the declaration is not valid."""
    declared = of(table)
    return _resolve_store(declared.get("store")) if declared else None


def name_key(table: str, many: bool = False) -> str | None:
    """The table's own name — a literal the declaration gave it, or a catalog key.

    One home for the convention, so the help, the listing and the matcher read
    the same name. A literal is handed back as it is: `tr` answers with the key
    when the catalog has no entry, which is exactly the literal.
    """
    declared = of(table)
    names = declared.get("name") if declared else None
    if isinstance(names, str) and names.strip():
        return names
    if not isinstance(names, dict):
        return None
    key = names.get("many" if many else "one")
    return key if isinstance(key, str) else None


def columns(table: str) -> list[str]:
    """The fields a listing shows, in the order the table declares them."""
    declared = of(table)
    value = declared.get("columns") if declared else None
    if not isinstance(value, list):
        return []
    return [name for name in value if isinstance(name, str)]


def primary(table: str) -> str | None:
    declared = of(table)
    value = declared.get("primary") if declared else None
    return value if isinstance(value, str) and value else None


def field(table: str, name: str) -> dict:
    """The declaration of one field; `{}` for a field nobody declared.

    An undeclared field is not an error: a store written by an older version may
    carry a key the schema no longer names, and the engine renders it as it is.
    """
    declared = of(table)
    fields = declared.get("fields") if declared else None
    if not isinstance(fields, dict):
        return {}
    value = fields.get(name)
    return value if isinstance(value, dict) else {}


# --------------------------------------------------------------- validation ---

def id_problem(value: object) -> str | None:
    """What is wrong with a table id, or `None` when it may be used.

    The id is the word a person types and the CLI dispatches. It is lowercase,
    starts with a letter, and may not steal a word the CLI already owns.
    """
    if not isinstance(value, str) or not ID.match(value):
        return tr("schema.problem.id", value=value)
    if value in RESERVED:
        return tr("schema.problem.reserved", id=value)
    return None


def store_problem(value: object) -> str | None:
    """What is wrong with a `store`, or `None` when it is a valid path."""
    if _resolve_store(value) is None:
        return tr("schema.problem.store", value=value)
    return None


def problems(table: str) -> list[str]:
    """Every readable problem of one declared table — empty when it is valid."""
    entries = [entry for entry in inventory() if entry.id == table]
    if not entries:
        return [tr("schema.problem.missing", table=table)]
    found: list[str] = []
    if len(entries) > 1:
        found.append(
            tr(
                "schema.problem.duplicate",
                files=", ".join(entry.file for entry in entries),
            )
        )
    return found + entry_problems(entries[0])


def entry_problems(entry: Entry) -> list[str]:
    """The problems of one file, legacy included only as a non-problem."""
    if entry.legacy:
        return []
    if entry.declared is None:
        return [tr("schema.problem.json", file=entry.file)]
    return declaration_problems(entry.declared, file_name=entry.file)


def declaration_problems(
    declared: dict, *, file_name: str | None = None
) -> list[str]:
    """The problems of a declaration, whether or not it is on disk yet.

    `file_name` is passed for a file already written and left out for a template
    about to be written; the name has to agree with the `id` either way.
    """
    out: list[str] = []
    ident = declared.get("id")
    if not isinstance(ident, str) or not ident:
        out.append(tr("schema.problem.id", value=ident))
        ident = file_name[: -len(SUFFIX)] if file_name else ""
    else:
        found = id_problem(ident)
        if found is not None:
            out.append(found)
    if file_name is not None and ident and file_name != f"{ident}{SUFFIX}":
        out.append(
            tr("schema.problem.file_name", expected=f"{ident}{SUFFIX}", file=file_name)
        )

    name = declared.get("name")
    if not (
        (isinstance(name, str) and name.strip())
        or (
            isinstance(name, dict)
            and any(isinstance(name.get(one), str) and name.get(one) for one in ("one", "many"))
        )
    ):
        out.append(tr("schema.problem.name"))

    found = store_problem(declared.get("store"))
    if found is not None:
        out.append(found)

    fields = declared.get("fields")
    if not isinstance(fields, dict):
        out.append(tr("schema.problem.fields"))
        fields = {}
    else:
        if "id" not in fields:
            out.append(tr("schema.problem.field_id"))
        known = set(tables()) | {ident}
        for field_name, field in fields.items():
            _field_problems(field_name, field, known, out)

    main = declared.get("primary")
    if not isinstance(main, str) or not main or (fields and main not in fields):
        out.append(tr("schema.problem.primary", value=main))

    listed = declared.get("columns")
    if not isinstance(listed, list):
        out.append(tr("schema.problem.columns"))
    else:
        for column in listed:
            if not isinstance(column, str) or (fields and column not in fields):
                out.append(tr("schema.problem.column", value=column))

    _lifecycle_problems(declared.get("lifecycle"), fields, out)
    return out


def _field_problems(
    name: object, field: object, known: set[str], out: list[str]
) -> None:
    if not isinstance(field, dict):
        out.append(tr("schema.problem.field_object", name=name))
        return
    kind = field.get("type")
    if kind is not None and kind not in TYPES:
        out.append(tr("schema.problem.field_type", name=name, value=kind))
    if kind == "list":
        items = field.get("items")
        if items is not None and items not in TYPES:
            out.append(tr("schema.problem.field_items", name=name, value=items))
    refs = field.get("ref")
    if refs is not None:
        if not (
            isinstance(refs, list)
            and refs
            and all(isinstance(target, str) and target for target in refs)
        ):
            out.append(tr("schema.problem.ref", name=name, value=refs))
        else:
            for target in refs:
                if target not in known:
                    out.append(tr("schema.problem.ref", name=name, value=target))
    choices = field.get("enum")
    if choices is not None:
        if not isinstance(choices, dict):
            out.append(tr("schema.problem.enum", name=name))
        else:
            for label in choices.values():
                if not isinstance(label, str):
                    out.append(tr("schema.problem.enum", name=name))
                    break
            default = field.get("default")
            if default is not None and default not in choices:
                out.append(tr("schema.problem.default", name=name, value=default))


def _lifecycle_problems(lifecycle: object, fields: dict, out: list[str]) -> None:
    if lifecycle is None:
        return
    if not isinstance(lifecycle, dict):
        out.append(tr("schema.problem.lifecycle"))
        return
    cancel = lifecycle.get("cancel")
    if cancel is None:
        return
    if not isinstance(cancel, dict):
        out.append(tr("schema.problem.lifecycle_cancel"))
        return
    status = cancel.get("status")
    if not isinstance(status, str) or not status:
        out.append(tr("schema.problem.lifecycle_status"))
    elif not any(
        isinstance(field, dict)
        and isinstance(field.get("enum"), dict)
        and status in field["enum"]
        for field in fields.values()
    ):
        out.append(tr("schema.problem.lifecycle_terminal", value=status))
    reason = cancel.get("reason")
    if reason is not None:
        if not isinstance(reason, dict):
            out.append(tr("schema.problem.lifecycle_reason", value=reason))
        else:
            into = reason.get("into")
            if into is not None and (
                not isinstance(into, str) or into not in fields
            ):
                out.append(tr("schema.problem.lifecycle_reason", value=into))
    required = cancel.get("reason_required")
    if required is not None and not isinstance(required, bool):
        out.append(tr("schema.problem.lifecycle_required"))


def validate(table: str) -> bool:
    """Whether one declared table has no problem at all."""
    return not problems(table)


def template(table: str, store: str | None = None) -> dict:
    """The minimal declaration `schema new` writes.

    It is a table a person can use at once: `id`, `name`, `store`, `primary`,
    `columns`, and the two fields every table needs — the row id and the title.
    Nothing of the product's old business tables is here.
    """
    return {
        "id": table,
        "name": table,
        "store": store if store is not None else f"data/{table}.jsonl",
        "primary": "name",
        "columns": ["name"],
        "fields": {
            "id": {"label": "id"},
            "name": {"label": "name", "required": True},
        },
    }


def reset() -> None:
    """Drop the cache — for tests, and for a table created while Atchi runs."""
    tables.cache_clear()
