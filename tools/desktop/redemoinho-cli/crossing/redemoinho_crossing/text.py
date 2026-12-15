"""Text to USB HID keyboard reports, by the layout or Unicode mode the target uses.

Physical-key forwarding stays in keys.py. This module owns only the text sender. Keyboard HID has
no UTF-8: each character becomes key usages under the target layout, or a Unicode input sequence
when the target has the corresponding input method enabled. It never emits Super/Meta (the Start
menu key) or Ctrl/Alt shortcuts; the only modifiers are Shift for direct text and, in the explicit
Unicode modes, Option (macOS) or Ctrl+Shift+U (Linux) for the code point sequence.
"""

import unicodedata

LAYOUTS = ("br", "us", "mac", "linux")
MAX_TEXT = 30000
CTRL = 0x01
SHIFT = 0x02
ALT = 0x04
RELEASE = (0, 0, 0, 0, 0, 0, 0)
ENTER = 0x28
SPACE = 0x2C


class TextError(Exception):
    """Carries the key of the message for the person."""

    def __init__(self, key, **details):
        super().__init__(key)
        self.details = details


def _alnum(table):
    for index, char in enumerate("abcdefghijklmnopqrstuvwxyz"):
        usage = 0x04 + index
        table[char] = ((0, usage),)
        table[char.upper()] = ((SHIFT, usage),)
    for index, char in enumerate("1234567890"):
        table[char] = ((0, 0x1E + index),)
    return table


def _us():
    table = _alnum({})
    for char, usage in zip("!@#$%^&*()", range(0x1E, 0x28)):
        table[char] = ((SHIFT, usage),)
    for plain, shifted, usage in (
        ("-", "_", 0x2D), ("=", "+", 0x2E), ("[", "{", 0x2F), ("]", "}", 0x30),
        ("\\", "|", 0x31), (";", ":", 0x33), ("'", '"', 0x34), ("`", "~", 0x35),
        (",", "<", 0x36), (".", ">", 0x37), ("/", "?", 0x38),
    ):
        table[plain] = ((0, usage),)
        table[shifted] = ((SHIFT, usage),)
    table[" "] = ((0, SPACE),)
    table["\n"] = ((0, ENTER),)
    return table


def _accents(table, dead, chars, mark):
    for char in chars:
        accented = unicodedata.normalize("NFC", char + mark)
        usage = 0x04 + ord(char) - ord("a")
        table[accented] = (dead, (0, usage))
        table[accented.upper()] = (dead, (SHIFT, usage))


def _hex_usage(char):
    if char.isdigit():
        return 0x1E + "1234567890".index(char)
    return 0x04 + ord(char) - ord("a")


def _state(modifiers, usage=0):
    return (modifiers, usage, 0, 0, 0, 0, 0)


def _direct(char, table):
    reports = []
    for modifiers, usage in table[char]:
        reports.append(_state(modifiers, usage))
        reports.append(RELEASE)
    return reports


def _mac_unicode(char):
    raw = char.encode("utf-16-be")
    units = [int.from_bytes(raw[index:index + 2], "big") for index in range(0, len(raw), 2)]
    reports = [_state(ALT)]
    for index, unit in enumerate(units):
        if index:
            reports.extend((_state(ALT | SHIFT, 0x2E), _state(ALT)))
        for digit in f"{unit:04x}":
            reports.extend((_state(ALT, _hex_usage(digit)), _state(ALT)))
    reports.append(RELEASE)
    return reports


def _linux_unicode(char):
    reports = [_state(CTRL | SHIFT, 0x18), RELEASE]
    for digit in f"{ord(char):x}":
        reports.extend((_state(0, _hex_usage(digit)), RELEASE))
    reports.extend((_state(0, ENTER), RELEASE))
    return reports


def _br():
    table = _alnum({})
    for char, usage in zip("!@#$%&*()", (0x1E, 0x1F, 0x20, 0x21, 0x22, 0x24, 0x25, 0x26, 0x27)):
        table[char] = ((SHIFT, usage),)
    table.update({
        " ": ((0, SPACE),),
        "\n": ((0, ENTER),),
        "-": ((0, 0x2D),), "_": ((SHIFT, 0x2D),),
        "=": ((0, 0x2E),), "+": ((SHIFT, 0x2E),),
        ",": ((0, 0x36),), "<": ((SHIFT, 0x36),),
        ".": ((0, 0x37),), ">": ((SHIFT, 0x37),),
        "/": ((0, 0x87),), "?": ((SHIFT, 0x87),),
        ";": ((0, 0x38),), ":": ((SHIFT, 0x38),),
        "[": ((0, 0x30),), "{": ((SHIFT, 0x30),),
        "]": ((0, 0x31),), "}": ((SHIFT, 0x31),),
        "\\": ((0, 0x64),), "|": ((SHIFT, 0x64),),
        "'": ((0, 0x35),), '"': ((SHIFT, 0x35),),
        "^": ((SHIFT, 0x34), (0, SPACE)),
        "`": ((SHIFT, 0x2F), (0, SPACE)),
        "~": ((0, 0x34), (0, SPACE)),
        "ç": ((0, 0x33),), "Ç": ((SHIFT, 0x33),),
    })
    _accents(table, (0, 0x2F), "aeiou", "\u0301")           # dead acute
    _accents(table, (SHIFT, 0x2F), "aeiou", "\u0300")       # dead grave
    _accents(table, (SHIFT, 0x34), "aeiou", "\u0302")       # dead circumflex
    _accents(table, (0, 0x34), "ao", "\u0303")              # dead tilde
    _accents(table, (SHIFT, 0x23), "aeiou", "\u0308")       # dead diaeresis
    return table


TABLES = {"us": _us(), "br": _br()}


def normalize(text):
    """CRLF and CR become LF; any UTF-8 text except control/binary characters is accepted."""
    if not isinstance(text, str):
        raise TextError("text.invalid")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text:
        raise TextError("text.empty")
    if len(text) > MAX_TEXT:
        raise TextError("text.too_long", limit=MAX_TEXT)
    for position, char in enumerate(text, 1):
        if char != "\n" and unicodedata.category(char).startswith("C"):
            raise TextError("text.unsupported", position=position)
    return text


def reports(text, layout):
    """The HID report sequence to type `text` under `layout` or a Unicode input mode."""
    normalized = normalize(text)
    if not isinstance(layout, str) or layout not in LAYOUTS:
        raise TextError("text.invalid_layout")
    result = []
    for char in normalized:
        if layout in ("br", "us"):
            table = TABLES[layout]
            if char not in table:
                if layout == "us" and char in TABLES["br"]:
                    raise TextError("text.needs_abnt2")
                raise TextError("text.use_unicode")
            result.extend(_direct(char, table))
        elif char == "\n" or " " <= char <= "~":
            result.extend(_direct(char, TABLES["us"]))
        elif layout == "mac":
            result.extend(_mac_unicode(char))
        else:
            result.extend(_linux_unicode(char))
    return result
