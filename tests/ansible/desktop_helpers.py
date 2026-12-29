"""Helpers compartilhados dos testes dos roles `trusted_device_*`: inventario, play e caminhos.

Nao casa com `test_*.py`, entao o discover nao o trata como suite (nao duplica teste).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402

ROOT = base.ANSIBLE.parent
ROLES = base.ROLES
DESKTOP_ROLES = ("trusted_device_packages", "trusted_device_dotfiles", "trusted_device_theme", "trusted_device_services", "trusted_device_secrets",
                 "trusted_device_stack")
SYSTEM = "trusted_device_system"
LOGIN = "trusted_device_login"
DEPLOY = ROOT / "ansible" / "files" / "trusted-device" / "deploy.yaml"


def _inventory(tmp: Path, features: list[str], extra: dict) -> Path:
    data = {
        "all": {
            "vars": {"redemoinho_instance_marker": "teste"},
            "hosts": {
                "desktop": {
                    "ansible_connection": "local",
                    "redemoinho_features": features,
                    "trusted_device_home": str(tmp / "home"),
                    "trusted_device_checkout": str(ROOT),
                    **extra,
                }
            },
        }
    }
    path = tmp / "inv.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _play(tmp: Path, inventory: Path, *args: str) -> subprocess.CompletedProcess:
    env = base._env(str(tmp / "ans"))
    env.update(HOME=str(tmp / "home"), PATH=f"{tmp / 'bin'}:{os.environ['PATH']}")
    return subprocess.run(
        [*base._command(), "-i", str(inventory), str(base.SITE), *args],
        capture_output=True, text=True, env=env, cwd=tmp, timeout=180,
    )
