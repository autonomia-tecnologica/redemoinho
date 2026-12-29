"""Freio do uso de SSH no código e nas units (sec-094, sec-095).

Monitoramento nunca depende de SSH: nenhum monitor, daemon ou unit de monitoramento chama o cliente
SSH (`ssh`, `scp`, `sshfs`, `ssh-agent`, `ssh-add`, `ssh-keygen`) nem referencia chave SSH (`~/.ssh/`,
`id_ed25519`, `SSH_AUTH_SOCK`, `IdentityFile`...). O resto do repo só usa SSH onde o inventário abaixo
declara, com classe e motivo; o inventário é o retrato verificável de onde o SSH vive:

- `deploy`: o deploy e o lab (Ansible por SSH com a chave da pessoa, arch-017/arch-190).
- `admin`: exceção administrativa que a pessoa roda à mão (revogar guest, conferir espelho, ACL).
- `sshd`: configuração do servidor SSH (chave autorizada, porta 22, trava de senha), não cliente.
- `other`: não é monitor nem deploy; apontado no #514 para a pessoa decidir (backup, montagem,
  política do agente, comentário de sistema de arquivos).

Uso novo fora do inventário reprova; entrada sem uso reprova (a lista só encolhe ou muda com motivo).
O Beszel é a exceção congelada de monitor: a chave ed25519 dele é de protocolo própria do hub, no
formato OpenSSH, não abre shell nem usa o sshd; a decisão de manter ou trocar é da pessoa (#514).
Só `unittest` e stdlib.
"""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Client command or key reference. Case-sensitive on purpose: prose says "SSH"; code says `ssh`.
CLIENT = re.compile(r"(?<![\w./-])(ssh|scp|sshfs|ssh-keygen|ssh-add|ssh-agent|ssh-copy-id)(?![\w./-])")
BIN = re.compile(r"/bin/(ssh|scp|sshfs|ssh-keygen|ssh-add|ssh-agent|ssh-copy-id)(?![\w.-])")
KEY = re.compile(r"\.ssh/|id_ed25519|id_rsa|id_ecdsa|SSH_AUTH_SOCK|IdentityFile|IdentitiesOnly")

SKIP_PREFIXES = ("tests/", "docs/", "backlog/", "instance/", "extras/", "frameworks/")
SKIP_SUFFIXES = (".md", ".jsonl", ".png", ".svg", ".glb", ".jpg", ".apk", ".ico", ".woff2")

LAB = ("redemoinho lab: VM de teste por SSH na gerência em 127.0.0.1 ou pela tailnet do lab "
       "(tailscale nc do controlador), chave própria do lab")

