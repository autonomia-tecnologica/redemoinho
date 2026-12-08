#!/usr/bin/env python3
"""Model, projection and state machine of the isometric prototype.

The geometry, the rendering and the fixture live in `iso_proto.py`; this module
has no HTML and no I/O, so the coordinate matrix, the state precedence and the
edge derivation are testable and readable alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TW = 120.0  # tile width, in SVG units, at 1x
PAD = 96.0
MIN_HIT = 48.0

FRESH_S = 120.0
STALE_WARN_S = 300.0
STALE_HARD_S = 900.0
LATENCY_WARN_MS = 150.0
LOSS_WARN_PCT = 1.0
LOSS_BAD_PCT = 50.0

STATES = ("ok", "warn", "bad", "unknown", "off", "maintenance")
SOLID_STATES = {"ok", "warn", "bad"}
GLYPHS = {"ok": "\u2713", "warn": "!", "bad": "\u00d7", "unknown": "?", "off": "\u2013",
          "maintenance": "M"}
STATE_LABELS = {"ok": "no ar", "warn": "aten\u00e7\u00e3o", "bad": "falha",
                "unknown": "desconhecido", "off": "desligado", "maintenance": "manuten\u00e7\u00e3o"}

# footprint (X x Y) and height (Z), in cells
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
PROVIDER_Z = 2.0


@dataclass(frozen=True)
class Projection:
    """Screen origin and scale. TW is the only scale input; zoom multiplies it."""

    ox: float = 0.0
    oy: float = 0.0
    tile_w: float = TW
    zoom: float = 1.0

    @property
    def tw(self) -> float:
        return self.tile_w * self.zoom

    @property
    def th(self) -> float:
        return self.tw / 2.0

    @property
    def zh(self) -> float:
        return self.th

    def project(self, x: float, y: float, z: float) -> tuple[float, float]:
        sx = self.ox + (x - y) * self.tw / 2.0
        sy = self.oy - (x + y) * self.th / 2.0 - z * self.zh
        return sx, sy

    def unproject_ground(self, sx: float, sy: float) -> tuple[float, float]:
        a = 2.0 * (sx - self.ox) / self.tw
        b = 2.0 * (self.oy - sy) / self.th
        return (a + b) / 2.0, (b - a) / 2.0


@dataclass(frozen=True)
class Reading:
    reachable: bool | None = None
    latency_ms: float | None = None
    loss_pct: float | None = None
    services_up: int | None = None
    services_expected: int | None = None
    age_s: float | None = None
    critical_alert: bool = False
    warning_alert: bool = False


@dataclass(frozen=True)
class Node:
    id: str
    label: str
    shape: str
    x: float
    y: float
    z: float
    expected: str
    reading: Reading
    source: str = "none"
    vendor: str | None = None
    address: str | None = None
    metrics: dict[str, float] | None = None
    services: dict[str, int] | None = None
    capabilities: tuple[str, ...] = ()
    state: str = field(default="unknown")
    reason: str = field(default="")


@dataclass(frozen=True)
class Edge:
    id: str
    source: str
    target: str
    layer: str
    transport: str
    label: str | None = None
    state: str = field(default="unknown")


@dataclass(frozen=True)
class Network:
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]


def fmt_age(seconds: float) -> str:
    if seconds < 120:
        return f"{int(seconds)} s"
    return f"{int(seconds // 60)} min"


def observe(expected: str, reading: Reading) -> tuple[str, str]:
    """Deterministic state machine. The first matching rule wins."""
    if expected == "maintenance":
        return "maintenance", "janela de manuten\u00e7\u00e3o declarada"
    if expected == "off":
        if reading.reachable is True:
            return "warn", "ligado fora do previsto"
        if reading.age_s is None:
            return "off", "desligado de prop\u00f3sito, sem leitura"
        return "off", "desligado de prop\u00f3sito"
    if reading.age_s is None:
        return "unknown", "sem leitura"
    if reading.age_s > STALE_HARD_S:
        return "unknown", f"sem leitura h\u00e1 {fmt_age(reading.age_s)}"
    if reading.critical_alert:
        return "bad", "alerta cr\u00edtico"
    if reading.reachable is False:
        if reading.age_s <= FRESH_S:
            return "bad", "sem resposta"
        return "warn", f"\u00faltima leitura fora h\u00e1 {fmt_age(reading.age_s)}"
    if reading.services_expected:
        up = reading.services_up or 0
        if up == 0:
            return "bad", "todos os servi\u00e7os fora"
        if up < reading.services_expected:
            down = reading.services_expected - up
            return "warn", f"{down} de {reading.services_expected} servi\u00e7os fora"
    if reading.loss_pct is not None and reading.loss_pct >= LOSS_BAD_PCT:
        return "bad", f"perda de {reading.loss_pct:g}%"
    if reading.reachable is None:
        return "unknown", "sem leitura"
    if reading.age_s > STALE_WARN_S:
        return "warn", f"sem leitura h\u00e1 {fmt_age(reading.age_s)}"
    if reading.warning_alert:
        return "warn", "alerta de aviso"
    if reading.loss_pct is not None and reading.loss_pct > LOSS_WARN_PCT:
        return "warn", f"perda de {reading.loss_pct:g}%"
    if reading.latency_ms is not None and reading.latency_ms > LATENCY_WARN_MS:
        return "warn", f"lat\u00eancia de {reading.latency_ms:g} ms"
    return "ok", "no ar e recente"


EDGE_SEVERITY = {"ok": 0, "off": 0, "maintenance": 0, "unknown": 1, "warn": 2, "bad": 3}


def derive_edge(source: Node, target: Node) -> str:
    states = (source.state, target.state)
    if "bad" in states:
        return "bad"
    if "warn" in states:
        return "warn"
    if "unknown" in states:
        return "unknown"
    if "off" in states or "maintenance" in states:
        return "off"
    return "ok"
