"""Validation of the help and completion data a command declares (`complete`, `notes`, `args`).

One owner for `commands.json` (core commands) and `redemoinho-extension.json` (extensions). Each
function raises `ValueError` with the reason; the caller wraps it in its own error type.
"""

from __future__ import annotations


def complete(raw: object, subcommands: dict) -> dict[str, str]:
    """Subcommand -> the subcommand that lists its candidates; both must be declared."""
    if raw is None:
        return {}
    if not isinstance(raw, dict) or not all(
        key in subcommands and isinstance(value, str) and value in subcommands
        for key, value in raw.items()
    ):
        raise ValueError("'complete' deve mapear subcomando para o subcomando que lista os candidatos")
    return dict(raw)


def notes(raw: object) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(line, str) for line in raw):
        raise ValueError("'notes' deve ser uma lista de textos")
    return tuple(raw)


def _texts(raw: object) -> bool:
    return isinstance(raw, dict) and all(
        isinstance(key, str) and key and isinstance(value, str) for key, value in raw.items()
    )


def args(raw: object, subcommands: dict) -> dict[str, dict[str, str]]:
    """Subcommand -> {argument: text}. A command without subcommands declares {argument: text},
    returned under the key ""."""
    if raw is None:
        return {}
    if not subcommands:
        if not _texts(raw):
            raise ValueError("'args' deve mapear argumento para descrição")
        return {"": dict(raw)}
    if not isinstance(raw, dict) or not all(
        key in subcommands and _texts(value) for key, value in raw.items()
    ):
        raise ValueError("'args' deve mapear subcomando declarado para {argumento: descrição}")
    return {key: dict(value) for key, value in raw.items()}
