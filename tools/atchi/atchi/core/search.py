"""A busca global — uma pergunta aos arquivos e às tabelas (B-21).

Ela varre a Pasta de Trabalho no momento em que é perguntada, sem índice para
ficar velho: dois lugares respondem, e cada um diz o que lê.

- `Arquivos/` — o NOME de cada arquivo, e o CONTEÚDO dos que são TEXTO (a mesma
  pergunta da leitura, `atchi.files.listing.is_text`). Acima de
  `search_max_bytes` — um ajuste da pasta — o arquivo é encontrado só pelo nome:
  ler um gigabyte para achar uma palavra é o que uma busca ao vivo não faz.
- as tabelas — os campos que declaram `searchable: true`, e só eles.

Um acerto é um dict, a mesma forma para toda superfície:

    {"kind": "file" | "row", "where": <caminho ou tabela>, "id": <caminho ou id>,
     "field": <"name" | "content" | o nome do campo>, "line": <int ou None>,
     "snippet": <o texto em volta do acerto>}

O casamento é substring, sem caixa. Nada aqui escreve.
"""

from __future__ import annotations

from atchi.core import settings, tables
from atchi.data import schema, store
from atchi.files import listing
from atchi.files import root as fileroot

# O teto padrão do conteúdo de um arquivo; a pasta pode mudar o valor em
# `settings.json` (`search_max_bytes`). Acima dele o arquivo é buscado pelo nome.
DEFAULT_MAX_CONTENT_BYTES = 1024 * 1024

# O que um acerto pode ser, e os dois nomes de campo de um acerto de ARQUIVO.
FILE = "file"
ROW = "row"
NAME = "name"
CONTENT = "content"

# Os caracteres mantidos de cada lado de um acerto no trecho.
CONTEXT = 40


def max_content_bytes() -> int:
    """O teto do conteúdo, vindo dos ajustes da pasta."""
    value = settings.get("search_max_bytes", DEFAULT_MAX_CONTENT_BYTES)
    if isinstance(value, int) and value > 0:
        return value
    return DEFAULT_MAX_CONTENT_BYTES


def snippet(text: str, at: int, length: int) -> str:
    """`text` em volta do acerto em `at`, numa linha e aparado."""
    start = max(0, at - CONTEXT)
    end = min(len(text), at + length + CONTEXT)
    piece = " ".join(text[start:end].split())
    return ("…" if start > 0 else "") + piece + ("…" if end < len(text) else "")


def _hit(kind: str, where: str, ident: object, field: str, text: str,
         at: int, length: int, line: int | None = None) -> dict:
    return {"kind": kind, "where": where, "id": ident, "field": field,
            "line": line, "snippet": snippet(text, at, length)}


def _files() -> list[tuple[str, object]]:
    """Os arquivos regulares de `Arquivos/`, sem symlink e sem pasta."""
    found: list[tuple[str, object]] = []
    for rel in listing.walk():
        where = fileroot.inside(rel, follow_last=False)
        if where.is_symlink() or not where.is_file():
            continue
        found.append((rel, where))
    return found


def files(term: str, limit: int | None = None) -> list[dict]:
    """Os arquivos cujo nome ou texto contêm `term`."""
    needle = term.casefold()
    found: list[dict] = []
    for rel, _ in _files():
        if limit is not None and len(found) >= limit:
            break
        at = rel.casefold().find(needle)
        if at >= 0:
            found.append(_hit(FILE, rel, rel, NAME, rel, at, len(needle)))
        for line, text, column in _lines(rel, needle):
            if limit is not None and len(found) >= limit:
                break
            found.append(_hit(FILE, rel, rel, CONTENT, text, column, len(needle), line))
    return found


def _lines(rel: str, needle: str) -> list[tuple[int, str, int]]:
    """(linha, texto, coluna) de cada linha de um arquivo TEXTO que contém `needle`."""
    where = fileroot.inside(rel, follow_last=False)
    if where.is_symlink() or not where.is_file():
        return []
    try:
        if where.stat().st_size > max_content_bytes():
            return []
        data = where.read_bytes()
    except OSError:
        return []
    if not listing.is_text(data):
        return []
    out: list[tuple[int, str, int]] = []
    for number, text in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        column = text.casefold().find(needle)
        if column >= 0:
            out.append((number, text, column))
    return out


def searchable(table: str) -> list[str]:
    """Os campos de `table` que respondem a uma busca, na ordem declarada."""
    fields = (schema.of(table) or {}).get("fields")
    if not isinstance(fields, dict):
        return []
    return [
        name for name, declared in fields.items()
        if isinstance(declared, dict) and declared.get("searchable")
    ]


def rows(term: str, limit: int | None = None) -> list[dict]:
    """As linhas, de toda tabela, cujos campos `searchable` contêm `term`."""
    needle = term.casefold()
    found: list[dict] = []
    for declared in schema.declared():
        table = str(declared["id"])
        names = searchable(table)
        if not names:
            continue
        for row in tables.rows(table, show_all=True):
            for name in names:
                value = row.get(name)
                if value is None or isinstance(value, (dict, list)):
                    continue
                text = str(value)
                at = text.casefold().find(needle)
                if at < 0:
                    continue
                if limit is not None and len(found) >= limit:
                    return found
                number = store.number_of(row)
                ident = tables.format_id(table, number) if number is not None else None
                found.append(_hit(ROW, table, ident, name, text, at, len(needle)))
    return found


def search(term: str, limit: int | None = None) -> list[dict]:
    """Tudo que contém `term`: os arquivos primeiro, depois as linhas.

    Um termo vazio não acha nada — casaria com todo byte que existe.
    """
    term = term.strip()
    if not term:
        return []
    found = files(term, limit)
    if limit is None:
        return found + rows(term)
    return found + rows(term, max(0, limit - len(found)))
