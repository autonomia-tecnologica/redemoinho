"""The legacy VPS deploy reads the house values from `instance/redemoinho.conf`.

No SSH, no sudo, no real instance: a temporary checkout holds a fake conf and the helper/`deploy.sh`
read it through the CLI's reader. The assertions name keys and fake values only.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
DEPLOY = SCRIPTS / "deploy.sh"
CONF_VARS = SCRIPTS / "conf_vars.py"

FAKE_CONF = """\
values:
  VPS: 198.51.100.10
  DOMAIN: example.test
  VPS_TAILNET_IP: 198.51.100.11
  VPS_PUBLIC_IP: 198.51.100.12
  TAILNET_IP_PC: 198.51.100.13
  TAILNET_IP_NAS: 198.51.100.14
  VPS_ADMIN_USERS: [alice]
  VPS_GUEST_USERS: [bob, carol]
  VPS_SUITE_APPS:
    - name: demo
      label: Demo
      description: App de teste
      groups: [admins]
"""


def _instance(tmp_path: Path, text: str = FAKE_CONF) -> dict[str, str]:
    checkout = tmp_path / "checkout"
    (checkout / "instance").mkdir(parents=True)
    (checkout / "instance" / "redemoinho.conf").write_text(text, encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text("manage: false\n", encoding="utf-8")
    return {
        "HOME": str(tmp_path),
        "REDEMOINHO_ROOT": str(checkout),
        "AT_WS_CONFIG": str(config),
        "PATH": os.environ.get("PATH", ""),
    }


def _run(env: dict[str, str], argv: list[str], stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(argv, env=env, input=stdin, capture_output=True, text=True, check=False)


@pytest.mark.skipif(shutil.which("python3") is None, reason="precisa de python3")
def test_helper_reads_scalar_and_json(tmp_path: Path) -> None:
    env = _instance(tmp_path)
    scalar = _run(env, [sys.executable, "-I", str(CONF_VARS), "DOMAIN"])
    assert scalar.returncode == 0, scalar.stderr
    assert scalar.stdout.strip() == "example.test"
    users = _run(env, [sys.executable, "-I", str(CONF_VARS), "--json", "VPS_GUEST_USERS"])
    assert users.returncode == 0, users.stderr
    assert users.stdout.strip() == '["bob", "carol"]'


@pytest.mark.skipif(shutil.which("python3") is None, reason="precisa de python3")
def test_helper_missing_key_names_only_the_key(tmp_path: Path) -> None:
    env = _instance(tmp_path)
    proc = _run(env, [sys.executable, "-I", str(CONF_VARS), "VPS_TAILNET_IP_MISSING"])
    assert proc.returncode == 1
    assert "VPS_TAILNET_IP_MISSING" in proc.stderr
    assert proc.stdout == ""


def _source(env: dict[str, str], body: str) -> subprocess.CompletedProcess:
    # set -- clears the script arguments before the source; DEPLOY_SOURCE_ONLY skips the modes.
    return _run(
        env,
        ["bash", "-c", f"set --; DEPLOY_SOURCE_ONLY=1; source '{DEPLOY}'; {body}"],
    )


@pytest.mark.skipif(shutil.which("bash") is None, reason="precisa de bash")
def test_deploy_sh_takes_vps_domain_and_tailnet_from_the_conf(tmp_path: Path) -> None:
    env = _instance(tmp_path)
    proc = _source(env, 'printf "%s|%s|%s\\n" "$VPS" "$DOMAIN" "$VPS_TAILNET_IP"')
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "198.51.100.10|example.test|198.51.100.11"


@pytest.mark.skipif(shutil.which("bash") is None, reason="precisa de bash")
def test_deploy_sh_fails_clearly_when_a_key_is_missing(tmp_path: Path) -> None:
    text = "\n".join(
        line for line in FAKE_CONF.splitlines() if "VPS_TAILNET_IP:" not in line
    ) + "\n"
    env = _instance(tmp_path, text)
    proc = _source(env, "true")
    assert proc.returncode != 0
    assert "VPS_TAILNET_IP" in proc.stderr
    assert "198.51.100.11" not in proc.stderr


@pytest.mark.skipif(shutil.which("bash") is None, reason="precisa de bash")
def test_deploy_sh_help_does_not_need_the_conf(tmp_path: Path) -> None:
    checkout = tmp_path / "empty"
    checkout.mkdir()
    config = tmp_path / "config.yaml"
    config.write_text("manage: false\n", encoding="utf-8")
    env = {
        "HOME": str(tmp_path),
        "REDEMOINHO_ROOT": str(checkout),
        "AT_WS_CONFIG": str(config),
        "PATH": os.environ.get("PATH", ""),
    }
    # --help exits while parsing the options, before the conf is read.
    proc = _run(env, ["bash", str(DEPLOY), "--help"])
    assert proc.returncode == 0, proc.stderr
    assert "Deploy da VPS" in proc.stdout
