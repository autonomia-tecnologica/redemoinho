"""Layout, serial frames and Wayland encoding, without a compositor or a board."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
CLI = ROOT / "tools/desktop/redemoinho-cli"
sys.path[:0] = [str(CLI), str(CLI / "crossing"), str(CLI / "crossing/firmware")]

import protocol  # noqa: E402
from redemoinho_crossing import config, flash, geometry, keys, link, wire  # noqa: E402


def settings(edge="bottom", offset=300.0, start=300.0, end=590.0):
    return {"schema": 1, "target": {"width_mm": 300.0, "height_mm": 190.0, "offset_mm": offset},
            "crossing": {"output": "A", "edge": edge, "from_mm": start, "to_mm": end,
                         "monitor_width_mm": None}, "speed": 1.0, "push_px": 40}


def monitor(name, x=0, y=0):
    return {"name": name, "x": x, "y": y, "width": 2560, "height": 1440,
            "width_mm": 597, "height_mm": 336}


class LayoutTest(unittest.TestCase):
    def test_each_edge_enters_on_the_opposite_side_and_returns_through_it(self):
        out = {"bottom": (0, -9), "top": (0, 9), "right": (-9, 0), "left": (9, 0)}
        for edge, back in out.items():
            with self.subTest(edge=edge):
                layout = geometry.Layout(settings(edge, offset=0, start=0, end=190), 0.25)
                pointer = geometry.Pointer(layout, 100)
                side = {"bottom": (pointer.y, 0), "top": (pointer.y, 190),
                        "right": (pointer.x, 0), "left": (pointer.x, 300)}[edge]
                self.assertEqual(*side)
                self.assertTrue(pointer.move(*back, dragging=True))
                self.assertFalse(pointer.move(*back))

    def test_only_the_declared_stretch_leads_back(self):
        layout = geometry.Layout(settings(start=400), 0.25)
        pointer = geometry.Pointer(layout, 0)
        pointer.move(-9999, 0)
        self.assertTrue(pointer.move(0, -50))

    def test_entry_keeps_the_place_and_the_pointer_stays_inside(self):
        layout = geometry.Layout(settings(), 0.25)
        pointer = geometry.Pointer(layout, layout.length / 2)
        self.assertAlmostEqual(pointer.x, 145, delta=1)
        pointer.move(99999, 99999)
        self.assertEqual(pointer.absolute(), (32767, 32767))


class ConfigTest(unittest.TestCase):
    def test_default_is_valid_and_survives_the_file(self):
        monitors = [monitor("A"), monitor("B", x=2560)]
        data = config.default(monitors)
        self.assertEqual(data["crossing"]["output"], "B")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ext" / "crossing.json"
            config.save(path, data)
            self.assertEqual(config.validate(config.load(path), monitors), data)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_refuses_what_it_does_not_know(self):
        for change in ({"extra": 1}, {"speed": 99}, {"speed": "1"}):
            with self.assertRaises(config.ConfigError):
                config.validate({**settings(), **change})
        with self.assertRaises(config.ConfigError):
            config.validate(settings(start=0))

    def test_refuses_missing_monitor_and_inner_edge(self):
        config.validate(settings(), [monitor("A")])
        for monitors in ([monitor("B")], [monitor("A"), monitor("B", y=1440)]):
            with self.assertRaises(config.ConfigError):
                config.validate(settings(), monitors)


class FlashTest(unittest.TestCase):
    def test_finds_the_board_by_content_and_writes_boot_last(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            drive, firmware = root / "FAEA-162D", root / "firmware"
            drive.mkdir()
            firmware.mkdir()
            (drive / "boot_out.txt").write_text("Adafruit CircuitPython\nBoard ID:s3\n")
            for name in flash.ORDER:
                (firmware / name).write_text(name)
            mounts = root / "mounts"
            mounts.write_text(f"/dev/sda1 {drive} vfat rw 0 0\n/dev/sdb1 {root} vfat rw 0 0\n")
            self.assertEqual(flash.find_drives(mounts), [drive])
            self.assertEqual(flash.board_name(drive), "s3")
            written = []
            flash.write(drive, firmware, lambda done, total: written.append(flash.ORDER[done - 1]))
            self.assertEqual(written[-1], "boot.py")


class ProtocolTest(unittest.TestCase):
    def test_linux_frames_are_what_the_board_accepts(self):
        report = (255, 135, 0, 0, 0, 0, 0)
        sent = link.mouse_frame(1, 32767, 5, -3) + link.keyboard_frame(report)
        lines = protocol.Lines().feed(sent.decode())
        self.assertEqual([protocol.parse(line) for line in lines],
                         [("M", (1, 32767, 5, -3)), ("K", report)])

    def test_rejects_anything_else(self):
        for line in ("", "K 1 2 3 4", "M 1 2 3", "M 1 2 3 x", "M 40000 0 0 0", "M 0 0 32 0"):
            self.assertIsNone(protocol.parse(line), line)

    def test_drops_long_lines_and_joins_chunks(self):
        lines = protocol.Lines()
        self.assertEqual(lines.feed("x" * 100 + "\nM 1 1"), [])
        self.assertEqual(lines.feed(" 0 0\n"), ["M 1 1 0 0"])


class CoalesceTest(unittest.TestCase):
    def test_keeps_only_the_latest_position_but_every_click(self):
        move = lambda x, buttons=0: ("M", (x, 0, buttons, 0))  # noqa: E731
        messages = [move(1), move(2), move(3, 1), move(4, 1), move(5)]
        self.assertEqual(protocol.coalesce(messages), [move(2), move(4, 1), move(5)])


class KeyboardTest(unittest.TestCase):
    def test_modifiers_and_keys_make_the_report(self):
        keyboard = keys.Keyboard()
        keyboard.change(125, True)  # Super is Command on macOS
        keyboard.change(46, True)  # C
        self.assertEqual(keyboard.report(), (8, 0x06, 0, 0, 0, 0, 0))
        keyboard.change(46, False)
        keyboard.change(125, False)
        self.assertEqual(keyboard.report(), (0,) * 7)

    def test_escape_goes_to_the_target_unless_ctrl_and_alt_are_down(self):
        keyboard = keys.Keyboard()
        self.assertFalse(keyboard.leaves(1, True))
        keyboard.change(29, True)
        keyboard.change(56, True)
        self.assertTrue(keyboard.leaves(1, True))

    def test_every_usage_fits_the_protocol(self):
        self.assertLessEqual(max(keys.USAGES.values()), 135)


class WireTest(unittest.TestCase):
    def test_event_round_trip_and_partial_data(self):
        data = wire.message(7, 2, wire.uint(3), wire.string("wl_seat"), wire.fixed(-1.5))
        events, rest = wire.split(data + data[:5])
        self.assertEqual(rest, data[:5])
        object_id, opcode, body = events[0]
        reader = wire.Reader(body)
        self.assertEqual((object_id, opcode), (7, 2))
        self.assertEqual((reader.uint(), reader.string(), reader.fixed()), (3, "wl_seat", -1.5))


if __name__ == "__main__":
    unittest.main()
