"""Reminders: a VTODO with an alarm, written to the person's task list in Radicale.

Radicale listens on loopback and trusts `Remote-User`, as it does for the Caddy
of the same host. The user name comes only from the grant, never from the request.
"""

from __future__ import annotations

import datetime as dt
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

MAX_TITLE = 200
MAX_REPLY = 512 * 1024
DAV = "{DAV:}"
CALDAV = "{urn:ietf:params:xml:ns:caldav}"
PROPFIND = (b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            b"<d:prop><d:resourcetype/><d:displayname/>"
            b"<c:supported-calendar-component-set/></d:prop></d:propfind>")


class ReminderError(Exception):
    """`status` is the HTTP status the API answers with; the message is safe to show."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _call(method: str, url: str, user: str, timeout: float, data: bytes, headers: dict) -> bytes:
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Remote-User": user, **headers})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(MAX_REPLY)
    except (urllib.error.URLError, OSError) as exc:
        raise ReminderError("o Radicale não respondeu como esperado", 502) from exc


def task_lists(base: str, user: str, timeout: float) -> dict[str, str]:
    """`name -> path` of the collections of the user that accept VTODO."""
    home = f"/{urllib.parse.quote(user)}/"
    raw = _call("PROPFIND", base.rstrip("/") + home, user, timeout, PROPFIND,
                {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"})
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ReminderError("o Radicale não respondeu como esperado", 502) from exc
    lists = {}
    for response in root.iter(f"{DAV}response"):
        href = response.findtext(f"{DAV}href", "")
        components = {c.get("name") for c in response.iter(f"{CALDAV}comp")}
        if (response.find(f".//{CALDAV}calendar") is None or "VTODO" not in components
                or not href.startswith(home) or ".." in href):
            continue
        name = response.findtext(f".//{DAV}displayname") or href.rstrip("/").rsplit("/", 1)[-1]
        lists[name] = href
    return lists


def _choose(lists: dict[str, str], wanted: str) -> tuple[str, str]:
    if not lists:
        raise ReminderError("não há lista de tarefas no Radicale; crie uma no aplicativo de tarefas", 409)
    if wanted:
        if wanted not in lists:
            raise ReminderError(f"lista desconhecida; há: {', '.join(sorted(lists))}", 409)
        return wanted, lists[wanted]
    if len(lists) > 1:
        raise ReminderError(f"há mais de uma lista, use --list: {', '.join(sorted(lists))}", 409)
    return next(iter(lists.items()))


def _text(value: str) -> str:
    value = "".join(c for c in value if c.isprintable())
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")


def _fold(line: str) -> str:
    """RFC 5545: lines of at most 75 octets, without splitting a character."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode("utf-8")) > 74:
            parts.append(current)
            current = ""
        current += char
    return "\r\n ".join([*parts, current])


def vtodo(uid: str, title: str, due: dt.datetime, now: dt.datetime) -> str:
    stamp = "%Y%m%dT%H%M%SZ"
    when = due.astimezone(dt.timezone.utc).strftime(stamp)
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//redemoinho//api//PT",
        "BEGIN:VTODO", f"UID:{uid}", f"DTSTAMP:{now.strftime(stamp)}",
        f"SUMMARY:{_text(title)}", f"DUE:{when}", "STATUS:NEEDS-ACTION",
        "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_text(title)}",
        f"TRIGGER;VALUE=DATE-TIME:{when}", "END:VALARM",
        "END:VTODO", "END:VCALENDAR",
    ]
    return "".join(_fold(line) + "\r\n" for line in lines)


def add(base: str, user: str, title: object, due: object, wanted: object, timeout: float) -> dict:
    if not isinstance(title, str) or not title.strip() or len(title) > MAX_TITLE:
        raise ReminderError(f"título de 1 a {MAX_TITLE} caracteres")
    try:
        moment = dt.datetime.fromisoformat(str(due))
    except ValueError as exc:
        raise ReminderError("data inválida") from exc
    if moment.tzinfo is None:
        raise ReminderError("data sem fuso")
    if not isinstance(wanted, str):
        raise ReminderError("lista inválida")
    name, path = _choose(task_lists(base, user, timeout), wanted)
    uid = str(uuid.uuid4())
    body = vtodo(uid, title.strip(), moment, dt.datetime.now(dt.timezone.utc))
    _call("PUT", f"{base.rstrip('/')}{path.rstrip('/')}/{uid}.ics", user, timeout,
          body.encode("utf-8"),
          {"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})
    return {"list": name, "due": moment.isoformat(timespec="minutes")}
