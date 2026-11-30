"""Testes do menu único (redemoinho-menu), sem tocar no desktop real.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    from PIL import Image
except ImportError:  # pragma: no cover - depende da máquina
    Image = None

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "redemoinho-menu"
THEME = HERE.parents[4] / "dotfiles/home/.config/rofi/menu.rasi"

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


def wait_comm(pid: int, name: str, timeout: float = 3.0) -> None:
    """Espera o /proc/<pid>/comm virar `name` (o exec do Popen é assíncrono)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            comm = Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip()
        except OSError:
            comm = ""
        if comm == name:
            return
        time.sleep(0.01)
    raise AssertionError(f"comm de {pid} não virou {name}")


def window_block(text: str) -> str:
    """Corpo do bloco `window` do tema (sem os comentários do resto)."""
    match = re.search(r"\bwindow\s*\{(.*?)\}", text, flags=re.S)
    return match.group(1) if match else ""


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
        self.runtime = root / "runtime"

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
            "XDG_CACHE_HOME": str(root / "cache"),
            "XDG_RUNTIME_DIR": str(self.runtime),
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
        with mock.patch.dict(
            os.environ,
            {"PATH": str(self.bin), "XDG_CACHE_HOME": str(self.root / "cache")},
        ):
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


class IconCacheTests(unittest.TestCase):
    """Chave, uso do cache e origem do ícone, sem depender do Papirus real."""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.data_home = self.root / "data-home"
        self.source = self.root / "origem.png"
        self.source.write_bytes(b"png")
        patcher = mock.patch.dict(
            os.environ, {"XDG_CACHE_HOME": str(self.root / "cache")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        write_desktop(
            self.data_home / "applications",
            "firefox.desktop",
            "Name=Firefox\nExec=firefox\nIcon=firefox\n",
        )

    def build(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.root / "bin")}), mock.patch.object(
            mod, "build_icon_theme", return_value=object()
        ), mock.patch.object(mod, "icon_source", return_value=self.source):
            return mod.build_items(
                home=self.home,
                data_home=self.data_home,
                data_dirs=[],
            )

    def firefox(self, items):
        return next(item for item in items if item.kind == "app")

    def test_key_changes_with_mtime_and_size(self) -> None:
        first = mod.icon_cache_key("firefox", self.source)
        self.assertEqual(first, mod.icon_cache_key("firefox", self.source))
        self.assertNotEqual(first, mod.icon_cache_key("outro", self.source))

        stat = self.source.stat()
        os.utime(
            self.source,
            ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000),
        )
        after_mtime = mod.icon_cache_key("firefox", self.source)
        self.assertNotEqual(first, after_mtime)
        self.assertNotEqual(stat.st_mtime_ns, self.source.stat().st_mtime_ns)

        with self.source.open("ab") as handle:
            handle.write(b"x")
        self.assertNotEqual(after_mtime, mod.icon_cache_key("firefox", self.source))

    def test_uses_the_cached_copy_when_it_exists(self) -> None:
        cache = mod.icon_cache_dir(self.home)
        cache.mkdir(parents=True)
        cached = cache / f"{mod.icon_cache_key('firefox', self.source)}.png"
        cached.write_bytes(b"png")

        self.assertEqual(self.firefox(self.build()).icon, str(cached))

    def test_missing_cache_keeps_the_original_and_is_not_generated(self) -> None:
        cache = mod.icon_cache_dir(self.home)
        cache.mkdir(parents=True)
        cached = cache / f"{mod.icon_cache_key('firefox', self.source)}.png"

        self.assertEqual(self.firefox(self.build()).icon, "firefox")
        self.assertFalse(cached.exists())

    def test_unresolved_icon_keeps_the_original_name(self) -> None:
        mod.icon_cache_dir(self.home).mkdir(parents=True)
        with mock.patch.dict(os.environ, {"PATH": str(self.root / "bin")}), mock.patch.object(
            mod, "build_icon_theme", return_value=object()
        ), mock.patch.object(mod, "icon_source", return_value=None):
            items = mod.build_items(
                home=self.home,
                data_home=self.data_home,
                data_dirs=[],
            )
        self.assertEqual(self.firefox(items).icon, "firefox")

    def test_absolute_icon_path_does_not_need_the_icon_theme(self) -> None:
        source = self.root / "fora-do-tema.png"
        source.write_bytes(b"png")

        self.assertEqual(mod.icon_source(str(source), None), source)
        self.assertIsNone(mod.icon_source(str(self.root / "nao-existe.png"), None))

    @unittest.skipUnless(Image is not None, "Pillow ausente")
    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert ausente")
    def test_mask_rounds_the_corners_and_keeps_the_center(self) -> None:
        source = self.root / "quadrado.png"
        Image.new("RGBA", (64, 64), (255, 0, 0, 255)).save(source)
        dest = self.root / "cache/sub/icone.png"

        self.assertTrue(mod.render_rounded_icon(source, dest))
        with Image.open(dest) as image:
            self.assertEqual(image.size, (64, 64))
            self.assertEqual(image.mode, "RGBA")
            alpha = image.getchannel("A")
            self.assertEqual(alpha.getpixel((0, 0)), 0)
            self.assertEqual(alpha.getpixel((63, 63)), 0)
            self.assertEqual(alpha.getpixel((32, 32)), 255)

    @unittest.skipUnless(Image is not None, "Pillow ausente")
    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert ausente")
    def test_svg_source_is_rasterized_before_the_mask(self) -> None:
        source = self.root / "icone.svg"
        source.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">'
            '<rect width="64" height="64" fill="#ff0000"/></svg>',
            encoding="utf-8",
        )
        dest = self.root / "cache/icone-svg.png"

        self.assertTrue(mod.render_rounded_icon(source, dest))
        with Image.open(dest) as image:
            alpha = image.getchannel("A")
            self.assertEqual(alpha.getpixel((0, 0)), 0)
            self.assertEqual(alpha.getpixel((32, 32)), 255)


