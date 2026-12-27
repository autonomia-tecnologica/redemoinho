"""Testes dos gates de IP do desktop (scripts/gates.py): grupos, IPs, instalação atômica e CLI.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

SCRIPTS = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"
sys.path.insert(0, str(SCRIPTS))

import gates  # noqa: E402

PEOPLE_YAML = """
tags:
  "tag:homedesktop": [admins]
people:
  - name: Fulano
    groups: [admins]
  - name: joao
    groups: [guest]
  - name: ana
    groups: [guest]
"""


@pytest.fixture
def people_file(tmp_path):
    path = tmp_path / "people.yaml"
    path.write_text(textwrap.dedent(PEOPLE_YAML), encoding="utf-8")
    return path


@pytest.fixture
def people_tags(people_file):
    return gates.load_people(people_file)


def node(ip: str, *, user_id: int = 0, tags=None) -> dict:
    return {"TailscaleIPs": [ip], "UserID": user_id, "Tags": tags or []}


def status_fixture() -> dict:
    """desktop (Self, tag:homedesktop), notebook do Fulano (user 1), celular do Fulano (1),
    João (user 2, guest), Ana (user 3, guest) e um nó com tag desconhecida (tag:proxy)."""
    return {
        "Self": node("192.0.2.8", user_id=99, tags=["tag:homedesktop"]),
        "User": {
            "1": {"LoginName": "Fulano@"},
            "2": {"LoginName": "joao@"},
            "3": {"LoginName": "ana@"},
            "99": {"LoginName": "tagged-devices"},
        },
        "Peer": {
            "a": node("192.0.2.9", user_id=1),
            "b": node("192.0.2.10", user_id=2),
            "c": node("192.0.2.1", user_id=3),
            "d": node("192.0.2.6", user_id=99, tags=["tag:proxy"]),
        },
    }


# ---------------------------------------------------------------- grupos


def test_admin_gate_has_Fulano_devices_and_desktop_pc_only(people_tags):
    people, tags = people_tags
    ips = gates.gate_members(status_fixture(), people, tags, ("admins",))
    assert ips == ["192.0.2.8", "192.0.2.9"]


def test_friend_is_not_in_admin_gate(people_tags):
    people, tags = people_tags
    ips = gates.gate_members(status_fixture(), people, tags, ("admins",))
    assert "192.0.2.10" not in ips


def test_only_admin_gate_exists():
    """Fatia 68: não há mais gate de arquivos; Serviço guest e serviço sem login do núcleo não têm gate de IP."""
    assert set(gates.GATE_GROUPS) == {"admin-ips.caddy"}
    assert gates.GATE_GROUPS["admin-ips.caddy"] == ("admins",)


def test_friend_never_reaches_admin_gate(people_tags):
    people, tags = people_tags
    status = status_fixture()
    for name, groups in gates.GATE_GROUPS.items():
        assert "192.0.2.10" not in gates.gate_members(status, people, tags, groups), name


def test_tagged_node_does_not_inherit_user_groups(people_tags):
    """Nó com tag não herda o usuário: o tag:proxy de user Fulano não entra no admin."""
    people, tags = people_tags
    status = status_fixture()
    status["Peer"]["d"] = node("192.0.2.3", user_id=1, tags=["tag:proxy"])
    assert "192.0.2.3" not in gates.gate_members(status, people, tags, ("admins",))


def test_unknown_user_gets_no_group(people_tags):
    people, tags = people_tags
    status = status_fixture()
    status["Peer"]["a"] = node("192.0.2.9", user_id=42)  # user sem LoginName no mapa
    assert gates.gate_members(status, people, tags, ("admins",)) == ["192.0.2.8"]


def test_config_users_fill_people(people_file, tmp_path):
    """O público não tem nome real; o config da instância preenche admins e guest."""
    config = tmp_path / "redemoinho.yaml"
    config.write_text(
        "values:\n  BORDER_SERVER_ADMIN_USERS: [alice]\n  BORDER_SERVER_GUEST_USERS: [bob, carol]\n",
        encoding="utf-8",
    )
    people, tags = gates.load_people(people_file, config)
    assert people["alice"] == {"admins"}
    assert people["bob"] == {"guest"}
    assert people["carol"] == {"guest"}
    assert "tag:homedesktop" in tags


def test_config_with_invalid_users_is_an_error(people_file, tmp_path):
    config = tmp_path / "redemoinho.yaml"
    config.write_text("values:\n  BORDER_SERVER_ADMIN_USERS: alice\n", encoding="utf-8")
    with pytest.raises(ValueError, match="BORDER_SERVER_ADMIN_USERS"):
        gates.load_people(people_file, config)


def test_login_name_domain_suffix_is_ignored(people_tags):
    people, tags = people_tags
    status = status_fixture()
    status["User"]["1"]["LoginName"] = "Fulano@example.test"
    assert "192.0.2.9" in gates.gate_members(status, people, tags, ("admins",))


def test_empty_group_renders_nobody(people_tags):
    people, tags = people_tags
    status = {"Self": {}, "User": {}, "Peer": {}}
    ips = gates.gate_members(status, people, tags, ("admins",))
    assert ips == []
    assert gates.render_gate(ips) == "remote_ip 192.0.2.1\n"


def test_render_gate_lists_ips_on_one_line():
    assert gates.render_gate(["192.0.2.8", "192.0.2.9"]) == "remote_ip 192.0.2.8 192.0.2.9\n"


# ---------------------------------------------------------------- IPs válidos


def test_invalid_ip_text_is_dropped_so_config_cannot_be_injected(people_tags):
    people, tags = people_tags
    status = status_fixture()
    status["Self"]["TailscaleIPs"] = ["192.0.2.8 } respond 200 {", "nao-e-ip", "192.0.2.8"]
    assert gates.gate_members(status, people, tags, ("admins",)) == ["192.0.2.8", "192.0.2.9"]


def test_ipv6_tailnet_address_is_accepted(people_tags):
    people, tags = people_tags
    status = status_fixture()
    status["Peer"]["a"]["TailscaleIPs"] = ["192.0.2.9", "fd7a:115c:a1e0::3"]
    ips = gates.gate_members(status, people, tags, ("admins",))
    assert "fd7a:115c:a1e0::3" in ips


def test_valid_ips_deduplicates_and_sorts():
    assert gates.valid_ips(["192.0.2.9", "192.0.2.8", "192.0.2.9"]) == ["192.0.2.8", "192.0.2.9"]


# ---------------------------------------------------------------- escrita e instalação


def test_write_gates_creates_both_files(tmp_path, people_tags):
    people, tags = people_tags
    out = tmp_path / "stage"
    result = gates.write_gates(status_fixture(), people, tags, out)
    assert sorted(p.name for p in out.iterdir()) == ["admin-ips.caddy"]
    assert (out / "admin-ips.caddy").read_text() == "remote_ip 192.0.2.8 192.0.2.9\n"
    assert set(result) == {"admin-ips.caddy"}


def _stage(tmp_path: Path, name: str, desktop: str = "A\n", admin: str = "remote_ip 1.1.1.1\n") -> Path:
    stage = tmp_path / name
    stage.mkdir()
    (stage / "desktop.caddy").write_text(desktop)
    (stage / "admin-ips.caddy").write_text(admin)
    return stage


def test_install_first_run_reports_everything(tmp_path):
    stage = _stage(tmp_path, "s1")
    dest = tmp_path / "site"
    assert gates.install(stage, dest) == ["desktop.caddy", "admin-ips.caddy"]
    assert (dest / "desktop.caddy").read_text() == "A\n"


def test_install_takes_the_node_config_name(tmp_path):
    stage = _stage(tmp_path, "s1")
    (stage / "desktop-nas.caddy").write_text("B\n")
    dest = tmp_path / "site"
    assert gates.install(stage, dest, "desktop-nas.caddy") == ["desktop-nas.caddy", "admin-ips.caddy"]
    assert (dest / "desktop-nas.caddy").read_text() == "B\n"
    assert not (dest / "desktop.caddy").exists()


def test_install_same_content_reports_nothing(tmp_path):
    dest = tmp_path / "site"
    gates.install(_stage(tmp_path, "s1"), dest)
    assert gates.install(_stage(tmp_path, "s2"), dest) == []


def test_install_reports_only_the_file_that_changed(tmp_path):
    dest = tmp_path / "site"
    gates.install(_stage(tmp_path, "s1"), dest)
    changed = gates.install(_stage(tmp_path, "s2", admin="remote_ip 3.3.3.3\n"), dest)
    assert changed == ["admin-ips.caddy"]
    assert (dest / "admin-ips.caddy").read_text() == "remote_ip 3.3.3.3\n"


def test_install_leaves_no_temp_files(tmp_path):
    dest = tmp_path / "site"
    gates.install(_stage(tmp_path, "s1"), dest)
    gates.install(_stage(tmp_path, "s2", admin="remote_ip 4.4.4.4\n"), dest)
    assert sorted(p.name for p in dest.iterdir()) == ["admin-ips.caddy", "desktop.caddy"]


def test_install_makes_the_site_traversable(tmp_path):
    # O Caddy roda sem capabilities e le /etc/caddy como `other`; 0700 (umask 077) da permission denied.
    dest = tmp_path / "site"
    gates.install(_stage(tmp_path, "s1"), dest)
    assert dest.stat().st_mode & 0o777 == 0o755
    os.chmod(dest, 0o700)
    gates.install(_stage(tmp_path, "s2"), dest)
    assert dest.stat().st_mode & 0o777 == 0o755


def test_install_refuses_incomplete_stage(tmp_path):
    stage = _stage(tmp_path, "s1")
    (stage / "admin-ips.caddy").unlink()
    with pytest.raises(gates.InstallError, match="admin-ips.caddy"):
        gates.install(stage, tmp_path / "site")
    assert not (tmp_path / "site" / "desktop.caddy").exists()


# ---------------------------------------------------------------- CLI


def test_cli_gates_reads_status_from_stdin(tmp_path, people_file):
    out = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / "gates.py"), "gates", "--status", "-",
         "--people", str(people_file), "--out", str(out)],
        input=json.dumps(status_fixture()), capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert (out / "admin-ips.caddy").read_text() == "remote_ip 192.0.2.8 192.0.2.9\n"


def test_cli_rejects_non_object_status(tmp_path, people_file):
    proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / "gates.py"), "gates", "--status", "-",
         "--people", str(people_file), "--out", str(tmp_path / "o")],
        input="[]", capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 1
    assert "objeto JSON" in proc.stderr


def test_cli_install_prints_changed_names(tmp_path):
    stage = _stage(tmp_path, "s1")
    dest = tmp_path / "site"
    first = subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / "gates.py"), "install", "--stage", str(stage), "--dest", str(dest)],
        capture_output=True, text=True, check=False,
    )
    again = subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / "gates.py"), "install", "--stage", str(stage), "--dest", str(dest)],
        capture_output=True, text=True, check=False,
    )
    assert first.stdout.strip() == "desktop.caddy admin-ips.caddy"
    assert again.stdout.strip() == ""


def test_real_people_file_has_no_names_only_tags():
    """O people.yaml público guarda a estrutura; nomes reais vêm do config da instância."""
    real = ROOT / "ansible" / "files" / "border-server" / "people.yaml"
    people, tags = gates.load_people(real)
    assert people == {}
    assert tags["tag:homedesktop"] == {"admins"}
    assert tags["tag:homenas"] == {"admins"}
