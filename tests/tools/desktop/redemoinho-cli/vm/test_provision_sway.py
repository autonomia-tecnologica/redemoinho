"""Testes sem root do provisionamento do guest: sintaxe, pacotes e recusa de não-Arch.

Cobre também a aceitação de Arch Linux base e de derivado Arch como compatibilidade.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GUEST = ROOT / "tools" / "desktop" / "redemoinho-cli" / "vm" / "guest"
SCRIPT = GUEST / "provision-sway.sh"
LAUNCHER = GUEST / "redemoinho-sway-guest"

BASE_PACKAGES = (
    "sway",
    "waybar",
    "ghostty",
    "rofi",
    "yazi",
    "ttf-jetbrains-mono-nerd",
    "noto-fonts",
    "firefox",
)


# Ferramentas padrão de toda VM: clipboard SPICE e o agente do QEMU (QGA).
GUEST_TOOLS = (
    "spice-vdagent",
    "qemu-guest-agent",
)


def repo_with_instance(tmp_path: Path) -> Path:
    """Repo de teste com os helpers que moram na instância (fora do checkout público)."""
    repo = tmp_path / "repo"
    bins = repo / "instance" / "dotfiles" / "home" / ".local" / "bin"
    bins.mkdir(parents=True, exist_ok=True)
    for name in ("redemoinho-theme", "redemoinho-vm-icon"):
        path = bins / name
        path.write_text("#!/bin/sh\n", encoding="utf-8")
        path.chmod(0o755)
    for name in ("dotfiles", "brand"):
        link = repo / name
        if not link.exists():
            link.symlink_to(ROOT / name, target_is_directory=True)
    return repo


def run(args, env=None):
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


class ScriptShapeTests(unittest.TestCase):
    def test_scripts_exist_and_are_executable(self):
        for path in (SCRIPT, LAUNCHER):
            with self.subTest(path=path.name):
                self.assertTrue(path.is_file())
                self.assertTrue(os.access(path, os.X_OK))

    def test_bash_syntax(self):
        for path in (SCRIPT, LAUNCHER):
            with self.subTest(path=path.name):
                proc = run(["bash", "-n", str(path)])
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_set_euo_pipefail(self):
        for path in (SCRIPT, LAUNCHER):
            with self.subTest(path=path.name):
                self.assertIn("set -euo pipefail", path.read_text(encoding="utf-8"))

    def test_no_secret_material(self):
        """O provisionamento não pode referenciar o cofre nem decifrar segredo."""
        for path in (SCRIPT, LAUNCHER):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotIn("secrets.enc.yaml", text)
                self.assertNotRegex(text, r"\bsops\b")

    def test_required_packages_are_listed(self):
        text = SCRIPT.read_text(encoding="utf-8")
        for package in BASE_PACKAGES:
            with self.subTest(package=package):
                self.assertRegex(text, rf"(?m)^\s*{re.escape(package)}\s*$")

    def test_menu_wrapper_is_copied_and_old_menu_is_gone(self):
        """O sway/waybar chamam sway-menu; o script Python do menu saiu (item 218)."""
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^\s*sway-menu\s*$")
        self.assertRegex(text, r"(?m)^\s*sway-power\s*$")
        self.assertNotIn("redemoinho-menu", text)
        self.assertNotIn("menu.rasi", text)

    def test_guest_tools_packages_are_listed_without_enable(self):
        """Os units são estáticos: instalar basta; `systemctl enable` não habilita nada."""
        text = SCRIPT.read_text(encoding="utf-8")
        for package in GUEST_TOOLS:
            with self.subTest(package=package):
                self.assertRegex(text, rf"(?m)^\s*{re.escape(package)}\s*$")
        # xorg-xset é a sonda do XWayland que o launcher usa antes de subir o agente.
        self.assertRegex(text, r"(?m)^\s*xorg-xset\s*$")
        self.assertNotIn("systemctl enable spice-vdagentd", text)
        self.assertNotIn("systemctl enable qemu-guest-agent", text)
        for needle in ("udev", "org.qemu.guest_agent.0"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_pacman_is_explicit_sudo_and_needed(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertRegex(text, r"sudo pacman -S --needed")
        self.assertNotRegex(text, r"(?m)^\s*pacman -S")


class OsReleaseTests(unittest.TestCase):
    def _write_os_release(self, directory: Path, body: str) -> Path:
        path = directory / "os-release"
        path.write_text(body, encoding="utf-8")
        return path

    def _env(self, directory: Path, os_release: Path, fake_bin: Path) -> dict:
        env = dict(os.environ)
        env["HOME"] = str(directory / "home")
        env["REDEMOINHO_OS_RELEASE"] = str(os_release)
        env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"
        return env

    def test_refuses_non_arch_without_calling_pacman(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "home").mkdir()
            fake_bin = tmp_path / "bin"
            fake_bin.mkdir()
            marker = tmp_path / "sudo-called"
            fake_sudo = fake_bin / "sudo"
            fake_sudo.write_text(f"#!/bin/sh\ntouch {marker}\nexit 99\n", encoding="utf-8")
            fake_sudo.chmod(0o755)

            os_release = self._write_os_release(
                tmp_path,
                'NAME="Debian GNU/Linux"\nID=debian\nID_LIKE=debian\n',
            )
            proc = run(
                ["bash", str(SCRIPT), "--repo", str(tmp_path)],
                env=self._env(tmp_path, os_release, fake_bin),
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("Arch", proc.stderr)
            self.assertFalse(marker.exists(), "sudo não pode ser chamado em distro não-Arch")

    def test_refuses_missing_os_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "home").mkdir()
            env = self._env(tmp_path, tmp_path / "nao-existe", tmp_path / "bin")
            proc = run(["bash", str(SCRIPT), "--repo", str(tmp_path)], env=env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("não li", proc.stderr)

    def test_accepts_arch_base_in_dry_run(self):
        """Arch Linux base passa; --dry-run não escreve nem chama sudo."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "home").mkdir()
            os_release = self._write_os_release(
                tmp_path,
                'NAME="Arch Linux"\nID=arch\nID_LIKE=arch\n',
            )
            proc = run(
                [
                    "bash",
                    str(SCRIPT),
                    "--repo",
                    str(repo_with_instance(tmp_path)),
                    "--dry-run",
                    "--skip-packages",
                    "--skip-theme",
                ],
                env=self._env(tmp_path, os_release, tmp_path / "bin"),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Arch Linux base", proc.stderr)
            self.assertIn("config: sway", proc.stderr)

    def test_accepts_arch_derivative_as_compatibility(self):
        """Derivado Arch passa como compatibilidade; não é exigido."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "home").mkdir()
            os_release = self._write_os_release(
                tmp_path,
                'NAME="EndeavourOS"\nID=endeavouros\nID_LIKE=arch\n',
            )
            proc = run(
                [
                    "bash",
                    str(SCRIPT),
                    "--repo",
                    str(repo_with_instance(tmp_path)),
                    "--dry-run",
                    "--skip-packages",
                    "--skip-theme",
                ],
                env=self._env(tmp_path, os_release, tmp_path / "bin"),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("compatibilidade", proc.stderr)
            self.assertIn("config: sway", proc.stderr)


class SpiceAgentTests(unittest.TestCase):
    """O launcher do guest sobe o agente de usuário do SPICE sob o XWayland.

    O agente oficial (`spice-vdagent`) é X11-only e o Sway não lê o autostart XDG,
    então o launcher espera o X responder e o inicia. Nada de `systemctl enable`.
    """

    def _env(self, tmp_path: Path, tools: dict) -> tuple[dict, Path]:
        home = tmp_path / "home"
        home.mkdir()
        run_dir = tmp_path / "run"
        run_dir.mkdir()
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        for name, body in tools.items():
            path = bin_dir / name
            path.write_text(body, encoding="utf-8")
            path.chmod(0o755)
        # O vigia do launcher usa seq/sleep e o teste chama bash; mantém os reais
        # no PATH mínimo (os scripts falsos usam /bin/sh absoluto).
        for real in ("seq", "sleep", "bash", "touch"):
            src = shutil.which(real)
            if src:
                (bin_dir / real).symlink_to(src)
        env = dict(os.environ)
        env["HOME"] = str(home)
        env["XDG_RUNTIME_DIR"] = str(run_dir)
        env["PATH"] = str(bin_dir)
        for name in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
            env.pop(name, None)
        return env, home

    def test_launcher_starts_agent_under_xwayland(self):
        """Com o XWayland respondendo, o agente sobe com DISPLAY e o sway inicia."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env, home = self._env(tmp_path, {
                "sway": '#!/bin/sh\ntouch "$HOME/sway-ran"\n',
                "xset": '#!/bin/sh\nexit 0\n',
                "spice-vdagent": '#!/bin/sh\nprintf "%s\\n" "$DISPLAY" > "$HOME/vdagent-display"\n',
            })
            proc = run(["bash", str(LAUNCHER)], env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            marker = home / "vdagent-display"
            for _ in range(30):
                if marker.is_file():
                    break
                time.sleep(0.1)
            self.assertTrue(marker.is_file(), "o launcher não iniciou o spice-vdagent")
            self.assertEqual(marker.read_text(encoding="utf-8").strip(), ":0")
            self.assertTrue((home / "sway-ran").is_file())

    def test_launcher_without_agent_binary_does_not_break(self):
        """Sem spice-vdagent no PATH, o launcher segue e entra no sway."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env, home = self._env(tmp_path, {
                "sway": '#!/bin/sh\ntouch "$HOME/sway-ran"\n',
            })
            proc = run(["bash", str(LAUNCHER)], env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((home / "sway-ran").is_file())
            self.assertFalse((home / "vdagent-display").exists())

    def test_launcher_nao_forca_o_xwayland(self):
        """O XWayland do Sway é o padrão; o launcher espera e não força nem desliga."""
        text = LAUNCHER.read_text(encoding="utf-8")
        for needle in ("spice-vdagent", "xset q", "X11-unix", "sleep 0.2",
                       "command -v spice-vdagent"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotRegex(text, r"(?m)^\s*xwayland\s")


class AutostartTests(unittest.TestCase):
    """--autostart escreve o bloco do tty1; sem a flag, o ~/.bash_profile não é tocado."""

    def _run(self, tmp_path: Path, *extra: str):
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        os_release = tmp_path / "os-release"
        os_release.write_text('NAME="Arch Linux"\nID=arch\nID_LIKE=arch\n', encoding="utf-8")
        env = dict(os.environ)
        env["HOME"] = str(home)
        env["REDEMOINHO_OS_RELEASE"] = str(os_release)
        env["PATH"] = f"{tmp_path / 'bin'}:{env.get('PATH', '')}"
        proc = run(
            ["bash", str(SCRIPT), "--repo", str(repo_with_instance(tmp_path)),
             "--skip-packages", "--skip-theme", *extra],
            env=env,
        )
        return proc, home

    def test_sem_flag_nao_cria_bash_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, home = self._run(Path(tmp))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse((home / ".bash_profile").exists())
            self.assertIn("autostart: não mexido", proc.stderr)

    def test_com_flag_escreve_bloco_no_tty1(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, home = self._run(Path(tmp), "--autostart")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            profile = (home / ".bash_profile").read_text(encoding="utf-8")
            self.assertIn("redemoinho-guest-autostart", profile)
            self.assertIn("/dev/tty1", profile)
            self.assertIn("redemoinho-sway-guest", profile)

    def test_rodar_duas_vezes_nao_duplica(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, home = self._run(Path(tmp), "--autostart")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            proc, _ = self._run(Path(tmp), "--autostart")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            profile = (home / ".bash_profile").read_text(encoding="utf-8")
            self.assertEqual(profile.count("redemoinho-guest-autostart"), 1)
            self.assertIn("já tem o bloco", proc.stderr)

    def test_dry_run_nao_escreve(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, home = self._run(Path(tmp), "--autostart", "--dry-run")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse((home / ".bash_profile").exists())
            self.assertIn("escreveria", proc.stderr)


if __name__ == "__main__":
    unittest.main()
