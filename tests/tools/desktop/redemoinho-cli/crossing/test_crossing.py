"""Layout, serial frames and Wayland encoding, without a compositor or a board."""

import itertools
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
CLI = ROOT / "tools/desktop/redemoinho-cli"
sys.path[:0] = [str(CLI), str(CLI / "crossing"), str(CLI / "crossing/firmware")]

import protocol  # noqa: E402
from redemoinho_crossing import (  # noqa: E402
    channel, command, config, edge, flash, geometry, keys, link, text, wire,
)


def settings(edge="bottom", offset=300.0, start=300.0, end=590.0, mode="absolute", screens=None,
             layout="br"):
    return {"schema": 1, "target": {"width_mm": 300.0, "height_mm": 190.0, "offset_mm": offset,
                                    "screens": [] if screens is None else screens},
            "crossing": {"output": "A", "edge": edge, "from_mm": start, "to_mm": end,
                         "monitor_width_mm": None}, "mode": mode, "speed": 1.0, "push_px": 40,
            "layout": layout}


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

    def test_absolute_mode_moves_the_same_physical_size(self):
        host = {"name": "A", "x": 0, "y": 0, "width": 2000, "height": 1000,
                "width_mm": 500.0, "height_mm": 250.0}
        layout = geometry.Layout(settings(offset=0, start=0, end=190, mode="absolute"), 0.25, host)
        pointer = geometry.Pointer(layout, 0)
        pointer.move(40, 20, dragging=True)
        self.assertAlmostEqual(pointer.x, 10.0)
        self.assertAlmostEqual(pointer.y, 5.0)

    def test_relative_mode_moves_the_same_screen_fraction_away_from_the_edge(self):
        host = {"name": "A", "x": 0, "y": 0, "width": 2000, "height": 1000,
                "width_mm": 500.0, "height_mm": 250.0}
        layout = geometry.Layout(settings(offset=0, start=0, end=190, mode="relative"), 0.25, host)
        pointer = geometry.Pointer(layout, 0, speed=2.0)
        pointer.move(200, 100, dragging=True)
        self.assertAlmostEqual(pointer.x, 100.0)  # along the edge: physical
        self.assertAlmostEqual(pointer.y, 38.0)

    def test_leaving_the_right_corner_returns_to_the_right_side_in_both_modes(self):
        host = {"name": "A", "x": 0, "y": 0, "width": 2000, "height": 1000,
                "width_mm": 500.0, "height_mm": 250.0}
        for mode in ("absolute", "relative"):
            with self.subTest(mode=mode):
                layout = geometry.Layout(settings(offset=0, start=0, end=300, mode=mode), 0.25, host)
                pointer = geometry.Pointer(layout, 0)
                pointer.move(100000, 0, dragging=True)
                self.assertFalse(pointer.move(0, -10))
                self.assertEqual(layout.return_point(pointer), (1200.0, -20))

    def test_additional_target_screens_extend_the_absolute_area(self):
        host = {"name": "A", "x": 0, "y": 0, "width": 2000, "height": 1000,
                "width_mm": 500.0, "height_mm": 250.0}
        extra = [{"width_mm": 200.0, "height_mm": 190.0, "x_mm": 300.0, "y_mm": 0.0}]
        layout = geometry.Layout(settings(offset=0, start=0, end=300, screens=extra), 0.25, host)
        pointer = geometry.Pointer(layout, 0)
        self.assertEqual(pointer.absolute(), (0, 0))
        pointer.move(2000, 0, dragging=True)
        self.assertAlmostEqual(pointer.x, 500.0)
        self.assertEqual(pointer.absolute(), (32767, 0))
        self.assertTrue(pointer.move(0, -10))

    def test_additional_target_screen_on_the_left_shifts_the_absolute_origin(self):
        host = {"name": "A", "x": 0, "y": 0, "width": 2000, "height": 1000,
                "width_mm": 500.0, "height_mm": 250.0}
        extra = [{"width_mm": 200.0, "height_mm": 190.0, "x_mm": -200.0, "y_mm": 0.0}]
        layout = geometry.Layout(settings(offset=0, start=0, end=300, screens=extra), 0.25, host)
        pointer = geometry.Pointer(layout, 0)
        self.assertEqual(pointer.absolute()[0], round(200 / 500 * geometry.ABSOLUTE_MAX))
        pointer.move(-2000, 0, dragging=True)
        self.assertAlmostEqual(pointer.x, -200.0)
        self.assertEqual(pointer.absolute()[0], 0)


