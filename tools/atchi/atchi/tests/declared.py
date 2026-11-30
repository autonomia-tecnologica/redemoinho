"""Tabelas de teste: declaradas pelo próprio teste, nunca pelo produto.

O produto não traz mais tabela de negócio: `task`, `project`, `note`, `reminder`
e `job` morreram com o corte. O que resta é o MECANISMO — frase → proposta,
engine, porta, auditoria, cache, busca — e ele só se prova sobre tabelas que o
teste escreve na pasta de trabalho dele, com os tipos de campo que importam
(texto, enum, dia, referência, lista, número).

Duas coisas o helper resolve sozinho:

- o rótulo de tabela e de campo: o catálogo do produto não tem chave para
  `item`, e uma chave crua na tela é exatamente o que estes testes vigiam. Por
  isso `wording()` soma os textos destas tabelas ao catálogo, só durante o teste;
- o vocabulário de palavras (`criar`, `pessoa`, ...) é do produto e não se
  estende; por isso os valores de enum que a frase pode nomear são os que o
  vocabulário já carrega (`person`, `agent`, `engine`).
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Iterator

from atchi import i18n
from atchi.core import paths
from atchi.data import schema

# O item de teste. As palavras de campo que a frase pode nomear são as que o
# vocabulário do produto carrega (`nome`, `status`, `tipo`, `valor`, `descrição`):
# o nome de um campo que o vocabulário não conhece não é lido da frase, e o texto
# dele vira resíduo. Por isso as chaves dos campos são as palavras canônicas.
ITEM = {
    "id": "item",
    "order": 90,
    "name": {"one": "table.item.name.one", "many": "table.item.name.many"},
    "store": "data/items.jsonl",
    "primary": "name",
    "columns": ["status", "name", "when", "value", "projeto"],
    "fields": {
        "id": {"label": "table.field.id", "filterable": True, "searchable": True},
        "name": {"label": "table.item.field.name", "required": True,
                 "searchable": True, "max_length": 40},
        "status": {
            "label": "table.item.field.status",
            "filterable": True,
            "enum": {
                "open": "table.item.field.status.open",
                "cancelled": "table.item.field.status.cancelled",
            },
            "default": "open",
        },
        "type": {
            "label": "table.item.field.type",
            "filterable": True,
            "enum": {
                "person": "table.item.field.type.person",
                "agent": "table.item.field.type.agent",
                "engine": "table.item.field.type.engine",
            },
        },
        "when": {"label": "table.item.field.when", "type": "day", "filterable": True},
        "value": {"label": "table.item.field.value", "type": "number"},
        "projeto": {"label": "table.item.field.projeto", "ref": ["projeto"]},
        "desc": {"label": "table.item.field.desc", "type": "markdown"},
    },
    "lifecycle": {
        "cancel": {
            "status": "cancelled",
            "reason": {"into": "desc", "text": "table.closed.reason"},
            "reason_required": False,
        }
    },
}

# A tabela alvo da referência: o nome é o título, e ele se acha pelo nome.
PROJETO = {
    "id": "projeto",
    "order": 91,
    "name": {"one": "table.projeto.name.one", "many": "table.projeto.name.many"},
    "store": "data/projetos.jsonl",
    "primary": "name",
    "columns": ["name"],
    "fields": {
        "id": {"label": "table.field.id", "filterable": True, "searchable": True},
        "name": {"label": "table.projeto.field.name", "required": True,
                 "searchable": True},
    },
}

# O que cada rótulo diz, nos dois idiomas. Só existe para estes testes.
WORDS = {
    "pt_BR": {
        "table.item.name.one": "item",
        "table.item.name.many": "itens",
        "table.item.field.name": "nome",
        "table.item.field.status": "status",
        "table.item.field.status.open": "aberto",
        "table.item.field.status.cancelled": "cancelado",
        "table.item.field.type": "tipo",
        "table.item.field.type.person": "pessoa",
        "table.item.field.type.agent": "agente",
        "table.item.field.type.engine": "motor",
        "table.item.field.when": "quando",
        "table.item.field.value": "valor",
        "table.item.field.projeto": "projeto",
        "table.item.field.desc": "descrição",
        "table.projeto.name.one": "projeto",
        "table.projeto.name.many": "projetos",
        "table.projeto.field.name": "nome",
    },
    "en_US": {
        "table.item.name.one": "item",
        "table.item.name.many": "items",
        "table.item.field.name": "name",
        "table.item.field.status": "status",
        "table.item.field.status.open": "open",
        "table.item.field.status.cancelled": "cancelled",
        "table.item.field.type": "type",
        "table.item.field.type.person": "person",
        "table.item.field.type.agent": "agent",
        "table.item.field.type.engine": "engine",
        "table.item.field.when": "when",
        "table.item.field.value": "value",
        "table.item.field.projeto": "projeto",
        "table.item.field.desc": "description",
        "table.projeto.name.one": "project",
        "table.projeto.name.many": "projects",
        "table.projeto.field.name": "name",
    },
}


def install(*declarations: dict) -> None:
    """Escreve as declarações na pasta de trabalho do teste e relê o registro."""
    where = paths.data_dir() / schema.SCHEMA_DIR
    where.mkdir(parents=True, exist_ok=True)
    for declared in declarations:
        (where / f"{declared['id']}.json").write_text(
            json.dumps(declared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    schema.reset()


@contextmanager
def wording() -> Iterator[None]:
    """Soma os rótulos destas tabelas ao catálogo enquanto o bloco roda."""
    real = i18n._catalog

    def merged(language: str) -> dict[str, str]:
        return {**real(language), **WORDS.get(language, {})}

    merged.cache_clear = real.cache_clear  # `i18n.reset()` ainda precisa dele
    from unittest import mock

    with mock.patch.object(i18n, "_catalog", merged):
        i18n.reset()
        try:
            yield
        finally:
            pass
