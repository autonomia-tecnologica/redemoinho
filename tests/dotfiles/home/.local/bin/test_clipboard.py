"""Testes do clipboard Wayland: wrappers xclip/xsel, seletor e configuração.

Os wrappers rodam com `wl-copy`/`wl-paste` falsos no PATH e não tocam no
clipboard real nem abrem janela. O seletor é importado como módulo e o rofi e o
cliphist são mockados. O resto lê os arquivos de configuração do repo.

Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
BIN = ROOT / "dotfiles" / "home" / ".local" / "bin"
SWAY_CONF = ROOT / "dotfiles" / "home" / ".config" / "sway" / "redemoinho-sway.conf"
GHOSTTY_CONF = ROOT / "dotfiles" / "home" / ".config" / "ghostty" / "config.ghostty"
UNIT_DIR = ROOT / "dotfiles" / "home" / ".config" / "systemd" / "user"
ARCH_BASE = ROOT / "dotfiles" / "pkg" / "arch-base.txt"
DOCS = ROOT / "docs" / "dotfiles" / "dotfiles.md"

MENU_SCRIPT = BIN / "clipboard-menu"
loader = importlib.machinery.SourceFileLoader("clipboard_menu", str(MENU_SCRIPT))
spec = importlib.util.spec_from_file_location("clipboard_menu", MENU_SCRIPT, loader=loader)
menu_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(menu_mod)


def shquote(path: Path) -> str:
    return "'" + str(path).replace("'", "'\\''") + "'"


class WrapperTests(unittest.TestCase):
    """xclip/xsel traduzindo para wl-copy/wl-paste falsos."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="clipboard-wrappers-")
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.bindir = self.dir / "bin"
        self.bindir.mkdir()
        self.copy_args = self.dir / "copy.args"
        self.copy_stdin = self.dir / "copy.stdin"
        self.paste_args = self.dir / "paste.args"
        self.paste_data = self.dir / "paste.data"
        self.real_log = self.dir / "real.args"
        self.paste_data.write_bytes(b"")

        self.write_fake(
            "wl-copy",
            f": > {shquote(self.copy_args)}\n"
            "for a in \"$@\"; do printf '%s\\n' \"$a\" >> "
            + shquote(self.copy_args)
            + "; done\n"
            f"cat > {shquote(self.copy_stdin)}\n",
        )
        self.write_fake(
            "wl-paste",
            f": > {shquote(self.paste_args)}\n"
            "for a in \"$@\"; do printf '%s\\n' \"$a\" >> "
            + shquote(self.paste_args)
            + "; done\n"
            f"cat {shquote(self.paste_data)} 2>/dev/null || true\n",
        )
        self.write_fake(
            "real-xclip",
            f"printf '%s\\n' \"$@\" > {shquote(self.real_log)}\necho real-xclip\n",
        )
        self.write_fake(
            "real-xsel",
            f"printf '%s\\n' \"$@\" > {shquote(self.real_log)}\necho real-xsel\n",
        )

    def write_fake(self, name: str, body: str) -> None:
        path = self.bindir / name
        path.write_text("#!/bin/sh\nset -eu\n" + body, encoding="utf-8")
        path.chmod(0o755)

    def env(self, wayland: bool = True, **extra: str) -> dict[str, str]:
        env = dict(os.environ)
        env["PATH"] = f"{self.bindir}{os.pathsep}{env.get('PATH', '')}"
        if wayland:
            env["WAYLAND_DISPLAY"] = "wayland-test"
        else:
            env.pop("WAYLAND_DISPLAY", None)
        env.update(extra)
        return env

    def invoke(self, argv: list[str], data: bytes = b"", wayland: bool = True, **extra: str):
        return subprocess.run(
            argv,
            input=data,
            capture_output=True,
            env=self.env(wayland=wayland, **extra),
            check=False,
        )

    def copied_args(self) -> list[str]:
        return self.copy_args.read_text(encoding="utf-8").splitlines()

    def pasted_args(self) -> list[str]:
        return self.paste_args.read_text(encoding="utf-8").splitlines()

    # xclip

    def test_xclip_writes_the_regular_clipboard(self):
        result = self.invoke([str(BIN / "xclip"), "-selection", "clipboard"], data=b"hello\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy_stdin.read_bytes(), b"hello\n")
        self.assertEqual(self.copied_args(), [])
        self.assertNotIn("--primary", self.copied_args())

    def test_xclip_reads_the_regular_clipboard(self):
        self.paste_data.write_bytes(b"hello\n")
        result = self.invoke([str(BIN / "xclip"), "-selection", "clipboard", "-o"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"hello\n")
        self.assertIn("-n", self.pasted_args())
        self.assertNotIn("--primary", self.pasted_args())

    def test_xclip_default_selection_is_primary(self):
        self.paste_data.write_bytes(b"primary\n")
        result = self.invoke([str(BIN / "xclip"), "-o"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"primary\n")
        self.assertIn("--primary", self.pasted_args())

    def test_xclip_maps_primary_read(self):
        self.paste_data.write_bytes(b"p\n")
        result = self.invoke([str(BIN / "xclip"), "-selection", "primary", "-o"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--primary", self.pasted_args())

    def test_xclip_targets_lists_types(self):
        self.paste_data.write_bytes(b"text/plain\nimage/png\n")
        result = self.invoke(
            [str(BIN / "xclip"), "-selection", "clipboard", "-o", "-t", "TARGETS"]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--list-types", self.pasted_args())

    def test_xclip_maps_x11_text_target(self):
        result = self.invoke(
            [str(BIN / "xclip"), "-selection", "clipboard", "-t", "UTF8_STRING"],
            data=b"x",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--type", self.copied_args())
        self.assertIn("text/plain;charset=utf-8", self.copied_args())

    def test_xclip_accepts_loops_and_in(self):
        result = self.invoke(
            [str(BIN / "xclip"), "-l", "1", "-in", "-selection", "clipboard"],
            data=b"x",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy_stdin.read_bytes(), b"x")

    def test_xclip_rmlastnl_maps_to_trim_newline(self):
        result = self.invoke(
            [str(BIN / "xclip"), "-rmlastnl", "-selection", "clipboard"], data=b"x\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--trim-newline", self.copied_args())

    def test_xclip_reads_a_file_argument(self):
        note = self.dir / "note.txt"
        note.write_bytes(b"from file\n")
        result = self.invoke([str(BIN / "xclip"), "-selection", "clipboard", str(note)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy_stdin.read_bytes(), b"from file\n")

    def test_xclip_unknown_option_warns_and_still_copies(self):
        result = self.invoke(
            [str(BIN / "xclip"), "-Z", "-selection", "clipboard"], data=b"x"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("não traduzida", result.stderr.decode())
        self.assertEqual(self.copy_stdin.read_bytes(), b"x")

    # xsel

    def test_xsel_clustered_input(self):
        result = self.invoke([str(BIN / "xsel"), "-bi"], data=b"hello")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy_stdin.read_bytes(), b"hello")
        self.assertNotIn("--primary", self.copied_args())

    def test_xsel_clustered_output(self):
        self.paste_data.write_bytes(b"hello")
        result = self.invoke([str(BIN / "xsel"), "-ob"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"hello")
        self.assertIn("-n", self.pasted_args())
        self.assertNotIn("--primary", self.pasted_args())

    def test_xsel_primary_output(self):
        self.paste_data.write_bytes(b"p")
        result = self.invoke([str(BIN / "xsel"), "-p", "-o"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--primary", self.pasted_args())

    def test_xsel_clear(self):
        result = self.invoke([str(BIN / "xsel"), "-bc"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--clear", self.copied_args())

    def test_xsel_clear_primary(self):
        result = self.invoke([str(BIN / "xsel"), "-pc"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--primary", self.copied_args())
        self.assertIn("--clear", self.copied_args())

    def test_xsel_long_forms(self):
        result = self.invoke([str(BIN / "xsel"), "--clipboard", "--input"], data=b"x")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy_stdin.read_bytes(), b"x")

    def test_xsel_append_concatenates_the_current_value(self):
        self.paste_data.write_bytes(b"old")
        result = self.invoke([str(BIN / "xsel"), "-ba"], data=b"new")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.copy_stdin.read_bytes(), b"oldnew")

    # fallback sem Wayland

    def test_xclip_falls_back_to_the_real_binary_without_wayland(self):
        result = self.invoke(
            [str(BIN / "xclip"), "-selection", "clipboard", "-o"],
            wayland=False,
            XCLIP_REAL=str(self.bindir / "real-xclip"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), b"real-xclip")
        self.assertEqual(
            self.real_log.read_text(encoding="utf-8").splitlines(),
            ["-selection", "clipboard", "-o"],
        )

    def test_xsel_falls_back_to_the_real_binary_without_wayland(self):
        result = self.invoke(
            [str(BIN / "xsel"), "-b", "-o"],
            wayland=False,
            XSEL_REAL=str(self.bindir / "real-xsel"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), b"real-xsel")

    def test_shell_wrappers_have_valid_syntax(self):
        for name in ("xclip", "xsel"):
            result = subprocess.run(
                ["sh", "-n", str(BIN / name)], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, f"{name}: {result.stderr}")

    def test_scripts_are_executable(self):
        for name in ("xclip", "xsel", "clipboard-menu"):
            self.assertTrue(os.access(BIN / name, os.X_OK), name)


class Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class MenuTests(unittest.TestCase):
    """clipboard-menu com cliphist/rofi/wl-copy mockados."""

    def setUp(self):
        self.calls: list[tuple[list[str], dict]] = []
        self.which = {tool: f"/usr/bin/{tool}" for tool in
                      ("cliphist", "rofi", "wl-copy", "notify-send")}
        self.list_results = [
            Proc(
                0,
                "1\ttext/plain;charset=utf-8\tfoo\n"
                "2\timage/png\t[[ binary data 1 KiB png 800x600 ]]\n",
            )
        ]
        self.list_index = 0
        self.decode_result = Proc(0, b"\x89PNG\r\n", b"")
        self.rofi_result = Proc(0, "2\t[[ binary data 1 KiB png 800x600 ]]\n")

    def fake_which(self, name: str):
        return self.which.get(name)

    def fake_run(self, args, **kwargs):
        args = list(args)
        self.calls.append((args, kwargs))
        if args[0] == "cliphist" and len(args) > 1 and args[1] == "list":
            index = min(self.list_index, len(self.list_results) - 1)
            self.list_index += 1
            return self.list_results[index]
        if args[0] == "cliphist" and len(args) > 1 and args[1] == "decode":
            return self.decode_result
        if args[0] == "rofi" and "-e" in args:
            return Proc(0)
        if args[0] == "rofi":
            return self.rofi_result
        if args[0] in ("wl-copy", "notify-send"):
            return Proc(0)
        raise AssertionError(f"comando inesperado: {args}")

    def patches(self):
        return (
            mock.patch.object(menu_mod.shutil, "which", side_effect=self.fake_which),
            mock.patch.object(menu_mod.subprocess, "run", side_effect=self.fake_run),
        )

    def test_image_item_is_copied_with_its_mime(self):
        which, run = self.patches()
        with which, run:
            self.assertEqual(menu_mod.main(), 0)

        decode = [call for call in self.calls if call[0][:2] == ["cliphist", "decode"]]
        self.assertEqual(len(decode), 1)
        self.assertEqual(decode[0][0], ["cliphist", "decode", "2"])
        copy = [call for call in self.calls if call[0][0] == "wl-copy"]
        self.assertEqual(len(copy), 1)
        self.assertEqual(copy[0][0], ["wl-copy", "--type", "image/png"])
        self.assertEqual(copy[0][1]["input"], b"\x89PNG\r\n")
        rofi = [call for call in self.calls if call[0][0] == "rofi" and "-dmenu" in call[0]]
        self.assertEqual(rofi[0][0][:5], ["rofi", "-dmenu", "-i", "-no-custom", "-p"])
        self.assertIn("1\tfoo", rofi[0][1]["input"])
        self.assertNotIn("image/png", rofi[0][1]["input"])

    def test_cancel_does_not_touch_the_clipboard(self):
        self.rofi_result = Proc(1, "")
        which, run = self.patches()
        with which, run:
            self.assertEqual(menu_mod.main(), 0)
        self.assertFalse([call for call in self.calls if call[0][0] == "wl-copy"])

    def test_empty_history_is_a_noop(self):
        self.list_results = [Proc(0, "")]
        which, run = self.patches()
        with which, run:
            self.assertEqual(menu_mod.main(), 0)
        self.assertFalse([call for call in self.calls if call[0][0] == "rofi"])

    def test_missing_cliphist_shows_a_clear_message(self):
        self.which["cliphist"] = None
        stderr = io.StringIO()
        which, run = self.patches()
        with which, run, contextlib.redirect_stderr(stderr):
            self.assertEqual(menu_mod.main(), 1)
        self.assertIn("cliphist", stderr.getvalue())
        errors = [
            call for call in self.calls
            if call[0][0] == "rofi" and "-e" in call[0]
        ]
        self.assertEqual(len(errors), 1)
        self.assertIn("cliphist", errors[0][0][2])

    def test_old_cliphist_falls_back_to_id_and_preview(self):
        self.list_results = [
            Proc(1, "", "flag provided but not defined: -fields"),
            Proc(0, "7\told item\n"),
        ]
        self.rofi_result = Proc(0, "7\told item\n")
        which, run = self.patches()
        with which, run:
            self.assertEqual(menu_mod.main(), 0)
        copy = [call for call in self.calls if call[0][0] == "wl-copy"]
        self.assertEqual(copy[0][0], ["wl-copy"])
        self.assertEqual(copy[0][1]["input"], b"\x89PNG\r\n")

    def test_decode_failure_is_reported(self):
        self.decode_result = Proc(1, b"", b"boom")
        stderr = io.StringIO()
        which, run = self.patches()
        with which, run, contextlib.redirect_stderr(stderr):
            self.assertEqual(menu_mod.main(), 1)
        self.assertIn("cliphist decode", stderr.getvalue())

    def test_python_script_has_valid_syntax(self):
        compile(MENU_SCRIPT.read_text(encoding="utf-8"), "clipboard-menu", "exec")


class SwayConfigTests(unittest.TestCase):
    def binding_keys(self) -> list[str]:
        keys: list[str] = []
        for line in SWAY_CONF.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line.startswith("bindsym "):
                continue
            tokens = line.split()
            index = 1
            while index < len(tokens) and tokens[index].startswith("--"):
                index += 1
            if index < len(tokens):
                keys.append(tokens[index])
        return keys

    def test_history_binding_is_unique_and_splitv_is_kept(self):
        keys = self.binding_keys()
        self.assertEqual(keys.count("$mod+Shift+v"), 1)
        self.assertIn("$mod+v", keys)

    def test_history_binding_runs_the_menu(self):
        text = SWAY_CONF.read_text(encoding="utf-8")
        self.assertRegex(
            text,
            r"(?m)^bindsym \$mod\+Shift\+v exec ~/\.local/bin/clipboard-menu$",
        )

    def test_sway_starts_the_clipboard_units(self):
        text = SWAY_CONF.read_text(encoding="utf-8")
        self.assertIn(
            "systemctl --user start wl-clip-persist.service cliphist.service", text
        )
        self.assertIn("systemctl --user import-environment WAYLAND_DISPLAY", text)


class UnitsAndPackagesTests(unittest.TestCase):
    def test_units_exist_with_restart_and_expected_exec(self):
        expected = {
            "cliphist.service": (
                "ExecStart=/usr/bin/wl-paste --watch /usr/bin/cliphist store"
            ),
            "wl-clip-persist.service": (
                "ExecStart=/usr/bin/wl-clip-persist --clipboard regular"
            ),
        }
        for name, exec_line in expected.items():
            path = UNIT_DIR / name
            self.assertTrue(path.is_file(), path)
            text = path.read_text(encoding="utf-8")
            self.assertIn(exec_line, text)
            self.assertIn("Restart=on-failure", text)
            self.assertIn("Type=simple", text)

    def test_arch_base_has_the_clipboard_packages_in_order(self):
        packages = [
            line.strip()
            for line in ARCH_BASE.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        for name in ("cliphist", "wl-clip-persist", "wl-clipboard"):
            self.assertIn(name, packages)
        self.assertEqual(packages, sorted(packages))

    def test_ghostty_blocks_osc52_writes_and_keeps_reads(self):
        # A escrita por OSC 52 deixa o cache do GDK velho e quebra o Ctrl+Shift+V
        # no Ghostty 1.4 (ghostty#13903 / #14932); a leitura continua para o Claude Code.
        text = GHOSTTY_CONF.read_text(encoding="utf-8")
        self.assertIn("clipboard-write = deny", text)
        self.assertIn("clipboard-read = allow", text)
        self.assertIn("copy-on-select = both", text)


class DocsTests(unittest.TestCase):
    def test_docs_explain_the_single_mechanism_and_the_bridge(self):
        text = DOCS.read_text(encoding="utf-8")
        for token in (
            "cliphist",
            "wl-clip-persist",
            "xclip",
            "xsel",
            "clipboard-menu",
            "Super+Shift+V",
            "Limitações da ponte",
        ):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
