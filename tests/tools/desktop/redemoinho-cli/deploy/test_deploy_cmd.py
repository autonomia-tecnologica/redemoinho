"""`redemoinho deploy` (deploy/redemoinho_deploy): ansible-playbook, ssh-add e git falsos; nada de rede.

Cada binário falso anexa uma linha a `calls`, então o teste prova o que vai em argv e no ambiente. O
Ansible real nunca roda aqui, e o deploy não chama git: o servidor recebe artefato, nunca clone.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli"
REDEMOINHO = ROOT / "redemoinho"
EXTENSION = ROOT / "deploy"

# Fake house values: the VPS extra-vars are rendered from this conf, never from host_vars.
HOUSE_CONF = """\
values:
  DOMAIN: example.test
  VPS: 198.51.100.10
  BORDER_SERVER_TAILNET_IP: 198.51.100.11
  VPS_PUBLIC_IP: 198.51.100.12
  TAILNET_IP_PC: 198.51.100.13
  TAILNET_IP_NAS: 198.51.100.14
  DNS_PROVIDER: exemplo
  DNS_MODULE_VERSION: v1.2.3
  DNS_TOKEN_VAULT_KEY: chave_de_teste
  BORDER_SERVER_ADMIN_USERS: [alice]
  BORDER_SERVER_GUEST_USERS: [bob, carol]
  BORDER_SERVER_SUITE_APPS:
    - name: demo
      label: Demo
      description: App de teste
      groups: [admins]
  SERVICES_ENABLED: [radicale, lute]
"""

GIT = """#!/usr/bin/env bash
# O deploy não pode chamar git no caminho do servidor: o fake registra e falha alto.
echo "git $*" >> "$LOG/calls"
exit 99
"""
ANSIBLE = """#!/usr/bin/env bash
echo "ansible-playbook" >> "$LOG/calls"
printf '%s\\n' "$@" > "$LOG/ansible_argv"
pwd > "$LOG/ansible_cwd"
env | grep -E '^ANSIBLE_' | sort > "$LOG/ansible_env"
env | cut -d= -f1 | sort > "$LOG/env_names"
# Capture the extra-vars file before the CLI removes it (it only exists during the run).
prev=""
for arg in "$@"; do
  if [ "$prev" = "-e" ]; then
    case "$arg" in
      @*)
        file="${arg#@}"
        cp "$file" "$LOG/extra_vars"
        stat -c %a "$file" > "$LOG/extra_vars_mode"
        printf '%s' "$file" > "$LOG/extra_vars_path"
        ;;
    esac
  fi
  prev="$arg"
done
# O plano do NAS é um arquivo temporário que a CLI remove depois; copia antes.
if [ -f "$LOG/extra_vars" ]; then
  plan=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("local_server_manifest_file",""))' "$LOG/extra_vars" 2>/dev/null || true)
  if [ -n "$plan" ] && [ -f "$plan" ]; then cp "$plan" "$LOG/nas_manifest"; fi
