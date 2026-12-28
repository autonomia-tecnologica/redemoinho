"""Testes do nut-notify.sh: curl, upsc e logger falsos no PATH; nada de rede nem de ntfy real."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "services" / "local-server" / "nut" / "bin" / "nut-notify.sh"
TOKEN = "tk_TesteDoNotificador0123456789"  # gitleaks:allow (token falso de teste)

CURL = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$LOG/argv"
cat > "$LOG/stdin"
exit "${FAKE_CURL_RC:-0}"
"""
UPSC = """#!/usr/bin/env bash
case "$2" in
  battery.charge) echo 87 ;;
  battery.runtime) echo 2520 ;;
esac
"""
LOGGER = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$LOG/logger"
"""


def notify(tmp_path: Path, type_: str, *, token: bool = True, curl_rc: int = 0, upsc: bool = True):
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    log = tmp_path / "log"
    log.mkdir(exist_ok=True)
    for name, body in {"curl": CURL, "logger": LOGGER, **({"upsc": UPSC} if upsc else {})}.items():
        path = fake / name
        path.write_text(body)
        path.chmod(0o755)
    token_file = tmp_path / "ntfy.token"
    if token:
        token_file.write_text(TOKEN + "\n")
    env = os.environ.copy()
    env.update(
        PATH=f"{fake}:{env['PATH']}",
        LOG=str(log),
        NUT_NTFY_TOKEN_FILE=str(token_file),
        NUT_NTFY_URL="http://ntfy.test:8093",
        NOTIFYTYPE=type_,
        UPSNAME="nobreak",
        FAKE_CURL_RC=str(curl_rc),
    )
    result = subprocess.run(
        ["bash", str(SCRIPT), "texto do nut"], env=env, capture_output=True, text=True, check=False
    )
    return result, log


def body_of(log: Path) -> dict:
    argv = (log / "argv").read_text().splitlines()
    return json.loads(argv[argv.index("-d") + 1])


def test_script_is_valid_bash() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_onbatt_publishes_power_lost_with_battery_details(tmp_path: Path) -> None:
    result, log = notify(tmp_path, "ONBATT")
    assert result.returncode == 0
    body = body_of(log)
    assert body["topic"] == "alerts"
    assert body["title"] == "Energia caiu"
    assert body["priority"] == 4
    assert "Carga 87%" in body["message"] and "42 min" in body["message"]
    assert "http://ntfy.test:8093" in (log / "argv").read_text().splitlines()


def test_token_goes_by_stdin_config_never_argv(tmp_path: Path) -> None:
    result, log = notify(tmp_path, "ONBATT")
    argv = (log / "argv").read_text()
    assert TOKEN not in argv
    assert "-K\n-\n" in argv
    assert (log / "stdin").read_text() == f'header = "Authorization: Bearer {TOKEN}"\n'
    assert TOKEN not in result.stdout + result.stderr


def test_without_upsc_the_alert_still_goes_without_battery(tmp_path: Path) -> None:
    fake_upsc_missing, log = notify(tmp_path, "ONBATT", upsc=False)
    assert fake_upsc_missing.returncode == 0
    assert body_of(log)["title"] == "Energia caiu"


@pytest.mark.parametrize(
    ("type_", "title", "priority"),
    [
        ("ONBATT", "Energia caiu", 4),
        ("ONLINE", "Energia voltou", 3),
        ("LOWBATT", "Bateria do nobreak quase no fim", 5),
        ("FSD", "Nobreak desligando as máquinas", 5),
        ("SHUTDOWN", "Nobreak desligando as máquinas", 5),
        ("COMMBAD", "Sem contato com o nobreak", 4),
        ("NOCOMM", "Sem contato com o nobreak", 4),
        ("COMMOK", "Contato com o nobreak voltou", 3),
        ("REPLBATT", "Trocar a bateria do nobreak", 3),
    ],
)
def test_each_event_has_its_title_and_priority(type_: str, title: str, priority: int, tmp_path: Path):
    result, log = notify(tmp_path, type_)
    assert result.returncode == 0
    body = body_of(log)  # JSON válido, com acento
    assert (body["title"], body["priority"]) == (title, priority)
    assert body["message"] and body["tags"]


@pytest.mark.parametrize("type_", ["", "NOPARENT", "QUALQUER"])
def test_unknown_event_publishes_nothing(type_: str, tmp_path: Path) -> None:
    result, log = notify(tmp_path, type_)
    assert result.returncode == 0
    assert not (log / "argv").exists()


def test_missing_token_never_fails_upsmon(tmp_path: Path) -> None:
    result, log = notify(tmp_path, "ONBATT", token=False)
    assert result.returncode == 0
    assert not (log / "argv").exists()
    assert "sem token" in (log / "logger").read_text()


def test_ntfy_failure_never_fails_upsmon(tmp_path: Path) -> None:
    result, log = notify(tmp_path, "ONBATT", curl_rc=22)
    assert result.returncode == 0
    assert "ntfy não aceitou" in (log / "logger").read_text()