# path -> (class, reason). Monitor never appears here.
INVENTORY: dict[str, tuple[str, str]] = {
    ".claude/hooks/cli_first.py": ("other", "hook que barra ssh direto nas sessões de IA; não abre conexão"),
    "access/model.yaml": ("other", "o modelo de acesso nomeia a ação ssh; não abre conexão"),
    "ansible/files/trusted-device/deploy.yaml": ("other", "pacote sshfs da montagem do backup (backup-mount)"),
    "ansible/files/trusted-device/systemd/backup-mount.service": (
        "other", "monta o HD de backup do NAS por sshfs com a chave da pessoa; acesso a dado, não monitor"),
    "ansible/files/local-server/deploy.example.yaml": ("deploy", "transporte do deploy do NAS e drop-in do sshd"),
    "ansible/files/local-server/etc/ssh/sshd_config.d/10-sem-senha.conf": ("sshd", "sshd do NAS só por chave"),
    "ansible/files/border-server/host/headscale/policy.hujson": ("sshd", "regra do SSH com login no NAS"),
    "ansible/files/border-server/cloud-init/bootstrap.sh": ("sshd", "bootstrap da VPS: chave autorizada, porta 22"),
    "ansible/files/border-server/deploy.yaml": ("deploy", "transporte do deploy da VPS"),
    "ansible/files/border-server/host/bin/guest-revoke.sh": ("admin", "a pessoa revoga guest na VPS por SSH"),
    "ansible/roles/admin_user/tasks/ssh_key.yml": ("sshd", "chave autorizada do admin"),
    "ansible/roles/base/defaults/main.yml": ("sshd", "nome do serviço sshd"),
    "ansible/roles/base/tasks/main.yml": ("sshd", "trava de senha do sshd"),
    "ansible/roles/bootstrap/tasks/main.yml": ("sshd", "chave autorizada no bootstrap"),
    "ansible/roles/trusted_device_firewall/defaults/main.yml": ("deploy", "aviso sobre conferir o firewall por SSH"),
    "ansible/roles/trusted_device_services/tasks/main.yml": ("other", "comentário: unit de montagem por SSH"),
    "ansible/roles/local_server/tasks/stack.yml": (
        "other", "ssh-keygen -y deriva a chave pública do hub do Beszel; não abre conexão"),
    "ansible/roles/ssh_lock/defaults/main.yml": ("sshd", "nome do serviço sshd"),
    "ansible/roles/border_server_host/tasks/backup.yml": ("sshd", "chave autorizada do admin na VPS"),
    "deps/arch/lab.txt": ("deploy", LAB),
    "dotfiles/env/manifest.yaml": ("deploy", "socket do ssh-agent da pessoa para o deploy (arch-190)"),
    "dotfiles/pkg/pkglist.txt": ("other", "pacote sshfs da montagem do backup"),
    "services/local-server/backup/bin/backup-vps-remote.py": (
        "other", "lado VPS do backup: comando forçado na chave autorizada do NAS"),
    "services/local-server/backup/bin/backup-vps.sh": (
        "other", "backup da VPS puxado pelo NAS por SSH com chave própria; backup, não monitor"),
    "services/local-server/nut/bin/install.sh": ("admin", "instrução manual: copiar a senha do NUT secundário"),
    "services/local-server/nut/bin/ntfy-token.sh": ("admin", "instrução manual: criar o token do NUT no NAS"),
    "tools/desktop/redemoinho-cli/commands.json": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/auth/i18n/pt-BR.json": ("admin", "texto do comando `redemoinho ssh nas`"),
    "tools/desktop/redemoinho-cli/auth/redemoinho-extension.json": ("admin", "texto do comando `redemoinho ssh nas`"),
    "tools/desktop/redemoinho-cli/auth/redemoinho_auth/remote.py": (
        "admin", "status e logs do NAS: leitura pela sessão do auth login, quando alguém pede"),
    "tools/desktop/redemoinho-cli/auth/redemoinho_auth/session_node.py": (
        "deploy", "SSH com login: o check do Tailscale SSH pelo nó de sessão (docs/access.md)"),
    "tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh": (
        "admin", "a pessoa confere à mão o espelho do NAS (sudo cat), sob demanda, sem daemon"),
    "tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py": ("sshd", "regra do SSH com login no NAS"),
    "tools/desktop/redemoinho-cli/deploy/vps/acl-probe.sh": ("admin", "a pessoa sonda a ACL da tailnet"),
    "tools/desktop/redemoinho-cli/deploy/i18n/pt-BR.json": ("deploy", "mensagens do deploy sobre o ssh-agent"),
    "tools/desktop/redemoinho-cli/i18n/pt-BR.json": ("deploy", "mensagens do deploy sobre o ssh-agent"),
    "tools/desktop/redemoinho-cli/lab/lab_apply.py": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/lab/lab_commands.py": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/lab/lab_instance.py": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/lab/lab_ssh.py": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/lab/lab_state.py": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/lab/lab_test.py": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/lab/redemoinho-lab": ("deploy", LAB),
    "tools/desktop/redemoinho-cli/publish/publish_config.py": (
        "other", "publish: repassa o socket do ssh-agent da pessoa ao git para remoto SSH (#533)"),
    "tools/desktop/redemoinho-cli/publish/publish_git.py": (
        "other", "publish: envio de branch por SSH, só para github.com e servidor declarado na instância"),
    "tools/desktop/redemoinho-cli/deploy/redemoinho_deploy/command.py": ("deploy", "o deploy exige chave no ssh-agent"),
    "tools/desktop/redemoinho-cli/vm/redemoinho-vm-net": ("other", "comentário: pasta em sshfs na VM"),
    "tools/desktop/redemoinho-cli/vm/redemoinho_vm_lib.py": ("other", "comentário: pasta em sshfs na VM"),
    "tools/desktop/redemoinho-cli/vm/redemoinho_vm_model.py": ("other", "comentário: pasta em sshfs na VM"),
    "tools/desktop/redemoinho-cli/vm/redemoinho_vm_qemu.py": ("other", "comentário: 9p sobre sshfs"),
}

