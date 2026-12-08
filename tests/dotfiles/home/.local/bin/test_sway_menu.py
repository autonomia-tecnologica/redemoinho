"""Testes do sway-menu: o wrapper chamado pelo Sway e pela Waybar.

O nwg-menu e o catcher são substituídos por stubs no PATH; nada abre janela.
O catcher real (GtkLayerShell) só se confere no guest; aqui ficam a ordem de
mapeamento, o clique fora, o toggle pelo logo e os flags do nwg-menu.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BIN = ROOT / "dotfiles/home/.local/bin"
SCRIPT = BIN / "sway-menu"
CATCHER = BIN / "sway-menu-catcher"

MENU_STUB = """#!/usr/bin/env bash
set -eu
dump="$DUMP_DIR"
printf '%s\\n' "$@" > "$dump/menu-args"
lock="$XDG_RUNTIME_DIR/nwg-menu.lock"
if [ -s "$lock" ]; then
    other="$(cat "$lock")"
    if [ "$other" != "$$" ] && kill -0 "$other" 2>/dev/null; then
        printf 'menu-toggle %s\\n' "$other" >> "$dump/events"
        kill -TERM "$other" 2>/dev/null || true
        exit 0
    fi
fi
printf '%s' "$$" > "$lock"
printf 'menu-start %s\\n' "$$" >> "$dump/events"
trap 'printf "menu-term %s\\n" "$$" >> "$dump/events"; exit 0' TERM
while :; do
    if [ -e "$dump/menu-exit" ]; then
        printf 'menu-exit %s\\n' "$$" >> "$dump/events"
        exit 0
    fi
    sleep 0.02
done
"""

MENU_IMMEDIATE = """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$@" > "$DUMP_DIR/menu-args"
printf 'menu-start %s\\n' "$$" >> "$DUMP_DIR/events"
exit 0
"""

CATCHER_STUB = """#!/usr/bin/env bash
set -eu
dump="$DUMP_DIR"
printf '%s\\n' "$@" > "$dump/catcher-args"
printf 'catcher-start %s\\n' "$$" >> "$dump/events"
ready=
while [ $# -gt 0 ]; do
    case "$1" in
        --ready-file) ready="$2"; shift 2 ;;
        *) shift ;;
    esac
done
[ -n "$ready" ] || exit 2
printf '%s' "$$" > "$ready"
trap 'printf "catcher-term %s\\n" "$$" >> "$dump/events"; exit 0' TERM
while :; do
    if [ -e "$dump/click-outside" ]; then
        printf 'catcher-click %s\\n' "$$" >> "$dump/events"
        exit 0
    fi
    sleep 0.02
