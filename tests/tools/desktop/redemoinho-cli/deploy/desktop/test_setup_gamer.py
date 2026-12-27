"""Testes de bin/setup-gamer.sh (ansible/files/trusted-device, item 103).

O script só mede o estado e imprime comandos: nenhum sudo roda, nenhum usuário
nasce e nada é escrito. O teste monta um mundo falso com `getent`, `id`,
`systemctl` e `sudo` de stub no PATH, e homes em diretório temporário.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import grp
import os
import pwd
import shutil
import stat
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

DESKTOP_PC = ROOT / "ansible" / "files" / "trusted-device"
REPO = ROOT
DESKTOP_FILES = ROOT / "ansible" / "files" / "trusted-device"
SCRIPT = DESKTOP_PC / "bin" / "setup-gamer.sh"
WRAPPER = REPO / "dotfiles" / "home" / ".local" / "bin" / "gamer-session"
BASH = shutil.which("bash") or "/bin/bash"
CURRENT_USER = pwd.getpwuid(os.getuid()).pw_name
CURRENT_GROUP = grp.getgrgid(os.getgid()).gr_name


def _stub(bindir: Path, name: str, body: str) -> None:
    path = bindir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(0o755)


def _write(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class World:
    """Estado falso da máquina para uma rodada do script."""

    def __init__(self, base: Path):
        self.base = base
        self.bin = base / "bin"
        self.bin.mkdir()
        self.admin_home = base / "home-user"
        self.gamer_home = base / "home-gamer"
        self.library = base / "steam-library"
        self.session_bin = base / "usr-local-bin" / "gamer-session"
        self.systemd_dir = base / "etc-systemd"
        self.gamer_systemd = self.gamer_home / ".config" / "systemd" / "user"
        self.sudo_log = base / "sudo.log"
        self.gamer_exists = 1
        self.gamer_groups = f"video render {CURRENT_GROUP}"
        self.admin_groups = CURRENT_GROUP
        self.library_group_exists = 1
        self.unit_enabled = 0
        self._write_stubs()

    def _write_stubs(self) -> None:
        _stub(
            self.bin,
            "getent",
            f"""case "${{1:-}}" in
  passwd)
    case "${{2:-}}" in
      desktop) echo "user:x:1000:1000::{self.admin_home}:/usr/bin/bash";;
      gamer) [[ "$GAMER_EXISTS" == 1 ]] || exit 2
             echo "gamer:x:1001:1001::{self.gamer_home}:/usr/bin/bash";;
      *) exit 2;;
    esac;;
  group) [[ "$LIBRARY_GROUP_EXISTS" == 1 ]] || exit 2; echo "$2:x:50:";;
  *) exit 2;;
esac
""",
        )
        _stub(
            self.bin,
            "id",
            """case "${1:-}" in
  -nG)
    case "${2:-}" in
      gamer) [[ "$GAMER_EXISTS" == 1 ]] || exit 2; echo "$GAMER_GROUPS";;
      desktop) echo "$ADMIN_GROUPS";;
      *) exit 2;;
    esac;;
  -gn) echo "desktop";;
  *) exit 2;;
esac
""",
        )
        _stub(
            self.bin,
            "systemctl",
            """[[ "$*" == *is-enabled* ]] && [[ "$UNIT_ENABLED" == 1 ]]
""",
        )
        _stub(
            self.bin,
            "sudo",
            f"""printf '%s\\n' "$*" >> {self.sudo_log!s}
exit 99
""",
        )
        # No mundo falso as pastas nascem do usuário do teste; só a dona da
        # config do Sunshine precisa responder "gamer" para o script.
        _stub(
            self.bin,
            "stat",
            f"""if [[ "$1" == "-c" && "$2" == "%U" && "$3" == "{self.gamer_home}/.config/sunshine" ]]; then
  echo gamer
  exit 0
