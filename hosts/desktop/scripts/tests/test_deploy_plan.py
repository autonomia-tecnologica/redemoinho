"""Deploy do desktop: manifesto comum e plano local em JSON."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[2]
HOSTS = DESKTOP.parent
RUNNER = DESKTOP / "scripts" / "deploy_runner.py"

sys.path.insert(0, str(HOSTS.parent / "tools" / "deploy-kit"))

from deploy_kit.manifest import load_manifest  # noqa: E402


def test_manifest_declares_the_desktop_state() -> None:
    manifest = load_manifest(DESKTOP / "deploy.yaml")
    assert manifest.transport == "local"
    assert manifest.package_manager == "pacman"
    units = {unit.name for unit in manifest.units}
    assert {
        "gamer-session.service",
        "caddy-sync.timer",
        "backup-mount.service",
        "sunshine.service",
    } <= units
    files = {item.name for item in manifest.files}
    assert {"nftables", "grub", "sunshine-conf"} <= files
    stacks = {stack.name: stack for stack in manifest.stacks}
    assert stacks["caddy"].up is False
    assert stacks["beszel"].env_file == "/home/exemplo/.config/beszel/.env"
    assert {"syncthing", "gamescope", "steam"} <= {
        package.name for package in manifest.packages
    }


def test_manifest_has_no_secret_value() -> None:
    text = (DESKTOP / "deploy.yaml").read_text(encoding="utf-8")
    assert "BESZEL_KEY=" not in text
    assert "CLOUDFLARE_API_TOKEN=" not in text
    assert "OPENCODE_AUTHZ=" not in text


def test_plan_offline_runner_is_json() -> None:
    proc = subprocess.run(
        [sys.executable, str(RUNNER), "--plan", "--json", "--offline"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["mode"] == "plan"
    assert data["offline"] is True
    assert data["ok"] is True
    sections = {item["section"] for item in data["items"]}
    assert {"units", "files", "stacks", "packages"} <= sections


def test_runner_refuses_offline_apply() -> None:
    proc = subprocess.run(
        [sys.executable, str(RUNNER), "--apply", "--json", "--offline"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "--offline" in proc.stderr