done
"""

CATCHER_FAIL = """#!/usr/bin/env bash
printf 'catcher-fail %s\\n' "$$" >> "$DUMP_DIR/events"
exit 1
"""


def cache_root() -> pathlib.Path:
    root = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or (pathlib.Path.home() / ".cache"))
    root.mkdir(parents=True, exist_ok=True)
    return root


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class SwayMenuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sway-menu-test-", dir=cache_root())
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.bin_dir = self.base / "bin"
        self.bin_dir.mkdir()
        self.runtime = self.base / "run"
        self.runtime.mkdir()
        self.dump = self.base / "dump"
        self.dump.mkdir()
        self.events = self.dump / "events"
        self.events.write_text("", encoding="utf-8")
        self.env = {
            **os.environ,
            "PATH": f"{self.bin_dir}:{os.environ.get('PATH', '')}",
            "XDG_RUNTIME_DIR": str(self.runtime),
            "DUMP_DIR": str(self.dump),
        }
        self.env.pop("SWAY_MENU_CATCHER", None)

    def write_stub(self, name, body):
        path = self.bin_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def install_menu(self, body=MENU_STUB):
        self.write_stub("nwg-menu", body)

    def install_catcher(self, body=CATCHER_STUB):
        path = self.write_stub("sway-menu-catcher", body)
        self.env["SWAY_MENU_CATCHER"] = str(path)

    def event_names(self):
        return [line.split(" ", 1)[0] for line in self.events.read_text(encoding="utf-8").splitlines()]

    def wait_value(self, getter, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = getter()
            if value is not None:
                return value
            time.sleep(0.02)
        self.fail(f"timeout; eventos: {self.events.read_text(encoding='utf-8')!r}")

    def wait_event(self, name, timeout=5.0):
        self.wait_value(
            lambda: True if name in self.event_names() else None,
            timeout=timeout,
        )

    def wait_menu_pid(self):
        def read():
            try:
                text = (self.runtime / "nwg-menu.lock").read_text(encoding="utf-8")
            except FileNotFoundError:
                return None
            return int(text) if text.isdigit() and pid_alive(int(text)) else None

        return self.wait_value(read)

    def start_wrapper(self):
        return subprocess.Popen(
            [str(SCRIPT)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.env,
        )

    def finish(self, proc):
        _out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 0, err)

    def run_wrapper(self, timeout=10):
        return subprocess.run(
            [str(SCRIPT)], capture_output=True, text=True, env=self.env, timeout=timeout
        )

    def test_is_executable_and_uses_nwg_menu(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("nwg-menu", text)
        self.assertNotRegex(text, r"redemoinho-(menu|mode|theme)")

    def test_passes_the_desktop_flags_without_k(self):
        self.install_menu(MENU_IMMEDIATE)
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = (self.dump / "menu-args").read_text(encoding="utf-8").splitlines()
        expected = [
            "-wm", "sway",
            "-term", "ghostty",
            "-fm", "dolphin",
            "-cmd-lock", "swaylock -f -c 000000",
            "-cmd-logout", "swaymsg exit",
            "-cmd-restart", "systemctl reboot",
            "-cmd-shutdown", "systemctl poweroff",
            "-mb", "31",
        ]
        self.assertEqual(args[:len(expected)], expected)
        self.assertNotIn("-k", args)

    def test_opens_with_the_catcher_mapped_first(self):
        self.install_menu()
        self.install_catcher()
        proc = self.start_wrapper()
        self.wait_event("menu-start")
        (self.dump / "menu-exit").touch()
        self.finish(proc)

        names = self.event_names()
        self.assertLess(names.index("catcher-start"), names.index("menu-start"))
        self.assertIn("catcher-term", names)
        self.assertIn("menu-exit", names)

        catcher_args = (self.dump / "catcher-args").read_text(encoding="utf-8").splitlines()
        self.assertEqual(catcher_args[0], "--bar-height")
        self.assertEqual(catcher_args[1], "29")
        self.assertEqual(catcher_args[2], "--ready-file")

    def test_click_outside_closes_the_menu(self):
        self.install_menu()
        self.install_catcher()
        proc = self.start_wrapper()
        self.wait_event("menu-start")
        menu_pid = self.wait_menu_pid()
        (self.dump / "click-outside").touch()
        self.finish(proc)

        names = self.event_names()
        self.assertIn("catcher-click", names)
        self.assertIn("menu-term", names)
        self.assertFalse(pid_alive(menu_pid))

    def test_logo_toggle_closes_without_duplicating(self):
        self.install_menu()
        self.install_catcher()
        first = self.start_wrapper()
        self.wait_event("menu-start")
        menu_pid = self.wait_menu_pid()

        second = self.run_wrapper()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.finish(first)

        names = self.event_names()
        self.assertEqual(names.count("menu-start"), 1)
        self.assertEqual(names.count("catcher-start"), 1)
        self.assertIn("menu-toggle", names)
        self.assertIn("menu-term", names)
        self.assertFalse(pid_alive(menu_pid))

    def test_menu_exit_stops_the_catcher(self):
        self.install_menu()
        self.install_catcher()
        proc = self.start_wrapper()
        self.wait_event("menu-start")
        ready = list(self.runtime.glob("sway-menu-ready.*"))
        self.assertEqual(len(ready), 1)
        catcher_pid = int(ready[0].read_text(encoding="utf-8"))
        (self.dump / "menu-exit").touch()
        self.finish(proc)

        self.assertIn("catcher-term", self.event_names())
        self.assertFalse(pid_alive(catcher_pid))

    def test_missing_catcher_still_opens_the_menu(self):
        self.install_menu(MENU_IMMEDIATE)
        self.env["SWAY_MENU_CATCHER"] = str(self.base / "sem-catcher")
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("menu-start", self.event_names())
        self.assertNotIn("catcher-start", self.event_names())

    def test_catcher_that_dies_before_ready_does_not_block(self):
        self.install_menu()
        self.install_catcher(CATCHER_FAIL)
        proc = self.start_wrapper()
        self.wait_event("menu-start")
        (self.dump / "menu-exit").touch()
        self.finish(proc)
        names = self.event_names()
        self.assertIn("catcher-fail", names)
        self.assertIn("menu-start", names)

    def test_catcher_overlay_keeps_the_bar_out(self):
        self.assertTrue(os.access(CATCHER, os.X_OK), CATCHER)
        source = CATCHER.read_text(encoding="utf-8")
        compile(source, str(CATCHER), "exec")
        for needle in (
            "GtkLayerShell.Layer.TOP",
            "GtkLayerShell.set_exclusive_zone(self, -1)",
            "GtkLayerShell.KeyboardMode.NONE",
            "GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, bar_height)",
            "button-release-event",
            "--bar-height",
            "--ready-file",
        ):
            self.assertIn(needle, source)

    def test_desktop_packages_include_pygobject(self):
        packages = (ROOT / "dotfiles/pkg/arch-base.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("python-gobject", packages)

    def test_falls_back_to_rofi_drun_without_nwg_menu(self):
        dumped = self.dump / "rofi-args"
        fake = self.write_stub("rofi", "#!/bin/sh\nprintf '%s\\n' \"$@\" > " + str(dumped) + "\n")
        self.assertTrue(fake.exists())
        result = subprocess.run(
            [shutil.which("bash"), str(SCRIPT)], capture_output=True, text=True,
            env={**os.environ, "PATH": str(self.bin_dir)}, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dumped.read_text(encoding="utf-8").split("\n")[:2], ["-show", "drun"])

    def test_call_sites_use_the_wrapper(self):
        sway = (ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf").read_text(
            encoding="utf-8")
        waybar = (ROOT / "dotfiles/home/.config/waybar/config.jsonc").read_text(
            encoding="utf-8")
        self.assertIn("set $menu ~/.local/bin/sway-menu", sway)
        self.assertIn('"on-click": "~/.local/bin/sway-menu"', waybar)
        self.assertNotRegex(sway + waybar, r"redemoinho-(menu|mode|theme)")
        self.assertNotIn("menu.rasi", sway + waybar)


if __name__ == "__main__":
    unittest.main()
