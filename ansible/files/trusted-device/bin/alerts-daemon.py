#!/usr/bin/env python3
"""Daemon de alertas do desktop: lê a central e o tópico de fora e mostra em notify-send.

Decisões sec-094 e sec-097: monitoramento nunca depende de SSH. Este daemon não chama o cliente SSH,
não usa chave SSH nem agente SSH; o freio é `tests/test_ssh_usage.py`. Fontes:

- Central: a API do Redemoinho no NAS (`GET /api/alerts`, atrás do Caddy com mTLS). O desktop usa um
  certificado de aparelho próprio, só leitura, emitido pela CA do Redemoinho. Configuração em
  `~/.config/alerts-daemon/`: `url` (https://api.<dominio>), `client.pem`, `client.key` (0600) e,
  opcional, `ca.pem`. A central reúne o ntfy da casa, inclusive o "sem sinal" e o "voltou" que o
  vigia central publica quando o agente de uma máquina para de mandar heartbeat.
- Tópico de fora: `https://ntfy.sh/<tópico>/json`, com o tópico em `~/.config/alerts-app/public-topic`.
  É por ele que chega a queda do próprio NAS (vigia `watch-nas` da VPS) e da VPS (`watch-vps` do NAS).

Vigia da fonte (sec-097): "sem heartbeat" é alerta da central sobre uma máquina; "fonte indisponível"
é este daemon sem conseguir ler a central. Credencial recusada (401/403), TLS recusado ou
configuração ausente avisam uma vez como fonte, na hora, e nunca como máquina fora do ar. Central
sem resposta, ou respondendo sem conseguir ler o ntfy da casa (`bus: stale`), avisa uma vez depois de
15 min, também como fonte; a queda do NAS em si é do vigia da VPS.
Na volta, "Central de alertas voltou", só se a falha tiver sido avisada.

Regras: alerta da central novo (id ainda não visto) vira notificação, crítica se a severidade for
`critical`; na primeira leitura só o que começou nos últimos 15 min notifica, para o histórico não
inundar a tela. Do tópico de fora, duplicata pela chave `sequence_id` (ou título+texto) em 10 min
aparece uma vez. Sem dependências fora da stdlib. Unit `--user` `alerts-daemon.service`; testes em
`tests/tools/desktop/redemoinho-cli/deploy/desktop/test_alerts_daemon.py` (relógio, rede e notify
injetados).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

DEDUPE_WINDOW = 600  # s
UNREACHABLE_GRACE = 900  # s sem resposta da central antes do aviso de fonte
RECENT_WINDOW = 900  # s: na primeira leitura, só alerta mais novo que isso notifica
CHECK_EVERY = 60  # s entre leituras da central
BACKOFF_MIN = 5  # s
BACKOFF_MAX = 60  # s
TIMEOUT = 15.0
ALERT_LIMIT = 50
CENTRAL_DIR = Path(os.path.expanduser("~/.config/alerts-daemon"))
PUBLIC_TOPIC_FILE = os.path.expanduser("~/.config/alerts-app/public-topic")
PUBLIC_BASE = "https://ntfy.sh"

OK, AUTH, CONFIG, UNREACHABLE, BUS = "ok", "auth", "config", "unreachable", "bus"

Notify = Callable[[str, str, bool], None]


def log(msg: str) -> None:
    print(f"alerts-daemon: {msg}", file=sys.stderr, flush=True)


# ------------------------------------------------------------------ tópico de fora


@dataclass(frozen=True)
class Msg:
    topic: str
    title: str
    text: str
    key: str
    priority: int


def parse_line(line: str) -> Optional[Msg]:
    """Uma linha do stream JSON do ntfy. Só `event == message` interessa (open e keepalive não)."""
    line = line.strip()
    if not line:
        return None
    try:
        data = json.loads(line)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("event") != "message":
        return None
    title = str(data.get("title") or "")
    text = str(data.get("message") or "")
    seq = data.get("sequence_id")
    key = f"seq:{seq}" if seq else f"tt:{title}\n{text}"
    try:
        priority = int(data.get("priority") or 3)
    except (TypeError, ValueError):
        priority = 3
    return Msg(topic=str(data.get("topic") or ""), title=title, text=text, key=key, priority=priority)


class Dedupe:
    """Chave vista em até DEDUPE_WINDOW segundos: a segunda vez não notifica."""

    def __init__(self, clock: Callable[[], float], window: float = DEDUPE_WINDOW):
        self.clock = clock
        self.window = window
        self.seen: dict[str, float] = {}

    def fresh(self, key: str) -> bool:
        now = self.clock()
        for k in [k for k, t in self.seen.items() if now - t >= self.window]:
            del self.seen[k]
        if key in self.seen:
            return False
        self.seen[key] = now
        return True


# ------------------------------------------------------------------ central


@dataclass(frozen=True)
class CentralConfig:
    url: str
    context: ssl.SSLContext


class ConfigError(Exception):
    """Configuração da central ausente ou inválida; vira aviso de fonte, não de máquina."""


def load_central(directory: Path = CENTRAL_DIR) -> CentralConfig:
    try:
        url = (directory / "url").read_text(encoding="utf-8").strip().rstrip("/")
    except OSError as exc:
        raise ConfigError(f"falta {directory / 'url'}") from exc
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ConfigError(f"{directory / 'url'} precisa ser https://<host>")
    cert, key, ca = directory / "client.pem", directory / "client.key", directory / "ca.pem"
    for path in (cert, key):
        if not path.is_file():
            raise ConfigError(f"falta {path}")
    context = ssl.create_default_context(cafile=str(ca) if ca.is_file() else None)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(certfile=str(cert), keyfile=str(key))
    except (ssl.SSLError, OSError) as exc:
        raise ConfigError(f"certificado do desktop ilegível ({type(exc).__name__})") from exc
    return CentralConfig(url, context)


def fetch_alerts(config: CentralConfig, timeout: float = TIMEOUT) -> tuple[str, object]:
    """(ok, {"alerts": [...], "bus": ok|stale|unknown}) | (auth, detalhe) | (unreachable, detalhe).

    Mesma classificação do agente (apps/redemoinho/agent/agent.py `post`); cópia declarada: o daemon é
    payload do desktop e não importa apps/.
    """
    request = urllib.request.Request(f"{config.url}/api/alerts?limit={ALERT_LIMIT}",
                                     headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=config.context) as resp:
            document = json.loads(resp.read(1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return (AUTH if exc.code in (401, 403) else UNREACHABLE), f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ssl.SSLError):
            return AUTH, f"TLS {type(exc.reason).__name__}"
        return UNREACHABLE, type(exc.reason).__name__
    except ssl.SSLError as exc:  # TLS 1.3: certificado recusado chega na leitura
        return AUTH, f"TLS {type(exc).__name__}"
    except (OSError, ValueError) as exc:
        return UNREACHABLE, type(exc).__name__
    alerts = document.get("alerts") if isinstance(document, dict) else None
    if not isinstance(alerts, list):
        return UNREACHABLE, "resposta sem alerts"
    bus = document.get("bus") if isinstance(document.get("bus"), str) else "unknown"
    return OK, {"alerts": [a for a in alerts if isinstance(a, dict)], "bus": bus}


def _epoch(value: object) -> Optional[float]:
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class SourceWatch:
    """Vigia da fonte: separa credencial recusada de central sem resposta; uma vez por transição."""

    def __init__(self, clock: Callable[[], float], grace: float = UNREACHABLE_GRACE):
        self.clock = clock
        self.grace = grace
        self.failing_since: Optional[float] = None
        self.kind = OK
        self.notified: Optional[str] = None

    def result(self, outcome: str, detail: str = "") -> list[tuple[str, str, bool]]:
        now = self.clock()
        if outcome == OK:
            events = []
            if self.notified:
                events.append(("Central de alertas voltou", "O desktop voltou a ler a central.", False))
            self.failing_since, self.kind, self.notified = None, OK, None
            return events
        if self.kind != outcome:
            self.kind, self.failing_since = outcome, now
        if self.notified == outcome:
            return []
        if outcome == BUS:
            if self.failing_since is not None and now - self.failing_since >= self.grace:
                self.notified = outcome
                return [(
                    "Central de alertas sem barramento",
                    f"A central responde, mas não lê o ntfy da casa há mais de {int(self.grace // 60)} "
                    "min: alerta novo não chega. Não é máquina fora do ar. No NAS: docker ps (ntfy).",
                    False,
                )]
            return []
        if outcome in (AUTH, CONFIG):
            self.notified = outcome
            what = "configuração ausente" if outcome == CONFIG else f"credencial recusada ({detail})"
            return [(
                "Central de alertas: fonte indisponível",
                f"O desktop não lê a central: {what}. Não é máquina fora do ar. Confira "
                "~/.config/alerts-daemon (url, client.pem, client.key). A queda do NAS chega pelo "
                "tópico de fora (vigia da VPS).",
                False,
            )]
        if self.failing_since is not None and now - self.failing_since >= self.grace:
            self.notified = outcome
            return [(
                "Central de alertas inacessível",
                f"Sem resposta da central há mais de {int(self.grace // 60)} min ({detail}). Se o NAS "
                "caiu, o vigia da VPS avisa pelo tópico de fora.",
                False,
            )]
        return []


class CentralFeed:
    """Alertas novos da central viram notificação; a primeira leitura não inunda a tela."""

    def __init__(self, clock: Callable[[], float] = time.time, recent: float = RECENT_WINDOW):
        self.clock = clock
        self.recent = recent
        self.seen: set[str] = set()
        self.primed = False

    def new(self, alerts: list[dict]) -> list[tuple[str, str, bool]]:
        now = self.clock()
        events = []
        for item in reversed(alerts):  # a API devolve do mais novo para o mais antigo
            ident = str(item.get("id") or "")
            if not ident or ident in self.seen:
                continue
            self.seen.add(ident)
            if not self.primed:
                since = _epoch(item.get("since"))
                if since is None or now - since > self.recent:
                    continue
            title = str(item.get("title") or "Alerta")
            events.append((title, str(item.get("message") or ""), item.get("severity") == "critical"))
        self.primed = True
        return events


class Central:
    """Junta fontes e vigia da fonte; thread-safe; `notify` é injetado."""

    def __init__(self, notify: Notify, clock: Callable[[], float] = time.time):
        self.notify = notify
        self.lock = threading.Lock()
        self.dedupe = Dedupe(clock)
        self.watch = SourceWatch(clock)
        self.feed = CentralFeed(clock)

    def on_public(self, msg: Msg) -> None:
        with self.lock:
            fresh = self.dedupe.fresh(msg.key)
        if fresh:
            self.notify(msg.title or "Alerta", msg.text, msg.priority >= 4)

    def on_central(self, outcome: str, payload: object) -> None:
        with self.lock:
            if outcome == OK and isinstance(payload, dict):
                state = BUS if payload.get("bus") == "stale" else OK
                events = self.watch.result(state, "ntfy")
                events += self.feed.new(list(payload.get("alerts") or []))
            else:
                events = self.watch.result(outcome, str(payload))
        for title, body, urgent in events:
            self.notify(title, body, urgent)


def poll_central(central: Central, loader: Callable[[], CentralConfig] = load_central,
                 fetch: Callable[[CentralConfig], tuple[str, object]] = fetch_alerts) -> str:
    """Uma leitura da central. A configuração é relida a cada vez (troca de certificado sem restart)."""
    try:
        config = loader()
    except ConfigError as exc:
        log(f"central: {exc}")
        central.on_central(CONFIG, str(exc))
        return CONFIG
    outcome, payload = fetch(config)
    if outcome != OK:
        log(f"central: {outcome} ({payload})")
    central.on_central(outcome, payload)
    return outcome


# ------------------------------------------------------------------ saída e laço


def notify_send(title: str, body: str, urgent: bool) -> None:
    cmd = ["notify-send", "-a", "alertas", "-u", "critical" if urgent else "normal", title, body]
    try:
        subprocess.run(cmd, check=False, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        log(f"notify-send falhou: {type(e).__name__}")


def read_public_topic(path: str = PUBLIC_TOPIC_FILE) -> Optional[str]:
    try:
        with open(path, encoding="utf-8") as f:
            topic = f.read().strip()
    except OSError:
        return None
    return topic or None


def stream_public(central: Central, stop: threading.Event) -> None:
    backoff = BACKOFF_MIN
    while not stop.is_set():
        topic = read_public_topic()
        if topic is None:
            log("tópico de fora não lido (~/.config/alerts-app/public-topic); nova tentativa depois")
            stop.wait(BACKOFF_MAX)
            continue
        try:
            req = urllib.request.Request(f"{PUBLIC_BASE}/{topic}/json")
            with urllib.request.urlopen(req, timeout=120) as resp:
                for raw in resp:
                    backoff = BACKOFF_MIN
                    msg = parse_line(raw.decode("utf-8", "replace"))
                    if msg is not None:
                        central.on_public(msg)
            log("fonte de fora terminou; reconectando")
        except (OSError, ValueError) as e:
            log(f"fonte de fora caiu ({type(e).__name__}); nova tentativa em {backoff} s")
        stop.wait(backoff)
        backoff = min(backoff * 2, BACKOFF_MAX)


def main() -> int:
    central = Central(notify_send)
    stop = threading.Event()
    threading.Thread(target=stream_public, args=(central, stop), daemon=True).start()
    log(f"no ar: central (mTLS) a cada {CHECK_EVERY} s e tópico de fora")
    try:
        while True:
            poll_central(central)
            time.sleep(CHECK_EVERY)
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
