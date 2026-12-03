"""The table's payload: the shape a table travels in, for every surface that says it as data.

It lives aqui porque o `atchi --json` o imprime, e a forma tem uma casa só: uma
segunda grafia seria um segundo formato. Nada aqui conhece uma superfície: ele lê
o schema, o store e o motor, e responde dicionários.
"""

from __future__ import annotations

from typing import cast

from atchi import i18n
from atchi.core import tables
from atchi.data import schema, store


def declared_fields(table: str) -> dict:
    fields = (schema.of(table) or {}).get("fields")
    return fields if isinstance(fields, dict) else {}


def label_key(table: str, name: str) -> str | None:
    key = schema.field(table, name).get("label")
    return key if isinstance(key, str) else None


def locked_values(table: str, name: str) -> list[str]:
    """Os valores de uma lista fechada que ninguém pode oferecer: hoje, o status
    que um `lifecycle.cancel` escreve.

    O motor é dono da regra (um valor terminal é alcançado pelo ato de fechar,
    nunca por escolha), e quem imprime só omite o que ela manda omitir. Um campo
    que não é o status terminal do lifecycle da tabela responde `[]`.
    """
    closed = tables.lifecycle(table).get("status")
    if closed is None:
        return []
    return [closed] if tables._terminal_field(table, closed) == name else []


def field_payload(table: str, name: str, field: dict) -> dict:
    """Um campo do schema, como o `--json` o publica.

    `labels` carrega a língua do produto (há uma só), e o texto continua sendo
    do núcleo, nunca de quem imprime.
    """
    key = label_key(table, name)
    refs = field.get("ref") or []
    enum = field.get("enum")
    choices = enum if isinstance(enum, dict) else {}
    return {
        "name": name,
        "labels": i18n.labels(key) if key else None,
        # O vocabulário fechado, cada valor já escrito na língua do produto: quem
        # desenha mostra a palavra, e a escrita manda o VALOR.
        "enum": {
            value: (i18n.labels(choices[value]) if isinstance(choices.get(value), str) else None)
            for value in choices
        },
        "type": field.get("type"),
        "primary": schema.primary(table) == name,
        "filterable": bool(field.get("filterable")),
        "searchable": bool(field.get("searchable")),
        "narrow": bool(field.get("narrow")),
        "editable": bool(field.get("editable")),
        # A CANETA DO MOTOR: `append`/`tracks`/`touch` são escritos pelo motor e
        # não são valor que uma superfície edita. Quem imprime lê a marca, sem
        # conhecer os nomes das chaves.
        "managed": bool(field.get("append") or field.get("tracks") or field.get("touch")),
        # THE CLOSED LIST'S TERMINAL VALUES, which a picker omits (see
        # `locked_values`).
        "locked": locked_values(table, name),
        "required": bool(field.get("required")),
        "max_length": field.get("max_length"),
        "hide": field.get("hide") or [],
        "refs": [
            {"key": target,
             "labels": i18n.labels(cast(str, schema.name_key(target, many=True))) if schema.name_key(target) else None}
            for target in refs
        ],
    }


def references(table: str, name: str, row: dict) -> list[dict]:
    """As referências que o VALOR carrega, para quem imprime nomear a coisa que
    ele aponta em vez da palavra, ninguém desmonta um id."""
    field = schema.field(table, name)
    targets = field.get("ref") or []
    value = row.get(name)
    if not targets or value is None:
        return []

    def one(target: str, number: object) -> dict | None:
        found = store.find(target, number) if isinstance(number, int) else None
        if found is None:
            return None
        title = tables.title(target, found)
        return {"key": target, "id": number, "title": title, "shown": title}

    if isinstance(value, list):
        # A field that may point at more than one table stores the PAIR
        # (`["project", 3]`); a list field stores the bare numbers.
        if len(value) == 2 and isinstance(value[0], str) and isinstance(value[1], int):
            return [entry for entry in (one(value[0], value[1]),) if entry]
        return [entry for item in value if (entry := one(targets[0], item))]
    return [entry for entry in (one(targets[0], value),) if entry]


def schema_payload(table: str) -> list[dict]:
    """Os campos declarados da tabela, como o `--json` os publica."""
    return [
        field_payload(table, name, field)
        for name, field in declared_fields(table).items()
        if isinstance(field, dict)
    ]


def stored(table: str, name: str, value: object) -> object:
    """The stored value a form starts from."""
    return value


def record(table: str, row: dict) -> dict:
    number = store.number_of(row)
    fields = declared_fields(table)
    return {
        "id": number,
        **says(table, row),
        "shown_id": tables.format_id(table, number) if number is not None else "",
        "title": tables.title(table, row),
        "fields": [
            {
                "name": name,
                "type": field.get("type"),
                # The value as a person reads it; `raw` as it is stored, so a
                # field that is going to be edited starts from the truth.
                "value": tables.format_id(table, number) if name == "id"
                         and number is not None
                         else tables.text_of(table, name, row.get(name)),
                "raw": stored(table, name, row.get(name)),
                "refs": references(table, name, row),
            }
            for name, field in fields.items()
            if isinstance(field, dict)
        ],
    }


def says(table: str, row: dict) -> dict:
    """What the row has to be TOLD, over what the fields already say (§4, item 11).

    The generic shape carries the fields and nothing more.
    """
    return {}


def table_payload(table: str, show_all: bool, rows: list[dict] | None = None) -> dict:
    """`rows` is a listing already narrowed (`--project`, a filter); left out, the table's own."""
    chosen = tables.rows(table, show_all=show_all) if rows is None else rows
    return {
        "key": table,
        "name": tables.table_name(table, many=True),
        "filter": None,
        "fields": schema_payload(table),
        # WHICH COLUMNS A LISTING CARRIES IS THE TABLE'S, not whoever wrote the
        # página (§4, "campos padrão na exibição"): o resto fica de lado no
        # pill, where the person can bring it back.
        "columns": schema.columns(table),
        "records": [record(table, row) for row in chosen],
    }
