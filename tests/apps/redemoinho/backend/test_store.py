"""Store do Redemoinho: esquema do alerta, dedup por chave e fonte muda."""

from __future__ import annotations

import sqlite3

import alert
from store import Store

SINCE = "2026-12-08T14:05:00Z"
READ = "2026-12-08T14:06:00Z"
LATER = "2026-12-08T14:20:00Z"


def make(**overrides) -> dict:
    fields = {
        "source": "beszel",
        "asset": "nas",
        "kind": "availability",
        "title": "NAS fora do ar",
        "message": "O NAS está inacessível desde 08/12 14:05. Verifique energia e rede.",
        "since": SINCE,
        "observed_at": READ,
    }
    fields.update(overrides)
    return alert.new_alert(**fields)


def test_add_alert_dedups_by_dedup_key_and_keeps_the_latest(tmp_path):
    store = Store(tmp_path / "redemoinho.sqlite3")
    store.init()

    first = make()
    assert store.add_alert(first)
    second = make(since=LATER, observed_at=LATER)
    assert store.add_alert(second)

    records = store.alerts(50, now=LATER)
    assert len(records) == 1
    assert records[0]["id"] == second["id"]
    assert records[0]["since"] == LATER
    assert records[0]["dedup_key"] == first["dedup_key"]


def test_an_older_occurrence_does_not_regress_the_state(tmp_path):
    store = Store(tmp_path / "redemoinho.sqlite3")
    store.init()
    store.add_alert(make(since=LATER, observed_at=LATER))
    assert store.add_alert(make(since=SINCE, observed_at=READ)) is False

    records = store.alerts(50, now=LATER)
    assert records[0]["since"] == LATER


def test_stale_source_stays_open_and_never_becomes_resolved(tmp_path):
    store = Store(tmp_path / "redemoinho.sqlite3")
    store.init()
    store.add_alert(make())

    records = store.alerts(50, now=LATER)
    assert records[0]["state"] == "open"
    assert records[0]["freshness"] == "stale"
    assert records[0]["resolved_at"] is None

    # Só uma leitura de recuperação resolve; o silêncio não.
    resolved = alert.resolve(make(), observed_at=LATER, resolved_at=LATER)
    store.add_alert(resolved)
    records = store.alerts(50, now="2027-01-01T00:00:00Z")
    assert records[0]["state"] == "resolved"
    assert records[0]["freshness"] == "closed"


def test_legacy_history_migrates_as_closed_records(tmp_path):
    path = tmp_path / "redemoinho.sqlite3"
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE alerts (id TEXT PRIMARY KEY, topic TEXT NOT NULL DEFAULT '', "
        "title TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '', "
        "level TEXT NOT NULL DEFAULT 'default', at TEXT NOT NULL);"
    )
    conn.execute(
        "INSERT INTO alerts (id, topic, title, message, level, at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("antigo-1", "alerts", "Disco cheio", "O disco do NAS encheu.", "max", SINCE),
    )
    conn.commit()
    conn.close()

    store = Store(path)
    store.init()
    records = store.alerts(50)
    assert len(records) == 1
    assert records[0]["schema"] == alert.SCHEMA_VERSION
    assert records[0]["state"] == "resolved"
    assert records[0]["freshness"] == "closed"
    assert records[0]["title"] == "Disco cheio"
