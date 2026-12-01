# Gate: move o cursor para 9 pontos da grade e clica em cada um.
#
# Se o cursor saltar para a fracao exata, o macOS aceitou o absoluto 1:1.
# Se andar em passos pequenos ou deslizar, o descritor foi tratado como relativo.

import time
import usb_hid

POINTER_USAGE_PAGE = 0x01
POINTER_USAGE = 0x02

_mouse = None
for _device in usb_hid.devices:
    if (
        getattr(_device, "usage_page", 0) == POINTER_USAGE_PAGE
        and getattr(_device, "usage", 0) == POINTER_USAGE
    ):
        _mouse = _device
        break

if _mouse is None:
    raise RuntimeError("mouse absoluto nao encontrado em usb_hid.devices")

_report = bytearray(6)  # botoes, x_lo, x_hi, y_lo, y_hi, wheel

GRID = (
    (0, 0), (16383, 0), (32767, 0),
    (0, 16383), (16383, 16383), (32767, 16383),
    (0, 32767), (16383, 32767), (32767, 32767),
)


def move(x, y, buttons=0):
    x = max(0, min(32767, int(x)))
    y = max(0, min(32767, int(y)))
    _report[0] = buttons
    _report[1] = x & 0xFF
    _report[2] = (x >> 8) & 0xFF
    _report[3] = y & 0xFF
    _report[4] = (y >> 8) & 0xFF
    _report[5] = 0
    _mouse.send_report(_report)


while True:
    for index, (x, y) in enumerate(GRID):
        move(x, y)
        print("ponto", index, x, y)
        time.sleep(1.5)
        move(x, y, buttons=1)
        time.sleep(0.15)
        move(x, y, buttons=0)
        time.sleep(0.35)
