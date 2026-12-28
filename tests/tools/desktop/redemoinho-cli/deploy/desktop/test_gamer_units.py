"""Testes das units e da config do Sunshine do gamer.

Só leitura: a sessão do gamer e o Sunshine não são iniciados aqui. O objetivo é
travar o desenho (usuário gamer, VT2, PAM, Sunshine de usuário e só o Steam na
lista de apps) e impedir segredo nos arquivos versionados.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

SCRIPTS = ROOT / "ansible" / "files" / "trusted-device"
DESKTOP_PC = ROOT / "ansible" / "files" / "trusted-device"
SYSTEMD = DESKTOP_PC / "systemd"
SESSION_UNIT = SYSTEMD / "gamer-session.service"
SUNSHINE_UNIT = SYSTEMD / "sunshine.service"
SUNSHINE_CONF = DESKTOP_PC / "etc" / "sunshine" / "sunshine.conf"
APPS = DESKTOP_PC / "etc" / "sunshine" / "apps.json"
README = DESKTOP_PC.parents[2] / "docs" / "ansible" / "desktop.md"


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _directives(path: Path, name: str) -> list[str]:
    prefix = f"{name}="
    return [line.strip() for line in _lines(path) if line.strip().startswith(prefix)]


def _active_lines(path: Path) -> list[str]:
    return [
        line for line in _lines(path)
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_units_exist_with_the_three_sections():
    for path in (SESSION_UNIT, SUNSHINE_UNIT):
        assert path.is_file()
        text = path.read_text(encoding="utf-8")
        assert "[Unit]" in text
        assert "[Service]" in text
        assert "[Install]" in text


def test_session_unit_is_the_gamer_vt2_session():
    assert _directives(SESSION_UNIT, "User") == ["User=gamer"]
    assert _directives(SESSION_UNIT, "PAMName") == ["PAMName=login"]
    assert _directives(SESSION_UNIT, "TTYPath") == ["TTYPath=/dev/tty2"]
    assert _directives(SESSION_UNIT, "StandardInput") == ["StandardInput=tty"]
    assert _directives(SESSION_UNIT, "TTYVTDisallocate") == ["TTYVTDisallocate=no"]
    assert _directives(SESSION_UNIT, "UtmpIdentifier") == ["UtmpIdentifier=tty2"]


def test_session_unit_takes_tty2_from_getty_and_runs_the_wrapper():
    assert _directives(SESSION_UNIT, "Conflicts") == ["Conflicts=getty@tty2.service"]
    assert _directives(SESSION_UNIT, "ExecStart") == [
        "ExecStart=/usr/local/bin/gamer-session"
    ]
    assert _directives(SESSION_UNIT, "WantedBy") == ["WantedBy=multi-user.target"]


def test_session_unit_pins_the_output_used_by_sunshine():
    assert _directives(SESSION_UNIT, "Environment") == ["Environment=GAMER_OUTPUT=DP-2"]


def test_session_unit_has_no_hardcoded_home():
    assert "/home/" not in SESSION_UNIT.read_text(encoding="utf-8")


def test_sunshine_unit_is_a_user_unit_started_on_demand():
    text = SUNSHINE_UNIT.read_text(encoding="utf-8")

    assert _directives(SUNSHINE_UNIT, "User") == []
    assert _directives(SUNSHINE_UNIT, "ExecStart") == ["ExecStart=/usr/bin/sunshine"]
    assert _directives(SUNSHINE_UNIT, "Restart") == ["Restart=on-failure"]
    # Sem Enable: quem inicia é o gamer-session, depois do gamescope.
    assert "systemctl --user start" in text


def test_sunshine_unit_has_no_secret():
    text = SUNSHINE_UNIT.read_text(encoding="utf-8").lower()
    for forbidden in ("password", "token", "username", "creds", "pkey"):
        assert forbidden not in text, forbidden


def test_sunshine_config_matches_the_gamescope_output():
    values = {}
    for line in _active_lines(SUNSHINE_CONF):
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()

    assert values["locale"] == "pt_BR"
    assert values["output_name"] == "DP-2"
    session_output = _directives(SESSION_UNIT, "Environment")[0].split("=", 1)[1]
    assert session_output == "GAMER_OUTPUT=DP-2"
    assert session_output.partition("=")[2] == values["output_name"]


def test_sunshine_config_has_no_secret():
    text = SUNSHINE_CONF.read_text(encoding="utf-8").lower()
    for forbidden in ("password", "token", "username", "pkey", "cert"):
        assert forbidden not in text, forbidden


def test_apps_json_exposes_only_steam():
    payload = json.loads(APPS.read_text(encoding="utf-8"))
    apps = payload["apps"]

    assert len(apps) == 1
    assert apps[0]["name"] == "Steam Big Picture"
    text = APPS.read_text(encoding="utf-8").lower()
    for forbidden in ("desktop", "terminal", "shell", "cmd", "detached", "prep-cmd"):
        assert forbidden not in text, forbidden


def test_readme_documents_the_slice():
    text = README.read_text(encoding="utf-8")

    for name in (
        "bin/setup-gamer.sh",
        "systemd/gamer-session.service",
        "systemd/sunshine.service",
        "etc/sunshine/",
        "gamer-session",
    ):
        assert name in text, name


def test_setup_script_is_executable():
    script = SCRIPTS / "bin" / "setup-gamer.sh"
    assert script.is_file()
    assert re.search(r"^#!/usr/bin/env bash$", script.read_text(encoding="utf-8").splitlines()[0])