# O lab é extensão opcional (worktree próprio): as entradas de SSH dele só valem quando o comando
# existe no checkout. No núcleo sem o lab, elas sairiam como entrada obsoleta.
LAB_BINARY = "tools/desktop/redemoinho-cli/lab/redemoinho-lab"
if not (ROOT / LAB_BINARY).is_file():
    INVENTORY = {name: entry for name, entry in INVENTORY.items() if entry[1] != LAB}

CLASSES = {"deploy", "admin", "sshd", "other"}

# Frozen monitor exception (only shrinks): Beszel protocol key, not an SSH login.
BESZEL = {
    "services/local-server/beszel/compose.yaml": "chave pública do hub no agente (KEY)",
    "services/trusted-device/beszel/compose.yaml": "chave pública do hub no agente (KEY)",
    "ansible/roles/local_server/templates/sudoers-nas.j2": "ssh-keygen -y deriva a chave pública do hub",
}

# Monitors, daemons and monitoring units. The pattern catches new ones by name.
MONITORS = (
    "ansible/files/trusted-device/bin/alerts-daemon.py",
    "ansible/files/trusted-device/systemd/alerts-daemon.service",
    "ansible/files/trusted-device/systemd/agent-heartbeat.service",
    "ansible/files/trusted-device/systemd/agent-heartbeat.timer",
    "ansible/files/local-server/bin/watch-vps.sh",
    "ansible/files/local-server/systemd/watch-vps.service",
    "ansible/files/local-server/systemd/watch-vps.timer",
    "ansible/files/local-server/systemd/agent-heartbeat.service",
    "ansible/files/local-server/systemd/agent-heartbeat.timer",
    "ansible/files/border-server/host/bin/watch-nas.sh",
    "ansible/files/border-server/host/sudoers.d/watch-nas",
    "ansible/files/border-server/cloud-init/units/watch-nas.service",
    "ansible/files/border-server/cloud-init/units/watch-nas.timer",
    "ansible/files/border-server/cloud-init/units/agent-heartbeat.service",
    "ansible/files/border-server/cloud-init/units/agent-heartbeat.timer",
    "apps/redemoinho/agent/agent.py",
    "apps/redemoinho/backend/heartbeat.py",
    "apps/redemoinho/backend/http_api.py",
    "apps/redemoinho/backend/upstream.py",
    "services/local-server/ntfy/bin/heartbeat.sh",
    "services/local-server/ntfy/systemd/ntfy-heartbeat.service",
    "services/local-server/ntfy/systemd/ntfy-heartbeat.timer",
    "services/local-server/uptime-kuma/bin/watchdog.sh",
    "services/local-server/uptime-kuma/bin/push.sh",
    "services/local-server/uptime-kuma/systemd/uptime-kuma-watchdog.service",
    "services/local-server/uptime-kuma/systemd/uptime-kuma-watchdog.timer",
)
MONITOR_NAME = re.compile(
    r"^(ansible|services|apps/redemoinho)/.*(alert|watch|heartbeat|monitor|vigia|watchdog|beszel|"
    r"uptime-kuma|ntfy/|redemoinho/agent|redemoinho/backend)"
)


