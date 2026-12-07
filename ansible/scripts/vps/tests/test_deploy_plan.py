"""Deploy da VPS: manifesto comum, plano JSON e apply pelo deploy.sh."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
VPS = Path(__file__).resolve().parents[3] / "files" / "vps"
SCRIPTS = Path(__file__).resolve().parents[1]
DEPLOY = SCRIPTS / "deploy.sh"
RUNNER = SCRIPTS / "deploy_runner.py"

sys.path.insert(0, str(REPO / "tools" / "deploy-kit"))
sys.path.insert(0, str(SCRIPTS))

from deploy_kit.manifest import load_manifest  # noqa: E402


def test_manifest_declares_the_vps_state() -> None:
    manifest = load_manifest(VPS / "deploy.yaml")
    assert manifest.transport == "ssh"
    assert manifest.ssh == "vps"
    assert manifest.package_manager == "apt"
    assert manifest.repo("core").path == "/srv/infra"
    assert {unit.name for unit in manifest.units} == {
        "infra-sync.service",
        "infra-sync.timer",
        "watch-nas.service",
        "watch-nas.timer",
    }
    files = {item.name for item in manifest.files}
    assert {"fail2ban-jail", "sudoers-watch-nas", "nftables-infra"} <= files
    assert next(stack for stack in manifest.stacks if stack.name == "infra").up is False
    assert {"docker-ce", "tailscale", "fail2ban"} <= {
        package.name for package in manifest.packages
    }


def test_manifest_has_no_secret_value() -> None:
    text = (VPS / "deploy.yaml").read_text(encoding="utf-8")
    assert "cloudflare_dns01_token=" not in text
    assert "BESZEL_KEY=" not in text
    manifest = load_manifest(VPS / "deploy.yaml")
    assert not any(stack.env_file for stack in manifest.stacks)


def test_dry_run_json_is_a_plan() -> None:
    proc = subprocess.run(
        ["bash", str(DEPLOY), "--dry-run", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["mode"] == "plan"
    assert data["offline"] is True
    assert data["ok"] is True
    assert data["counts"]["ok"] > 0
    sections = {item["section"] for item in data["items"]}
    assert {"units", "files", "stacks", "packages"} <= sections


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


def test_apply_runs_the_fixed_deploy_script(monkeypatch) -> None:
    import deploy_runner

    calls: list[list[str]] = []

    class Done:
        returncode = 0
        stdout = b"ok\n"
        stderr = b""

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        return Done()

    monkeypatch.setattr(deploy_runner.subprocess, "run", fake_run)
    report = deploy_runner._apply_report()
    assert calls == [["bash", str(DEPLOY)]]
    assert report.mode == "apply"
    assert report.ok()


def test_apply_json_does_not_leak_secret() -> None:
    text = RUNNER.read_text(encoding="utf-8")
    assert "sops" not in text
    assert "SECRET_MAP" not in text
