"""Contract tests for the versioned operational alert schema (`alert.py`)."""

from __future__ import annotations

import pytest

import alert

SINCE = "2026-12-08T14:05:00Z"
READ = "2026-12-08T14:06:00Z"
LATER = "2026-12-08T14:20:00Z"


def make(**overrides) -> dict:
    fields = {
        "source": "kuma",
        "asset": "nas",
        "kind": "availability",
        "title": "NAS fora do ar",
        "message": "O NAS está inacessível desde 08/12 14:05. Verifique energia e rede.",
        "since": SINCE,
        "observed_at": READ,
    }
    fields.update(overrides)
    return alert.new_alert(**fields)


def test_new_alert_builds_a_stable_occurrence_identity():
    record = make()
    assert record["schema"] == alert.SCHEMA_VERSION
    assert record["dedup_key"] == "kuma.nas.availability"
    assert record["id"] == alert.occurrence_id("kuma", "nas", "availability", SINCE)
    assert record["severity"] == "critical"
    assert record["state"] == "open"
    assert make()["id"] == record["id"]

    # A recurrence after a resolution is a new occurrence, with the same dedup key.
    recurring = make(since=LATER, observed_at=LATER)
    assert recurring["dedup_key"] == record["dedup_key"]
    assert recurring["id"] != record["id"]


def test_overrides_resolve_and_acknowledge_keep_the_identity():
    record = make()
    acknowledged = alert.acknowledge(record, at=LATER)
    assert acknowledged["state"] == "acknowledged"
    assert acknowledged["acknowledged_at"] == LATER
    assert acknowledged["id"] == record["id"]

    resolved = alert.resolve(acknowledged, observed_at=LATER, resolved_at=LATER)
    assert resolved["state"] == "resolved"
    assert resolved["resolved_at"] == LATER
    assert resolved["id"] == record["id"]


def test_open_alert_rejects_resolution_and_resolved_requires_its_time():
    record = make()
    broken = dict(record, state="resolved")
    with pytest.raises(alert.AlertError):
        alert.validate(broken)

    broken = dict(record, state="open", resolved_at=LATER)
    with pytest.raises(alert.AlertError):
        alert.validate(broken)

    broken = dict(record, state="acknowledged")
    with pytest.raises(alert.AlertError):
        alert.validate(broken)


def test_validation_rejects_missing_unknown_and_invalid_fields():
    record = make()

    missing = dict(record)
    del missing["title"]
    with pytest.raises(alert.AlertError) as caught:
        alert.validate(missing)
    assert any("missing field" in problem for problem in caught.value.problems)

    with pytest.raises(alert.AlertError) as caught:
        alert.validate(dict(record, color="red"))
    assert any("unknown field" in problem for problem in caught.value.problems)

    for field, value in (
        ("source", "outra"),
        ("kind", "security"),
        ("severity", "max"),
        ("state", "closed"),
        ("schema", 2),
    ):
        with pytest.raises(alert.AlertError):
            alert.validate(dict(record, **{field: value}))


def test_validation_rejects_inconsistent_identity_and_time_order():
    record = make()

    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, id="kuma.nas.availability@1"))
    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, dedup_key="kuma.nas.resource"))

    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, since=LATER, observed_at=READ))

    # The canonical form is UTC with Z; a naive or offset timestamp is rejected.
    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, observed_at="2026-12-08T14:06:00+00:00"))
    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, observed_at="2026-12-08T14:06:00"))


def test_language_guard_rejects_emoji_and_repeated_punctuation():
    record = make()
    for text in ("NAS caiu!!!", "NAS fora do ar??", "NAS fora do ar \U0001F525"):
        with pytest.raises(alert.AlertError) as caught:
            alert.validate(dict(record, title=text))
        assert caught.value.problems

    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, message="Linha um\nlinha dois"))
    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, title=" Com espaço"))


