#!/usr/bin/env python3
"""SQLite do painel: histórico de alertas e fila de enrollment.

Só biblioteca padrão. Um arquivo por API, no disco da VPS (`/data` no container).
O histórico é a razão de existir: o cache do ntfy dura 24 h, este banco não.
`sqlite3` é aberto por operação: a API é multithread e o driver não compartilha
conexão entre threads com segurança.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    level TEXT NOT NULL DEFAULT 'default',
    at TEXT NOT NULL
);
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
"""


class EnrollmentExists(Exception):
    """Nonce já está na fila; a API responde 409."""


def utc_now() -> str:
    """Agora em ISO-8601 UTC, com `Z` e segundos."""
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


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
            conn.executescript(SCHEMA)

    # ------------------------------------------------------------ alertas

    def add_alert(self, alert: dict) -> bool:
        """Insere sem sobrescrever: o mesmo id do ntfy entra uma vez só."""
        with self._session() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO alerts (id, topic, title, message, level, at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    alert["id"],
                    alert.get("topic") or "",
                    alert.get("title") or "",
                    alert.get("message") or "",
                    alert.get("level") or "default",
                    alert["at"],
                ),
            )
            return cur.rowcount == 1

    def alerts(self, limit: int) -> list[dict]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT id, title, message, level, at FROM alerts "
                "ORDER BY at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def prune_alerts(self, days: int) -> int:
        """Remove alerta mais velho que a retenção; devolve quantos saíram."""
        if days <= 0:
            return 0
        cutoff = (
            dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
        ).isoformat(timespec="seconds").replace("+00:00", "Z")
        with self._session() as conn:
            cur = conn.execute("DELETE FROM alerts WHERE at < ?", (cutoff,))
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
