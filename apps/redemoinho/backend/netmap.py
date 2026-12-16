#!/usr/bin/env python3
"""Grafo de rede da tela Início: contrato, estado e layout.

O Redemoinho não desenha geometria: este módulo lê o `netmap.json` gerado no deploy
(nós, arestas e metadados de clique), deriva `shape`, posição e o estado de
apresentação, e devolve um JSON versionado para o app. A fonte viva conhecida
pela API é o Beszel e o histórico do ntfy (Kuma); AdGuard e Headscale não têm
leitura hoje e ficam `unknown`. Sem leitura nunca vira `ok`.

Regras e limiares vêm de `docs/network/isometric.md`. O token das fontes não
entra no documento nem na resposta.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

STATES = ("ok", "warn", "bad", "unknown", "off", "maintenance")
SOLID_STATES = {"ok", "warn", "bad"}
SHAPES = {
    "provider": (1.4, 1.4, 0.25),
    "modem": (1.6, 0.9, 0.6),
    "router": (0.9, 0.9, 0.7),
    "switch": (1.0, 0.6, 0.4),
    "nas": (1.4, 0.9, 1.1),
    "desktop": (0.8, 0.8, 1.1),
    "vps": (0.8, 0.8, 1.4),
    "kvm": (1.0, 0.8, 0.8),
    "phone": (0.45, 0.8, 0.15),
    "tv": (1.3, 0.7, 0.6),
    "printer": (1.0, 0.8, 0.7),
    "ups": (0.9, 0.9, 1.0),
    "generic": (0.8, 0.8, 0.7),
}
ROLE_SHAPE = {
    "provider": "provider",
    "modem": "modem",
    "router": "router",
    "switch": "switch",
    "workstation": "desktop",
    "desktop": "desktop",
    "mobile": "phone",
    "phone": "phone",
    "tv": "tv",
    "printer": "printer",
    "ups": "ups",
    "kvm": "kvm",
}
SKIP_KINDS = {"network", "service", "identity"}
SLUG_RE = re.compile(r"[^a-z0-9_.-]+")
CLICK_KEYS = ("summary", "docs", "icon", "threats", "url_template")


class NetmapError(ValueError):
    """Documento do mapa ilegível ou fora do contrato."""


@dataclass(frozen=True)
class Limits:
    """Limiares da máquina de estado; ficam na configuração da API."""

    fresh_s: float = 120.0
    stale_warn_s: float = 300.0
    stale_hard_s: float = 900.0
    latency_warn_ms: float = 150.0
    loss_warn_pct: float = 1.0
    loss_bad_pct: float = 50.0


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _slug(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return SLUG_RE.sub("-", text).strip("-._")


def _text(value: object, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    return cleaned[:limit] or None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _parse_time(value: object) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _age_seconds(value: object, now: dt.datetime) -> float | None:
    seen = _parse_time(value)
    if seen is None:
        return None
    return max(0.0, (now - seen).total_seconds())


def fmt_age(seconds: float) -> str:
    if seconds < 120:
        return f"{int(seconds)} s"
    return f"{int(seconds // 60)} min"


# ---------------------------------------------------------------- estado


def derive_state(expected: object, reading: dict | None, limits: Limits) -> tuple[str, str]:
    """Máquina de apresentação; a primeira regra que casa vence."""
    expected = str(expected or "up")
    reading = reading or {}
    age = _number(reading.get("age_s"))
    reachable = reading.get("reachable")
    if expected == "maintenance":
        return "maintenance", "janela de manutenção declarada"
    if expected == "off":
        if reachable is True:
            return "warn", "ligado fora do previsto"
        if age is None:
            return "off", "desligado de propósito, sem leitura"
        return "off", "desligado de propósito"
    if age is None or age > limits.stale_hard_s:
        if age is None:
            return "unknown", "sem leitura"
        return "unknown", f"sem leitura há {fmt_age(age)}"
    if reading.get("critical_alert") is True:
        return "bad", "alerta crítico"
    if reachable is False:
        if age <= limits.fresh_s:
            return "bad", "sem resposta"
        return "warn", f"última leitura fora há {fmt_age(age)}"
    expected_services = reading.get("services_expected")
    if isinstance(expected_services, int) and expected_services > 0:
        up = reading.get("services_up")
        up = up if isinstance(up, int) else 0
        if up == 0:
            return "bad", "todos os serviços fora"
        if up < expected_services:
            return "warn", f"{expected_services - up} de {expected_services} serviços fora"
    loss = _number(reading.get("loss_pct"))
    if loss is not None and loss >= limits.loss_bad_pct:
        return "bad", f"perda de {loss:g}%"
    if reachable is None:
        return "unknown", "sem leitura"
    if age > limits.stale_warn_s:
        return "warn", f"sem leitura há {fmt_age(age)}"
    if reading.get("warning_alert") is True:
        return "warn", "alerta de aviso"
    if loss is not None and loss > limits.loss_warn_pct:
        return "warn", f"perda de {loss:g}%"
    latency = _number(reading.get("latency_ms"))
    if latency is not None and latency > limits.latency_warn_ms:
        return "warn", f"latência de {latency:g} ms"
    return "ok", "no ar e recente"


def derive_edge(source: str, target: str) -> str:
    states = (source, target)
    if "bad" in states:
        return "bad"
    if "warn" in states:
        return "warn"
    if "unknown" in states:
        return "unknown"
    if "off" in states or "maintenance" in states:
        return "off"
    return "ok"


def condition_for(reading: dict | None, limits: Limits) -> str:
    reading = reading or {}
    age = _number(reading.get("age_s"))
    if age is None:
        return "unknown"
    if age > limits.stale_hard_s:
        return "stale"
    if reading.get("reachable") is False:
        return "down"
    if reading.get("reachable") is True:
        return "up"
    return "unknown"


# ---------------------------------------------------------------- geometria


def shape_for(node: dict) -> str | None:
    declared = node.get("shape")
    if isinstance(declared, str) and declared in SHAPES:
        return declared
    kind = str(node.get("kind") or "asset")
    role = str(node.get("role") or "").lower()
    layers = node.get("layer") or []
    if isinstance(layers, str):
        layers = [layers]
    if kind in SKIP_KINDS:
        return None
    if role in ROLE_SHAPE:
        return ROLE_SHAPE[role]
    if role == "server":
        if kind == "asset" and "lan" in layers:
            return "nas"
        if "wan" in layers or "overlay" in layers:
            return "vps"
        return "generic"
    return "generic"


def _layout(nodes: list[dict], edges: list[dict]) -> None:
    """Coloca provedora no alto e casa embaixo, em faixas por profundidade.

    A posição declarada vence. Sem ela, a busca em largura a partir da provedora
    define X = -profundidade e Y centraliza os irmãos por id.
    """
    by_id = {node["id"]: node for node in nodes}
    neighbors: dict[str, set[str]] = {node["id"]: set() for node in nodes}
    for edge in edges:
        source, target = edge.get("from"), edge.get("to")
        if source in by_id and target in by_id:
            neighbors[source].add(target)
            neighbors[target].add(source)
    root = next((node["id"] for node in nodes if node.get("shape") == "provider"), None)
    if root is None:
        root = next((node["id"] for node in nodes if node.get("role") == "provider"), None)
    if root is None and nodes:
        root = sorted(node["id"] for node in nodes)[0]
    depth: dict[str, int] = {}
    if root is not None:
        queue = [root]
        depth[root] = 0
        while queue:
            current = queue.pop(0)
            for other in sorted(neighbors[current]):
                if other not in depth:
                    depth[other] = depth[current] + 1
                    queue.append(other)
    missing = sorted(node["id"] for node in nodes if node["id"] not in depth)
    base = max(depth.values()) + 1 if depth else 0
    for index, node_id in enumerate(missing):
        depth[node_id] = base + index // 8
    bands: dict[int, list[str]] = {}
    for node in nodes:
        position = node.get("position")
        if isinstance(position, dict) and all(
                _number(position.get(axis)) is not None for axis in ("x", "y")):
            node["position"] = {
                "x": _number(position.get("x")),
                "y": _number(position.get("y")),
                "z": _number(position.get("z")) or 0.0,
            }
            continue
        bands.setdefault(depth[node["id"]], []).append(node["id"])
    for level, ids in bands.items():
        ids.sort()
        for index, node_id in enumerate(ids):
            by_id[node_id]["position"] = {
                "x": float(-level),
                "y": float(index - (len(ids) - 1) / 2.0),
                "z": 0.0,
            }


def public_click(value: object) -> dict:
    if not isinstance(value, dict):
        return {}
    click = {}
    for key in CLICK_KEYS:
        item = value.get(key)
        if key == "docs" and isinstance(item, (list, tuple)):
            click[key] = [str(doc) for doc in item if isinstance(doc, str)][:20]
        elif key == "threats" and isinstance(item, (list, tuple)):
            click[key] = [str(threat) for threat in item if isinstance(threat, str)][:20]
        elif isinstance(item, str) and item.strip():
            click[key] = item.strip()[:400]
    return click


# ---------------------------------------------------------------- leitura viva


def _aliases(node: dict) -> set[str]:
    values = [node.get("id"), node.get("label"), node.get("beszel"), node.get("kuma")]
    return {_slug(value) for value in values if value}


def readings_from_beszel(nodes: list[dict], status: dict | None) -> dict[str, dict]:
    """Sistemas do hub Beszel viram leitura recente; ausência não vira zero."""
    if not isinstance(status, dict):
        return {}
    systems: dict[str, str] = {}
    nas = status.get("nas")
    if isinstance(nas, str):
        systems["nas"] = nas
    for service in status.get("services") or []:
        if isinstance(service, dict) and isinstance(service.get("name"), str):
            systems[_slug(service["name"])] = str(service.get("state") or "down")
    readings: dict[str, dict] = {}
    for node in nodes:
        for alias in _aliases(node):
            if alias in systems:
                readings[node["id"]] = {
                    "reachable": systems[alias] == "up",
                    "age_s": 0.0,
                    "source": "beszel",
                }
                break
    return readings


def readings_from_kuma(nodes: list[dict], alerts: list[dict] | None, now: dt.datetime) -> dict[str, dict]:
    """Último alerta do Kuma por ativo; alerta vencido deixa a leitura velha."""
    if not alerts:
        return {}
    latest: dict[str, dict] = {}
    for item in alerts:
        if not isinstance(item, dict):
            continue
        asset = _slug(item.get("asset"))
        seen = item.get("observed_at") or item.get("since")
        current = latest.get(asset)
        if current is None or str(seen or "") > str(current.get("seen") or ""):
            latest[asset] = {"seen": seen, "item": item}
    readings: dict[str, dict] = {}
    for node in nodes:
        for alias in _aliases(node):
            match = latest.get(alias)
            if match is None:
                continue
            item = match["item"]
            severity = str(item.get("severity") or "warning")
            resolved = item.get("state") == "resolved"
            reading = {
                "reachable": True if resolved or severity != "critical" else False,
                "age_s": _age_seconds(match["seen"], now),
                "source": "kuma",
            }
            if severity == "warning" and not resolved:
                reading["warning_alert"] = True
            if severity == "critical" and not resolved:
                reading["critical_alert"] = True
            readings[node["id"]] = reading
            break
    return readings


# ---------------------------------------------------------------- documento


class Netmap:
    """Leitor do netmap.json e dono do estado de apresentação."""

    def __init__(self, path: Path, limits: Limits | None = None):
        self.path = Path(path)
        self.limits = limits or Limits()
        self._stamp: float | None = None
        self._document: dict | None = None
        self._since: dict[str, tuple[str, str]] = {}

    def _load(self) -> dict:
        try:
            stamp = self.path.stat().st_mtime
        except OSError as exc:
            raise NetmapError("netmap.json ausente") from exc
        if self._document is not None and stamp == self._stamp:
            return self._document
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise NetmapError("netmap.json ilegível") from exc
        if not isinstance(document, dict) or not isinstance(document.get("nodes"), list):
            raise NetmapError("netmap.json sem a lista `nodes`")
        if not isinstance(document.get("edges", []), list):
            raise NetmapError("netmap.json com `edges` inválido")
        self._document = document
        self._stamp = stamp
        return document

    def snapshot(self, beszel: dict | None = None, kuma: list[dict] | None = None) -> dict:
        document = self._load()
        now = dt.datetime.now(dt.timezone.utc)
        nodes_in = [node for node in document.get("nodes", [])
                    if isinstance(node, dict) and isinstance(node.get("id"), str)]
        nodes: list[dict] = []
        for raw in nodes_in:
            shape = shape_for(raw)
            if shape is None:
                continue
            position = raw.get("position") if isinstance(raw.get("position"), dict) else {}
            nodes.append({
                "id": raw["id"],
                "kind": str(raw.get("kind") or "asset"),
                "role": str(raw.get("role") or ""),
                "shape": shape,
                "label": _text(raw.get("label"), 80) or raw["id"],
                "expected": str(raw.get("expected") or "up"),
                "since": None,
                "reason": None,
                "source": "none",
                "vendor": _text(raw.get("vendor"), 80),
                "address": _text(raw.get("address"), 120),
                "position": position or None,
                "reading": raw.get("reading"),
                "metrics": raw.get("metrics") if isinstance(raw.get("metrics"), dict) else None,
                "services": raw.get("services") if isinstance(raw.get("services"), dict) else None,
                "click": public_click(raw.get("click")),
                "capabilities": [str(item) for item in raw.get("capabilities") or []
                                 if isinstance(item, str)][:20],
            })
        by_id = {node["id"]: node for node in nodes}
        edges_in = [edge for edge in document.get("edges", [])
                    if isinstance(edge, dict) and edge.get("from") in by_id and edge.get("to") in by_id]
        _layout(nodes, edges_in)
        live = readings_from_beszel(nodes, beszel)
        live.update(readings_from_kuma(nodes, kuma, now))
        for node in nodes:
            reading = _declared_reading(node, document, now)
            reading.update(live.get(node["id"], {}))
            state, reason = derive_state(node["expected"], reading, self.limits)
            node["state"] = state
            node["condition"] = condition_for(reading, self.limits)
            node["reason"] = reason
            node["source"] = reading.get("source") or "none"
            node["reading"] = _public_reading(reading)
            node["since"] = self._since_for(node["id"], state, now)
        edges: list[dict] = []
        for raw in edges_in:
            state = derive_edge(by_id[raw["from"]]["state"], by_id[raw["to"]]["state"])
            edges.append({
                "id": str(raw.get("id") or f"{raw['from']}-{raw['to']}"),
                "from": raw["from"],
                "to": raw["to"],
                "layer": str(raw.get("layer") or "physical"),
                "transport": str(raw.get("transport") or "unknown"),
                "protocol": _text(raw.get("protocol"), 40),
                "auth": _text(raw.get("auth"), 40),
                "direction": _text(raw.get("direction"), 40),
                "label": _text(raw.get("label"), 80),
                "state": state,
                "condition": derive_condition(by_id[raw["from"]], by_id[raw["to"]]),
                "since": self._since_for(f"edge:{raw.get('id')}", state, now),
            })
        edges.sort(key=lambda item: item["id"])
        return {
            "version": 1,
            "source": "netmap.json",
            "generated_at": _text(document.get("generated_at"), 40),
            "nodes": nodes,
            "edges": edges,
        }

    def _since_for(self, key: str, state: str, now: dt.datetime) -> str | None:
        previous = self._since.get(key)
        if previous is None:
            self._since[key] = (state, "")
            return None
        if previous[0] != state:
            stamp = now.isoformat(timespec="seconds").replace("+00:00", "Z")
            self._since[key] = (state, stamp)
            return stamp
        return previous[1] or None


def derive_condition(source: dict, target: dict) -> str:
    states = (source.get("condition"), target.get("condition"))
    for wanted in ("down", "stale", "up"):
        if wanted in states:
            return wanted
    return "unknown"


def _declared_reading(node: dict, document: dict, now: dt.datetime) -> dict:
    """Leitura já medida no deploy, quando o modelo trouxer `reading`."""
    raw = node.get("reading")
    if not isinstance(raw, dict):
        return {}
    reading = {
        "reachable": raw.get("reachable") if isinstance(raw.get("reachable"), bool) else None,
        "latency_ms": _number(raw.get("latency_ms")),
        "loss_pct": _number(raw.get("loss_pct")),
        "services_up": raw.get("services_up") if isinstance(raw.get("services_up"), int) else None,
        "services_expected": raw.get("services_expected")
        if isinstance(raw.get("services_expected"), int) else None,
        "source": _text(raw.get("source"), 40) or "declared",
    }
    age = _number(raw.get("age_s"))
    if age is None:
        age = _age_seconds(raw.get("at"), now)
    reading["age_s"] = age
    if raw.get("at"):
        reading["at"] = raw.get("at")
    return reading


def _public_reading(reading: dict) -> dict | None:
    if not reading:
        return None
    return {
        "at": _text(reading.get("at"), 40),
        "age_s": _number(reading.get("age_s")),
        "latency_ms": _number(reading.get("latency_ms")),
        "loss_pct": _number(reading.get("loss_pct")),
    }


def snapshot_with_sources(graph: "Netmap", metrics, alerts_source, since: str,
                          log) -> dict:
    """Junta Beszel e Kuma ao grafo; fonte fora do ar só deixa o nó sem leitura."""
    from upstream import UpstreamError

    beszel = kuma = None
    try:
        beszel = metrics.status()
    except UpstreamError as exc:
        log(f"beszel indisponível para o mapa: {exc}")
    try:
        kuma = alerts_source.fetch(since)
    except UpstreamError as exc:
        log(f"ntfy indisponível para o mapa: {exc}")
    return graph.snapshot(beszel=beszel, kuma=kuma)
