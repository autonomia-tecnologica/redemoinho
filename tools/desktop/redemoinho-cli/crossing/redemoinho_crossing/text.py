"""ASCII text to USB HID keyboard reports, by the layout the target uses.

Physical-key forwarding stays in keys.py. This module owns only the text sender: the page's text is
validated as ASCII and mapped to the HID usage the chosen target layout expects.
"""

LAYOUTS = ("us", "br")
MAX_TEXT = 30000
SHIFT = 0x02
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
    })
    return table


TABLES = {"us": _us(), "br": _br()}


def normalize(text):
    """CRLF and CR become LF; only printable ASCII and LF are accepted."""
    if not isinstance(text, str):
        raise TextError("text.invalid")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text:
        raise TextError("text.empty")
    if len(text) > MAX_TEXT:
        raise TextError("text.too_long", limit=MAX_TEXT)
    for position, char in enumerate(text, 1):
        if not (" " <= char <= "~" or char == "\n"):
            raise TextError("text.non_ascii", position=position)
    return text


def reports(text, layout):
    """The HID reports to type `text`: each group presses and releases one key."""
    normalized = normalize(text)
    table = TABLES.get(layout) if isinstance(layout, str) else None
    if table is None:
        raise TextError("text.invalid_layout")
    result = []
    for char in normalized:
        for modifiers, usage in table[char]:
            result.append((modifiers, usage, 0, 0, 0, 0, 0))
            result.append(RELEASE)
    return result