def test_silence_is_not_resolution():
    record = make()
    silenced = alert.silence(record, until=LATER, reason="Janela de manutenção")
    assert alert.is_silenced(silenced, now=READ)
    assert not alert.is_silenced(silenced, now="2026-12-08T14:21:00Z")
    assert silenced["state"] == "open"

    restored = alert.unsilence(silenced)
    assert restored["silenced_until"] is None
    assert restored["silence_reason"] is None

    with pytest.raises(alert.AlertError):
        alert.validate(dict(record, silenced_until=LATER))
    with pytest.raises(alert.AlertError):
        alert.silence(record, until=LATER, reason="  ")


def test_freshness_never_turns_silence_into_ok():
    record = make()
    assert alert.freshness(record, now=READ) == "current"
    assert alert.freshness(record, now="2026-12-08T15:00:00Z") == "stale"

    resolved = alert.resolve(record, observed_at=READ, resolved_at=READ)
    assert alert.freshness(resolved, now="2027-01-01T00:00:00Z") == "closed"

    assert alert.source_freshness("beszel", None, now=READ) == "unknown"
    assert alert.source_freshness("beszel", "", now=READ) == "unknown"
    assert alert.source_freshness("beszel", "nao-e-data", now=READ) == "unknown"
    assert alert.source_freshness("beszel", READ, now=READ) == "current"
    assert alert.source_freshness("beszel", READ, now=LATER) == "stale"


def test_derive_color_is_a_projection_not_a_stored_level():
    assert alert.derive_color(make()) == "bad"
    assert alert.derive_color(make(kind="resource", severity="warning")) == "warn"
    assert alert.derive_color(make(severity="info")) == "accent"
    resolved = alert.resolve(make(), observed_at=LATER, resolved_at=LATER)
    assert alert.derive_color(resolved) == "muted"


def test_collapse_keeps_the_latest_occurrence_per_dedup_key():
    first = make()
    second = make(since=LATER, observed_at=LATER)
    resource = make(
        kind="resource",
        title="Disco do NAS em 87%",
        message="O disco de dados do NAS está em 87% desde 08/12 14:05. Libere espaço.",
    )
    ordered = alert.collapse([first, second, resource])
    assert [item["kind"] for item in ordered] == ["availability", "resource"]
    assert ordered[0]["id"] == second["id"]


def test_from_ntfy_adapter_validates_and_records_the_source():
    message = {
        "event": "message",
        "id": "ntfy-1",
        "time": 1796738700,
        "title": "Disco do NAS em 87%",
        "message": "O disco de dados do NAS está em 87%. Libere espaço.",
    }
    record = alert.from_ntfy(
        message, source="kuma", asset="nas", kind="resource",
        observed_at=READ,
    )
    assert record["severity"] == "warning"
    assert record["since"] == SINCE
    assert record["id"].startswith("kuma.nas.resource@")

    with pytest.raises(alert.AlertError):
        alert.from_ntfy({"event": "open", "time": 1}, source="kuma", asset="nas",
                        kind="resource")
    with pytest.raises(alert.AlertError):
        alert.from_ntfy({"time": 0}, source="kuma", asset="nas", kind="resource")


def test_to_card_keeps_the_legacy_api_shape():
    card = alert.to_card(make())
    assert set(card) == {"id", "title", "message", "level", "at"}
    assert card["level"] == "max"
    assert card["at"] == SINCE


def test_default_severity_by_operational_kind():
    assert alert.severity_for("availability") == "critical"
    assert alert.severity_for("health") == "critical"
    assert alert.severity_for("backup") == "critical"
    assert alert.severity_for("resource") == "warning"
    assert alert.severity_for("certificate") == "warning"
    assert alert.severity_for("data_gap") == "warning"


def test_asset_slug_is_stable_and_ascii():
    assert alert.asset_slug("Disco: sda") == "disco-sda"
    assert alert.asset_slug("  NAS  ") == "nas"
    assert alert.asset_slug("") == "unknown"
