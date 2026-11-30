"""The table declarations — `data/schema/<table>.json`.

One file per table. It says what the table is (`id`), where its rows live
(`store`), the field a person reads as a row's title (`primary`), the position it
takes in the panel (`order`), and the fields it declares.

**It carries no text a person reads.** A label here is a key of `i18n`, never
the words themselves (§4) — so a translation changes nothing in the
declaration, and the declaration changes nothing in a translation.

The schema is DECLARATION, and the folder is its only home: nothing ships with
the product, and a new folder is born with no table at all. The ids are the
instance's, like the rows.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from atchi.core import paths

SCHEMA_DIR = "schema"
SUFFIX = ".json"


def directory() -> Path:
    """Where the declarations of THIS folder live."""
    return paths.data_dir() / SCHEMA_DIR


@lru_cache(maxsize=None)
def tables() -> dict[str, dict]:
    """Every declared table, keyed by its machine word.

    A malformed declaration is skipped rather than fatal: one broken file must
    not take the whole registry down and leave every surface blank.
    """
    found: dict[str, dict] = {}
    root = directory()
    if not root.is_dir():
        return found
    for entry in sorted(root.glob(f"*{SUFFIX}")):
        try:
            declared = json.loads(entry.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(declared, dict):
            continue
        table = declared.get("id") or entry.stem
        found[str(table)] = declared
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


def store_path(table: str) -> Path | None:
    """Where the table's rows live, relative to the Working Folder.

    The declaration names the folder by its INTERNAL name — `data/tasks.jsonl` —
    and the resolution happens HERE, never in the declaration (§3). A folder
    that changes its name changes a path, and the declaration is published while
    the name on disk is the instance's: writing the localized name into it would
    put one folder's language into every other folder's copy.

    A first segment that is not an internal name is taken as it is written, so a
    table of the instance's own can still point anywhere it likes.
    """
    declared = of(table)
    relative = declared.get("store") if declared else None
    if not isinstance(relative, str) or not relative:
        return None
    head, _, tail = relative.partition("/")
    root = paths.folder(head) if head in paths.NAMES else paths.working_folder() / head
    return root / tail if tail else root


def name_key(table: str, many: bool = False) -> str | None:
    """The i18n key of the table's own name — one home for the convention, so
    the help, the panel and the header all read the same key."""
    declared = of(table)
    names = declared.get("name") if declared else None
    if not isinstance(names, dict):
        return None
    key = names.get("many" if many else "one")
    return key if isinstance(key, str) else None


def columns(table: str) -> list[str]:
    """The fields a listing shows, in the order the table declares them.

    Which columns a list carries is a property of the table (§4, "campos padrão
    na exibição"), not a choice of whoever wrote the surface — that is what makes
    the CLI and the WebApp show the same thing.
    """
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


def reset() -> None:
    """Drop the cache — for tests, and for a table created while Atchi runs."""
    tables.cache_clear()
