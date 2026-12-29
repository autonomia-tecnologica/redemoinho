"""Opt-in do Ansible: sem marca, sem features ou sem variavel o preflight FALHA, e so a feature
declarada entra. Nada conecta em maquina: so conexao `local` com roles de teste (`debug`) e
`--list-tasks`/`--syntax-check`. Pula se `ansible-playbook` nao existir."""

from __future__ import annotations

import json
import re
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ANSIBLE = ROOT / "ansible"
ROLES = ANSIBLE / "roles"
SITE = ANSIBLE / "playbooks" / "site.yml"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROBE_ROLES = FIXTURES / "probe_roles"
DANGEROUS = ("bootstrap", "tailnet", "ssh_lock")
FEATURE_ROLES = ("bootstrap", "base", "firewall", "stacks", "secrets", "tailnet", "ssh_lock", "border_server_host")

HAVE_ANSIBLE = shutil.which("ansible-playbook") is not None


def _env(tmp: str) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        ANSIBLE_CONFIG=str(ANSIBLE / "ansible.cfg"),
        ANSIBLE_LOCAL_TEMP=f"{tmp}/local",
        ANSIBLE_REMOTE_TEMP=f"{tmp}/remote",
        ANSIBLE_ROLES_PATH=f"{ROLES}:{PROBE_ROLES}",
        ANSIBLE_NOCOLOR="1",
        ANSIBLE_FORCE_COLOR="0",
        HOME=tmp,
    )
    return env


# Em sandbox que proibe socket AF_UNIX o servidor RPC do ansible-core nao sobe; o mesmo
# playbook roda trocando a familia do gerenciador para TCP em loopback (so no processo de teste).
_TCP_LAUNCHER = (
    "import sys, multiprocessing.connection as c; c.default_family = 'AF_INET'; "
    "from ansible.cli.playbook import main; sys.argv[0] = 'ansible-playbook'; main()"
)


def _unix_sockets_blocked() -> bool:
    try:
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as sock:
            sock.bind(f"{tmp}/probe.sock")
    except OSError:
        return True
    return False


UNIX_BLOCKED = _unix_sockets_blocked()


def _command() -> list[str]:
    if UNIX_BLOCKED:
        return [sys.executable, "-c", _TCP_LAUNCHER]
    return ["ansible-playbook"]


