"""Keeps an animation on the terminal until `q` or Ctrl+C, and puts the terminal back as it was.
The frames come from the caller."""

from __future__ import annotations

import os


def run(stream, keys, frames, still: str, delay: float) -> None:
    import select
    import termios
    import tty

    saved = termios.tcgetattr(keys.fileno())
    try:
        tty.setcbreak(keys.fileno())
        stream.write("\x1b[?25l")
        for frame in frames:
            stream.write(frame)
            stream.flush()
            if select.select([keys], [], [], delay)[0]:
                typed = os.read(keys.fileno(), 32)
                if not typed or b"q" in typed.lower():  # empty: the terminal closed
                    break
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(keys.fileno(), termios.TCSADRAIN, saved)
        print(still, file=stream)
        stream.write("\x1b[?25h")
        stream.flush()
