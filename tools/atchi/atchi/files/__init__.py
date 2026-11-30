"""`Arquivos/`: os arquivos que não são dado estruturado.

A raiz e a validação de caminho moram em `root`; a listagem e a árvore em
`listing`; os oito atos — `list`, `find`, `read`, `write`, `move`, `copy`,
`delete`, `mkdir` — em `ops`, o único escritor do material da pessoa.
"""

from __future__ import annotations

from atchi.files import listing, ops, root
from atchi.files.ops import copy, delete, find, list, list_entries, mkdir, move, read, write
from atchi.files.root import ROOT_NAME, Refused, display, inside, lexical

__all__ = [
    "ROOT_NAME",
    "Refused",
    "copy",
    "delete",
    "display",
    "find",
    "inside",
    "lexical",
    "list",
    "list_entries",
    "listing",
    "mkdir",
    "move",
    "ops",
    "read",
    "root",
    "write",
]
