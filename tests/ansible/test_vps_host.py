"""Role border_server_host: estrutura estatica e, com ansible instalado, syntax-check, lista de tarefas por tag
e preflight reprovando variavel faltante. Nada conecta em maquina."""

from __future__ import annotations

import subprocess
import unittest

import yaml

import test_ansible as base

ROLE = base.ROLES / "border_server_host"
TAGS = ("border_server_config", "border_server_derived", "border_server_oidc_guard", "border_server_beszel", "border_server_watch", "border_server_backup")


def _load(name: str):
    return yaml.safe_load((ROLE / "tasks" / name).read_text(encoding="utf-8"))


def _all_tasks_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROLE / "tasks").glob("*.yml")))


class Structure(unittest.TestCase):
    def test_disabled_by_default_with_required_vars(self):
        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIs(data["border_server_host_enabled"], False)
        self.assertIn("border_server_host_backup_pubkey", data["border_server_host_backup_required_vars"])
        for name in data["border_server_host_required_vars"]:
            self.assertIn(name, data)
            self.assertEqual(data[name] if name not in ("border_server_host_vpn_root", "border_server_host_secrets_root") else "", "")

    def test_single_guarded_block_without_never(self):
        main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(main), 1)
        self.assertIn("border_server_host_enabled", main[0]["when"])
        self.assertTrue(main[0]["become"])
        self.assertNotIn("never", main[0]["tags"], "firewall e sshd nao sao deste role")

    def test_secret_tasks_use_no_log_and_no_real_values(self):
        text = _all_tasks_text()
        # Segredo, digest, Beszel e topico do vigia (o Authelia e o Redis sairam da VPS, arch-328).
        self.assertGreaterEqual(text.count("no_log: true"), 4)
        self.assertIn("community.sops.sops", text)
        self.assertNotIn("ansible-vault", text)

    def test_validates_sudoers_before_install(self):
        text = _all_tasks_text()
        self.assertEqual(text.count("validate: visudo -cf %s"), 2)

    def test_backup_sudoers_and_forced_command_are_the_same_command(self):
        """Diferiu um argumento, o `sudo -n` pede senha e o backup da VPS para."""
        import jinja2

        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        values = {**data, "border_server_host_admin_user": "admin", "border_server_host_backup_from": "192.0.2.5",
                  "border_server_host_backup_pubkey": "ssh-ed25519 AAAA nas"}
        env = jinja2.Environment(undefined=jinja2.StrictUndefined)
        command = values["border_server_host_backup_command"] = env.from_string(
            data["border_server_host_backup_command"]).render(values)
        self.assertEqual(command, "/usr/bin/python3 -I /srv/infra/backup/backup-vps-remote.py "
                                  "--vpn-root /srv/vpn --secrets /etc/infra/secrets")
        sudoers = env.from_string((ROLE / "templates" / "sudoers-backup.j2").read_text(encoding="utf-8")).render(values)
        self.assertEqual(sudoers.splitlines()[-1], f"admin ALL=(root) NOPASSWD: {command}")
        key = next(t["ansible.builtin.lineinfile"] for t in _load("backup.yml") if "ansible.builtin.lineinfile" in t)
        line = env.from_string(key["line"]).render(values)
        self.assertEqual(line, f'command="sudo -n {command}",from="192.0.2.5",restrict ssh-ed25519 AAAA nas')
        self.assertRegex(line, env.from_string(key["regexp"]).render(values))

    def test_static_tls_is_refused_outside_the_test_domain(self):
        """Freio do ponto de troca do TLS: producao (padrao dns01) nunca usa `static`."""
        import jinja2

        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(data["border_server_host_caddy_tls"], "dns01")
        tasks = _load("caddy.yml")
        guard = next(t for t in tasks if t["name"] == "Modo de TLS conhecido")
        known, brake = guard["ansible.builtin.assert"]["that"]
        env = jinja2.Environment()
        self.assertFalse(env.compile_expression(known)(border_server_host_caddy_tls="acme"))
        allowed = env.compile_expression(brake)
        self.assertTrue(allowed(border_server_host_caddy_tls="static", border_server_domain="lab.test"))
        self.assertTrue(allowed(border_server_host_caddy_tls="dns01", border_server_domain="example.com"))
        for domain in ("example.com", "lab.test.example.com", ""):
            self.assertFalse(allowed(border_server_host_caddy_tls="static", border_server_domain=domain), domain)
        self.assertFalse(allowed(border_server_host_caddy_tls="static"))

    def test_the_vps_keeps_only_the_headscale_secret(self):
        """sec-208: o unico segredo OIDC que nasce na VPS e o do Headscale; o digest fica ao lado dele."""
        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(data["border_server_host_oidc_pairs"], [
            {"src": "headscale/headscale_oidc_client_secret", "dst": "headscale/headscale_oidc_client_secret_digest"}])
        self.assertNotIn("vps_host_redis_raw", data)

    def test_sso_purge_runs_only_when_asked_and_after_the_relay_answers(self):
        """arch-328: apagar o SSO antigo e irreversivel: tag `never` e o health do auth. antes de apagar."""
        block = _load("main.yml")[0]["block"]
        purge = next(t for t in block if "border_server_sso_purge" in t.get("tags", []))
        self.assertIn("never", purge["tags"])
        tasks = _load(purge["ansible.builtin.import_tasks"])
        names = [t["name"] for t in tasks]
        delete = next(i for i, t in enumerate(tasks) if t.get("ansible.builtin.file", {}).get("state") == "absent")
        health = next(i for i, t in enumerate(tasks) if "ansible.builtin.uri" in t)
        guard = next(i for i, t in enumerate(tasks) if "ansible.builtin.assert" in t)
        self.assertLess(health, guard, names)
        self.assertLess(guard, delete, names)
        self.assertIn("/api/health", tasks[health]["ansible.builtin.uri"]["url"])

    def test_every_component_file_is_imported_once(self):
        """Componente esquecido fora do main.yml nao rodaria e ninguem avisaria."""
        imported = [t["ansible.builtin.import_tasks"] for t in _load("main.yml")[0]["block"]]
        files = {p.name for p in (ROLE / "tasks").glob("*.yml")} - {"main.yml", "required.yml"}
        self.assertEqual(sorted(imported), sorted(files))

    def test_every_tag_is_used(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        for tag in TAGS:
            self.assertIn(f"tags: [{tag}]", text)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class Playbook(unittest.TestCase):
    inv = base.FIXTURES / "inv_vps_host.yml"

    def test_syntax_check(self):
        result = base.run(base.SITE, self.inv, "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_each_tag_lists_its_tasks_only(self):
        seen = {}
        for tag in TAGS:
            seen[tag] = base.task_names("border_server_host", (tag,))
            self.assertTrue(seen[tag], tag)
        for a in TAGS:
            for b in TAGS:
                if a < b:
                    self.assertFalse(seen[a] & seen[b], f"{a}/{b}: tarefa repetida")

    def test_missing_required_var_fails_preflight_without_value(self):
        text = self.inv.read_text(encoding="utf-8").replace("border_server_host_backup_pubkey: ssh-ed25519 AAAAexample nas-backup", "border_server_host_backup_pubkey: CHANGEME")
        with base.tempfile.TemporaryDirectory() as tmp:
            inv = base.Path(tmp) / "inv.yml"
            inv.write_text(text, encoding="utf-8")
            result = base.run(base.SITE, inv)
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("border_server_host_backup_pubkey", out)


class SshLock(unittest.TestCase):
    """Trava de acesso: armar -> trocar -> confirmar -> desarmar, com volta ao estado guardado.
    Estatico e `--list-tasks`; nada conecta em maquina e nada e aplicado."""

    main = yaml.safe_load((base.ROLES / "ssh_lock" / "tasks" / "main.yml").read_text(encoding="utf-8"))
    tasks = main[0]["block"]
    inv = base.FIXTURES / "inv_ssh_lock.yml"

    def _ordered_names(self):
        """Nomes das tarefas do role na ordem de `--list-tasks` (playbook estatico de teste)."""
        with base.tempfile.TemporaryDirectory() as tmp:
            play = base.Path(tmp) / "one.yml"
            play.write_text(
                yaml.safe_dump([{"hosts": "all", "gather_facts": False,
                                 "tasks": [{"ansible.builtin.import_role": {"name": "ssh_lock"}}]}]),
                encoding="utf-8",
            )
            out = base.list_tasks(play, self.inv, "--tags", "ssh_lock")
        names = []
        for line in out.splitlines():
            line = line.strip()
            if "TAGS:" in line and not line.startswith("play #") and line != "tasks:":
                names.append(line.split("\tTAGS:")[0].strip().split(" : ", 1)[-1])
        return names

    def _find(self, tasks, name):
        for index, task in enumerate(tasks):
            if task.get("name") == name:
                return index, task
        self.fail(f"tarefa nao achada: {name}")

    def test_defaults_require_recovery_path_without_default_value(self):
        data = yaml.safe_load((base.ROLES / "ssh_lock" / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIn("border_server_recovery_path", data["ssh_lock_required_vars"])
        self.assertNotIn("border_server_recovery_path", data, "o valor vem da instancia, nunca do role")
        self.assertIs(data["ssh_lock_enabled"], False)

    def test_change_block_only_runs_out_of_check_mode(self):
        _, guarded = self._find(self.tasks, "Troca guardada por reversor (--check so mostra o plano)")
        self.assertEqual(guarded["when"], "not ansible_check_mode")
        _, change = self._find(guarded["block"], "Troca, com o reversor armado")
        self.assertNotIn("when", change)

    def test_probes_are_read_only_and_run_in_check_mode(self):
        for name in ("Estado na tailnet", "IP da tailnet"):
            _, task = self._find(self.tasks, name)
            self.assertIs(task.get("check_mode"), False, name)

    def test_order_arm_change_confirm_disarm(self):
        guarded = self._find(self.tasks, "Troca guardada por reversor (--check so mostra o plano)")[1]["block"]
        names = [t.get("name", "") for t in guarded]
        order = [
            "Estado anterior guardado, regra da 22",
            "Script que volta ao estado anterior",
            "Reversor armado ANTES de trocar",
            "Troca, com o reversor armado",
        ]
        positions = [names.index(n) for n in order]
        self.assertEqual(positions, sorted(positions), order)
        _, change = self._find(guarded, "Troca, com o reversor armado")
        inner = [t.get("name", "") for t in change["block"]]
        self.assertLess(inner.index("Regras carregadas"), inner.index("Acesso confirmado por conexao nova"))
        self.assertLess(inner.index("Acesso confirmado por conexao nova"), inner.index("Reversor cancelado (acesso confirmado)"))
        self.assertEqual(inner[-1], "Reversor cancelado (acesso confirmado)")
        # A confirmacao e por conexao nova: reset antes do wait_for_connection.
        self.assertLess(inner.index("Fecha a conexao reaproveitada (ControlMaster)"), inner.index("Acesso confirmado por conexao nova"))
        self.assertIn("ansible.builtin.wait_for_connection", change["block"][inner.index("Acesso confirmado por conexao nova")])

    def test_rescue_restarts_revert_service_and_stops_timer(self):
        _, change = self._find(self._find(self.tasks, "Troca guardada por reversor (--check so mostra o plano)")[1]["block"], "Troca, com o reversor armado")
        rescue = [t.get("name", "") for t in change["rescue"]]
        self.assertIn("Desfaz agora, pelo servico do reversor", rescue)
        self.assertLess(rescue.index("Desfaz agora, pelo servico do reversor"), rescue.index("Reversor do timer desarmado (o servico ja roda)"))

    def test_revert_script_renders_and_passes_sh_syntax(self):
        from jinja2 import Environment, StrictUndefined

        guarded = self._find(self.tasks, "Troca guardada por reversor (--check so mostra o plano)")[1]["block"]
        script_task = self._find(guarded, "Script que volta ao estado anterior")[1]
        template = script_task["ansible.builtin.copy"]["content"]
        defaults = yaml.safe_load((base.ROLES / "ssh_lock" / "defaults" / "main.yml").read_text(encoding="utf-8"))
        rendered = {}
        for label, (dropin, active, enabled) in {
            "com drop-in e socket ativo": ({"stat": {"exists": True}}, "active", "enabled"),
            "sem drop-in e socket inativo": ({"stat": {"exists": False}}, "inactive", "disabled"),
        }.items():
            env = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
            text = env.from_string(template).render(
                **{k: v for k, v in defaults.items()},
                ssh_lock_dropin_before=dropin,
                ssh_lock_socket_active={"stdout": active},
                ssh_lock_socket_enabled={"stdout": enabled},
            )
            rendered[label] = text
            with base.tempfile.TemporaryDirectory() as tmp:
                path = base.Path(tmp) / "revert.sh"
                path.write_text(text, encoding="utf-8")
                check = subprocess.run(["sh", "-n", str(path)], capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, f"{label}: {check.stderr}")
            lines = text.splitlines()
            self.assertIn("set -eu", lines)
            # Primeiro restaura a regra da 22, depois recarrega as regras, depois o sshd.
            self.assertLess(text.index("ssh.nft"), text.index("nft -f"))
            self.assertLess(text.index("nft -f"), text.index("systemctl"))
            self.assertNotIn("{{", text)
            self.assertNotIn("{%", text)
        self.assertIn("rm -f", rendered["sem drop-in e socket inativo"])
        self.assertNotIn("rm -f", rendered["com drop-in e socket ativo"])
        self.assertIn('systemctl start "ssh.socket"', rendered["com drop-in e socket ativo"])
        self.assertNotIn('systemctl start "ssh.socket"', rendered["sem drop-in e socket inativo"])
        self.assertIn('systemctl restart "ssh"', rendered["sem drop-in e socket inativo"])

    def test_arm_uses_systemd_run_on_active_with_configured_secs(self):
        _, change_group = self._find(self.tasks, "Troca guardada por reversor (--check so mostra o plano)")
        _, arm = self._find(change_group["block"], "Reversor armado ANTES de trocar")
        argv = arm["ansible.builtin.command"]["argv"]
        self.assertEqual(argv[0], "systemd-run")
        self.assertIn("--on-active={{ ssh_lock_revert_secs }}", argv)
        self.assertEqual(argv[-1], "{{ ssh_lock_state_dir }}/revert.sh")

    @unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
    def test_syntax_and_list_tasks_follow_the_order(self):
        result = base.run(base.SITE, self.inv, "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        names = self._ordered_names()
        arm = names.index("Reversor armado ANTES de trocar")
        change = names.index("Regra da 22 so pela interface da tailnet")
        confirm = names.index("Acesso confirmado por conexao nova")
        disarm = names.index("Reversor cancelado (acesso confirmado)")
        self.assertLess(arm, change)
        self.assertLess(change, confirm)
        self.assertLess(confirm, disarm)

    @unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
    def test_missing_or_placeholder_recovery_path_fails_preflight_without_value(self):
        text = self.inv.read_text(encoding="utf-8")
        cases = {
            "ausente": "\n".join(l for l in text.splitlines() if "border_server_recovery_path" not in l) + "\n",
            "CHANGEME": text.replace("console do provedor, testado em 01/01/2026 (valor de teste)", "CHANGEME"),
        }
        for label, body in cases.items():
            with self.subTest(label), base.tempfile.TemporaryDirectory() as tmp:
                inv = base.Path(tmp) / "inv.yml"
                inv.write_text(body, encoding="utf-8")
                result = base.run(base.SITE, inv)
            out = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, out)
            self.assertIn("border_server_recovery_path", out)
            self.assertNotIn("valor de teste", out)


def _pbkdf2_matches(digest: str, secret: bytes) -> bool:
    """Confere um digest `$pbkdf2-sha512$<iter>$<salt>$<hash>` (ab64 do Authelia) contra o segredo."""
    import base64
    import hashlib

    _, scheme, iters, salt, value = digest.strip().split("$")
    assert scheme == "pbkdf2-sha512", digest
    ab64 = lambda s: base64.b64decode(s.replace(".", "+") + "=" * (-len(s) % 4))
    return hashlib.pbkdf2_hmac("sha512", secret, ab64(salt), int(iters)) == ab64(value)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class DerivedApply(unittest.TestCase):
    """sec-208: o segredo OIDC do Headscale nasce na VPS (so se faltar, sem cofre) e o digest deriva dele.
    Roda de verdade o bloco border_server_derived, local, sem root, numa pasta temporaria."""

    PAIRS = [{"src": "headscale/headscale_oidc_client_secret",
              "dst": "headscale/headscale_oidc_client_secret_digest"},
             {"src": "outro/outro_oidc_client_secret", "dst": "outro/outro_oidc_client_secret_digest"}]

    def setUp(self) -> None:
        self._tmp = base.tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = base.Path(self._tmp.name)
        self.root = self.tmp / "secrets"
        self.playbook = self.tmp / "pb.yml"
        self.playbook.write_text(yaml.safe_dump([{
            "hosts": "localhost", "connection": "local", "gather_facts": False,
            "tasks": [{"ansible.builtin.import_role": {"name": "border_server_host"}}]}]))
        self.inv = self.tmp / "inv.yml"
        self.inv.write_text(yaml.safe_dump({"all": {"hosts": {"localhost": {
            "ansible_connection": "local", "ansible_python_interpreter": base.sys.executable}}}}))
        self.vars = self.tmp / "vars.json"
        self.vars.write_text(base.json.dumps({
            "border_server_host_enabled": True, "ansible_become": False, "border_server_host_secrets_root": str(self.root),
            "border_server_host_oidc_pairs": self.PAIRS}))

    def apply(self, *extra: str) -> subprocess.CompletedProcess:
        result = base.run(self.playbook, self.inv, "--tags", "border_server_derived", "-e", f"@{self.vars}", *extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_generated_once_digest_matches_and_a_lost_secret_is_regenerated(self):
        first = self.apply()
        secrets = {}
        for pair in self.PAIRS:
            src = self.root / pair["src"]
            secrets[pair["src"]] = src.read_bytes()
            self.assertRegex(secrets[pair["src"]].decode(), r"^[0-9a-f]{64}$", "hex sem newline")
            self.assertEqual(src.stat().st_mode & 0o777, 0o600)
            self.assertEqual(src.parent.stat().st_mode & 0o777, 0o700)
            digest = (self.root / pair["dst"]).read_text()
            self.assertTrue(_pbkdf2_matches(digest, secrets[pair["src"]]), pair["dst"])
            self.assertNotIn(secrets[pair["src"]].decode(), first.stdout + first.stderr)
        self.assertNotEqual(*secrets.values())

        # Repetir nao regera nada.
        again = self.apply()
        self.assertRegex(again.stdout, r"localhost\s*:.*changed=0")
        for pair in self.PAIRS:
            self.assertEqual((self.root / pair["src"]).read_bytes(), secrets[pair["src"]])

        # Perdeu um segredo: o deploy regera e refaz o digest dele; o outro fica.
        lost = self.PAIRS[1]
        (self.root / lost["src"]).unlink()
        self.apply()
        new = (self.root / lost["src"]).read_bytes()
        self.assertNotEqual(new, secrets[lost["src"]])
        digest = (self.root / lost["dst"]).read_text()
        self.assertTrue(_pbkdf2_matches(digest, new))
        self.assertFalse(_pbkdf2_matches(digest, secrets[lost["src"]]))
        kept = self.PAIRS[0]
        self.assertEqual((self.root / kept["src"]).read_bytes(), secrets[kept["src"]])

    def test_check_mode_generates_nothing(self):
        self.apply("--check")
        self.assertFalse((self.root / self.PAIRS[0]["src"]).exists())


if __name__ == "__main__":
    unittest.main()