class FakeWayland:
    def __init__(self):
        self.next, self.sent = 10, []

    def new(self, handler=None):
        object_id = self.next
        self.next += 1
        return object_id

    def send(self, object_id, opcode, *arguments, fd=None):
        self.sent.append((object_id, opcode, b"".join(arguments)))


class FakeSession:
    def __init__(self):
        self.wl = FakeWayland()
        self.globals = {"wl_compositor": 2, "zwlr_layer_shell_v1": 3, "wl_seat": 4,
                        "zwp_relative_pointer_manager_v1": 5, "zwlr_virtual_pointer_manager_v1": 6}

    def monitors(self):
        return [{"name": "A", "x": 0, "y": 0, "width": 1920, "height": 1080},
                {"name": "B", "x": 1920, "y": 0, "width": 1920, "height": 1080}]


class EdgeTest(unittest.TestCase):
    def test_release_warps_the_host_pointer_to_the_surface_position(self):
        session = FakeSession()
        strip = edge.Edge(session)
        output = types.SimpleNamespace(proxy=99, x=1920, y=0, width=1920, height=1080)
        strip.show(None, output, (2 | 4, (0, 0, 0, 0), 968, 1))
        strip.release(968, -20)
        calls = [body for object_id, opcode, body in session.wl.sent
                 if object_id == strip.virtual and opcode == 1]
        self.assertEqual(len(calls), 1)
        reader = wire.Reader(calls[0])
        reader.uint()  # timestamp
        self.assertEqual((reader.uint(), reader.uint(), reader.uint(), reader.uint()),
                         (2888, 1059, 3840, 1080))


def real_monitor(name="B", x=1920):
    """A 27 inch 1080p panel as the compositor reports it."""
    return {"name": name, "x": x, "y": 0, "width": 1920, "height": 1080,
            "width_mm": 600, "height_mm": 340}


def real_settings(mode="absolute", edge="bottom"):
    """A 14 inch MacBook panel at the start of a monitor edge."""
    data = settings(edge, offset=0, start=0,
                    end=302.4 if edge in ("top", "bottom") else 196.4, mode=mode)
    data["target"].update(width_mm=302.4, height_mm=196.4)
    return data


class RealSizesTest(unittest.TestCase):
    """The millimetres typed in settings, checked on real panel sizes from entry to exit."""

    def layout(self, mode="absolute", edge="bottom"):
        host = real_monitor()
        pixels, millimetres = config.along(edge, host)
        return geometry.Layout(real_settings(mode, edge), millimetres / pixels, host)

    def test_strip_has_the_physical_size_of_the_target_on_every_edge(self):
        for name, size in {"bottom": (968, 1), "top": (968, 1),
                           "left": (1, 624), "right": (1, 624)}.items():
            with self.subTest(edge=name):
                self.assertEqual(self.layout(edge=name).surface()[2:], size)

    def test_both_modes_exit_where_the_hand_took_it(self):
        cases = ((0, 0), (100, 500), (900, -500), (484, 400), (967, -967))
        for mode, (entry, moved) in itertools.product(config.MODES, cases):
            with self.subTest(mode=mode, entry=entry, moved=moved):
                session = FakeSession()
                session.globals["zwp_pointer_constraints_v1"] = 7
                monitors = [real_monitor("A", 0), real_monitor()]
                session.monitors = lambda: monitors
                strip = edge.Edge(session)
                layout = self.layout(mode)
                crossing = command.Crossing(strip, layout, mock.Mock(), 1.0, 40, lambda key: None)
                output = types.SimpleNamespace(proxy=99, **real_monitor())
                strip.show(crossing, output, layout.surface())
                strip.entry = (float(entry), 0.0)
                crossing.enter()
                crossing.motion(0, 40)
                crossing.motion(0, 200)
                crossing.motion(moved, 0)
                crossing.motion(0, -999)
                self.assertIsNone(crossing.target)
                warp = [body for object_id, opcode, body in session.wl.sent
                        if object_id == strip.virtual and opcode == 1][-1]
                reader = wire.Reader(warp)
                reader.uint()  # timestamp
                x, y, width, height = (reader.uint() for _ in range(4))
                self.assertAlmostEqual(x, 1920 + entry + moved, delta=1)
                self.assertEqual((y, width, height), (1059, 3840, 1080))

    def test_side_edges_keep_the_place_in_both_modes(self):
        for mode, name in itertools.product(config.MODES, ("left", "right")):
            with self.subTest(mode=mode, edge=name):
                layout = self.layout(mode, name)
                pointer = geometry.Pointer(layout, 100)
                pointer.move(0, 300, dragging=True)
                self.assertAlmostEqual(layout.return_point(pointer)[1], 400)

    def test_relative_mode_crosses_the_target_height_with_the_monitor_height(self):
        pointer = geometry.Pointer(self.layout("relative"), 0)
        pointer.move(484, 540, dragging=True)
        self.assertAlmostEqual(pointer.x, 302.4 / 2, delta=0.2)
        self.assertAlmostEqual(pointer.y, 196.4 / 2)
        pointer.move(484, 540, dragging=True)
        self.assertEqual(pointer.absolute(), (32767, 32767))


