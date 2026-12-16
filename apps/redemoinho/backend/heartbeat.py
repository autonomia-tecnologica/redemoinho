#!/usr/bin/env python3
"""Agent heartbeats: who may post, what the body may carry and the central watcher.

Decision sec-094/sec-096: monitoring never depends on SSH. Each machine runs an
agent that posts `POST /api/heartbeat` with its own mTLS certificate, CN
`redemoinho-agent-<machine>`. The machine comes from the certificate, never from the
body. The watcher here declares a machine silent after `heartbeat_max_s` without a
heartbeat and publishes "sem sinal" and "voltou" on the ntfy bus with a write-only
token; the ingestion of `upstream.py` brings the message back into the history that
the phone and the desktop read.

A restart of the API does not raise a false alarm: the silence is counted from the
latest of (last heartbeat, API start), so agents get one full window to post again;
and it does not raise a false recovery: "voltou" needs a real heartbeat.
A failed publish stays pending and is retried on the next tick; a pending "sem
sinal" that recovers before it went out is dropped, never sent late.

Standard library only. The persistence is `store.py` (single owner of the SQLite).
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Callable

AGENT_CN_PREFIX = "redemoinho-agent-"
HOST_RE = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
HEARTBEAT_MAX_DEFAULT = 900.0  # s; the agent timer is 5 min
PUBLISH_TIMEOUT = 10.0

# Optional state the agent may report. Anything else is refused (400), so the body
# cannot smuggle text, paths or secrets into the central.
STATE_FIELDS: dict[str, tuple[type, float, float]] = {
    "uptime_s": (int, 0, 10**10),
    "load1": (float, 0.0, 10_000.0),
    "disk_root_pct": (int, 0, 100),
    "failed_units": (int, 0, 10_000),
}
AGENT_VERSION_RE = re.compile(r"^[0-9]{1,3}(\.[0-9]{1,3}){0,2}$")

# Title suffixes understood by `upstream._monitor` (asset + status).
DOWN_SUFFIX = " sem sinal"
UP_SUFFIX = " voltou"


def is_agent(common_name: str) -> bool:
    return common_name.startswith(AGENT_CN_PREFIX)


def agent_host(common_name: str) -> str | None:
    """Machine name of an agent certificate, or None when the CN is not an agent's."""
    if not is_agent(common_name):
        return None
    host = common_name[len(AGENT_CN_PREFIX):]
    return host if HOST_RE.match(host) else None


def parse_hosts(raw: str) -> tuple[str, ...]:
    """`REDEMOINHO_API_AGENTS`: comma separated machine names; empty turns the watcher off."""
    hosts: list[str] = []
    for part in raw.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if not HOST_RE.match(name):
            raise ValueError(f"nome de máquina inválido: {name!r}")
        if name not in hosts:
            hosts.append(name)
    return tuple(hosts)


def clean_state(document: dict) -> dict:
    """Validated agent state. Raises ValueError with a message safe to return."""
    state = document.get("state", {})
    if not isinstance(state, dict):
        raise ValueError("state precisa ser um objeto")
    clean: dict[str, float | int] = {}
    for key, value in state.items():
        spec = STATE_FIELDS.get(key)
        if spec is None:
            raise ValueError(f"campo de estado desconhecido: {str(key)[:32]!r}")
        kind, low, high = spec
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} precisa ser número")
        if kind is int and not isinstance(value, int):
            raise ValueError(f"{key} precisa ser inteiro")
        if not low <= value <= high:
            raise ValueError(f"{key} fora do intervalo")
        clean[key] = kind(value)
    version = document.get("agent")
    if version is not None:
        if not isinstance(version, str) or not AGENT_VERSION_RE.match(version):
            raise ValueError("agent precisa ser uma versão curta (ex.: 1 ou 1.2)")
        clean["agent"] = version
    unknown = set(document) - {"state", "agent"}
    if unknown:
        raise ValueError(f"campo desconhecido: {sorted(unknown)[0][:32]!r}")
    return clean


