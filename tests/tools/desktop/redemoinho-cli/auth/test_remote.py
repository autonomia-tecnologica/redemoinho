"""`status` and `logs`: only through the login session, and no name reaches the remote shell unchecked."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[5]
for folder in ("auth", ""):
    sys.path.insert(0, str(ROOT / "tools" / "desktop" / "redemoinho-cli" / folder))

from redemoinho_auth import remote  # noqa: E402


def context(said):
    return SimpleNamespace(t=lambda key, **kw: key,
                           out=SimpleNamespace(say=said.append, err=said.append))


@pytest.mark.parametrize("args, line", [
    (["radicale"], "docker logs --tail 100 radicale 2>&1"),
    (["a-1", "--tail", "5", "--since", "10m"], "docker logs --tail 5 --since 10m a-1 2>&1"),
    (["ssh.service", "--unit", "--since", "1h"],
     "sudo -n journalctl --no-pager -u ssh.service -n 100 --since=-1h"),
])
def test_logs_line(args, line):
    assert remote.logs_command(args) == line


@pytest.mark.parametrize("args", [
    [], ["a", "b"], ["x;reboot"], ["$(id)"], ["-f"], ["a", "--tail", "1;id"],
    ["a", "--since", "yesterday"], ["a", "--tail"],
])
def test_logs_refuses(args):
    assert remote.logs_command(args) is None


def test_without_a_session_nothing_is_run(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(remote, "ssh_target", lambda: "admin@192.0.2.5")
    said, calls = [], []
    assert remote.run_remote(context(said), "true", run=lambda *a, **kw: calls.append(a)) == 1
    assert not calls and said == ["remote.no_session"]


def test_goes_through_the_session_node(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(remote, "ssh_target", lambda: "admin@192.0.2.5")
    sock = remote.session_node.socket_path()
    sock.parent.mkdir(parents=True)
    sock.touch()
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    assert remote.run_remote(context([]), "uptime", run=run) == 0
    assert remote.session_node.proxy(sock) in calls[0]
    assert calls[0][-2:] == ["admin@192.0.2.5", "uptime"]


@pytest.mark.parametrize("up, logins", [(True, 0), (False, 1)])
def test_ssh_nas_opens_a_session_only_when_there_is_none(tmp_path, monkeypatch, up, logins):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(remote, "ssh_target", lambda: "admin@192.0.2.5")
    started, calls = [], []
    monkeypatch.setattr(remote.session_node, "running", lambda: up)
    monkeypatch.setattr(remote.session_node, "start", lambda target: started.append(target) or True)

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    assert remote.ssh(context([]), ["nas", "uptime"], run=run) == 0
    assert len(started) == logins
    assert calls[0][-2:] == ["admin@192.0.2.5", "uptime"]


def test_ssh_refuses_another_host():
    said = []
    assert remote.ssh(context(said), ["vps"], run=None) == 2


def test_scp_paths():
    assert remote.scp_paths(["a.txt", "nas:/tmp/"]) == ([], ["a.txt", "nas:/tmp/"])
    assert remote.scp_paths(["-r", "nas:/x", "."]) == (["-r"], ["nas:/x", "."])
    assert remote.scp_paths(["admin@nas:/x", "."]) == ([], ["admin@nas:/x", "."])
    for bad in (["root@nas:/x", "."], ["a", "b"], ["nas:/x"], ["vps:/x", "nas:/y"], ["-oProxyCommand=id", "nas:/y"]):
        assert remote.scp_paths(bad) is None, bad


def test_scp_replaces_the_server_alias(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(remote, "ssh_target", lambda: "admin@192.0.2.5")
    monkeypatch.setattr(remote.session_node, "running", lambda: True)
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    assert remote.scp(context([]), ["a", "nas:/tmp/"], run=run) == 0
    assert calls[0][-3:] == ["--", "a", "admin@192.0.2.5:/tmp/"]