fi
exec /usr/bin/stat "$@"
""",
        )

    def env(self) -> dict[str, str]:
        return {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "HOME": str(self.base / "home"),
            "GAMER_USER": "gamer",
            "ADMIN_USER": "desktop",
            "GAMER_HOME": str(self.gamer_home),
            "ADMIN_HOME": str(self.admin_home),
            "GAMER_LIBRARY_DIR": str(self.library),
            "GAMER_LIBRARY_GROUP": CURRENT_GROUP,
            "GAMER_SESSION_BIN": str(self.session_bin),
            "SYSTEMD_DIR": str(self.systemd_dir),
            "GAMER_SYSTEMD_DIR": str(self.gamer_systemd),
            "GAMER_EXISTS": str(self.gamer_exists),
            "GAMER_GROUPS": self.gamer_groups,
            "ADMIN_GROUPS": self.admin_groups,
            "LIBRARY_GROUP_EXISTS": str(self.library_group_exists),
            "UNIT_ENABLED": str(self.unit_enabled),
        }

    def run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [BASH, str(SCRIPT), *args],
            env=self.env(),
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

    def make_ready(self) -> None:
        self.admin_home.mkdir(parents=True)
        os.chmod(self.admin_home, 0o700)
        self.library.mkdir(parents=True)
        os.chmod(self.library, 0o2775)
        self.gamer_home.mkdir(parents=True)
        _write(self.gamer_home / ".config/sunshine/apps.json", "{}\n")
        _write(self.gamer_home / ".config/sunshine/sunshine.conf", "locale = pt_BR\n")
        self.gamer_systemd.mkdir(parents=True)
        self.systemd_dir.mkdir(parents=True)
        self.session_bin.parent.mkdir(parents=True)
        shutil.copy2(DESKTOP_FILES / "systemd" / "sunshine.service", self.gamer_systemd / "sunshine.service")
        (self.gamer_systemd / "app-dev.lizardbyte.app.Sunshine.service").symlink_to("/dev/null")
        shutil.copy2(WRAPPER, self.session_bin)
        self.session_bin.chmod(0o755)
        shutil.copy2(DESKTOP_FILES / "systemd" / "gamer-session.service", self.systemd_dir / "gamer-session.service")
        self.unit_enabled = 1

    def assert_no_sudo(self) -> None:
        assert not self.sudo_log.exists(), self.sudo_log.read_text(encoding="utf-8")


@pytest.fixture()
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_script_exists_and_is_executable():
    assert SCRIPT.is_file()
    assert SCRIPT.stat().st_mode & stat.S_IXUSR


def test_help_lists_the_modes(world: World):
    proc = world.run("--help")

    assert proc.returncode == 0, proc.stderr
    assert "--check" in proc.stdout
    assert "plano" in proc.stdout or "comandos" in proc.stdout


def test_fresh_machine_plans_user_groups_library_and_units(world: World):
    world.admin_home.mkdir(parents=True)
    os.chmod(world.admin_home, 0o755)
    world.gamer_exists = 0

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert "useradd --create-home" in proc.stdout
    assert "--groups video,render," in proc.stdout
    assert "chmod o-rwx" in proc.stdout
    assert "install -d -m 2775" in proc.stdout
    assert "sunshine.conf" in proc.stdout
    assert "gamer-session.service" in proc.stdout
    assert "systemctl enable --now gamer-session.service" in proc.stdout
    assert "install -D -m 0755" in proc.stdout
    assert "gamer-session" in proc.stdout
    assert "app-dev.lizardbyte.app.Sunshine.service" in proc.stdout
    world.assert_no_sudo()


def test_admin_enters_the_library_group(world: World):
    world.admin_groups = "wheel"

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert f"usermod -aG {CURRENT_GROUP} desktop" in proc.stdout


def test_missing_library_group_is_created_before_the_useradd(world: World):
    world.gamer_exists = 0
    world.library_group_exists = 0

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert " 1. sudo groupadd" in proc.stdout
    assert " 2. sudo useradd" in proc.stdout


def test_fresh_machine_check_fails_with_the_missing_commands(world: World):
    world.gamer_exists = 0

    proc = world.run("--check")

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert "falta: sudo useradd" in proc.stderr
    world.assert_no_sudo()


def test_missing_groups_become_one_usermod(world: World):
    world.make_ready()
    world.gamer_groups = CURRENT_GROUP  # sem video e render

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert "usermod -aG video,render" in proc.stdout
    assert proc.stdout.count("usermod -aG") == 1


def test_privileged_group_is_reported_and_fixed(world: World):
    world.make_ready()
    world.gamer_groups = f"video render {CURRENT_GROUP} wheel"

    proc = world.run("--check")

    assert proc.returncode == 1
    assert "aviso: gamer está no grupo wheel" in proc.stderr
    assert "falta: sudo gpasswd -d gamer wheel" in proc.stderr


def test_input_group_does_not_block_but_is_warned(world: World):
    world.make_ready()
    world.gamer_groups = f"video render input {CURRENT_GROUP}"

    proc = world.run("--check")

    assert proc.returncode == 0, proc.stderr
    assert "gamer está no grupo input" in proc.stderr


def test_ready_machine_is_a_no_op(world: World):
    world.make_ready()
    world.gamer_groups = f"video render {CURRENT_GROUP}"

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert "nada a fazer" in proc.stdout
    assert "sudo " not in proc.stdout
    world.assert_no_sudo()


def test_ready_machine_check_passes(world: World):
    world.make_ready()
    world.gamer_groups = f"video render {CURRENT_GROUP}"

    proc = world.run("--check")

    assert proc.returncode == 0, proc.stderr
    assert "pronto" in proc.stdout
    world.assert_no_sudo()


def test_an_old_installed_unit_is_planned_again(world: World):
    world.make_ready()
    with (world.systemd_dir / "gamer-session.service").open("a", encoding="utf-8") as handle:
        handle.write("# edição local antiga\n")

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert "gamer-session.service" in proc.stdout
    assert "daemon-reload" in proc.stdout
    world.assert_no_sudo()


def test_run_twice_prints_the_same_plan(world: World):
    world.gamer_exists = 0

    first = world.run()
    second = world.run()

    assert first.returncode == second.returncode == 0
    assert first.stdout == second.stdout
    assert first.stderr == second.stderr


def test_library_dir_wrong_group_and_mode_is_repaired(world: World):
    world.make_ready()
    os.chmod(world.library, 0o0755)

    proc = world.run()

    assert proc.returncode == 0, proc.stderr
    assert "chmod g+s" in proc.stdout
    assert "chmod g+w" in proc.stdout
    # O grupo da pasta no teste é o do usuário atual, que é o esperado.
    assert "chgrp" not in proc.stdout


def test_script_has_no_secret_and_does_not_hardcode_the_admin_home():
    text = SCRIPT.read_text(encoding="utf-8").lower()

    for forbidden in ("password", "token", "secret"):
        assert forbidden not in text
    assert "/home/exemplo" not in text