fi
exit "${FAKE_ANSIBLE_RC:-0}"
"""
SSH_ADD = """#!/usr/bin/env bash
echo "ssh-add" >> "$LOG/calls"
exit "${FAKE_AGENT_RC:-0}"
"""


class DeployCommandTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name).resolve()
        self.checkout = tmp / "checkout"
        self.log = tmp / "log"
        self.bin = tmp / "bin"
        for folder in (self.log, self.bin):
            folder.mkdir()
        # NAS and VPS: public playbooks, the instance supplies only the inventory.
        (self.checkout / "ansible/playbooks").mkdir(parents=True)
        (self.checkout / "ansible/playbooks/site.yml").write_text("- hosts: all\n")
        (self.checkout / "ansible/playbooks/nas.yml").write_text("- hosts: all\n")
        (self.checkout / "ansible/ansible.cfg").write_text("[defaults]\n")
        (self.checkout / "instance/ansible/inventory").mkdir(parents=True)
        (self.checkout / "instance/ansible/inventory/hosts.yml").write_text("all: {}\n")
        (self.checkout / "instance/redemoinho.yaml").write_text(HOUSE_CONF)
        # Desktop still uses the instance host folder (legacy layout).
        (self.checkout / "instance/hosts/desktop/ansible/inventory").mkdir(parents=True)
        (self.checkout / "instance/hosts/desktop/ansible/inventory/hosts.yml").write_text("all: {}\n")
        self.install_fakes(ansible=True)
        self.config = tmp / "config.yaml"
        self.config.write_text("manage: false\n")
        self.env = dict(os.environ, HOME=str(tmp), REDEMOINHO_ROOT=str(self.checkout),
                        AT_WS_CONFIG=str(self.config), NO_COLOR="1", LOG=str(self.log),
                        PATH=f"{self.bin}:{os.environ['PATH']}")
        # A login open on this machine (`auth login`) must not change what a test sees.
        self.env["XDG_RUNTIME_DIR"] = str(tmp / "run")
        self.env.pop("ANSIBLE_SSH_ARGS", None)
        self.env.pop("ANSIBLE_CONFIG", None)

    def install_fakes(self, ansible):
        fakes = {"git": GIT, "ssh-add": SSH_ADD, **({"ansible-playbook": ANSIBLE} if ansible else {})}
        for name, body in fakes.items():
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)

    def deploy(self, *args, **extra):
        env = dict(self.env, **extra)
        return subprocess.run([sys.executable, str(REDEMOINHO), "deploy", *args], env=env,
                              capture_output=True, text=True, check=False, timeout=60)

    def calls(self):
        path = self.log / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def ansible_argv(self):
        return (self.log / "ansible_argv").read_text().splitlines()

    def extra_vars(self):
        return json.loads((self.log / "extra_vars").read_text())

    def with_extension(self):
        """Cria a extensão de fixture e a declara no `redemoinho.yaml` da instância."""
        conf = self.checkout / "instance/redemoinho.yaml"
        conf.write_text(HOUSE_CONF + "extensions:\n  - path: extras/media\n    targets: [nas]\n",
                        encoding="utf-8")
        media = self.checkout / "extras/media"
        (media / "deploy").mkdir(parents=True)
        (media / "services.yaml").write_text("services: []\n", encoding="utf-8")
        (media / "icons").mkdir()
        (media / "icons" / "jellyfin.svg").write_text("<svg/>\n", encoding="utf-8")
        (media / "deploy/nas.yaml").write_text(
            "units:\n"
            "  - name: media-watch.service\n"
            "    repo: extras\n"
            "    source: media/watch.service\n"
            "    dest: /etc/systemd/system/media-watch.service\n"
            "stacks:\n"
            "  - name: media\n"
            "    repo: extras\n"
            "    file: media/compose.yaml\n"
            "    project: media\n",
            encoding="utf-8",
        )
        manifest = self.checkout / "instance/hosts/nas/deploy.yaml"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(
            "version: 1\n"
            "ssh: nas\n"
            "repos:\n"
            "  - name: extras\n"
            "    local: extras\n"
            "    path: /srv/redemoinho-extras\n"
            "stacks:\n"
            "  - name: core\n"
            "    repo: extras\n"
            "    file: core/compose.yaml\n"
            "    project: core\n",
            encoding="utf-8",
        )
        return manifest

    # --- uso --------------------------------------------------------------------------------
    def test_help(self):
        result = self.deploy("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("redemoinho deploy", "--check", "--tags", "--login-user",
                     "--ask-become-pass", "nas, vps ou desktop"):
            self.assertIn(text, result.stdout)

    def test_no_host_shows_the_help_from_the_manifest_and_runs_nothing(self):
        result = self.deploy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("redemoinho deploy", result.stdout)
        self.assertNotIn("ansible-playbook", self.calls())

    def test_host_help_lists_its_arguments_and_runs_nothing(self):
        result = self.deploy("nas", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--login-user", result.stdout)
        self.assertNotIn("ansible-playbook", self.calls())

    def test_two_hosts_is_a_usage_error(self):
        self.assertEqual(self.deploy("nas", "vps").returncode, 2)

    def test_unknown_option_is_a_usage_error(self):
        self.assertEqual(self.deploy("nas", "--nope").returncode, 2)

    def test_tags_without_value_is_a_usage_error(self):
        self.assertEqual(self.deploy("nas", "--tags").returncode, 2)

    def test_login_user_without_value_is_a_usage_error(self):
        self.assertEqual(self.deploy("nas", "--login-user").returncode, 2)

    def test_login_user_reaches_ansible_as_extra_var(self):
        result = self.deploy("desktop", "--login-user", "conta-antiga")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.ansible_argv()
        self.assertEqual(argv[argv.index("-e") + 1], "ansible_user=conta-antiga")

    def test_without_login_user_ansible_has_no_ansible_user_override(self):
        result = self.deploy("desktop")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("ansible_user=admin", " ".join(self.ansible_argv()))

    def test_unknown_host_lists_the_known_ones_and_runs_nothing(self):
        result = self.deploy("mainframe")
        self.assertEqual(result.returncode, 2)
        for host in ("nas", "vps", "desktop"):
            self.assertIn(host, result.stderr)
        self.assertEqual(self.calls(), [])

    # --- pré-condições ----------------------------------------------------------------------
    def test_missing_playbook_names_the_path(self):
        (self.checkout / "ansible/playbooks/nas.yml").unlink()
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 1)
        self.assertIn("playbooks/nas.yml", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_ansible_says_how_to_install_it(self):
        (self.bin / "ansible-playbook").unlink()
        result = self.deploy("nas", PATH=str(self.bin))  # só os falsos: nenhum ansible no PATH
        self.assertEqual(result.returncode, 1)
        self.assertIn("ansible-core", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_remote_host_without_agent_key_stops_before_the_playbook(self):
        result = self.deploy("nas", FAKE_AGENT_RC="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ssh-add", result.stderr)
        self.assertEqual(self.calls(), ["ssh-add"])

    def test_local_host_does_not_need_the_agent(self):
        result = self.deploy("desktop", FAKE_AGENT_RC="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("ssh-add", self.calls())

    def test_desktop_uses_the_core_playbook_and_the_instance_inventory(self):
        result = self.deploy("desktop")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.ansible_argv()
        self.assertEqual(argv[argv.index("-i") + 1],
                         str(self.checkout / "instance/hosts/desktop/ansible/inventory"))
        self.assertIn(str(self.checkout / "ansible/playbooks/site.yml"), argv)
        self.assertIn("--ask-become-pass", argv)
        self.assertEqual((self.log / "ansible_cwd").read_text().strip(), str(self.checkout / "ansible"))

    def test_desktop_check_and_tags_reach_ansible(self):
        result = self.deploy("desktop", "--check", "--tags", "zshrc")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.ansible_argv()
        self.assertIn("--check", argv)
        self.assertEqual(argv[argv.index("--tags") + 1], "zshrc")
        self.assertEqual(self.calls(), ["ansible-playbook"])

    def test_desktop_missing_inventory_names_the_path(self):
        (self.checkout / "instance/hosts/desktop/ansible/inventory/hosts.yml").unlink()
        (self.checkout / "instance/hosts/desktop/ansible/inventory").rmdir()
        result = self.deploy("desktop")
        self.assertEqual(result.returncode, 1)
        self.assertIn("hosts/desktop/ansible/inventory", result.stderr)

    # --- aplicar ----------------------------------------------------------------------------
    def test_apply_argv_has_inventory_playbook_and_become_prompt(self):
        self.deploy("nas")
        argv = self.ansible_argv()
        self.assertEqual(argv[:4], ["-i", str(self.checkout / "instance/ansible/inventory"),
                                    str(self.checkout / "ansible/playbooks/nas.yml"), "--ask-become-pass"])
        self.assertEqual(argv[argv.index("--limit") + 1], "nas")
        self.assertNotIn("--check", argv)

    def test_no_ask_become_pass_removes_the_prompt(self):
        result = self.deploy("nas", "--no-ask-become-pass")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("--ask-become-pass", self.ansible_argv())
        self.assertNotIn("-K", self.ansible_argv())

    def test_ask_become_pass_short_alias_is_accepted(self):
        result = self.deploy("nas", "-K")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--ask-become-pass", self.ansible_argv())
        self.assertEqual(self.ansible_argv().count("--ask-become-pass"), 1)

    def test_playbook_runs_inside_its_ansible_folder(self):
        self.deploy("nas")
        cwd = (self.log / "ansible_cwd").read_text().strip()
        self.assertEqual(cwd, str(self.checkout / "ansible"))

    def test_ssh_connection_is_reused(self):
        self.deploy("nas")
        env = (self.log / "ansible_env").read_text()
        self.assertIn("ControlMaster=auto", env)
        self.assertIn("ControlPersist", env)

    def test_public_ansible_cfg_is_used(self):
        cfg = self.checkout / "ansible/ansible.cfg"
        self.deploy("nas")
        self.assertIn(f"ANSIBLE_CONFIG={cfg}", (self.log / "ansible_env").read_text())

    def test_missing_inventory_names_the_instance_path(self):
        (self.checkout / "instance/ansible/inventory/hosts.yml").unlink()
        (self.checkout / "instance/ansible/inventory").rmdir()
        result = self.deploy("vps")
        self.assertEqual(result.returncode, 1)
        self.assertIn("instance/ansible/inventory", result.stderr)

    def test_sudo_password_never_goes_through_argv_or_environment(self):
        self.deploy("nas")
        self.assertIn("--ask-become-pass", self.ansible_argv())
        names = (self.log / "env_names").read_text().upper()
        self.assertNotIn("BECOME_PASS", names)
        self.assertNotIn("SUDO_PASS", names)

    def test_tags_are_forwarded(self):
        self.deploy("nas", "--tags", "nut,firewall")
        argv = self.ansible_argv()
        self.assertEqual(argv[argv.index("--tags") + 1], "nut,firewall")

    def test_ansible_exit_code_is_the_commands(self):
        self.assertEqual(self.deploy("nas", FAKE_ANSIBLE_RC="4").returncode, 4)

    def test_deploy_never_calls_git(self):
        for host in ("nas", "vps", "desktop"):
            with self.subTest(host=host):
                self.deploy(host)
                self.assertFalse([call for call in self.calls() if call.startswith("git")],
                                 self.calls())

    # --- check ------------------------------------------------------------------------------
    def test_vps_renders_the_conf_values_as_extra_vars(self):
        result = self.deploy("vps")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.ansible_argv()
        self.assertIn("-e", argv)
        extra_path = argv[argv.index("-e") + 1]
        self.assertTrue(extra_path.startswith("@"))
        self.assertGreater(len(extra_path), 1)
        values = self.extra_vars()
        self.assertEqual(values["border_server_domain"], "example.test")
        self.assertEqual(values["ansible_host"], "198.51.100.11")
        self.assertEqual(values["BORDER_SERVER_TAILNET_IP"], "198.51.100.11")
        self.assertEqual(values["vps_public_ip"], "198.51.100.12")
        self.assertEqual(values["vps_desktop_tailnet_ip"], "198.51.100.13")
        self.assertEqual(values["border_server_local_server_tailnet_ip"], "198.51.100.14")
        self.assertEqual(values["vps_admin_users"], ["alice"])
        self.assertEqual(values["vps_guest_users"], ["bob", "carol"])
        self.assertEqual([app["name"] for app in values["vps_suite_apps"]], ["demo"])

    def test_extra_vars_file_is_outside_the_repo_and_private(self):
        self.deploy("vps")
        path = Path(self.ansible_argv()[self.ansible_argv().index("-e") + 1][1:])
        self.assertNotIn(self.checkout, path.parents)
        self.assertEqual((self.log / "extra_vars_mode").read_text().strip(), "600")
        self.assertFalse(path.exists(), "o arquivo temporário sai depois do deploy")

    def test_vps_missing_conf_key_stops_before_the_playbook_and_names_only_the_key(self):
        (self.checkout / "instance/redemoinho.yaml").write_text(
            "values:\n  DOMAIN: example.test\n  BORDER_SERVER_TAILNET_IP: 198.51.100.11\n"
        )
        result = self.deploy("vps", FAKE_AHEAD_INSTANCE="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("VPS_PUBLIC_IP", result.stderr)
        self.assertEqual(self.calls(), ["ssh-add"])

    def test_vps_broken_conf_fails_with_the_path(self):
        (self.checkout / "instance/redemoinho.yaml").write_text("values: [\n")
        result = self.deploy("vps")
        self.assertEqual(result.returncode, 1)
        self.assertIn("redemoinho.yaml", result.stderr)
        self.assertNotIn("ansible-playbook", self.calls())

    def test_nas_uses_the_login_session_without_a_password_prompt(self):
        runtime = Path(self.env["XDG_RUNTIME_DIR"]) / "redemoinho"
        runtime.mkdir(parents=True)
        (runtime / "tailnet.sock").touch()
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        env = (self.log / "ansible_env").read_text()
        self.assertIn("ProxyCommand=tailscale --socket=", env)
        self.assertIn("ControlMaster=no", env)
        self.assertNotIn("--ask-become-pass", self.ansible_argv())
        self.assertNotIn("ssh-add", self.calls())
        self.assertIn("local_server_border_server_become=false", self.ansible_argv())

    def test_nas_does_not_need_the_vps_values(self):
        (self.checkout / "instance/redemoinho.yaml").unlink()
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        # Só o que é do NAS (o render da página apps, arch-328); nenhum valor da VPS.
        self.assertTrue(all(key.startswith("local_server_") for key in self.extra_vars()), self.extra_vars())

    # --- config -----------------------------------------------------------------------------
    def test_config_moves_the_root_and_the_host_dir(self):
        other = self.checkout / "playbooks" / "caixa" / "ansible"
        other.mkdir(parents=True)
        (other / "site.yml").write_text("- hosts: all\n")
        (other / "inventory.yml").write_text("all: {}\n")
        self.config.write_text("deploy:\n  root: playbooks\n  hosts:\n    nas:\n      dir: caixa\n"
                               "      inventory: inventory.yml\n"
                               "      workdir: playbooks/caixa/ansible\n")
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.log / "ansible_cwd").read_text().strip(), str(other))
        self.assertNotIn("git", " ".join(self.calls()))

    def test_config_can_declare_a_new_host(self):
        extra = self.checkout / "instance" / "hosts" / "roteador" / "ansible"
        extra.mkdir(parents=True)
        (extra / "site.yml").write_text("- hosts: all\n")
        (extra / "inventory.yml").write_text("all: {}\n")
        self.config.write_text("deploy:\n  hosts:\n    roteador:\n      ssh: false\n")
        result = self.deploy("roteador")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.log / "ansible_cwd").read_text().strip(), str(extra))

    def test_bare_inventory_name_without_dir_is_the_instance_inventory(self):
        # The real config still carries `dir: ""` and `inventory: inventory` for the VPS.
        self.config.write_text("deploy:\n  hosts:\n    vps:\n      dir: \"\"\n"
                               "      inventory: inventory\n")
        result = self.deploy("vps")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.ansible_argv()
        self.assertEqual(argv[argv.index("-i") + 1],
                         str(self.checkout / "instance/ansible/inventory"))


    # --- extensões --------------------------------------------------------------------------
    def test_vps_receives_the_extension_catalog(self):
        self.with_extension()
        result = self.deploy("vps")
        self.assertEqual(result.returncode, 0, result.stderr)
        values = self.extra_vars()
        self.assertEqual(values["stacks_render_args"], [
            "--extra-catalog", str(self.checkout / "extras/media/services.yaml"),
            "--enabled", "radicale", "--enabled", "lute",
        ])
        self.assertEqual(values["vps_services_enabled"], ["radicale", "lute"])
        self.assertNotIn("vps_extra_icons", values, "a página apps saiu da VPS (arch-328)")

    def test_nas_receives_the_merged_manifest(self):
        self.with_extension()
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        values = self.extra_vars()
        self.assertIn("local_server_manifest_file", values)
        # arch-328: o apps.json e os ícones das extensões são da página apps, no NAS.
        self.assertEqual(values["local_server_apps_render_args"], [
            "--extra-catalog", str(self.checkout / "extras/media/services.yaml"),
            "--enabled", "radicale", "--enabled", "lute",
        ])
        self.assertEqual(values["local_server_apps_extra_icons"], [str(self.checkout / "extras/media/icons")])
        merged = (self.log / "nas_manifest").read_text(encoding="utf-8")
        self.assertIn("core", merged)
        self.assertIn("media", merged)
        self.assertIn("media-watch.service", merged)

    def test_nas_duplicate_manual_entry_stops_before_ansible(self):
        manifest = self.with_extension()
        manifest.write_text(
            manifest.read_text(encoding="utf-8")
            + "  - name: media\n"
              "    repo: extras\n"
              "    file: media/compose.yaml\n"
              "    project: outro\n",
            encoding="utf-8",
        )
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 1)
        self.assertIn("já existe", result.stderr)
        self.assertNotIn("ansible-playbook", self.calls())

    def test_vps_without_extension_has_no_render_args(self):
        self.deploy("vps")
        # sem extensão não há catálogo extra; os serviços ligados da instância entram sempre
        values = self.extra_vars()
        self.assertEqual(values["stacks_render_args"], ["--enabled", "radicale", "--enabled", "lute"])
        self.assertEqual(values["vps_services_enabled"], ["radicale", "lute"])


    def test_nas_filters_the_stack_of_an_unlinked_service_and_asks_to_take_it_down(self):
        """O stack do catálogo que a instância não liga sai do manifesto e vai na lista de baixar."""
        conf = self.checkout / "instance/redemoinho.yaml"
        conf.write_text(HOUSE_CONF.replace("SERVICES_ENABLED: [radicale, lute]",
                                           "SERVICES_ENABLED: [radicale]"), encoding="utf-8")
        catalog = self.checkout / "ansible/files/trusted-device/services.yaml"
        catalog.parent.mkdir(parents=True, exist_ok=True)
        catalog.write_text(
            "services:\n"
            "  - name: radicale\n"
            "    compose: services/local-server/radicale/compose.yaml\n"
            "  - name: lute\n"
            "    compose: services/local-server/lute/compose.yaml\n",
            encoding="utf-8",
        )
        manifest = self.checkout / "instance/hosts/nas/deploy.yaml"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(
            "version: 1\n"
            "ssh: nas\n"
            "repos:\n"
            "  - name: core\n"
            "    local: .\n"
            "    path: /srv/redemoinho\n"
            "stacks:\n"
            "  - name: radicale\n"
            "    repo: core\n"
            "    file: services/local-server/radicale/compose.yaml\n"
            "    project: radicale\n"
            "  - name: lute\n"
            "    repo: core\n"
            "    file: services/local-server/lute/compose.yaml\n"
            "    project: lute\n"
            "  - name: media\n"
            "    repo: core\n"
            "    file: media/compose.yaml\n"
            "    project: media\n",
            encoding="utf-8",
        )
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        values = self.extra_vars()
        self.assertEqual(values["nas_services_enabled"], ["radicale"])
        self.assertEqual(values["local_server_services_disabled"], [
            {"name": "lute", "file": "services/local-server/lute/compose.yaml", "project": "lute"},
        ])
        merged = yaml.safe_load((self.log / "nas_manifest").read_text(encoding="utf-8"))
        files = [s["file"] for s in merged["stacks"]]
        self.assertIn("services/local-server/radicale/compose.yaml", files)
        self.assertNotIn("services/local-server/lute/compose.yaml", files)
        self.assertIn("media/compose.yaml", files)  # stack fora do catálogo fica

    def test_nas_without_services_enabled_disables_every_catalog_service(self):
        conf = self.checkout / "instance/redemoinho.yaml"
        conf.write_text(HOUSE_CONF.replace("  SERVICES_ENABLED: [radicale, lute]\n", ""),
                        encoding="utf-8")
        catalog = self.checkout / "ansible/files/trusted-device/services.yaml"
        catalog.parent.mkdir(parents=True, exist_ok=True)
        catalog.write_text("services:\n  - name: lute\n    compose: services/local-server/lute/compose.yaml\n",
                           encoding="utf-8")
        manifest = self.checkout / "instance/hosts/nas/deploy.yaml"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(
            "version: 1\n"
            "repos:\n"
            "  - name: core\n"
            "    local: .\n"
            "    path: /srv/redemoinho\n"
            "stacks:\n"
            "  - name: lute\n"
            "    repo: core\n"
            "    file: services/local-server/lute/compose.yaml\n"
            "    project: lute\n",
            encoding="utf-8",
        )
        result = self.deploy("nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        values = self.extra_vars()
        self.assertEqual(values["nas_services_enabled"], [])
        self.assertEqual(values["local_server_services_disabled"][0]["name"], "lute")
        merged = yaml.safe_load((self.log / "nas_manifest").read_text(encoding="utf-8"))
        self.assertEqual(merged["stacks"], [])



class DeployRegistryTest(unittest.TestCase):
    def test_manifest_lists_the_hosts_the_code_knows(self):
        sys.path[:0] = [str(ROOT), str(EXTENSION)]
        try:
            from redemoinho_deploy import command
        finally:
            del sys.path[:2]
        manifest = json.loads((EXTENSION / "redemoinho-extension.json").read_text(encoding="utf-8"))
        entry = manifest["commands"]["deploy"]
        self.assertEqual(sorted(entry["subcommands"]), sorted(command.DEFAULT_HOSTS))

    def test_completion_offers_the_hosts(self):
        result = subprocess.run([sys.executable, str(REDEMOINHO), "completion", "bash"],
                                capture_output=True, text=True, check=False, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"deploy\) COMPREPLY=.*nas.*vps|deploy\) COMPREPLY=.*desktop")


if __name__ == "__main__":
    unittest.main()
