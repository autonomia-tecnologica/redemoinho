#!/usr/bin/env python3
"""Daemon de alertas do desktop: as mesmas fontes e regras do APK antigo, em notify-send.

Fontes:
- NAS: `ssh nas` roda `curl -sN` no loopback do ntfy (127.0.0.1:8093) com um token SÓ DE LEITURA em `alerts*`
  (`~admin/.config/ntfy/desktop.token`). O token é lido e usado dentro do NAS; nunca sai dele nem aparece em argv
  ou log daqui (vai ao curl por `-K -`, pela entrada padrão).
- Tópico de fora: `https://ntfy.sh/<tópico>/json`, com o tópico lido de `~/.config/alerts-app/public-topic`.

Regras (as do APK): heartbeat (`alerts-heartbeat`, só do NAS) nunca vira notificação, só alimenta o vigia;
duplicata pela chave `sequence_id` (ou título+texto), mesma chave em 10 min aparece uma vez; sem heartbeat há
15 min, "NAS sem sinal" uma vez; quando volta, "NAS voltou a responder". Reconecta com espera de 5 s a 60 s.

Sem dependências fora da stdlib. Rodar pela unit `--user` `alerts-daemon.service`; testes em
`tests/tools/desktop/redemoinho-cli/deploy/desktop/test_alerts_daemon.py` (relógio e notify injetados; nada de rede).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

HEARTBEAT_TOPIC = "alerts-heartbeat"
DEDUPE_WINDOW = 600  # s
SILENCE_LIMIT = 900  # s sem heartbeat
CHECK_EVERY = 30  # s entre checagens do vigia
BACKOFF_MIN = 5  # s
BACKOFF_MAX = 60  # s
PUBLIC_TOPIC_FILE = os.path.expanduser("~/.config/alerts-app/public-topic")
PUBLIC_BASE = "https://ntfy.sh"
# Roda no NAS (ssh nas). O token fica no arquivo do NAS e entra no curl por -K - (stdin), não por argv.
REMOTE_CMD = (
    'T=$(tr -d "\\n" < ~/.config/ntfy/desktop.token) && '
    'printf "header = \\"Authorization: Bearer %s\\"\\n" "$T" | '
    "curl -sN -K - 'http://127.0.0.1:8093/alerts,alerts-heartbeat/json'"
)
SSH_CMD = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30", "nas", REMOTE_CMD]

Notify = Callable[[str, str, bool], None]


def log(msg: str) -> None:
    print(f"alerts-daemon: {msg}", file=sys.stderr, flush=True)


@dataclass(frozen=True)
class Msg:
    source: str  # "nas" ou "publico"
    topic: str
    title: str
    text: str
    key: str
    priority: int

    @property
    def is_heartbeat(self) -> bool:
        return self.source == "nas" and self.topic == HEARTBEAT_TOPIC


def parse_line(line: str, source: str) -> Optional[Msg]:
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
    return Msg(source=source, topic=str(data.get("topic") or ""), title=title, text=text, key=key, priority=priority)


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


class Vigia:
    """Heartbeat do NAS. Devolve os avisos a emitir; cada transição sai uma vez."""

    def __init__(self, clock: Callable[[], float], limit: float = SILENCE_LIMIT):
        self.clock = clock
        self.limit = limit
        self.last_hb = clock()  # o período de graça começa no start do daemon
        self.down = False

    def heartbeat(self) -> list[tuple[str, str, bool]]:
        self.last_hb = self.clock()
        if self.down:
            self.down = False
            return [("NAS voltou a responder", "O heartbeat da central voltou a chegar.", False)]
        return []

    def tick(self) -> list[tuple[str, str, bool]]:
        if not self.down and self.clock() - self.last_hb > self.limit:
            self.down = True
            return [(
                "NAS sem sinal",
                "Sem heartbeat do NAS há mais de 15 min. No NAS: systemctl list-timers ntfy-heartbeat.timer",
                True,
            )]
        return []


class Central:
    """Junta as fontes: dedupe, heartbeat e vigia. Thread-safe; `notify` é injetado."""

    def __init__(self, notify: Notify, clock: Callable[[], float] = time.monotonic):
        self.notify = notify
        self.lock = threading.Lock()
        self.dedupe = Dedupe(clock)
        self.vigia = Vigia(clock)

    def on_msg(self, msg: Msg) -> None:
        if msg.is_heartbeat:
            with self.lock:
                events = self.vigia.heartbeat()
            for title, body, urgent in events:
                self.notify(title, body, urgent)
            return
        with self.lock:
            fresh = self.dedupe.fresh(msg.key)
        if fresh:
            self.notify(msg.title or "Alerta", msg.text, msg.priority >= 4)

    def tick(self) -> None:
        with self.lock:
            events = self.vigia.tick()
        for title, body, urgent in events:
            self.notify(title, body, urgent)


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


def stream_nas(central: Central, stop: threading.Event) -> None:
    backoff = BACKOFF_MIN
    while not stop.is_set():
        try:
            proc = subprocess.Popen(SSH_CMD, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        except OSError as e:
            log(f"ssh nas não subiu: {type(e).__name__}")
            proc = None
        if proc is not None:
            for line in proc.stdout:
                backoff = BACKOFF_MIN
                msg = parse_line(line, "nas")
                if msg is not None:
                    central.on_msg(msg)
            rc = proc.wait()
            log(f"fonte NAS caiu (ssh saiu com {rc}); nova tentativa em {backoff} s")
        stop.wait(backoff)
        backoff = min(backoff * 2, BACKOFF_MAX)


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
                    msg = parse_line(raw.decode("utf-8", "replace"), "publico")
                    if msg is not None:
                        central.on_msg(msg)
            log("fonte de fora terminou; reconectando")
        except (OSError, ValueError) as e:
            log(f"fonte de fora caiu ({type(e).__name__}); nova tentativa em {backoff} s")
        stop.wait(backoff)
        backoff = min(backoff * 2, BACKOFF_MAX)


def main() -> int:
    central = Central(notify_send)
    stop = threading.Event()
    for target in (stream_nas, stream_public):
        threading.Thread(target=target, args=(central, stop), daemon=True).start()
    log("no ar: fontes NAS e de fora, vigia do heartbeat a cada 30 s")
    try:
        while True:
            central.tick()
            time.sleep(CHECK_EVERY)
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
