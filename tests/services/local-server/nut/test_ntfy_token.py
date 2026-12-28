"""Testes do ntfy-token.sh: docker e openssl falsos; o token só pode sair na saída padrão."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[4] / "services" / "local-server" / "nut" / "bin" / "ntfy-token.sh"
TOKEN = "tk_AbC123def456GhI789"  # gitleaks:allow (token falso de teste)

DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$LOG/docker"
case "$*" in
  *"user list"*) [[ -n ${FAKE_HAS_USER:-} ]] && echo "user nut (role: user, tier: none)"; \\
                 echo "user * (role: anonymous, tier: none)" ;;
  *"user add"*) echo "pw_len=${#NTFY_PASSWORD}" >> "$LOG/pw"; echo "user nut added with role user" ;;
  *"access"*) echo "granted write-only access to alerts*" ;;
  *"token add"*) [[ -n ${FAKE_NO_TOKEN:-} ]] && { echo "erro do ntfy"; exit 1; }; \\
                 echo "token $FAKE_TOKEN created for user nut, never expires" ;;
esac
"""
OPENSSL = """#!/usr/bin/env bash
echo 0123456789abcdef0123456789abcdef0123456789abcdef
"""


def run_script(tmp_path: Path, **extra: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    log = tmp_path / "log"
    log.mkdir(exist_ok=True)
    for name, body in {"docker": DOCKER, "openssl": OPENSSL}.items():
        (fake / name).write_text(body)
        (fake / name).chmod(0o755)
    compose = tmp_path / "compose.yaml"
    compose.write_text("services: {}\n")
    env = os.environ.copy()
    env.update(PATH=f"{fake}:{env['PATH']}", LOG=str(log), NTFY_COMPOSE=str(compose), FAKE_TOKEN=TOKEN, **extra)
    result = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False)
    return result, log


def test_script_is_valid_bash() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_stdout_is_only_the_token(tmp_path: Path) -> None:
    result, _ = run_script(tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == TOKEN + "\n"
    assert TOKEN not in result.stderr


def test_creates_user_with_random_password_and_write_only_access(tmp_path: Path) -> None:
    _, log = run_script(tmp_path)
    calls = (log / "docker").read_text()
    assert "user add nut" in calls
    assert "access nut alerts* wo" in calls
    assert "token add --label nut nut" in calls
    assert "pw_len=48" in (log / "pw").read_text()
    assert "0123456789abcdef" not in calls  # a senha não vai por argv


def test_existing_user_is_not_recreated(tmp_path: Path) -> None:
    result, log = run_script(tmp_path, FAKE_HAS_USER="1")
    assert result.returncode == 0
    assert "user add" not in (log / "docker").read_text()
    assert "access nut alerts* wo" in (log / "docker").read_text()


def test_token_failure_prints_nothing_on_stdout(tmp_path: Path) -> None:
    result, _ = run_script(tmp_path, FAKE_NO_TOKEN="1")
    assert result.returncode != 0
    assert result.stdout == ""


def test_missing_compose_file_fails_clearly(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["NTFY_COMPOSE"] = str(tmp_path / "nao-existe.yaml")
    result = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False)
    assert result.returncode != 0 and result.stdout == ""
    assert "NTFY_COMPOSE" in result.stderr
