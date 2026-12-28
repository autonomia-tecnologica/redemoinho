"""Decisão de acesso como função pura de `model.yaml`: sem rede, sem relógio, negado por padrão."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

MODEL = Path(__file__).with_name("model.yaml")
Model = dict[str, Any]


@dataclass(frozen=True)
class Grant:
    """Concessão ao agente, assinada por quem tem `authority`. Instantes em segundos (epoch)."""

    action: str
    target: str
    issued_on: str
    expires: float


def load(path: Path = MODEL) -> Model:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _rule_allows(model: Model, person: str, machine: str, action: str) -> bool:
    device = model["machines"].get(machine)
    if device is None:
        return False
    return any(
        rule["person"] == person
        and rule["from"] == device["role"]
        and (not rule.get("authority") or device.get("authority", False))
        and action in rule["actions"]
        for rule in model["rules"]
    )


def allows(model: Model, person: str, machine: str, action: str, target: str,
           grants: tuple[Grant, ...] = (), now: float | None = None) -> bool:
    """`person`, usando `machine`, pode fazer `action` em `target`?"""
    if target not in model["machines"] or person not in model["people"]:
        return False
    if person != "agent":
        return _rule_allows(model, person, machine, action)
    if now is None or action in model["never_granted"]:
        return False
    return any(
        g.action == action
        and g.target == target
        and now < g.expires
        # A concessão só vale se quem a emitiu ainda pode conceder, e o agente só age de onde o admin agiria.
        and _rule_allows(model, "admin", g.issued_on, "grant")
        and _rule_allows(model, "admin", machine, action)
        for g in grants
    )


def tailnet_grants(model: Model) -> list[dict[str, list[str]]]:
    """Projeção do modelo para os `grants` da política do headscale."""
    tag = {name: role["tag"] for name, role in model["roles"].items() if "tag" in role}

    def ports(values: list[Any]) -> list[str]:
        return ["*" if v == "*" else f"tcp:{v}" for v in values]

    people = [
        {"src": [g["group"]], "dst": [tag.get(t, t) for t in g["to"]], "ip": ports(g["ports"])}
        for g in model["groups"]
    ]
    flows = [
        {"src": [tag[f["from"]]], "dst": [tag[t] for t in f["to"]], "ip": ports(f["ports"])}
        for f in model["flows"]
    ]
    return people + flows
