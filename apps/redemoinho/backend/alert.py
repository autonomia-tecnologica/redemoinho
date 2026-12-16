#!/usr/bin/env python3
"""Versioned schema for the operational alerts of the Redemoinho API.

The API, the sources and the tests share this module. It defines one record
shape, the objective severity per operational kind, the open/acknowledged/
resolved cycle, deduplication and silence. The display colour is derived from
the severity and the state, never stored as a level.

Standard library only. The human guide is `docs/alerts/standard.md`.
"""

from __future__ import annotations

import datetime as dt
import re

SCHEMA_VERSION = 1

# Sources of the Redemoinho API. A new source is a schema change, not an ad hoc string.
SOURCES = frozenset({"kuma", "beszel", "smart", "nas", "ntfy", "api"})

# Operational kinds. Security alerts are out of scope for this schema.
KINDS = frozenset({
    "availability",   # the asset or service is unreachable
    "resource",       # a resource threshold was crossed
    "health",         # disk/hardware health failed
    "backup",         # a backup did not complete inside its window
    "certificate",    # a certificate is close to expiry
    "data_gap",       # the source is silent; the state is unknown
})

SEVERITIES = frozenset({"info", "warning", "critical"})
STATES = frozenset({"open", "acknowledged", "resolved"})

SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}

# Objective default. Recovery keeps the severity of the condition; the colour
# is muted by the resolved state.
DEFAULT_SEVERITY = {
    "availability": "critical",
    "health": "critical",
    "backup": "critical",
    "resource": "warning",
    "certificate": "warning",
    "data_gap": "warning",
}

COLORS = {"critical": "bad", "warning": "warn", "info": "accent"}
RESOLVED_COLOR = "muted"

# Expected interval between readings, used to tell "current" from "stale".
# A source that stays silent past its interval is `stale`, never `ok`.
SOURCE_INTERVAL_SECONDS = {
    "kuma": 1200,
    "beszel": 300,
    "smart": 1200,
    "nas": 900,
    "ntfy": 900,
    "api": 300,
}

MAX_TITLE = 200
MAX_MESSAGE = 2000
MAX_ASSET = 64

EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
SLUG_RE = re.compile(r"[^a-z0-9_.-]+")

REQUIRED_FIELDS = frozenset({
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
})

OPTIONAL_FIELDS = frozenset({
    "acknowledged_at",
    "resolved_at",
    "silenced_until",
    "silence_reason",
})

ALLOWED_FIELDS = REQUIRED_FIELDS | OPTIONAL_FIELDS

ZERO = dt.timedelta(0)


class AlertError(ValueError):
    """One or more schema violations. `problems` lists every message."""

    def __init__(self, problems: list[str]):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def utc_now() -> str:
    return _iso(dt.datetime.now(dt.timezone.utc))


def from_epoch(epoch: int) -> str:
    return _iso(dt.datetime.fromtimestamp(int(epoch), dt.timezone.utc))


