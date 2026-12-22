#!/usr/bin/env python3
"""SQLite do Redemoinho: histórico de alertas, fila de enrollment e heartbeat dos agentes.

Só biblioteca padrão. Um arquivo por API, no disco da VPS (`/data` no container).
O histórico é a razão de existir: o cache do ntfy dura 24 h, este banco não.
`sqlite3` é aberto por operação: a API é multithread e o driver não compartilha
conexão entre threads com segurança.

O alerta persistido segue o esquema versionado de `alert.py`: uma linha por
`dedup_key`, a ocorrência mais recente, com `freshness` calculado na leitura.
Fonte muda não vira `resolved`: o estado fica como está e a leitura é `stale`.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import alert

ALERT_FIELDS = (
    "schema",
    "id",
    "dedup_key",
    "source",
    "asset",
    "kind",
    "severity",
    "title",
    "message",
    "since",
    "observed_at",
    "state",
    "acknowledged_at",
    "resolved_at",
    "silenced_until",
    "silence_reason",
)

ALERTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    dedup_key TEXT PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    schema INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL,
    asset TEXT NOT NULL,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    since TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'open',
    acknowledged_at TEXT,
    resolved_at TEXT,
    silenced_until TEXT,
    silence_reason TEXT
);
CREATE INDEX IF NOT EXISTS alerts_since ON alerts(since DESC, id DESC);
CREATE INDEX IF NOT EXISTS alerts_observed ON alerts(observed_at);
"""

SCHEMA = ALERTS_SCHEMA + """
CREATE TABLE IF NOT EXISTS enrollments (
    nonce TEXT PRIMARY KEY,
    device TEXT NOT NULL,
    csr TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending',
    certificate TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    decided_by TEXT
);
CREATE TABLE IF NOT EXISTS heartbeats (
    host TEXT PRIMARY KEY,
    last_seen REAL,
    state TEXT NOT NULL DEFAULT '{}',
    alarm TEXT NOT NULL DEFAULT 'ok',
    pending TEXT NOT NULL DEFAULT ''
);
"""

# Nível antigo do card (prioridade do ntfy) para a severidade do esquema.
LEGACY_SEVERITY = {"max": "critical", "high": "warning", "default": "info",
                   "low": "info", "min": "info"}


class EnrollmentExists(Exception):
    """Nonce já está na fila; a API responde 409."""


def utc_now() -> str:
    """Agora em ISO-8601 UTC, com `Z` e segundos."""
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _clean_text(value: object, limit: int) -> str:
    """Texto do card antigo na linguagem do esquema: sem controle, emoji nem repetição."""
    text = alert.CONTROL_RE.sub(" ", str(value or ""))
    text = alert.EMOJI_RE.sub("", text)
    text = text.replace("!!", ".").replace("??", ".")
    return " ".join(text.split())[:limit].strip()


def _legacy_record(row: sqlite3.Row) -> dict | None:
    """Converte uma linha do formato antigo em ocorrência já resolvida."""
    at = row["at"] if isinstance(row["at"], str) and row["at"].endswith("Z") else utc_now()
    severity = LEGACY_SEVERITY.get(str(row["level"] or "default"), "info")
    title = _clean_text(row["title"], alert.MAX_TITLE) or "Alerta antigo"
    message = _clean_text(row["message"], alert.MAX_MESSAGE) or (
        "Registro migrado do formato antigo do Redemoinho."
    )
    asset = _clean_text(row["topic"], alert.MAX_ASSET) or "api"
    try:
        record = alert.new_alert(
            source="ntfy",
            asset=asset,
            kind="availability",
            title=title,
            message=message,
            since=at,
            observed_at=at,
            severity=severity,
        )
        return alert.resolve(record, observed_at=at, resolved_at=at)
    except alert.AlertError:
        return None


