"""Testes do menu único (redemoinho-menu), sem tocar no desktop real.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "redemoinho-menu"

loader = importlib.machinery.SourceFileLoader("redemoinho_menu", str(SCRIPT))
spec = importlib.util.spec_from_loader("redemoinho_menu", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod  # dataclass precisa do módulo registrado (3.14)
loader.exec_module(mod)


def write_script(path: Path, body: str) -> None:
    """Cria um executável Python falso, com o interpretador do teste."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!{sys.executable}\n" + textwrap.dedent(body), encoding="utf-8")
    path.chmod(0o755)


def write_desktop(directory: Path, filename: str, body: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / filename).write_text(
        "[Desktop Entry]\n" + textwrap.dedent(body) + "\n", encoding="utf-8"
    )


def wait_for(path: Path, timeout: float = 3.0) -> str:
    """Espera o processo solto gravar o marcador (ele não bloqueia o menu)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return path.read_text(encoding="utf-8")
        time.sleep(0.02)
    raise AssertionError(f"marcador não apareceu: {path}")


FAKE_ROFI = """
import html
import os
import sys

raw = sys.stdin.buffer.read().decode("utf-8")
lines = [line for line in raw.split("\\n") if line]
capture = os.environ.get("FAKE_ROFI_CAPTURE")
if capture:
    with open(capture, "w", encoding="utf-8") as handle:
        handle.write(raw)
choice = os.environ.get("FAKE_ROFI_CHOICE", "")
if not choice:
    sys.exit(1)
index = None
for position, line in enumerate(lines):
    if choice in html.unescape(line.split("\\0", 1)[0]):
        index = position
        break
if index is None:
    sys.exit(1)
fmt = "s"
for position, argument in enumerate(sys.argv):
    if argument == "-format" and position + 1 < len(sys.argv):
        fmt = sys.argv[position + 1]
if fmt == "i":
    print(index)
else:
    print(lines[index].split("\\0", 1)[0])
"""

FAKE_MARKER = """
import os
import sys

with open(os.environ["FAKE_MARKER"], "w", encoding="utf-8") as handle:
    handle.write(" ".join(sys.argv[1:]))
