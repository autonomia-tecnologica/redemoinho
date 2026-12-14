# The only messages accepted from the host:
#   "M x y buttons wheel\n"      absolute mouse
#   "K modifiers k1 ... k6\n"    keyboard state
#
# Anything else is dropped. No imports, so it runs on the board and in the tests.

MAX_LINE = 32
LIMITS = {
    "M": ((0, 32767), (0, 32767), (0, 31), (-127, 127)),
    "K": ((0, 255),) + ((0, 135),) * 6,
}


def parse(line):
    """("M" or "K", values), or None."""
    parts = line.split()
    limits = LIMITS.get(parts[0]) if parts else None
    if limits is None or len(parts) != len(limits) + 1:
        return None
    try:
        values = tuple(int(part) for part in parts[1:])
    except ValueError:
        return None
    for value, (low, high) in zip(values, limits):
        if not low <= value <= high:
            return None
    return parts[0], values


def coalesce(messages):
    """Drops a pointer position that a newer one replaces. Clicks, wheel and keys are all kept."""
    kept = []
    for message in messages:
        previous = kept[-1] if kept else None
        if (previous and message[0] == previous[0] == "M" and previous[1][3] == 0
                and previous[1][2] == message[1][2]):
            kept[-1] = message
        else:
            kept.append(message)
    return kept


class Lines:
    """Rebuilds lines from chunks and throws away the ones that grow too long."""

    def __init__(self):
        self._buffer = ""
        self._overflow = False

    def feed(self, chunk):
        parts = chunk.replace("\r", "\n").split("\n")
        complete = []
        for index, part in enumerate(parts):
            if len(self._buffer) + len(part) > MAX_LINE:
                self._overflow = True
                self._buffer = ""
            elif not self._overflow:
                self._buffer += part
            if index < len(parts) - 1:  # a newline ended this line
                if self._buffer and not self._overflow:
                    complete.append(self._buffer)
                self._buffer = ""
                self._overflow = False
        return complete