def run(playbook: Path, inventory: Path, *args: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        return subprocess.run(
            [*_command(), "-i", str(inventory), str(playbook), *args],
            capture_output=True,
            text=True,
            env=_env(tmp),
            cwd=tmp,
            timeout=120,
        )


def list_tasks(playbook: Path, inventory: Path, *args: str) -> str:
    result = run(playbook, inventory, "--list-tasks", *args)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def task_names(role: str, tags: tuple[str, ...] = ()) -> set[str]:
    """Nomes das tarefas de um role, listadas por `--list-tasks` num playbook estatico de teste."""
    with tempfile.TemporaryDirectory() as tmp:
        play = Path(tmp) / "one.yml"
        play.write_text(
            yaml.safe_dump(
                [{"hosts": "all", "gather_facts": False, "tasks": [{"ansible.builtin.import_role": {"name": role}}]}]
            ),
            encoding="utf-8",
        )
        args = ["--tags", ",".join(tags)] if tags else []
        out = list_tasks(play, FIXTURES / "inv_ok.yml", *args)
    names = set()
    for line in out.splitlines():
        line = line.strip()
        if "TAGS:" in line and not line.startswith("play #") and line != "tasks:":
            names.add(line.split("\tTAGS:")[0].strip())
    return names


@unittest.skipUnless(HAVE_ANSIBLE, "ansible-playbook nao instalado")
class PreflightFails(unittest.TestCase):
    def assertFails(self, inventory: str, needle: str) -> None:
        result = run(SITE, FIXTURES / inventory)
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn(needle, out)
        self.assertNotIn("PROBE-", out, "nenhuma feature pode rodar depois de o preflight falhar")

    def test_empty_inventory_fails(self):
        self.assertFails("inv_empty.yml", "Inventario sem host")

    def test_missing_marker_fails(self):
        self.assertFails("inv_no_marker.yml", "redemoinho_instance_marker")

    def test_empty_feature_list_fails(self):
        self.assertFails("inv_no_features.yml", "redemoinho_features")

    def test_placeholder_required_var_fails(self):
        self.assertFails("inv_missing_var.yml", "probe_a_value")

    def test_preflight_still_rejects_missing_var_with_role_tag(self):
        result = run(SITE, FIXTURES / "inv_missing_var.yml", "--tags", "probe_a")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("probe_a_value", out)
        self.assertNotIn("PROBE-", out)

    def test_missing_required_var_names_only_the_variable(self):
        result = run(SITE, FIXTURES / "inv_no_marker.yml")
        self.assertNotIn("probe_a_value: x", result.stdout + result.stderr)


@unittest.skipUnless(HAVE_ANSIBLE, "ansible-playbook nao instalado")
class OptIn(unittest.TestCase):
    def test_only_declared_feature_runs(self):
        result = run(SITE, FIXTURES / "inv_probe.yml")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("PROBE-A-RAN", out)
        self.assertNotIn("PROBE-B-RAN", out)

    def test_syntax_check(self):
        for playbook in (SITE, SITE.with_name("nas.yml")):
            with self.subTest(playbook.name):
                result = run(playbook, FIXTURES / "inv_ok.yml", "--syntax-check")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_list_tasks_of_declared_feature_only(self):
        features = yaml.safe_load((FIXTURES / "inv_ok.yml").read_text())["all"]["hosts"]["vps"]["redemoinho_features"]
        self.assertEqual(features, ["firewall"])
        wanted = task_names("firewall", ("firewall",))
        self.assertTrue(wanted, "o firewall tem tarefas")
        for other in FEATURE_ROLES:
            if other == "firewall":
                continue
            self.assertFalse(task_names(other, (other,)) & wanted, f"{other}: tarefa repetida no firewall")
        # O playbook so inclui o role declarado: o despachante e dinamico e nao lista role algum.
        listing = list_tasks(SITE, FIXTURES / "inv_ok.yml", "--tags", "firewall")
        for other in FEATURE_ROLES:
            if other == "firewall":
                continue
            for name in task_names(other, (other,)):
                self.assertNotIn(name, listing)

    def test_dangerous_actions_never_run_without_their_tag(self):
        for role in DANGEROUS:
            self.assertEqual(task_names(role), set(), f"{role}: tarefa sem a tag explicita")
            self.assertTrue(task_names(role, (role,)), f"{role}: tag propria nao lista tarefas")


class Structure(unittest.TestCase):
    """Estatico: roda mesmo sem ansible instalado."""

    def test_no_internal_vars_dictionary(self):
        """O ansible-core 2.24 remove o dicionario interno `vars`; o preflight inteiro dependia dele."""
        used = [str(path) for path in sorted(ANSIBLE.rglob("*.yml"))
                if re.search(r"(?<![\w.])vars\[|\bin vars\b", path.read_text(encoding="utf-8"))]
        self.assertEqual(used, [], "use lookup('ansible.builtin.vars', nome, default='')")

    def test_every_role_declares_its_required_vars_the_same_way(self):
        for role in sorted(p for p in ROLES.iterdir() if p.is_dir() and p.name != "preflight"):
            task = yaml.safe_load((role / "tasks" / "required.yml").read_text(encoding="utf-8"))[0]
            include = task["ansible.builtin.include_role"]
            self.assertEqual((include["name"], include["tasks_from"]), ("preflight", "check_required.yml"), role.name)
            self.assertIn(f"{role.name}_required_vars", task["vars"]["preflight_required"], role.name)

    def test_site_has_no_roles_key_and_loops_over_features(self):
        plays = yaml.safe_load(SITE.read_text(encoding="utf-8"))
        text = SITE.read_text(encoding="utf-8")
        for play in plays:
            self.assertNotIn("roles", play)
        self.assertNotIn("import_role", text.replace("tasks_from", ""))
        self.assertIn("loop: \"{{ redemoinho_features }}\"", text)
        preflight = [p for p in plays if p["name"] == "Preflight"][0]
        self.assertEqual(preflight["hosts"], "all")
        self.assertFalse(preflight["gather_facts"])

    def test_cfg_has_no_inventory_and_no_become(self):
        text = (ANSIBLE / "ansible.cfg").read_text(encoding="utf-8")
        lines = [ln.split("=")[0].strip() for ln in text.splitlines() if "=" in ln and not ln.lstrip().startswith("#")]
        self.assertNotIn("inventory", lines)
        self.assertIn("become = False", text)

    def test_roles_default_to_disabled_with_required_vars(self):
        for role in FEATURE_ROLES:
            data = yaml.safe_load((ROLES / role / "defaults" / "main.yml").read_text(encoding="utf-8"))
            self.assertIs(data[f"{role}_enabled"], False, role)
            self.assertIsInstance(data[f"{role}_required_vars"], list, role)
            self.assertTrue((ROLES / role / "tasks" / "required.yml").is_file(), role)
            main = yaml.safe_load((ROLES / role / "tasks" / "main.yml").read_text(encoding="utf-8"))
            self.assertEqual(len(main), 1, f"{role}: main.yml e um bloco unico guardado")
            self.assertIn(f"{role}_enabled", main[0]["when"], role)

    def test_firewall_has_no_never(self):
        main = yaml.safe_load((ROLES / "firewall" / "tasks" / "main.yml").read_text(encoding="utf-8"))
        self.assertNotIn("never", main[0]["tags"])

    def test_dangerous_roles_carry_never(self):
        for role in DANGEROUS:
            main = yaml.safe_load((ROLES / role / "tasks" / "main.yml").read_text(encoding="utf-8"))
            self.assertIn("never", main[0]["tags"], role)

    def test_secret_tasks_use_no_log(self):
        for path in (ROLES / "secrets" / "tasks" / "main.yml", ROLES / "tailnet" / "tasks" / "main.yml"):
            text = path.read_text(encoding="utf-8")
            self.assertIn("no_log: true", text)
        tasks = json.dumps(yaml.safe_load((ROLES / "secrets" / "tasks" / "main.yml").read_text(encoding="utf-8")))
        self.assertIn("community.sops.sops", tasks)

    def test_no_literal_ip_or_instance_value_in_public_roles(self):
        # Generic guard: no value of any instance lives in the public roles. Real names,
        # domains and addresses are variables; a literal IPv4 outside the documentation and
        # loopback ranges is a leak.
        ipv4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
        allowed = ("127.", "0.0.0.0", "192.0.2.", "198.51.100.", "203.0.113.", "10.0.0.",
                   "9.9.9.", "149.112.112.112", "100.64.")
        for path in (ANSIBLE / "roles").rglob("*"):
            if "tests" in path.parts:
                continue
            if path.is_file() and path.suffix in {".yml", ".yaml", ".cfg"} and path != Path(__file__):
                for match in ipv4.finditer(path.read_text(encoding="utf-8")):
                    self.assertTrue(match.group(0).startswith(allowed), f"{path}: literal IPv4")

if __name__ == "__main__":
    unittest.main()
