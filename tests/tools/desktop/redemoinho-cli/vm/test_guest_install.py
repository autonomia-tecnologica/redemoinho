"""Testes sem root do fluxo de instalação do guest: install-arch.sh e make-repo-tar.sh.

Nada aqui particiona disco, chama pacman, monta 9p ou toca rede: só sintaxe, conteúdo e o
tarball curado (que é gerado de verdade em diretório temporário).
"""
from __future__ import annotations

import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GUEST = ROOT / "tools" / "desktop" / "redemoinho-cli" / "vm" / "guest"
INSTALL = GUEST / "install-arch.sh"
MAKE_TAR = GUEST / "make-repo-tar.sh"
MOUNT_HOST = GUEST / "mount-host.sh"

FORBIDDEN_IN_TAR = ("secrets.enc.yaml", ".sops.yaml", ".git/", "__pycache__/",
                    "node_modules/", ".venv/", ".pyc")


def run(args, env=None):
    return subprocess.run(args, capture_output=True, text=True, env=env, timeout=120)


class ScriptShape(unittest.TestCase):
    def test_scripts_existem_e_sao_executaveis(self):
        for path in (INSTALL, MAKE_TAR, MOUNT_HOST):
            with self.subTest(path=path.name):
                self.assertTrue(path.is_file())
                self.assertTrue(os.access(path, os.X_OK))

    def test_bash_syntax(self):
        for path in (INSTALL, MAKE_TAR, MOUNT_HOST):
            with self.subTest(path=path.name):
                proc = run(["bash", "-n", str(path)])
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_set_euo_pipefail(self):
        for path in (INSTALL, MAKE_TAR, MOUNT_HOST):
            with self.subTest(path=path.name):
                self.assertIn("set -euo pipefail", path.read_text(encoding="utf-8"))