class ConfigTest(unittest.TestCase):
    def test_default_is_valid_and_survives_the_file(self):
        monitors = [monitor("A"), monitor("B", x=2560)]
        data = config.default(monitors)
        self.assertEqual(data["crossing"]["output"], "B")
        self.assertEqual(data["mode"], "absolute")
        self.assertEqual(data["layout"], "br")
        self.assertEqual(data["target"]["screens"], [])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ext" / "crossing.json"
            config.save(path, data)
            self.assertEqual(config.validate(config.load(path), monitors), data)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_refuses_what_it_does_not_know(self):
        for change in ({"extra": 1}, {"speed": 99}, {"speed": "1"}, {"mode": "other"},
                       {"layout": "other"}):
            with self.assertRaises(config.ConfigError):
                config.validate({**settings(), **change})
        with self.assertRaises(config.ConfigError):
            config.validate(settings(start=0))
        for layout in ("br", "us", "mac", "linux"):
            config.validate(settings(layout=layout))

    def test_old_file_without_layout_loads_with_default(self):
        monitors = [monitor("A")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ext" / "crossing.json"
            data = config.default(monitors)
            data.pop("layout")
            config.save(path, data)
            self.assertEqual(config.load(path)["layout"], "br")

    def test_refuses_missing_monitor_and_inner_edge(self):
        config.validate(settings(), [monitor("A")])
        for monitors in ([monitor("B")], [monitor("A"), monitor("B", y=1440)]):
            with self.assertRaises(config.ConfigError):
                config.validate(settings(), monitors)

    def test_accepts_additional_target_screens_and_refuses_bad_ones(self):
        extra = [{"width_mm": 597.0, "height_mm": 336.0, "x_mm": 300.0, "y_mm": 10.0}]
        config.validate(settings(screens=extra))
        for screens in ([{"width_mm": 10, "height_mm": 336.0, "x_mm": 0, "y_mm": 0}],
                        [{"width_mm": 597.0, "height_mm": 336.0, "x_mm": 0}],
                        {"width_mm": 597.0}):
            with self.assertRaises(config.ConfigError):
                config.validate(settings(screens=screens))

    def test_stored_settings_are_reloaded_when_the_file_changes(self):
        monitors = [monitor("A")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ext" / "crossing.json"
            config.save(path, config.default(monitors))
            stored = command.Stored(None, path)
            self.assertEqual(stored.read(monitors)["mode"], "absolute")
            self.assertFalse(stored.changed())
            config.save(path, {**config.default(monitors), "mode": "relative"})
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1000))
            self.assertTrue(stored.changed())
            self.assertEqual(stored.read(monitors)["mode"], "relative")
            self.assertFalse(stored.changed())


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

    def test_abnt_keys_keep_their_physical_hid_usage(self):
        for code, usage in ((41, 0x35), (86, 0x64), (89, 0x87), (26, 0x2F), (27, 0x30), (43, 0x31)):
            with self.subTest(code=code):
                keyboard = keys.Keyboard()
                self.assertTrue(keyboard.change(code, True))
                self.assertEqual(keyboard.report(), (0, usage, 0, 0, 0, 0, 0))