class Publisher:
    """Posts one message on the ntfy bus with a write-only token (never logged)."""

    def __init__(self, base_url: str, token: str, topic: str, timeout: float = PUBLISH_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.topic = topic
        self.timeout = timeout

    @property
    def ready(self) -> bool:
        return bool(self.base_url and self.token)

    def publish(self, title: str, message: str, priority: str) -> bool:
        if not self.ready:
            return False
        request = urllib.request.Request(
            f"{self.base_url}/{self.topic}",
            data=message.encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Title": title,
                "Priority": priority,
                "Tags": "heartbeat",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return 200 <= response.status < 300
        except (urllib.error.URLError, OSError, ValueError):
            return False


Log = Callable[[str], None]


class Watcher:
    """Central watcher of the declared agents. `clock` is epoch seconds (injectable)."""

    def __init__(self, store, publisher: Publisher, hosts: tuple[str, ...], limit: float,
                 log: Log, clock: Callable[[], float] = time.time):
        self.store = store
        self.publisher = publisher
        self.hosts = hosts
        self.limit = limit
        self.log = log
        self.clock = clock
        self.started = clock()

    def record(self, host: str, state: dict) -> None:
        self.store.record_heartbeat(host, self.clock(), json.dumps(state, sort_keys=True))

    def _age(self, row: dict | None, now: float) -> float:
        last = row["last_seen"] if row else 0.0
        return now - max(last or 0.0, self.started)

    def tick(self) -> list[str]:
        """Advance every declared host; returns the events published in this tick."""
        now = self.clock()
        rows = self.store.heartbeats()
        sent: list[str] = []
        for host in self.hosts:
            row = rows.get(host)
            alarm = row["alarm"] if row else "ok"
            pending = row["pending"] if row else ""
            last = row["last_seen"] if row else None
            # Raising counts the start grace; recovering needs a real heartbeat.
            silent = self._age(row, now) > self.limit
            fresh = bool(last) and now - last <= self.limit
            if alarm == "ok" and silent:
                alarm, pending = "down", ("" if pending == "up" else "down")
            elif alarm == "down" and fresh:
                alarm, pending = "ok", ("" if pending == "down" else "up")
            if pending and self._publish(host, pending, row, now):
                sent.append(f"{host}:{pending}")
                pending = ""
            if not row or (alarm, pending) != (row["alarm"], row["pending"]):
                self.store.set_heartbeat_alarm(host, alarm, pending)
        return sent

    def _publish(self, host: str, event: str, row: dict | None, now: float) -> bool:
        minutes = int(self.limit // 60)
        if event == "down":
            title = f"Agente {host}{DOWN_SUFFIX}"
            last = row["last_seen"] if row and row["last_seen"] else None
            seen = f" Último heartbeat há {int((now - last) // 60)} min." if last else ""
            body = f"Sem heartbeat do agente {host} há mais de {minutes} min.{seen}"
            priority = "high"
        else:
            title = f"Agente {host}{UP_SUFFIX}"
            body = f"O heartbeat do agente {host} voltou a chegar."
            priority = "default"
        if self.publisher.publish(title, body, priority):
            self.log(f"heartbeat: aviso {event} de {host} publicado no ntfy")
            return True
        self.log(f"heartbeat: ntfy indisponível ou sem token de escrita; {event} de {host} pendente")
        return False

    def snapshot(self) -> list[dict]:
        """Per-host state for `/api/status`: up, down or unknown (never posted)."""
        now = self.clock()
        rows = self.store.heartbeats()
        names = list(self.hosts) + sorted(set(rows) - set(self.hosts))
        result = []
        for host in names:
            row = rows.get(host)
            last = row["last_seen"] if row else None
            if not last:
                state = "unknown"
            elif now - last > self.limit:
                state = "down"
            else:
                state = "up"
            result.append({
                "name": host,
                "state": state,
                "declared": host in self.hosts,
                "last_seen": _iso(last) if last else None,
            })
        return result


def _iso(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))
