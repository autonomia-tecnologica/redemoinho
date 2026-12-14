# Forwards what arrives on the COM port to the managed machine through the USB port as mouse and keyboard.
#
# Releases every button and key when the host goes quiet, so nothing stays pressed.

import sys
import time

import board
import busio
import supervisor
import usb_hid

from protocol import Lines, coalesce, parse

SILENCE_SECONDS = 1.0


def find_device(usage):
    for device in usb_hid.devices:
        if (getattr(device, "usage_page", 0), getattr(device, "usage", 0)) == (0x01, usage):
            return device
    raise RuntimeError("HID device not found in usb_hid.devices")


def open_input():
    """Returns a function that reads what arrived, without blocking."""
    try:
        uart = busio.UART(board.TX, board.RX, baudrate=115200, timeout=0)
    except ValueError:  # the console owns these pins, so the same bytes arrive on stdin
        def read_console():
            waiting = supervisor.runtime.serial_bytes_available
            return sys.stdin.read(waiting) if waiting else ""

        return read_console

    def read_uart():
        data = uart.read(uart.in_waiting) if uart.in_waiting else None
        return str(data, "ascii", "ignore") if data else ""

    return read_uart


mouse = find_device(0x02)
keyboard = find_device(0x06)
read = open_input()
lines = Lines()
pointer = bytearray(6)  # buttons, x_lo, x_hi, y_lo, y_hi, wheel
keys = bytearray(8)  # modifiers, reserved, six keys
last_message = time.monotonic()

while True:
    chunk = read()
    messages = [parse(line) for line in lines.feed(chunk)] if chunk else []
    for kind, values in coalesce([message for message in messages if message]):
        if kind == "M":
            x, y, buttons, wheel = values
            pointer[0] = buttons
            pointer[1] = x & 0xFF
            pointer[2] = x >> 8
            pointer[3] = y & 0xFF
            pointer[4] = y >> 8
            pointer[5] = wheel & 0xFF
            mouse.send_report(pointer)
        else:
            keys[0] = values[0]
            keys[2:] = bytes(values[1:])
            keyboard.send_report(keys)
        last_message = time.monotonic()
    if time.monotonic() - last_message > SILENCE_SECONDS:
        if pointer[0]:
            pointer[0] = pointer[5] = 0
            mouse.send_report(pointer)
        if any(keys):
            keys[:] = bytes(8)
            keyboard.send_report(keys)
