"""Freio do valor da casa: o que está em `instance/redemoinho.conf` não aparece no público.

Princípio do `ARCH.md`: tudo que define a rede é público, menos o dado do dono. Os valores
da casa (IP, usuário, domínio, UUID de disco, impressora) moram em `instance/redemoinho.conf`;
este freio lê esse arquivo, quando ele existe, e reprova arquivo versionado que traga um
desses valores escrito. A mensagem cita a chave e o lugar, nunca o valor. Sem a instância
(CI, clone novo) não há o que comparar. Só stdlib.
"""

from __future__ import annotations

from pathlib import Path

VALUES_FILE = Path("instance") / "redemoinho.conf"

# Valor curto demais (`nas`, `1`, `true`) casa com qualquer texto e não identifica a casa.
MIN_VALUE_LENGTH = 6

# Ajuste genérico, não dado do dono: o fuso sozinho não identifica a casa e aparece em compose
# público como padrão. `CADDY_CONFIG` é o nome do artefato do nó, e o compose público traz o mesmo
# padrão de propósito. Ambos continuam em `redemoinho.conf` e nos valores da instância.
NOT_IDENTIFYING = {"TZ", "PRINTER_DRV_MODEL", "CADDY_CONFIG"}

# Caminho de disco não identifica a casa; o freio procura IP, domínio, usuário, UUID e afins.
PATH_PREFIXES = ("/mnt/", "/srv/", "/home/", "/var/", "/etc/")

# Arquivo grande ou binário não é texto de definição; fica fora da leitura.
MAX_BYTES = 2_000_000


def _scalar(text: str) -> str:
    """Valor de uma linha `KEY: valor`, sem aspas e sem comentário."""
    text = text.strip()
    if text[:1] in ("'", '"'):
        end = text.find(text[0], 1)
        return text[1:end] if end > 0 else ""
    if " #" in text:
        text = text.split(" #", 1)[0]
    return text.strip()


def load_house_values(path: Path) -> dict[str, str]:
    """Pares `KEY: valor` da seção `values:` do arquivo, sem depender de PyYAML.

    Só os filhos diretos de `values:` entram. Listas/mapas (ex.: `VPS_SUITE_APPS` com `name` e
    `groups` aninhados) são estrutura e não identificam a casa; tratar seus itens como chave
    faria `groups: [admins]` casar com qualquer arquivo público.
    """
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    inside = False
    key_indent: int | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith((" ", "\t")):
            inside = raw.split("#", 1)[0].strip() == "values:"
            key_indent = None
            continue
        if not inside or ":" not in raw:
            continue
        indent = len(raw) - len(raw.lstrip())
        if key_indent is None:
            key_indent = indent
        if indent != key_indent:
            continue
        key, _, rest = raw.strip().partition(":")
        value = _scalar(rest)
        if key and value and not value.startswith(("[", "{", "-")):
            values[key] = value
    return values


def _text(path: Path) -> str:
    """Conteúdo de texto do arquivo, ou vazio se for grande ou binário."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return ""
        data = path.read_bytes()
    except OSError:
        return ""
    if b"\0" in data[:8192]:
        return ""
    return data.decode("utf-8", errors="replace")


def house_value_problems(
    base: Path,
    paths: list[str],
    values: dict[str, str],
) -> list[str]:
    """`arquivo:linha` de arquivo versionado com valor da casa escrito; nunca o valor."""
    checked = {
        key: value
        for key, value in values.items()
        if len(value) >= MIN_VALUE_LENGTH
        and key not in NOT_IDENTIFYING
        and not value.startswith(PATH_PREFIXES)
    }
    problems: list[str] = []
    if not checked:
        return problems
    for relative in paths:
        text = _text(base / relative)
        if not text or not any(value in text for value in checked.values()):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for key, value in sorted(checked.items()):
                if value in line:
                    problems.append(
                        f"{relative}:{number}: valor da casa `{key}` escrito no público; "
                        "leia de instance/redemoinho.conf"
                    )
    return problems
