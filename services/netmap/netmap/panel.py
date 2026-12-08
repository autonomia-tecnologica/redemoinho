#!/usr/bin/env python3
"""Converte o modelo declarativo da rede no `netmap.json` consumido pela API.

O modelo (item 380) descreve entidades, relações e evidência. A tela Início
precisa de nós, arestas e metadados de clique, mas não decide `shape`, posição
nem estado: isso continua na API do painel (`apps/panel/backend/netmap.py`).
Aqui só entram os ativos que têm caixa, as relações entre eles, o `expected`, o
`click` e a leitura medida que o modelo já trouxe.

Nada de valor pessoal: endereço `ref:` só resolve quando o valor estiver no
próprio modelo (na instância). Token, senha e domínio real não entram.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

SKIP_KINDS = {"network", "service", "identity"}
CLICK_KEYS = ("summary", "docs", "icon", "threats", "url_template")
BUILDING_ROLES = {
    "provider", "modem", "router", "switch", "server", "workstation", "mobile",
    "tv", "printer", "ups", "kvm",
}


def _text(value: object, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    return cleaned[:limit] or None


def _resolve(model: dict, value: object) -> str | None:
    """Resolve `ref:NOME` no bloco `values`; valor ausente vira None."""
    text = _text(value, 200)
    if text is None or not text.startswith("ref:"):
        return text
    name = text[len("ref:"):]
    values = model.get("values")
    if not isinstance(values, dict):
        return None
    entry = values.get(name)
    if not isinstance(entry, dict):
        return None
    resolved = entry.get("value")
    return _text(resolved, 200)


def _click(entity: dict) -> dict:
    raw = entity.get("click")
    if not isinstance(raw, dict):
        return {}
    click = {}
    for key in CLICK_KEYS:
        value = raw.get(key)
        if key in ("docs", "threats") and isinstance(value, (list, tuple)):
            items = [str(item) for item in value if isinstance(item, str)][:20]
            if items:
                click[key] = items
        elif isinstance(value, str) and value.strip():
            click[key] = value.strip()[:400]
    return click


def _endpoint(value: object) -> str | None:
    text = _text(value, 80)
    if text is None:
        return None
    return text.split(" ", 1)[0]


def _addresses(entity: dict) -> str | None:
    """Primeiro endereço resolvido; `ref:` sem valor não vira texto público."""
    for address in entity.get("addresses") or []:
        if isinstance(address, dict):
            value = address.get("value")
            if isinstance(value, str) and value and not value.startswith("ref:"):
                return value
    return None


def _reading(entity: dict) -> dict | None:
    state = entity.get("state")
    if not isinstance(state, dict):
        return None
    value = state.get("value")
    source = state.get("source")
    if source not in ("measured", "inferred") or value not in ("up", "down"):
        return None
    last_seen = state.get("last_seen")
    if not isinstance(last_seen, str) or not last_seen:
        return None
    return {
        "reachable": value == "up",
        "at": last_seen,
        "source": source,
    }


def build_panel_document(model: dict, generated_at: str | None = None) -> dict:
    """`netmap.json` sem `shape`, posição ou estado de tela (a API deriva)."""
    if not isinstance(model, dict) or not isinstance(model.get("entities"), list):
        raise ValueError("modelo sem a lista `entities`")
    entities = []
    for entity in model["entities"]:
        if not isinstance(entity, dict) or not isinstance(entity.get("id"), str):
            continue
        kind = str(entity.get("kind") or "asset")
        role = str(entity.get("role") or "").lower()
        if kind in SKIP_KINDS or role not in BUILDING_ROLES:
            continue
        node = {
            "id": entity["id"],
            "kind": kind,
            "role": role,
            "label": _text(entity.get("name"), 80) or entity["id"],
            "expected": str(entity.get("expected") or "up"),
            "layer": entity.get("layer") if isinstance(entity.get("layer"), list) else [],
            "vendor": _text(entity.get("vendor"), 80),
            "address": _addresses(entity),
            "click": _click(entity),
            "capabilities": [item for item in entity.get("capabilities") or []
                             if isinstance(item, str)][:20],
            "beszel": _text(entity.get("beszel"), 80),
            "kuma": _text(entity.get("kuma"), 80),
        }
        reading = _reading(entity)
        if reading:
            node["reading"] = reading
        entities.append(node)
    present = {node["id"] for node in entities}
    relations = []
    for relation in model.get("relations") or []:
        if not isinstance(relation, dict):
            continue
        source = _endpoint(relation.get("from"))
        target = _endpoint(relation.get("to"))
        if source not in present or target not in present:
            continue
        relations.append({
            "id": _text(relation.get("id"), 80) or f"{source}-{target}",
            "from": source,
            "to": target,
            "layer": _text(relation.get("layer"), 40) or "physical",
            "transport": _text(relation.get("transport"), 40) or "unknown",
            "protocol": _text(relation.get("protocol"), 40),
            "auth": _text(relation.get("auth"), 40),
            "direction": _text(relation.get("direction"), 40),
            "label": _text((relation.get("click") or {}).get("label"), 80)
            if isinstance(relation.get("click"), dict) else None,
        })
    entities.sort(key=lambda item: item["id"])
    relations.sort(key=lambda item: item["id"])
    stamp = generated_at or dt.datetime.now(dt.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    return {
        "version": 1,
        "generated_at": stamp,
        "nodes": entities,
        "edges": relations,
    }


def write_panel(model_path: Path, output: Path, generated_at: str | None = None) -> Path:
    model = json.loads(model_path.read_text(encoding="utf-8"))
    document = build_panel_document(model, generated_at)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    return output