def repo_files() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"],
            capture_output=True, text=True, check=True,
        ).stdout
        names = out.splitlines()
    except (OSError, subprocess.CalledProcessError):
        names = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()]
    return sorted(
        n for n in names
        if not n.startswith(SKIP_PREFIXES) and not n.endswith(SKIP_SUFFIXES)
        and "__pycache__" not in n and (ROOT / n).is_file()
    )


def ssh_hits(text: str) -> list[str]:
    return [line.strip()[:120] for line in text.splitlines()
            if CLIENT.search(line) or BIN.search(line) or KEY.search(line)]


def scan(files: list[str]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for name in files:
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hits = ssh_hits(text)
        if hits:
            found[name] = hits
    return found


class DetectorTests(unittest.TestCase):
    def test_detects_client_and_key_but_not_prose_or_server_names(self) -> None:
        for bad in ('SSH_CMD = ["ssh", "-o", "BatchMode=yes", "nas"]', "ExecStart=/usr/bin/sshfs nas:/x /y",
                    "scp a nas:", "key = ~/.ssh/id_ed25519", "IdentityFile x", "SSH_AUTH_SOCK=/run/x",
                    "subprocess.run(['ssh-add', '-l'])"):
            self.assertTrue(ssh_hits(bad), bad)
        for ok in ("monitoramento nunca depende de SSH", "systemctl reload sshd", "ssh.socket",
                   "/etc/ssh/sshd_config.d/", "ssh_lock_dir", "ssh-ed25519 AAAA"):
            self.assertFalse(ssh_hits(ok), ok)


class SshInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.files = repo_files()
        cls.found = scan(cls.files)

    def test_every_ssh_use_is_declared(self) -> None:
        undeclared = sorted(set(self.found) - set(INVENTORY) - set(BESZEL))
        self.assertEqual(undeclared, [], "uso de SSH fora do inventário (tests/test_ssh_usage.py): "
                         "declare a classe e o motivo, ou tire o SSH; monitor nunca entra")

    def test_inventory_has_no_stale_entry_and_valid_class(self) -> None:
        for name, (kind, reason) in INVENTORY.items():
            with self.subTest(path=name):
                self.assertIn(kind, CLASSES)
                self.assertTrue(reason.strip())
                self.assertIn(name, self.found, "entrada sem uso de SSH: remova do inventário")

    def test_beszel_exception_is_frozen_and_still_needed(self) -> None:
        self.assertEqual(len(BESZEL), 3, "a exceção do Beszel só encolhe")
        for name in BESZEL:
            with self.subTest(path=name):
                self.assertIn(name, self.found, "exceção sem uso: remova")
                for line in self.found[name]:
                    self.assertTrue("id_ed25519" in line or "KEY" in line, line)


class MonitorWithoutSshTests(unittest.TestCase):
    def test_declared_monitors_exist(self) -> None:
        missing = [name for name in MONITORS if not (ROOT / name).is_file()]
        self.assertEqual(missing, [], "monitor declarado sem arquivo: atualize MONITORS")

    def test_no_monitor_calls_ssh_or_references_ssh_key(self) -> None:
        monitors = set(MONITORS) | {n for n in repo_files() if MONITOR_NAME.search(n)}
        offenders = {}
        for name in sorted(monitors - set(BESZEL)):
            path = ROOT / name
            if not path.is_file():
                continue
            try:
                hits = ssh_hits(path.read_text(encoding="utf-8"))
            except UnicodeDecodeError:
                continue
            if hits:
                offenders[name] = hits[:3]
        self.assertEqual(offenders, {}, "monitor com SSH (sec-094): use agente + central + ntfy")

    def test_monitors_are_not_in_the_inventory(self) -> None:
        self.assertEqual(sorted(set(MONITORS) & set(INVENTORY)), [])


if __name__ == "__main__":
    unittest.main()
