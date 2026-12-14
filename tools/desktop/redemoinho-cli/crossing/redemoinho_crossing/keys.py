"""Linux key codes to the USB HID keyboard report. Pure, no input or output.

Physical keys are forwarded; the layout is the one the target applies.
"""

ESCAPE = 1
MODIFIERS = {29: 1, 42: 2, 56: 4, 125: 8, 97: 16, 54: 32, 100: 64, 126: 128}


def _row(first, usages):
    return {first + index: usage for index, usage in enumerate(usages)}


USAGES = {
    ESCAPE: 0x29,
    **_row(2, range(0x1E, 0x28)),  # 1 to 0
    **_row(12, (0x2D, 0x2E, 0x2A, 0x2B)),
    **_row(16, (0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30, 0x28)),
    **_row(30, (0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34, 0x35)),
    **_row(43, (0x31, 0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38)),
    **_row(55, (0x55,)),
    **_row(57, (0x2C, 0x39)),
    **_row(59, range(0x3A, 0x44)),  # F1 to F10
    **_row(69, (0x53, 0x47, 0x5F, 0x60, 0x61, 0x56, 0x5C, 0x5D, 0x5E, 0x57)),
    **_row(79, (0x59, 0x5A, 0x5B, 0x62, 0x63)),
    **_row(86, (0x64, 0x44, 0x45, 0x87)),
    **_row(96, (0x58,)),
    **_row(98, (0x54, 0x46)),
    **_row(102, (0x4A, 0x52, 0x4B, 0x50, 0x4F, 0x4D, 0x51, 0x4E, 0x49, 0x4C)),
    119: 0x48,
    121: 0x85,
    127: 0x65,
}


class Keyboard:
    """Which keys are down, as the target should see them."""

    def __init__(self):
        self.modifiers = 0
        self.keys = []

    def change(self, code, pressed):
        """True when the report changed."""
        before = (self.modifiers, list(self.keys))
        if code in MODIFIERS:
            bit = MODIFIERS[code]
            self.modifiers = self.modifiers | bit if pressed else self.modifiers & ~bit
        elif code in USAGES:
            usage = USAGES[code]
            if not pressed and usage in self.keys:
                self.keys.remove(usage)
            elif pressed and usage not in self.keys and len(self.keys) < 6:
                self.keys.append(usage)
        return before != (self.modifiers, self.keys)

    def leaves(self, code, pressed):
        """Ctrl+Alt+Esc brings the input back to the host."""
        return pressed and code == ESCAPE and self.modifiers & 0x11 and self.modifiers & 0x44

    def report(self):
        return (self.modifiers, *self.keys, *([0] * (6 - len(self.keys))))

    def clear(self):
        self.modifiers, self.keys = 0, []