def _iso(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def parse_time(value: str) -> dt.datetime:
    """Parse the canonical ISO-8601 UTC form (seconds, trailing `Z`)."""
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp must be ISO-8601 UTC with Z")
    try:
        parsed = dt.datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError("timestamp must be ISO-8601 UTC with Z") from exc
    if parsed.utcoffset() != ZERO:
        raise ValueError("timestamp must be UTC")
    return parsed


def asset_slug(asset: str) -> str:
    """Stable, ASCII asset token used by the id and the dedup key."""
    slug = SLUG_RE.sub("-", str(asset).strip().lower()).strip("-.")
    return slug or "unknown"


def dedup_key(source: str, asset: str, kind: str) -> str:
    return f"{source}.{asset_slug(asset)}.{kind}"


def occurrence_id(source: str, asset: str, kind: str, since: str) -> str:
    """Stable per occurrence: same condition keeps the id, a recurrence gets a new one."""
    return f"{dedup_key(source, asset, kind)}@{int(parse_time(since).timestamp())}"


def severity_for(kind: str) -> str:
    return DEFAULT_SEVERITY.get(kind, "warning")


def derive_color(record: dict) -> str:
    """The colour is a projection of severity and state; it is never stored."""
    if record.get("state") == "resolved":
        return RESOLVED_COLOR
    return COLORS.get(str(record.get("severity")), "muted")


def _text_problems(field: str, value: object, limit: int) -> list[str]:
    problems: list[str] = []
    if not isinstance(value, str):
        return [f"{field} must be a string"]
    if not value:
        return [f"{field} must not be empty"]
    if len(value) > limit:
        problems.append(f"{field} longer than {limit} characters")
    if value != value.strip():
        problems.append(f"{field} must not have leading or trailing whitespace")
    if CONTROL_RE.search(value):
        problems.append(f"{field} must be a single line without control characters")
    if EMOJI_RE.search(value):
        problems.append(f"{field} must not contain emoji")
    if "!!" in value or "??" in value:
        problems.append(f"{field} must not repeat exclamation or question marks")
    return problems


def validate(record: object) -> dict:
    """Validate one record and return a shallow copy. Raises `AlertError`."""
    if not isinstance(record, dict):
        raise AlertError(["alert must be an object"])

    problems: list[str] = []
    unknown = sorted(set(record) - ALLOWED_FIELDS)
    missing = sorted(REQUIRED_FIELDS - set(record))
    if unknown:
        problems.append(f"unknown field(s): {', '.join(unknown)}")
    if missing:
        problems.append(f"missing field(s): {', '.join(missing)}")

    if record.get("schema") != SCHEMA_VERSION:
        problems.append(f"schema must be {SCHEMA_VERSION}")
    if record.get("source") not in SOURCES:
        problems.append("source must be one of: " + ", ".join(sorted(SOURCES)))
    if record.get("kind") not in KINDS:
        problems.append("kind must be one of: " + ", ".join(sorted(KINDS)))
    if record.get("severity") not in SEVERITIES:
        problems.append("severity must be one of: " + ", ".join(sorted(SEVERITIES)))
    if record.get("state") not in STATES:
        problems.append("state must be one of: " + ", ".join(sorted(STATES)))

    asset = record.get("asset")
    if not isinstance(asset, str) or not asset.strip():
        problems.append("asset must be a non-empty string")
    elif len(asset) > MAX_ASSET:
        problems.append(f"asset longer than {MAX_ASSET} characters")
    elif CONTROL_RE.search(asset):
        problems.append("asset must not contain control characters")

    problems.extend(_text_problems("title", record.get("title"), MAX_TITLE))
    problems.extend(_text_problems("message", record.get("message"), MAX_MESSAGE))

    source = record.get("source")
    kind = record.get("kind")
    if isinstance(source, str) and isinstance(asset, str) and isinstance(kind, str):
        expected_key = dedup_key(source, asset, kind)
        if record.get("dedup_key") != expected_key:
            problems.append(f"dedup_key must be {expected_key}")
        since = record.get("since")
        if isinstance(since, str):
            try:
                expected_id = occurrence_id(source, asset, kind, since)
            except ValueError:
                expected_id = None
            if expected_id is not None and record.get("id") != expected_id:
                problems.append(f"id must be {expected_id}")

    times: dict[str, dt.datetime] = {}
    for field in ("since", "observed_at", "acknowledged_at", "resolved_at", "silenced_until"):
        value = record.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            problems.append(f"{field} must be an ISO-8601 UTC string or null")
            continue
        try:
            times[field] = parse_time(value)
        except ValueError:
            problems.append(f"{field} must be an ISO-8601 UTC string ending in Z")

    since = times.get("since")
    observed = times.get("observed_at")
    if since and observed and since > observed:
        problems.append("since must not be after observed_at")

    state = record.get("state")
    acknowledged = times.get("acknowledged_at")
    resolved = times.get("resolved_at")
    if state == "open":
        if acknowledged is not None:
            problems.append("open alert must not have acknowledged_at")
        if resolved is not None:
            problems.append("open alert must not have resolved_at")
    elif state == "acknowledged":
        if acknowledged is None:
            problems.append("acknowledged alert requires acknowledged_at")
        if resolved is not None:
            problems.append("acknowledged alert must not have resolved_at")
    elif state == "resolved":
        if resolved is None:
            problems.append("resolved alert requires resolved_at")
    if acknowledged and since and acknowledged < since:
        problems.append("acknowledged_at must not be before since")
    if resolved and since and resolved < since:
        problems.append("resolved_at must not be before since")

    silence_until = record.get("silenced_until")
    silence_reason = record.get("silence_reason")
    if (silence_until is None) != (silence_reason is None):
        problems.append("silenced_until and silence_reason must be set together")
    if silence_reason is not None and not isinstance(silence_reason, str):
        problems.append("silence_reason must be a string")
    elif isinstance(silence_reason, str) and not silence_reason.strip():
        problems.append("silence_reason must not be empty")
    elif isinstance(silence_reason, str) and len(silence_reason) > MAX_TITLE:
        problems.append(f"silence_reason longer than {MAX_TITLE} characters")

    if problems:
        raise AlertError(problems)
    return dict(record)


def new_alert(
    *,
    source: str,
    asset: str,
    kind: str,
    title: str,
    message: str,
    since: str | None = None,
    observed_at: str | None = None,
    severity: str | None = None,
    state: str = "open",
) -> dict:
    """Build and validate a record. `since` defaults to the reading time."""
    observed = observed_at or utc_now()
    started = since or observed
    record = {
        "schema": SCHEMA_VERSION,
        "id": occurrence_id(source, asset, kind, started),
        "dedup_key": dedup_key(source, asset, kind),
        "source": source,
        "asset": asset,
        "kind": kind,
        "severity": severity or severity_for(kind),
        "title": title.strip() if isinstance(title, str) else title,
        "message": message.strip() if isinstance(message, str) else message,
        "since": started,
        "observed_at": observed,
        "state": state,
        "acknowledged_at": None,
        "resolved_at": None,
        "silenced_until": None,
        "silence_reason": None,
    }
    return validate(record)


def acknowledge(record: dict, at: str | None = None) -> dict:
    updated = dict(validate(record))
    updated["state"] = "acknowledged"
    updated["acknowledged_at"] = at or utc_now()
    updated["resolved_at"] = None
    return validate(updated)


def resolve(record: dict, observed_at: str | None = None,
            resolved_at: str | None = None) -> dict:
    updated = dict(validate(record))
    moment = resolved_at or observed_at or utc_now()
    updated["state"] = "resolved"
    updated["resolved_at"] = moment
    updated["observed_at"] = observed_at or moment
    return validate(updated)


def observe(record: dict, observed_at: str | None = None) -> dict:
    """Keep the alert open and move only the last reading."""
    updated = dict(validate(record))
    updated["observed_at"] = observed_at or utc_now()
    return validate(updated)


def silence(record: dict, until: str, reason: str) -> dict:
    updated = dict(validate(record))
    updated["silenced_until"] = until
    updated["silence_reason"] = reason.strip()
    return validate(updated)


def unsilence(record: dict) -> dict:
    updated = dict(validate(record))
    updated["silenced_until"] = None
    updated["silence_reason"] = None
    return validate(updated)


def is_silenced(record: dict, now: str | None = None) -> bool:
    validate(record)
    until = record.get("silenced_until")
    if not until:
        return False
    return parse_time(until) > parse_time(now or utc_now())


def freshness(record: dict, now: str | None = None) -> str:
    """`current`, `stale` or `closed`. A silent source is never made `resolved`."""
    validate(record)
    if record["state"] == "resolved":
        return "closed"
    interval = SOURCE_INTERVAL_SECONDS[record["source"]]
    age = (parse_time(now or utc_now()) - parse_time(record["observed_at"])).total_seconds()
    return "current" if age <= interval else "stale"


def source_freshness(source: str, last_seen: str | None,
                     now: str | None = None) -> str:
    """`current`, `stale` or `unknown` for a source reading; empty is not `ok`."""
    if source not in SOURCES:
        raise AlertError([f"source must be one of: {', '.join(sorted(SOURCES))}"])
    if not last_seen:
        return "unknown"
    try:
        seen = parse_time(last_seen)
    except ValueError:
        return "unknown"
    age = (parse_time(now or utc_now()) - seen).total_seconds()
    return "current" if age <= SOURCE_INTERVAL_SECONDS[source] else "stale"


def collapse(records: list[dict]) -> list[dict]:
    """One record per dedup key: the most recent occurrence, most severe first."""
    latest: dict[str, dict] = {}
    for record in records:
        valid = validate(record)
        key = valid["dedup_key"]
        current = latest.get(key)
        if current is None or parse_time(valid["since"]) > parse_time(current["since"]):
            latest[key] = valid
    ordered = sorted(
        latest.values(),
        key=lambda item: (
            -SEVERITY_RANK[item["severity"]],
            -parse_time(item["since"]).timestamp(),
        ),
    )
    return ordered


def from_ntfy(
    message: dict,
    *,
    source: str,
    asset: str,
    kind: str,
    severity: str | None = None,
    observed_at: str | None = None,
) -> dict:
    """Adapter for an already normalized ntfy message (event, time, title, message)."""
    if not isinstance(message, dict) or message.get("event", "message") != "message":
        raise AlertError(["message is not an ntfy message"])
    epoch = message.get("time")
    if not isinstance(epoch, int) or epoch <= 0:
        raise AlertError(["message needs a positive integer time"])
    title = str(message.get("title") or "").strip()
    body = str(message.get("message") or "").strip()
    return new_alert(
        source=source,
        asset=asset,
        kind=kind,
        title=title or f"{asset}: alerta operacional",
        message=body or "Sem detalhe informado pela fonte.",
        since=from_epoch(epoch),
        observed_at=observed_at or utc_now(),
        severity=severity,
    )


LEGACY_LEVEL = {"critical": "max", "warning": "high", "info": "default"}


def to_card(record: dict) -> dict:
    """Legacy `GET /api/alerts` card, for a compatible API transition."""
    valid = validate(record)
    return {
        "id": valid["id"],
        "title": valid["title"],
        "message": valid["message"],
        "level": LEGACY_LEVEL[valid["severity"]],
        "at": valid["since"],
    }
