"""Opt-in dos serviços no render: o catálogo declara, a instância liga (`SERVICES_ENABLED`)."""

from __future__ import annotations

import json
import os


def _from_environment() -> list[str] | None:
    """`REDEMOINHO_SERVICES_ENABLED` (JSON). `None` sem a variável; lista vazia desliga tudo."""
    raw = os.environ.get("REDEMOINHO_SERVICES_ENABLED", "").strip()
    if not raw:
        return None
    try:
        names = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"REDEMOINHO_SERVICES_ENABLED precisa ser uma lista JSON: {exc}") from exc
    if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
        raise ValueError("REDEMOINHO_SERVICES_ENABLED precisa ser uma lista de nomes de serviço")
    return names


def apply(data: dict, enabled: list[str] | None) -> None:
    """Filtra `data["services"]`; nome desconhecido é erro. Sem lista nenhuma, vale o catálogo inteiro.

    O opt-in vale para o catálogo núcleo (os primeiros `_core_count` serviços). Serviço de catálogo
    extra (mídia) fica como declarado: `SERVICES_ENABLED` não o desliga.
    """
    if enabled is None:
        enabled = _from_environment()
    count = data.get("_core_count", len(data["services"]))
    core = {svc["name"] for svc in data["services"][:count]}
    if enabled is not None:
        unknown = sorted(set(enabled) - {svc["name"] for svc in data["services"]})
        if unknown:
            raise ValueError(f"serviço ligado inexistente no catálogo: {', '.join(unknown)}")
    wanted = set(enabled) if enabled is not None else core
    for svc in data["services"]:
        svc["enabled"] = svc["name"] not in core or svc["name"] in wanted
    data["services"] = [svc for svc in data["services"] if svc["enabled"]]