class RofiConfigTests(unittest.TestCase):
    def test_rofi_command_forces_click_to_exit(self) -> None:
        command = mod.rofi_command(Path("/nao/existe.rasi"))
        self.assertIn("-click-to-exit", command)
        self.assertNotIn("-theme", command)

    def test_theme_lifts_the_window_above_the_bar(self) -> None:
        block = window_block(THEME.read_text(encoding="utf-8"))
        match = re.search(r"y-offset\s*:\s*(-?\d+)px", block)
        self.assertIsNotNone(match, block)
        self.assertGreaterEqual(int(match.group(1)), 32)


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

    def test_second_launch_closes_the_live_menu(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        live_dir = self.root / "live"
        live_dir.mkdir()
        live = live_dir / "rofi"
        shutil.copy(shutil.which("sleep") or "/bin/sleep", live)
        live.chmod(0o755)
        process = subprocess.Popen([str(live), "30"])
        self.addCleanup(process.wait, 3)
        self.addCleanup(process.kill)
        wait_comm(process.pid, "rofi")

        pidfile = harness.runtime / "redemoinho" / "menu.pid"
        pidfile.parent.mkdir(parents=True)
        pidfile.write_text(f"{process.pid}\n", encoding="utf-8")
        harness.capture.write_text("antigo", encoding="utf-8")

        result = harness.run(choice="")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(process.wait(timeout=3), -signal.SIGTERM)
        self.assertEqual(harness.capture.read_text(encoding="utf-8"), "antigo")
        self.assertFalse(pidfile.exists())

    def test_stale_pidfile_does_not_block_and_is_removed(self) -> None:
        for case, content in (("invalido", "lixo\n"), ("morto", "99999999\n")):
            with self.subTest(case=case):
                base = self.root / case
                base.mkdir()
                harness = Harness(base, gtk_launch=True)
                pidfile = harness.runtime / "redemoinho" / "menu.pid"
                pidfile.parent.mkdir(parents=True)
                pidfile.write_text(content, encoding="utf-8")

                result = harness.run(choice="")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(harness.capture.exists())
                self.assertFalse(pidfile.exists())

    def test_pidfile_is_removed_after_a_normal_menu(self) -> None:
        harness = Harness(self.root, gtk_launch=True)
        result = harness.run(choice="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(harness.capture.exists())
        self.assertFalse((harness.runtime / "redemoinho" / "menu.pid").exists())


class ScriptTests(unittest.TestCase):
    def test_is_executable(self) -> None:
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)


if __name__ == "__main__":
    unittest.main()