"""


class Harness:
    """Uma HOME/XDG temporária com um rofi falso e os apps de teste."""

    def __init__(self, root: Path, *, gtk_launch: bool, ghostty: bool = False):
        self.root = root
        self.home = root / "home"
        self.bin = root / "bin"
        self.data_home = root / "data-home"
        self.data_dir = root / "data-dir"
        self.capture = root / "capture.txt"
        self.marker = root / "marker.txt"

        write_script(self.bin / "rofi", FAKE_ROFI)
        write_script(
            self.home / ".local/bin/redemoinho-mode",
            FAKE_MARKER,
        )
        if gtk_launch:
            write_script(self.bin / "gtk-launch", FAKE_MARKER)
        if ghostty:
            write_script(self.bin / "ghostty", FAKE_MARKER)

        write_desktop(
            self.data_home / "applications",
            "firefox.desktop",
            """\
            Name=Firefox
            Exec=firefox %u
            Icon=firefox
            Terminal=false
            """,
        )
        write_desktop(
            self.data_home / "applications",
            "terminal.desktop",
            """\
            Name=Terminal App
            Exec=myterm --flag %U
            Icon=utilities-terminal
            Terminal=true
            """,
        )
        write_desktop(
            self.data_home / "applications",
            "hidden.desktop",
            """\
            Name=Hidden App
            Exec=hidden-app
            NoDisplay=true
            """,
        )
        write_desktop(
            self.data_dir / "applications",
            "alpha.desktop",
            """\
            Name=alpha
            Exec=alpha-app
            Hidden=true
            """,
        )

        self.env = {
            "HOME": str(self.home),
            "XDG_DATA_HOME": str(self.data_home),
            "XDG_DATA_DIRS": str(self.data_dir),
            # Só os falsos: o gtk-launch real do sistema não pode vazar.
            "PATH": f"{self.bin}:{self.home / '.local/bin'}",
            "FAKE_ROFI_CAPTURE": str(self.capture),
            "FAKE_MARKER": str(self.marker),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }

    def run(self, choice: str = "") -> subprocess.CompletedProcess[str]:
        env = {**self.env, "FAKE_ROFI_CHOICE": choice}
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )

    def captured(self) -> str:
        return self.capture.read_text(encoding="utf-8")


class ItemListTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.data_home = self.root / "data-home"
        self.data_dir = self.root / "data-dir"
        self.bin = self.root / "bin"
        self.bin.mkdir()

    def build(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.bin)}):
            return mod.build_items(
                home=self.home,
                data_home=self.data_home,
                data_dirs=[self.data_dir],
            )

    def test_order_is_actions_then_separator_then_sorted_apps(self) -> None:
        (self.bin / "gtk-launch").write_text("", encoding="utf-8")
        (self.bin / "gtk-launch").chmod(0o755)
        for base, filename, body in [
            (self.data_home, "zeta.desktop", "Name=Zeta\nExec=zeta\n"),
            (self.data_home, "firefox.desktop", "Name=Firefox\nExec=firefox %u\nIcon=firefox\n"),
            (self.data_dir, "alpha.desktop", "Name=alpha\nExec=alpha\n"),
            (self.data_dir, "firefox.desktop", "Name=Outro Firefox\nExec=other\n"),
        ]:
            write_desktop(base / "applications", filename, body)

        items = self.build()
        kinds = [item.kind for item in items]
        self.assertEqual(kinds[0], "separator")
        self.assertEqual(items[0].text.count("Ações"), 1)
        self.assertIn("\0nonselectable\x1ftrue", mod.encode_row(items[0]))
        actions = [item.text for item in items if item.kind == "action"]
        self.assertEqual(
            actions,
            [
                f"{mod.ICON_POWER}  Desligar",
                f"{mod.ICON_RESTART}  Reiniciar",
                f"{mod.ICON_LOGOUT}  Sair",
                f"{mod.ICON_THEME}  Modo P&amp;B",
                f"{mod.ICON_RELOAD}  Recarregar Sway",
            ],
        )
        separator = next(item for item in items if "Aplicações" in item.text)
        self.assertEqual(separator.kind, "separator")
        self.assertIn("\0nonselectable\x1ftrue", mod.encode_row(separator))
        self.assertEqual(
            [item.text for item in items if item.kind == "app"],
            ["alpha", "Firefox", "Zeta"],
        )
        firefox = next(item for item in items if item.text == "Firefox")
        self.assertEqual(firefox.icon, "firefox")
        self.assertEqual(firefox.command, ("gtk-launch", "firefox.desktop"))

    def test_nodisplay_hidden_and_terminal(self) -> None:
        write_desktop(
            self.data_home / "applications",
            "editor.desktop",
            "Name=Editor\nExec=nano %F\nTerminal=true\n",
        )
        write_desktop(
            self.data_home / "applications",
            "hidden.desktop",
            "Name=Hidden\nExec=hidden\nNoDisplay=true\n",
        )
        write_desktop(
            self.data_home / "applications",
            "hidden2.desktop",
            "Name=Hidden2\nExec=hidden2\nHidden=true\n",
        )
        items = self.build()
        apps = {item.text: item for item in items if item.kind == "app"}
        self.assertEqual(list(apps), ["Editor"])
        self.assertEqual(apps["Editor"].command, ("ghostty", "-e", "nano"))

    def test_hidden_entry_shadows_the_lower_priority_copy(self) -> None:
        write_desktop(
            self.data_home / "applications",
            "shadowed.desktop",
            "Name=Hidden Copy\nExec=hidden\nHidden=true\n",
        )
        write_desktop(
            self.data_dir / "applications",
            "shadowed.desktop",
            "Name=Visible Copy\nExec=visible\n",
        )
        apps = [item.text for item in self.build() if item.kind == "app"]
        self.assertEqual(apps, [])

    def test_actions_use_installed_icons_instead_of_the_glyph(self) -> None:
        actions = self.data_home / "redemoinho/rofi/actions"
        actions.mkdir(parents=True)
        names = ("power", "restart", "logout", "contrast", "reload")
        for name in names:
            (actions / f"{name}.svg").write_text("<svg/>", encoding="utf-8")

        items = self.build()
        rows = {item.text: item for item in items if item.kind == "action"}
        expected = {
            "Desligar": "power",
            "Reiniciar": "restart",
            "Sair": "logout",
            "Modo P&amp;B": "contrast",
            "Recarregar Sway": "reload",
        }
        self.assertEqual(list(rows), list(expected))
        for label, name in expected.items():
            with self.subTest(label=label):
                self.assertEqual(rows[label].icon, str(actions / f"{name}.svg"))
                self.assertNotIn(mod.ICON_POWER, rows[label].text)
                self.assertIn(f"icon\x1f{actions / f'{name}.svg'}", mod.encode_row(rows[label]))

    def test_actions_fall_back_to_the_glyph_without_the_copy(self) -> None:
        items = self.build()
        rows = {item.text: item for item in items if item.kind == "action"}
        self.assertEqual(
            list(rows),
            [
                f"{mod.ICON_POWER}  Desligar",
                f"{mod.ICON_RESTART}  Reiniciar",
                f"{mod.ICON_LOGOUT}  Sair",
                f"{mod.ICON_THEME}  Modo P&amp;B",
                f"{mod.ICON_RELOAD}  Recarregar Sway",
            ],
        )
        self.assertFalse(any(item.icon for item in rows.values()))

    def test_field_codes_and_quotes_never_reach_a_shell(self) -> None:
        self.assertEqual(
            mod.parse_exec('gtk3-demo --name="a b" %U --flag=%i %c'),
            ["gtk3-demo", "--name=a b", "--flag="],
        )
        self.assertEqual(mod.parse_exec('app "" %f'), ["app"])


class DispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_captured_list_has_actions_separator_and_filtered_apps(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        result = harness.run(choice="")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = [line for line in harness.captured().splitlines() if line]
        self.assertIn("Ações", lines[0])
        self.assertIn("Desligar", lines[1])
        self.assertIn("Modo P&amp;B", harness.captured())
        separator = next(line for line in lines if "Aplicações" in line and "─" in line)
        self.assertIn("nonselectable", separator)
        self.assertNotIn("Hidden App", harness.captured())
        self.assertLess(harness.captured().find("Desligar"), harness.captured().find("Firefox"))
        self.assertLess(harness.captured().find("Aplicações"), harness.captured().find("Firefox"))

    def test_mode_action_runs_fake_binary(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        result = harness.run(choice="Modo P&B")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(wait_for(harness.marker), "toggle")

    def test_app_goes_through_gtk_launch(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        result = harness.run(choice="Firefox")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(wait_for(harness.marker), "firefox.desktop")

    def test_terminal_app_falls_back_to_ghostty_without_gtk_launch(self) -> None:
        harness = Harness(self.root, gtk_launch=False, ghostty=True)
        result = harness.run(choice="Terminal App")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(wait_for(harness.marker), "-e myterm --flag")

    def test_separator_selection_does_nothing(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        result = harness.run(choice="Aplicações")
        self.assertEqual(result.returncode, 0, result.stderr)
        time.sleep(0.1)
        self.assertFalse(harness.marker.exists())

    def test_cancel_does_nothing(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        result = harness.run(choice="")
        self.assertEqual(result.returncode, 0, result.stderr)
        time.sleep(0.1)
        self.assertFalse(harness.marker.exists())


class ScriptTests(unittest.TestCase):
    def test_is_executable(self) -> None:
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)


if __name__ == "__main__":
    unittest.main()