class TextTest(unittest.TestCase):
    def downs(self, reports):
        return [report[:2] for report in reports[::2]]

    def test_tables_cover_all_printable_ascii_and_newline(self):
        expected = {chr(code) for code in range(0x20, 0x7F)} | {"\n"}
        self.assertEqual(set(text.TABLES["us"]), expected)
        self.assertLessEqual(expected, set(text.TABLES["br"]))
        self.assertIn("ç", text.TABLES["br"])
        self.assertIn("ã", text.TABLES["br"])

    def test_us_reports_keys_and_shift(self):
        self.assertEqual(self.downs(text.reports("a", "us")), [(0, 0x04)])
        self.assertEqual(self.downs(text.reports("A!?", "us")),
                         [(2, 0x04), (2, 0x1E), (2, 0x38)])
        self.assertEqual(self.downs(text.reports("\\/[]", "us")),
                         [(0, 0x31), (0, 0x38), (0, 0x2F), (0, 0x30)])
        self.assertEqual(self.downs(text.reports("\n", "us")), [(0, 0x28)])
        reports = text.reports("a", "us")
        self.assertEqual(reports, [(0, 0x04, 0, 0, 0, 0, 0), (0,) * 7])

    def test_br_uses_abnt2_positions_and_dead_keys(self):
        cases = {"/": (0, 0x87), ";": (0, 0x38), "[": (0, 0x30), "]": (0, 0x31),
                 "\\": (0, 0x64), "'": (0, 0x35), "?": (2, 0x87), "|": (2, 0x64)}
        for char, expected in cases.items():
            with self.subTest(char=char):
                self.assertEqual(self.downs(text.reports(char, "br")), [expected])
        for char, expected in {"^": (2, 0x34), "`": (2, 0x2F), "~": (0, 0x34)}.items():
            with self.subTest(char=char):
                reports = text.reports(char, "br")
                self.assertEqual(self.downs(reports), [expected, (0, 0x2C)])
                self.assertEqual(reports[1::2], [(0,) * 7, (0,) * 7])

    def test_br_types_portuguese_accents_with_dead_keys(self):
        cases = {
            "á": [(0, 0x2F), (0, 0x04)], "Á": [(0, 0x2F), (2, 0x04)],
            "à": [(2, 0x2F), (0, 0x04)], "À": [(2, 0x2F), (2, 0x04)],
            "â": [(2, 0x34), (0, 0x04)], "Â": [(2, 0x34), (2, 0x04)],
            "ã": [(0, 0x34), (0, 0x04)], "Ã": [(0, 0x34), (2, 0x04)],
            "é": [(0, 0x2F), (0, 0x08)], "ê": [(2, 0x34), (0, 0x08)],
            "í": [(0, 0x2F), (0, 0x0C)], "ó": [(0, 0x2F), (0, 0x12)],
            "ô": [(2, 0x34), (0, 0x12)], "õ": [(0, 0x34), (0, 0x12)],
            "ú": [(0, 0x2F), (0, 0x18)], "ü": [(2, 0x23), (0, 0x18)],
            "ç": [(0, 0x33)], "Ç": [(2, 0x33)],
            "É": [(0, 0x2F), (2, 0x08)],
        }
        for char, expected in cases.items():
            with self.subTest(char=char):
                self.assertEqual(self.downs(text.reports(char, "br")), expected)
        text_pt = "Ação, coração, pão, você, português, saída, ônibus, ü."
        reports = text.reports(text_pt, "br")
        self.assertEqual(reports.count((0,) * 7), len(reports) // 2)

    def test_accepts_any_utf8_text_but_refuses_control(self):
        self.assertEqual(text.normalize("a\r\nb\rc"), "a\nb\nc")
        for good in ("Ação çãõéêíóôúü", "中文", "😀", "Olá, 中文 😀 — fim"):
            self.assertEqual(text.normalize(good), good)
        for bad in ("", "\t", "ok\x00", "\x07", "\x7f", "\ud800", None, 1):
            with self.subTest(bad=bad), self.assertRaises(text.TextError):
                text.normalize(bad)

    def test_direct_layouts_point_to_unicode_mode_for_other_chars(self):
        with self.assertRaises(text.TextError) as raised:
            text.reports("ação", "us")
        self.assertEqual(str(raised.exception), "text.needs_abnt2")
        for layout in ("br", "us"):
            with self.subTest(layout=layout), self.assertRaises(text.TextError) as raised:
                text.reports("中", layout)
            self.assertEqual(str(raised.exception), "text.use_unicode")

    def test_unicode_modes_type_any_character(self):
        mac = text.reports("中", "mac")
        self.assertEqual(mac[0], (0x04, 0, 0, 0, 0, 0, 0))
        self.assertEqual([report[1] for report in mac if report[1]],
                         [0x21, 0x08, 0x1F, 0x07])
        self.assertEqual(mac[-1], (0, 0, 0, 0, 0, 0, 0))
        emoji = text.reports("😀", "mac")
        usages = [report[1] for report in emoji if report[1]]
        self.assertEqual(len(usages), 9)
        self.assertEqual(usages.count(0x2E), 1)
        linux = text.reports("中", "linux")
        self.assertEqual(linux[0], (0x03, 0x18, 0, 0, 0, 0, 0))
        self.assertEqual([report[1] for report in linux if report[1]],
                         [0x18, 0x21, 0x08, 0x1F, 0x07, 0x28])

    def test_no_text_mode_emits_start_menu_super(self):
        samples = {"br": "Oi, ação!\n", "us": "Oi, ASCII!\n",
                   "mac": "Oi, ação! 中文 😀\n", "linux": "Oi, ação! 中文 😀\n"}
        for layout, sample in samples.items():
            for report in text.reports(sample, layout):
                with self.subTest(layout=layout, report=report):
                    self.assertEqual(report[0] & 0x88, 0)

    def test_refuses_bad_layout_and_too_long_text(self):
        for bad in ("abnt2", "US", "", None, 1):
            with self.subTest(layout=bad), self.assertRaises(text.TextError):
                text.reports("a", bad)
        with self.assertRaises(text.TextError):
            text.normalize("a" * (text.MAX_TEXT + 1))


class FakeLink:
    def __init__(self):
        self.path = "/dev/null"
        self.sent = []

    def keyboard(self, report):
        self.sent.append(report)


class CrossingTextTest(unittest.TestCase):
    def setUp(self):
        self.link = FakeLink()
        self.crossing = command.Crossing(None, None, self.link, 1.0, 40, lambda key: None)

    def test_types_one_report_per_interval_and_releases(self):
        reports = text.reports("Ab", "us")
        with mock.patch.object(command.time, "monotonic", return_value=10.0) as clock:
            self.assertEqual(self.crossing.start_text(reports), (True, "text.started"))
            self.crossing.tick()
            self.assertEqual(self.link.sent, [reports[0]])
            clock.return_value = 10.0 + command.TYPE_SECONDS - 0.001
            self.crossing.tick()
            self.assertEqual(len(self.link.sent), 1)
            clock.return_value = 10.0 + command.TYPE_SECONDS
            self.crossing.tick()
            self.assertEqual(self.link.sent, reports[:2])
            for _ in range(2, len(reports)):
                clock.return_value += command.TYPE_SECONDS
                self.crossing.tick()
            self.assertEqual(self.link.sent, reports)
            self.assertFalse(self.crossing.typing)
            self.assertEqual(self.link.sent[-1], (0,) * 7)

    def test_refuses_busy_or_pointer_on_target(self):
        self.crossing.target = object()
        self.assertEqual(self.crossing.start_text(text.reports("a", "us")),
                         (False, "text.on_target"))
        self.crossing.target = None
        self.assertEqual(self.crossing.start_text(text.reports("a", "us")),
                         (True, "text.started"))
        self.assertEqual(self.crossing.start_text(text.reports("b", "us")),
                         (False, "text.busy"))

    def test_physical_key_still_only_goes_with_pointer_on_target(self):
        self.crossing.key(30, True)
        self.assertEqual(self.link.sent, [])

    def test_wait_until_next_report_due(self):
        with mock.patch.object(command.time, "monotonic", return_value=5.0):
            self.crossing.start_text(text.reports("a", "us"))
            self.assertAlmostEqual(self.crossing.wait(), 0.0)
        with mock.patch.object(command.time, "monotonic", return_value=5.0 + command.TYPE_SECONDS):
            self.crossing.tick()
        with mock.patch.object(command.time, "monotonic", return_value=5.0 + command.TYPE_SECONDS):
            self.assertAlmostEqual(self.crossing.wait(), command.TYPE_SECONDS)


class ChannelTest(unittest.TestCase):
    def test_socket_round_trip_and_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "crossing.sock"
            inbox = channel.Inbox(path)
            try:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                seen = []

                def handler(request):
                    seen.append(request)
                    return True, "text.started"

                inbox.handler = handler
                thread = threading.Thread(target=inbox.serve_one)
                thread.start()
                answer = channel.request(path, {"text": "Oi\n", "layout": "us"})
                thread.join(2)
                self.assertFalse(thread.is_alive())
                self.assertEqual(answer, (True, "text.started"))
                self.assertEqual(seen, [{"text": "Oi\n", "layout": "us"}])
            finally:
                inbox.close()
            self.assertFalse(path.exists())

    def test_missing_socket_returns_none(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(channel.request(Path(folder) / "missing.sock", {"text": "a"}))


class SettingsSendTest(unittest.TestCase):
    def ctx(self):
        return types.SimpleNamespace(
            paths=types.SimpleNamespace(root=CLI / "crossing"),
            t=lambda key, **kw: key.format(**kw) if kw else key)

    def test_settings_validates_and_sends_to_service(self):
        page = command.settings_page(self.ctx(), Path("/nonexistent"), flash.Job(),
                                     find_monitors=lambda: [monitor("A")])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / channel.SOCKET_NAME
            inbox = channel.Inbox(path)
            seen = []
            inbox.handler = lambda request: (seen.append(request) or True, "ok")
            thread = threading.Thread(target=inbox.serve_one)
            thread.start()
            try:
                with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": folder}):
                    answer = page.actions["send"]({"text": "Ação\r\n", "layout": "br"})
                    self.assertEqual(page.actions["send"]({"text": "á", "layout": "us"}),
                                     (False, "text.needs_abnt2"))
                thread.join(2)
                self.assertEqual(answer, (True, "ok"))
                self.assertEqual(seen, [{"text": "Ação\n", "layout": "br"}])
            finally:
                inbox.close()
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": folder}):
            self.assertEqual(page.actions["send"]({"text": "Oi", "layout": "us"}),
                             (False, "text.no_service"))


class PortTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.pin = self.dir / "ext/crossing.port"
        self.said = []
        self.ctx = types.SimpleNamespace(t=lambda key, **details: key,
                                         out=types.SimpleNamespace(say=self.said.append))

    def board(self, name):
        path = self.dir / name
        path.touch()
        return str(path)

    def wait(self, found, chosen=None):
        """The port picked, or None when it would keep waiting."""
        with mock.patch.object(command, "find_ports", return_value=found), \
                mock.patch.object(command.time, "sleep", side_effect=InterruptedError):
            try:
                return command.wait_for_port(self.ctx, chosen, self.pin)
            except InterruptedError:
                return None

    def test_a_board_alone_is_pinned(self):
        board = self.board("b")
        self.assertEqual(self.wait([board]), board)
        self.assertEqual(link.pinned_port(self.pin), board)

    def test_another_board_never_takes_the_place_of_the_pinned_one(self):
        other, board = self.board("a"), self.board("b")
        link.pin_port(self.pin, board)
        self.assertEqual(self.wait([other, board]), board)
        os.remove(board)
        self.assertIsNone(self.wait([other]))
        self.assertEqual(link.pinned_port(self.pin), board)

    def test_several_boards_and_none_pinned_picks_nothing(self):
        self.assertIsNone(self.wait([self.board("a"), self.board("b")]))
        self.assertEqual(self.said, ["crossing.several"])
        self.assertFalse(self.pin.exists())

    def test_the_port_argument_wins_and_is_not_pinned(self):
        board = self.board("a")
        self.assertEqual(self.wait([], chosen=board), board)
        self.assertFalse(self.pin.exists())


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
