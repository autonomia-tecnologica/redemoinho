#!/usr/bin/env python3
"""Closed constants and the shared error of the `redemoinho vm` library.

Every name, qcode, layout, mount tag and range the VM accepts lives here, in closed form: a value
outside these tables is refused, never passed raw to QEMU or the QMP. The other `redemoinho_vm_*`
modules import from here and keep one responsibility each.
"""
import re

WG_PORT = 51820
B64_KEY = re.compile(r"^[A-Za-z0-9+/]{43}=$")
HOSTNAME = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")
CC = re.compile(r"^[A-Za-z]{2}$")
VM_NAME = re.compile(r"^[a-z0-9-]{1,32}$")
RAM = re.compile(r"^([1-9][0-9]{0,4})([GM])$")
CPUS = re.compile(r"^[1-9][0-9]?$")
MEM_MIN_MB, MEM_MAX_MB = 1024, 32768
CPUS_MIN, CPUS_MAX = 1, 16
DEFAULT_MEM_MB, DEFAULT_CPUS = 8192, 4

# Pasta extra do host exposta ao guest (9p, uma tag por pasta). A tag vira o nome do
# ponto de montagem no guest (`/mnt/<tag>`), então é formato fechado e `hostshare` é
# reservada para a pasta shared padrão da VM.
MOUNT_TAG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")
RESERVED_TAGS = frozenset(("hostshare",))
DEFAULT_MOUNT_TAG = "mount"

# Ponteiro absoluto e teclado pelo QMP (`input-send-event` e `send-key`). Tudo é fechado:
# nome, qcode, botão e faixa de coordenada saem de lista/mapa daqui, nunca de string crua.
DEFAULT_OUTPUT = "1920x1080"  # mesmo output do Sway do guest (docs/tools/redemoinho-vm-guest.md)
OUTPUT = re.compile(r"^[1-9][0-9]{1,4}x[1-9][0-9]{1,4}$")
OUTPUT_MAX = 16384           # por lado; acima disso é erro de digitação, não tela de VM
POINTER_MAX = 32767          # eixo absoluto do QMP: 0..32767
COORD = re.compile(r"^[0-9]{1,5}$")
BUTTONS = ("left", "right", "middle")
KEY_HOLD_MS = 50             # `key`: tecla segurada (send-key)
TYPE_HOLD_MS = 20            # `type`: por caractere, para não emendar uma tecla na outra
CLICK_HOLD_MS = 0.05         # `click`: segundos entre down e up; duração zero não chega ao Waybar
MODIFIERS = ("ctrl", "shift", "alt", "super")

# Nome do usuário -> QKeyCode do QEMU. Fechado de propósito: o QMP recebe o qcode, não o texto.
KEYCODES = {
    "enter": "ret",
    "return": "ret",  # apelido, pelo nome da tecla no teclado
    "tab": "tab",
    "esc": "esc",
    "backspace": "backspace",
    "space": "spc",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "home": "home",
    "end": "end",
    "ctrl": "ctrl",
    "shift": "shift",
    "alt": "alt",
    "super": "meta_l",  # Super do Sway = meta_l no guest
}
KEYCODES.update({c: c for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
KEYCODES.update({f"f{n}": f"f{n}" for n in range(1, 13)})

# `type`: caractere ASCII -> grupos de qcodes. Cada grupo vira uma mensagem `send-key` e as
# teclas do grupo são pressionadas juntas (é assim que Shift+tecla funciona). Um caractere
# ocupa mais de um grupo quando precisa de duas mensagens em sequência, como a tecla morta
# seguida do espaço que a fecha.
TYPED = {c: [[c]] for c in "abcdefghijklmnopqrstuvwxyz0123456789"}
TYPED.update({c: [["shift", c.lower()]] for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
TYPED.update({
    " ": [["spc"]], "-": [["minus"]], "=": [["equal"]],
    "[": [["bracket_left"]], "]": [["bracket_right"]], "\\": [["backslash"]],
    ";": [["semicolon"]], "'": [["apostrophe"]], "`": [["grave_accent"]],
    ",": [["comma"]], ".": [["dot"]], "/": [["slash"]],
    "!": [["shift", "1"]], "@": [["shift", "2"]], "#": [["shift", "3"]], "$": [["shift", "4"]],
    "%": [["shift", "5"]], "^": [["shift", "6"]], "&": [["shift", "7"]], "*": [["shift", "8"]],
    "(": [["shift", "9"]], ")": [["shift", "0"]], "_": [["shift", "minus"]],
    "+": [["shift", "equal"]], "{": [["shift", "bracket_left"]], "}": [["shift", "bracket_right"]],
    "|": [["shift", "backslash"]], ":": [["shift", "semicolon"]], '"': [["shift", "apostrophe"]],
    "~": [["shift", "grave_accent"]], "<": [["shift", "comma"]], ">": [["shift", "dot"]],
    "?": [["shift", "slash"]],
})

# `type --layout br`: posições físicas do ABNT2 (xkb `br(abnt2)`), não os nomes US dos qcodes.
# ABNT2 muda a posição da pontuação: `'`/`"` ficam na tecla do TLDE, `/` no `ro` (AB11),
# `;` no `slash` (AB10), `[`/`{` no `bracket_right` (AD12), `]`/`}` no `backslash` (BKSL),
# `\`/`|` no `less` (LSGT) e `~`/`^` no `apostrophe` (AC11), como teclas mortas.
TYPED_BR = {c: keys for c, keys in TYPED.items() if c.isalnum()}
TYPED_BR.update({
    " ": [["spc"]], "-": [["minus"]], "=": [["equal"]],
    ",": [["comma"]], ".": [["dot"]], "/": [["ro"]],
    ";": [["slash"]], "[": [["bracket_right"]], "]": [["backslash"]],
    "\\": [["less"]], "'": [["grave_accent"]], '"': [["shift", "grave_accent"]],
    "_": [["shift", "minus"]], "+": [["shift", "equal"]], "!": [["shift", "1"]],
    "@": [["shift", "2"]], "#": [["shift", "3"]], "$": [["shift", "4"]],
    "%": [["shift", "5"]], "&": [["shift", "7"]], "*": [["shift", "8"]],
    "(": [["shift", "9"]], ")": [["shift", "0"]], ":": [["shift", "slash"]],
    "<": [["shift", "comma"]], ">": [["shift", "dot"]], "?": [["shift", "ro"]],
    "{": [["shift", "bracket_right"]], "}": [["shift", "backslash"]],
    "|": [["shift", "less"]],
    # teclas mortas do ABNT2: a tecla e o espaço que a fecha, em duas mensagens.
    "^": [["shift", "apostrophe"], ["spc"]],
    "`": [["shift", "bracket_left"], ["spc"]],
    "~": [["apostrophe"], ["spc"]],
})
LAYOUTS = {"us": TYPED, "br": TYPED_BR}
QCODES = (frozenset(KEYCODES.values())
          | frozenset(q for table in LAYOUTS.values()
                      for groups in table.values() for group in groups for q in group))


class LibError(Exception):
    pass