class MountHost(unittest.TestCase):
    def text(self):
        return MOUNT_HOST.read_text(encoding="utf-8")

    def test_instala_unit_e_monta_tags(self):
        text = self.text()
        for needle in ("/usr/local/sbin/redemoinho-vm-mounts",
                       "/etc/systemd/system/redemoinho-vm-mounts.service",
                       "systemctl enable", "systemctl restart",
                       "for f in /sys/bus/virtio/devices/*/mount_tag",
                       "tr -d '\\000'", "hostshare", "version=9p2000.L", "--no-start"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_nao_usa_find_type_f_que_nao_segue_o_link(self):
        # regressão: find -type f não vê os mount_tag (links de device); o glob vê.
        self.assertNotIn("find /sys/bus/virtio -name mount_tag", self.text())

    def test_sem_eval_e_sem_segredo(self):
        text = self.text()
        self.assertNotRegex(text, r"(?m)(^|[;&|]\s*)eval\s")
        self.assertNotIn("secrets.enc.yaml", text)
        self.assertNotIn("vm_guest_password", text)

    def test_install_arch_instala_o_unit_para_as_vms_novas(self):
        text = INSTALL.read_text(encoding="utf-8")
        self.assertIn('"$SHARED_MNT/mount-host.sh"', text)
        self.assertIn("--no-start", text)


class InstallArch(unittest.TestCase):
    def text(self):
        return INSTALL.read_text(encoding="utf-8")

    def test_segue_o_guia_do_arch(self):
        text = self.text()
        for needle in (
            "/dev/vda", "wipefs", "sgdisk", "ef02", "mkfs.ext4", "pacstrap", "genfstab",
            "arch-chroot", "grub-install --target=i386-pc", "mkinitcpio",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_identidade_do_guest(self):
        text = self.text()
        for needle in (
            "redemoinho-test", "pt_BR.UTF-8", "en_US.UTF-8", "America/Sao_Paulo",
            "useradd --create-home --groups wheel --shell /bin/bash redemoinho",
            "%wheel ALL=(ALL:ALL) ALL", "getty@tty1.service.d", "--autologin redemoinho",
            "systemctl enable NetworkManager", "poweroff",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_instala_os_agentes_da_vm_sem_enable_invalido(self):
        """spice-vdagentd e qemu-guest-agent são units estáticos: nada de `systemctl enable`."""
        text = self.text()
        self.assertIn("spice-vdagent qemu-guest-agent", text)
        self.assertNotIn("systemctl enable spice-vdagentd", text)
        self.assertNotIn("systemctl enable qemu-guest-agent", text)
        for needle in ("regra udev da porta virtio", "org.qemu.guest_agent.0"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_deixa_o_shared_montado_no_sistema(self):
        text = self.text()
        self.assertIn("install -d -m 0755 \"$ROOT_MNT/mnt/shared\"", text)
        self.assertIn(
            "9p trans=virtio,version=9p2000.L,_netdev,nofail 0 0", text)
        self.assertIn("mount -t 9p -o trans=virtio,version=9p2000.L", text)

    def test_extrai_o_repo_do_shared(self):
        text = self.text()
        self.assertIn("$SHARED_MNT/repo.tar.gz", text)
        self.assertIn("tar -xzf \"$SHARED_MNT/repo.tar.gz\"", text)

    def test_extrai_so_quando_o_tarball_existe(self):
        text = self.text()
        guard = text.index('if [[ -f "$SHARED_MNT/repo.tar.gz" ]]')
        extract = text.index('tar -xzf "$SHARED_MNT/repo.tar.gz"')
        fallback = text.index("repo.tar.gz ausente")
        self.assertLess(guard, extract)
        self.assertLess(extract, fallback)

    def test_nao_resolve_usuario_no_live(self):
        text = self.text()
        # O usuário nasce dentro do arch-chroot; no ISO live ele não existe.
        self.assertNotRegex(text, r"install\s+-d[^\n]*-o\s+\"?\$USER_NAME")
        self.assertNotRegex(text, r"install\s+-d[^\n]*-g\s+\"?\$USER_NAME")
        for line in text.splitlines():
            if "chown" in line and not line.lstrip().startswith("#"):
                with self.subTest(line=line):
                    self.assertIn("arch-chroot", line)

    def test_cria_o_home_e_ajusta_o_dono_dentro_do_chroot(self):
        text = self.text()
        self.assertIn('install -d -m 0755 "$ROOT_MNT/home/$USER_NAME/Repos/redemoinho"', text)
        self.assertIn(
            'arch-chroot "$ROOT_MNT" chown -R "$USER_NAME:$USER_NAME" '
            '"/home/$USER_NAME/Repos"',
            text)

    def test_sem_eval_e_sem_segredo(self):
        text = self.text()
        self.assertNotRegex(text, r"(?m)(^|[;&|]\s*)eval\s")
        self.assertNotIn("secrets.enc.yaml", text)
        self.assertNotRegex(text, r"\bsops\b")
        self.assertNotIn("vm_guest_password", text)


class MakeRepoTar(unittest.TestCase):
    def _fake_repo(self, root: Path) -> Path:
        repo = root / "repo"
        for rel, body in {
            "brand/tokens.json": "{}\n",
            "apps/brand-generator/theme/make_theme.py": "# generator\n",
            "dotfiles/home/.config/sway/sway.conf": "# sway\n",
            "dotfiles/home/.local/bin/helper": "#!/bin/sh\n",
            "instance/dotfiles/home/.local/bin/redemoinho-theme": "#!/bin/sh\n",
            "dotfiles/pkg/base.txt": "sway\n",
            "tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh": "#!/usr/bin/env bash\n",
            "tools/desktop/redemoinho-cli/vm/guest/install-arch.sh": "#!/usr/bin/env bash\n",
            "tools/desktop/redemoinho-cli/vm/guest/readme.md": "# guest\n",
            "tools/desktop/redemoinho-cli/vm/guest/mount-host.sh": "#!/usr/bin/env bash\n",
            "Makefile": "all:\n\t@true\n",
            "README.md": "# redemoinho\n",
        }.items():
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        return repo

    def test_check_do_repo_real_passa(self):
        proc = run(["bash", str(MAKE_TAR), "--repo", str(ROOT), "--check"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("sem segredo", proc.stderr)

    def test_gera_tarball_curado_sem_proibidos(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._fake_repo(Path(tmp))
            out = Path(tmp) / "repo.tar.gz"
            proc = run(["bash", str(MAKE_TAR), "--repo", str(repo), "--out", str(out)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.is_file())
            with tarfile.open(out) as tar:
                names = tar.getnames()
            self.assertIn("tools/desktop/redemoinho-cli/vm/guest/install-arch.sh", names)
            self.assertIn("tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh", names)
            self.assertIn("instance/dotfiles/home/.local/bin/redemoinho-theme", names)
            self.assertIn("brand/tokens.json", names)
            self.assertIn("apps/brand-generator/theme/make_theme.py", names)
            self.assertIn("dotfiles/home/.config/sway", names)
            for pattern in ("secrets.enc.yaml", ".sops.yaml", "/.git/", "__pycache__",
                            "node_modules", ".venv"):
                with self.subTest(pattern=pattern):
                    self.assertFalse(any(pattern in name for name in names),
                                     f"{pattern} entrou no tarball")
            self.assertFalse(any(name.endswith(".pyc") for name in names))

    def test_check_recusa_segredo_dentro_do_caminho_curado(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._fake_repo(Path(tmp))
            secret = repo / "dotfiles/home/.config/secrets.enc.yaml"
            secret.write_text("ENC[" + "AES256_GCM,data:nao-digitado]\n", encoding="utf-8")
            proc = run(["bash", str(MAKE_TAR), "--repo", str(repo), "--check"])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("secrets.enc.yaml", proc.stderr)
            self.assertNotIn("nao-digitado", proc.stderr)

    def test_check_recusa_arquivo_grande(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._fake_repo(Path(tmp))
            big = repo / "dotfiles/home/.local/bin/video.bin"
            with open(big, "wb") as f:
                f.truncate(21 * 1024 * 1024)
            proc = run(["bash", str(MAKE_TAR), "--repo", str(repo), "--check"])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("grande demais", proc.stderr)

    def test_check_nao_grava_e_out_recusa_virgula(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "a,b.tar.gz"
            proc = run(["bash", str(MAKE_TAR), "--repo", str(ROOT), "--out", str(out)])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("vírgula", proc.stderr)
            self.assertFalse(out.exists())


class GuestReadme(unittest.TestCase):
    def test_fluxo_da_shared_documentado(self):
        text = (ROOT / "docs/tools/redemoinho-vm-guest.md").read_text(encoding="utf-8")
        for needle in ("redemoinho vm shared", "hostshare", "mount -t 9p", "/mnt/shared",
                       "repo.tar.gz", "type --stdin", "vm_guest_password",
                       "install-arch.sh", "provision-sway.sh --autostart",
                       "make-repo-tar.sh"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn("não tem virtiofs nem 9p", text)


if __name__ == "__main__":
    unittest.main()
