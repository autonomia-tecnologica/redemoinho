#!/usr/bin/env python3
"""Leitura do ntfy e do Beszel para a API do painel ().

A API é o único ponto que fala com eles: o cliente (app do painel) nunca recebe
a URL, o token nem o payload cru. Só biblioteca padrão (`urllib`).

- ntfy: `/TOPICO/json?poll=1&since=...` devolve uma mensagem JSON por linha.
  O cache do servidor é de 24 h; a API persiste o que lê no SQLite (store.py).
- Beszel: a API do hub (`/api/collections/systems/records`) devolve os sistemas
  com `name` e `status`. Aqui vira `{"nas": "up|down", "services": [...]}`.

Credenciais vêm do ambiente (env_file fora do repo) e nunca entram na resposta.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.error
import urllib.request
from urllib.parse import quote

MAX_RESPONSE = 1024 * 1024
TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
# Prioridade do ntfy (1 a 5) para o nível que o painel mostra.
LEVELS = {1: "min", 2: "low", 3: "default", 4: "high", 5: "max"}
TITLE_MAX = 200
MESSAGE_MAX = 2000


class UpstreamError(Exception):
    """Fonte externa indisponível ou com resposta inválida. Sem valor de token."""


def _get(url: str, token: str, timeout: float, auth: str) -> bytes:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    if token:
        request.add_header("Authorization", f"{auth} {token}" if auth else token)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_RESPONSE + 1)
    except urllib.error.HTTPError as exc:
        raise UpstreamError(f"{url.split('?', 1)[0]}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise UpstreamError(f"{url.split('?', 1)[0]}: indisponível") from exc
    if len(data) > MAX_RESPONSE:
        raise UpstreamError(f"{url.split('?', 1)[0]}: resposta grande demais")
    return data


def _iso_utc(epoch: int) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def normalize_alert(message: dict, topic: str) -> dict | None:
    """Mensagem do ntfy no formato do card do painel; None quando não é alerta."""
    if not isinstance(message, dict) or message.get("event", "message") != "message":
        return None
    identifier = message.get("id")
    epoch = message.get("time")
    if not isinstance(identifier, str) or not identifier:
        return None
    if not isinstance(epoch, int) or epoch <= 0:
        return None
    try:
        priority = int(message.get("priority") or 3)
    except (TypeError, ValueError):
        priority = 3
    title = str(message.get("title") or "").strip()[:TITLE_MAX]
    body = str(message.get("message") or "").strip()[:MESSAGE_MAX]
    return {
        "id": identifier,
        "topic": str(message.get("topic") or topic)[:64],
        "title": title or "(sem título)",
        "message": body,
        "level": LEVELS.get(priority, "default"),
        "at": _iso_utc(epoch),
    }


class AlertSource:
    """ntfy: histórico curto que a API transforma em histórico próprio."""

    def __init__(self, base_url: str, token: str, topic: str, timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.topic = topic
        self.timeout = timeout
        if not TOPIC_RE.match(topic):
            raise ValueError(f"tópico inválido: {topic!r}")

    def fetch(self, since: str = "24h") -> list[dict]:
        if not self.base_url:
            raise UpstreamError("ntfy: URL não configurada")
        url = f"{self.base_url}/{quote(self.topic, safe='')}/json?poll=1&since={quote(since, safe='')}"
        data = _get(url, self.token, self.timeout, "Bearer")
        alerts: list[dict] = []
        for line in data.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            alert = normalize_alert(item, self.topic)
            if alert is not None:
                alerts.append(alert)
        return alerts


class MetricsSource:
    """Beszel: estado do NAS e dos sistemas cadastrados no hub."""

    def __init__(self, base_url: str, token: str, nas_system: str, timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.nas_system = nas_system.strip().lower()
        self.timeout = timeout

    def status(self) -> dict:
        if not self.base_url:
            raise UpstreamError("beszel: URL não configurada")
        url = f"{self.base_url}/api/collections/systems/records?perPage=200&skipTotal=1"
        data = _get(url, self.token, self.timeout, "")
        try:
            document = json.loads(data.decode("utf-8"))
        except ValueError as exc:
            raise UpstreamError("beszel: resposta não é JSON") from exc
        items = document.get("items") if isinstance(document, dict) else None
        if not isinstance(items, list):
            raise UpstreamError("beszel: resposta sem `items`")
        nas = "down"
        services: list[dict] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            state = "up" if item.get("status") == "up" else "down"
            if name.lower() == self.nas_system:
                nas = state
            else:
                services.append({"name": name[:64], "state": state})
        services.sort(key=lambda service: service["name"].lower())
        return {"nas": nas, "services": services}
