#!/usr/bin/env python3
"""Leitura do ntfy e do Beszel para a API do Redemoinho.

A API é o único ponto que fala com eles: o cliente (aplicativo Redemoinho) nunca recebe
a URL, o token nem o payload cru. Só biblioteca padrão (`urllib`).

- ntfy: `/TOPICO/json?poll=1&since=...` devolve uma mensagem JSON por linha.
  O cache do servidor é de 24 h; a API persiste o que lê no SQLite (store.py).
- Beszel: a API do hub (`/api/collections/systems/records`) devolve os sistemas
  com `name` e `status`. Aqui vira `{"nas": "up|down", "services": [...]}`.

Credenciais vêm do ambiente (env_file fora do repo) e nunca entram na resposta.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from urllib.parse import quote

import alert
import heartbeat

MAX_RESPONSE = 1024 * 1024
TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
TITLE_MAX = 200
MESSAGE_MAX = 2000
KUMA_SUFFIX = " [Uptime-Kuma]"
KUMA_STATUS = (" Down", " Up", " Pending", " Maintenance")
# Suffixes of the central heartbeat watcher (heartbeat.py): title "Agente <machine> sem sinal|voltou".
HEARTBEAT_STATUS = {heartbeat.DOWN_SUFFIX: "down", heartbeat.UP_SUFFIX: "up"}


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


def _clean_text(value: object, limit: int) -> str:
    """Texto da fonte na linguagem do esquema: sem controle, emoji nem repetição."""
    text = alert.CONTROL_RE.sub(" ", str(value or ""))
    text = alert.EMOJI_RE.sub("", text)
    text = text.replace("!!", ".").replace("??", ".")
    return " ".join(text.split())[:limit].strip()


def _monitor(title: str, topic: str) -> tuple[str, str]:
    """Ativo e estado a partir do título do Kuma; sem sufixo, o título é o ativo."""
    name = title.strip()
    if name.endswith(KUMA_SUFFIX):
        name = name[: -len(KUMA_SUFFIX)].strip()
    status = ""
    for suffix in KUMA_STATUS:
        if name.endswith(suffix):
            status = suffix.strip().lower()
            name = name[: -len(suffix)].strip()
            break
    else:
        for suffix, value in HEARTBEAT_STATUS.items():
            if name.endswith(suffix):
                status = value
                name = name[: -len(suffix)].strip()
                break
    return alert.asset_slug(name or topic)[: alert.MAX_ASSET].strip("-._") or "unknown", status


def _severity(status: str) -> str:
    if status == "up":
        return "info"
    if status in ("pending", "maintenance"):
        return "warning"
    return alert.severity_for("availability")


def normalize_alert(message: dict, topic: str) -> dict | None:
    """Mensagem do ntfy no esquema versionado; None quando não é alerta.

    O tópico `alerts` reúne fontes diferentes. O adaptador usa o título para
    separar o ativo (o monitor) e reconhecer a volta; a classificação fina por
    fonte continua sendo o próximo passo (docs/alerts/standard.md).
    """
    if not isinstance(message, dict) or message.get("event", "message") != "message":
        return None
    identifier = message.get("id")
    epoch = message.get("time")
    if not isinstance(identifier, str) or not identifier:
        return None
    if not isinstance(epoch, int) or epoch <= 0:
        return None
    title = _clean_text(message.get("title"), TITLE_MAX)
    body = _clean_text(message.get("message"), MESSAGE_MAX)
    asset, status = _monitor(title, topic)
    severity = _severity(status)
    observed = alert.from_epoch(epoch)
    try:
        return alert.from_ntfy(
            {
                "event": "message",
                "time": epoch,
                "title": title,
                "message": body,
            },
            source="ntfy",
            asset=asset,
            kind="availability",
            severity=severity,
            observed_at=observed,
        )
    except alert.AlertError:
        # Um texto da fonte fora da linguagem não derruba a ingestão inteira.
        return alert.new_alert(
            source="ntfy",
            asset=asset,
            kind="availability",
            title=f"{asset}: alerta operacional",
            message="Sem detalhe informado pela fonte.",
            since=observed,
            observed_at=observed,
            severity=severity,
        )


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
