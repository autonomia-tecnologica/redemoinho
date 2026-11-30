"""O texto ao usuário — a fonte única de toda frase que uma pessoa lê (§3).

Os textos moram em **blocos** sob `blocks/`: um arquivo por assunto, os dois
idiomas lado a lado. O nome do arquivo é o namespace das chaves — `blocks/boot.json`
guarda `first_run.confirm`, lido como `boot.first_run.confirm` — então uma chave
nomeia o assunto duas vezes só se o assunto merecer.

O produto fala **uma língua só, `pt_BR`**. `lang` morreu, e com ela a escolha
gravada em `App/i18n/active`: não há resolução de idioma, nem ambiente, nem
locale, nem pasta — o catálogo viaja dentro do binário e é o mesmo para todo
mundo. As chaves continuam sendo **ids estáveis**, nunca a frase: renomear um
texto não pode renomear uma chave.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources

# A língua do produto, e a única. O nome existe porque o resto da camada ainda
# o carrega por argumento; ele não escolhe mais nada.
CODE = "pt_BR"

_BLOCKS = "blocks"
SUFFIX = ".json"


def tr(key: str, **kw: object) -> str:
    """O texto de `key` na língua do produto.

    Uma chave que não existe volta como a própria chave — visível, nunca
    silenciosa.
    """
    text = _catalog().get(key)
    if text is None:
        return key
    return text.format(**kw) if kw else text


def text(key: str, language: str | None = None) -> str:
    """O texto de `key`. O `language` fica na assinatura, mas não escolhe nada:
    há uma língua só."""
    return _catalog().get(key, key)


def keys(prefix: str, language: str | None = None) -> list[str]:
    """Toda chave sob `prefix` (`prefix.` e o que segue), na ordem do bloco —
    o catálogo lido como DADO, para uma lista que mora num bloco (as intenções
    e suas subintenções) crescer editando o JSON e nunca o código."""
    head = prefix + "."
    return [key for key in _catalog() if key.startswith(head)]


def labels(key: str) -> dict[str, str]:
    """Uma chave, escrita na língua do produto.

    O mapa de uma entrada só mantém a forma que o `--json` já publica; ele não
    promete tradução nenhuma.
    """
    return {CODE: text(key)}


def reset() -> None:
    """Descarta o catálogo em cache — para os testes."""
    _catalog.cache_clear()


@lru_cache(maxsize=None)
def _catalog() -> dict[str, str]:
    catalog: dict[str, str] = {}
    for block in _block_files():
        data = json.loads(block.read_text(encoding="utf-8"))
        namespace = block.name[: -len(SUFFIX)]
        for key, text in data.get(CODE, {}).items():
            catalog[f"{namespace}.{key}"] = text
    return catalog


def _block_files() -> list:
    directory = resources.files(__name__) / _BLOCKS
    return sorted(
        (entry for entry in directory.iterdir() if entry.name.endswith(SUFFIX)),
        key=lambda entry: entry.name,
    )
