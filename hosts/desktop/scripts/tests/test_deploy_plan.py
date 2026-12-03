"""Deploy do desktop: manifesto comum e plano local em JSON."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

DESKTOP = Path(__file__).resolve().parents[2]
HOSTS = DESKTOP.parent
RUNNER = DESKTOP / "scripts" / "deploy_runner.py"

sys.path.insert(0, str(HOSTS.parent / "tools" / "deploy-kit"))

from deploy_kit.manifest import ManifestError, load_manifest  # noqa: E402

SYSTEMD = DESKTOP / "systemd"
# Units que falam com o NAS por ssh/sshfs: com a chave recusada, falham na hora.
SSH_UNITS = ("backup-mount.service", "torrents-mount.service", "torrent-client-tunnel.service")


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
    assert stacks["beszel"].env_file == f"{Path.home()}/.config/beszel/.env"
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


def test_manifest_home_comes_from_who_runs(tmp_path: Path) -> None:
    manifest = load_manifest(DESKTOP / "deploy.yaml", home="/home/alguem")
    assert manifest.repo("core").path == "/home/alguem/Repos/redemoinho"
    user_units = [u for u in manifest.units if u.scope == "user"]
    assert user_units
    for unit in user_units:
        assert unit.dest.startswith("/home/alguem/.config/systemd/user/"), unit.dest
    stacks = {stack.name: stack for stack in manifest.stacks}
    assert stacks["beszel"].env_file == "/home/alguem/.config/beszel/.env"


def test_tilde_is_refused_over_ssh(tmp_path: Path) -> None:
    manifest = tmp_path / "hosts" / "x" / "deploy.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        "version: 1\ntransport: ssh\nrepos:\n"
        "  - {name: core, local: ., path: ~/repo, remote: null}\n",
        encoding="utf-8",
    )
    with pytest.raises(ManifestError, match="transport: local"):
        load_manifest(manifest)


def test_no_fixed_user_home_in_desktop_state() -> None:
    """Nenhuma home de usuario fixa: so `~`/`%h`; /home/gamer e o usuario de sistema do gamer."""
    files = [DESKTOP / "deploy.yaml", *sorted(SYSTEMD.iterdir())]
    for path in files:
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"(?<![\w.-])/home/([A-Za-z0-9._-]+)", text):
            assert match.group(1) == "gamer", f"{path.name}: home fixa /home/{match.group(1)}"


@pytest.mark.parametrize("name", SSH_UNITS)
def test_ssh_units_give_up_instead_of_flooding_the_nas(name: str) -> None:
    text = (SYSTEMD / name).read_text(encoding="utf-8")
    unit = text.split("[Service]")[0]
    assert re.search(r"^StartLimitIntervalSec=\S+", unit, re.M), name
    assert re.search(r"^StartLimitBurst=\d+", unit, re.M), name
    assert "BatchMode=yes" in text, name
