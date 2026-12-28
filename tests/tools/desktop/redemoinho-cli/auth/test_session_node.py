"""The session node of `auth login`: what it runs, and that a failure leaves nothing up."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "tools" / "desktop" / "redemoinho-cli" / "auth"))

from redemoinho_auth import session_node  # noqa: E402

PREFS = '{"ControlURL": "https://vpn.example.test"}'


def fake(tmp_path, monkeypatch, fail=""):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        if argv[0] == "systemd-run":
            session_node.socket_path().touch()
        return subprocess.CompletedProcess(argv, int(fail != "" and argv[0] == fail), PREFS, "")

    def interactive(argv):
        return run(argv).returncode

    return calls, run, interactive


def test_node_is_unprivileged_in_memory_and_expires(tmp_path, monkeypatch):
    calls, run, interactive = fake(tmp_path, monkeypatch)
    assert session_node.start("admin@192.0.2.5", run=run, interactive=interactive)
    daemon = next(c for c in calls if c[0] == "systemd-run")
    assert "--property=RuntimeMaxSec=3600" in daemon
    assert "--state=mem:" in daemon and "--tun=userspace-networking" in daemon
    assert calls[-1][0] == "ssh" and calls[-1][-2:] == ["admin@192.0.2.5", "true"]


def test_failed_ssh_leaves_nothing_up(tmp_path, monkeypatch):
    calls, run, interactive = fake(tmp_path, monkeypatch, fail="ssh")
    assert not session_node.start("admin@192.0.2.5", run=run, interactive=interactive)
    assert not session_node.socket_path().exists()
    assert any(c[:2] == ["systemctl", "--user"] and "stop" in c for c in calls)


def test_the_address_to_log_in_is_opened(capsys):
    opened = []
    code = session_node.follow([sys.executable, "-c", "print('visit: https://vpn.example.test/a/1')"],
                               opener=opened.append)
    assert code == 0 and opened == ["https://vpn.example.test/a/1"]
    assert "visit:" in capsys.readouterr().out


def test_the_premature_success_line_is_not_shown(capsys):
    session_node.follow([sys.executable, "-c", "print('# Authentication checked with Headscale SSH.')"],
                        opener=lambda url: None)
    out = capsys.readouterr().out
    assert "checked" not in out and "aguardando" in out