class Store:
    """Uma instância por processo da API; o caminho é o dono do estado."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def _session(self):
        """Conexão por operação: commit no sucesso e close sempre (thread-safe)."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init(self) -> None:
        with self._session() as conn:
            self._migrate_alerts(conn)
            conn.executescript(SCHEMA)

    def _migrate_alerts(self, conn: sqlite3.Connection) -> None:
        """Leva o histórico do card antigo para o esquema; é uma vez só."""
        rows = conn.execute("PRAGMA table_info(alerts)").fetchall()
        if not rows:
            return
        columns = {row["name"] for row in rows}
        if "dedup_key" in columns:
            return
        legacy = conn.execute(
            "SELECT id, topic, title, message, level, at FROM alerts ORDER BY at DESC"
        ).fetchall()
        conn.execute("ALTER TABLE alerts RENAME TO alerts_legacy")
        conn.executescript(ALERTS_SCHEMA)
        for row in legacy:
            record = _legacy_record(row)
            if record is not None:
                conn.execute(
                    "INSERT OR IGNORE INTO alerts (" + ", ".join(ALERT_FIELDS) + ") "
                    "VALUES (" + ", ".join("?" for _ in ALERT_FIELDS) + ")",
                    tuple(record[field] for field in ALERT_FIELDS),
                )
        conn.execute("DROP TABLE alerts_legacy")

    # ------------------------------------------------------------ alertas

    def add_alert(self, record: dict) -> bool:
        """Grava uma ocorrência; o mesmo `dedup_key` atualiza, não duplica.

        A ocorrência mais recente vence: uma leitura velha que chega depois não
        regride o estado. Devolve False quando nada mudou (id já visto e mais novo).
        """
        valid = alert.validate(record)
        values = tuple(valid[field] for field in ALERT_FIELDS)
        updates = ", ".join(
            f"{field} = excluded.{field}" for field in ALERT_FIELDS
            if field != "dedup_key"
        )
        with self._session() as conn:
            cur = conn.execute(
                "INSERT INTO alerts (" + ", ".join(ALERT_FIELDS) + ") "
                "VALUES (" + ", ".join("?" for _ in ALERT_FIELDS) + ") "
                "ON CONFLICT(dedup_key) DO UPDATE SET " + updates +
                " WHERE excluded.since >= alerts.since",
                values,
            )
            return cur.rowcount == 1

    def alerts(self, limit: int, now: str | None = None) -> list[dict]:
        """Ocorrências do mais novo para o mais antigo, com frescor e campos legados."""
        with self._session() as conn:
            rows = conn.execute(
                "SELECT " + ", ".join(ALERT_FIELDS) + " FROM alerts "
                "ORDER BY since DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        records: list[dict] = []
        for row in rows:
            record = {field: row[field] for field in ALERT_FIELDS}
            try:
                freshness = alert.freshness(record, now=now)
            except alert.AlertError:
                freshness = "unknown"
            record["freshness"] = freshness
            record["level"] = alert.LEGACY_LEVEL[record["severity"]]
            record["at"] = record["since"]
            records.append(record)
        return records

    def prune_alerts(self, days: int) -> int:
        """Remove alerta mais velho que a retenção; devolve quantos saíram."""
        if days <= 0:
            return 0
        cutoff = (
            dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
        ).isoformat(timespec="seconds").replace("+00:00", "Z")
        with self._session() as conn:
            cur = conn.execute("DELETE FROM alerts WHERE observed_at < ?", (cutoff,))
            return cur.rowcount

    # ------------------------------------------------------------ enrollment

    def create_enrollment(self, nonce: str, device: str, csr: str) -> None:
        """Fila de espera; nonce repetido vira `EnrollmentExists` (409 na API)."""
        try:
            with self._session() as conn:
                conn.execute(
                    "INSERT INTO enrollments (nonce, device, csr, state, created_at) "
                    "VALUES (?, ?, ?, 'pending', ?)",
                    (nonce, device, csr, utc_now()),
                )
        except sqlite3.IntegrityError as exc:
            raise EnrollmentExists(nonce) from exc

    def enrollment(self, nonce: str) -> dict | None:
        with self._session() as conn:
            row = conn.execute(
                "SELECT nonce, device, state, certificate, created_at, decided_at, decided_by "
                "FROM enrollments WHERE nonce = ?",
                (nonce,),
            ).fetchone()
        return dict(row) if row else None

    def decide_enrollment(
        self, nonce: str, state: str, certificate: str | None, by: str
    ) -> bool:
        """Fecha a fila só se ainda estiver pendente; False quando já foi decidida."""
        with self._session() as conn:
            cur = conn.execute(
                "UPDATE enrollments SET state = ?, certificate = ?, decided_at = ?, "
                "decided_by = ? WHERE nonce = ? AND state = 'pending'",
                (state, certificate, utc_now(), by, nonce),
            )
            return cur.rowcount == 1

    def pending_enrollments(self) -> list[dict]:
        """Pedidos à espera de decisão, do mais antigo ao mais novo (rota de admin)."""
        with self._session() as conn:
            rows = conn.execute(
                "SELECT nonce, device, csr, created_at FROM enrollments "
                "WHERE state = 'pending' ORDER BY created_at, nonce"
            ).fetchall()
        return [dict(row) for row in rows]

    def count_pending(self) -> int:
        """Pedidos ainda pendentes: base do teto global de enrollment."""
        with self._session() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM enrollments WHERE state = 'pending'"
            ).fetchone()
        return int(row[0])

    def prune_enrollments(self, hours: int = 24) -> int:
        """Apaga pedido pendente velho: nonce esquecido não vira fila eterna."""
        if hours <= 0:
            return 0
        cutoff = (
            dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        ).isoformat(timespec="seconds").replace("+00:00", "Z")
        with self._session() as conn:
            cur = conn.execute(
                "DELETE FROM enrollments WHERE state = 'pending' AND created_at < ?",
                (cutoff,),
            )
            return cur.rowcount

    # ------------------------------------------------------------ heartbeat dos agentes

    def record_heartbeat(self, host: str, at: float, state: str) -> None:
        """Último heartbeat e estado do agente; o alarme fica com o vigia (heartbeat.py)."""
        with self._session() as conn:
            conn.execute(
                "INSERT INTO heartbeats (host, last_seen, state) VALUES (?, ?, ?) "
                "ON CONFLICT(host) DO UPDATE SET last_seen = excluded.last_seen, "
                "state = excluded.state",
                (host, at, state),
            )

    def heartbeats(self) -> dict[str, dict]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT host, last_seen, state, alarm, pending FROM heartbeats"
            ).fetchall()
        return {row["host"]: dict(row) for row in rows}

    def set_heartbeat_alarm(self, host: str, alarm: str, pending: str) -> None:
        """Estado do vigia por máquina, persistido para o restart não repetir aviso."""
        with self._session() as conn:
            conn.execute(
                "INSERT INTO heartbeats (host, alarm, pending) VALUES (?, ?, ?) "
                "ON CONFLICT(host) DO UPDATE SET alarm = excluded.alarm, "
                "pending = excluded.pending",
                (host, alarm, pending),
            )
