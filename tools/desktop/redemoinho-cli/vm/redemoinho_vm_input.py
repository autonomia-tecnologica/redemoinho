"""QMP input: pointer (usb-tablet), keys and typed text.

The messages are built from closed tables: coordinate, button, key name and qcode never come from an
arbitrary string. Typed text may be a password from `--stdin`; an error never repeats the character.
"""
from redemoinho_vm_common import (
    BUTTONS,
    CLICK_HOLD_MS,
    COORD,
    DEFAULT_OUTPUT,
    KEY_HOLD_MS,
    KEYCODES,
    LAYOUTS,
    MODIFIERS,
    OUTPUT,
    OUTPUT_MAX,
    POINTER_MAX,
    QCODES,
    TYPE_HOLD_MS,
    LibError,
)

def parse_output(text):
    """`--output WxH` em pixel do guest (ex.: 1920x1080); devolve (largura, altura)."""
    if not isinstance(text, str) or not OUTPUT.match(text):
        raise LibError(f"--output no formato <largura>x<altura> (ex.: {DEFAULT_OUTPUT}): {text!r}")
    width, height = (int(v) for v in text.split("x"))
    if width > OUTPUT_MAX or height > OUTPUT_MAX:
        raise LibError(f"--output grande demais (máximo {OUTPUT_MAX} por lado): {text!r}")
    return width, height


def pointer_axis(value, size, label):
    """Pixel (0..size-1) -> eixo absoluto do QMP (0..32767), arredondado."""
    if isinstance(value, bool):
        raise LibError(f"coordenada {label} precisa ser inteiro em pixel: {value!r}")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and COORD.match(value):
        number = int(value)
    else:
        raise LibError(f"coordenada {label} precisa ser inteiro em pixel: {value!r}")
    if not 0 <= number < size:
        raise LibError(f"coordenada {label} fora do output (0 a {size - 1}): {number}")
    return (number * POINTER_MAX + (size - 1) // 2) // (size - 1)


def pointer_message(action, x, y, output=DEFAULT_OUTPUT, button="left"):
    """Mensagem QMP `input-send-event` que posiciona o ponteiro absoluto (usb-tablet).

    x e y são pixel do output do guest (não do desktop do host); `output` é `WxH`.
    A posição vai em uma mensagem só, com os dois eixos. O clique completo usa
    `pointer_plan`, que manda o botão em mensagens separadas, com `CLICK_HOLD_MS`
    entre down e up (duração zero não chega ao Waybar/rofi do guest).
    """
    if action not in ("move", "click"):
        raise LibError(f"ação de ponteiro desconhecida (move ou click): {action!r}")
    if action == "click" and button not in BUTTONS:
        raise LibError(f"botão inválido (left, right ou middle): {button!r}")
    width, height = parse_output(output)
    events = [
        {"type": "abs", "data": {"axis": "x", "value": pointer_axis(x, width, "x")}},
        {"type": "abs", "data": {"axis": "y", "value": pointer_axis(y, height, "y")}},
    ]
    return {"execute": "input-send-event", "arguments": {"events": events}}


def button_message(button, down):
    """Mensagem QMP `input-send-event` de um botão do ponteiro: down ou up."""
    if button not in BUTTONS:
        raise LibError(f"botão inválido (left, right ou middle): {button!r}")
    if not isinstance(down, bool):
        raise LibError(f"estado do botão precisa ser booleano: {down!r}")
    return {
        "execute": "input-send-event",
        "arguments": {"events": [
            {"type": "btn", "data": {"down": down, "button": button}},
        ]},
    }


def pointer_plan(action, x, y, output=DEFAULT_OUTPUT, button="left"):
    """Mensagens do ponteiro e as pausas antes de cada uma, em segundos.

    `move`: uma mensagem (posição). `click`: três (posição, down, up), com
    `CLICK_HOLD_MS` antes do up. Devolve `(messages, pauses)`, em que `pauses`
    mapeia o índice da mensagem para a espera antes dela.
    """
    move = pointer_message(action, x, y, output, button)
    if action == "move":
        return [move], {}
    return [move, button_message(button, True), button_message(button, False)], {
        2: CLICK_HOLD_MS,
    }


def parse_key_combo(combo):
    """`ctrl+shift+t` -> qcodes ['ctrl','shift','t']; nome e ordem são fechados.

    Modificadores (ctrl, shift, alt, super) só no começo, sem repetir; exatamente uma tecla final.
    """
    if not isinstance(combo, str) or not combo:
        raise LibError("tecla vazia: use um nome como enter, ctrl+c, f5")
    parts = combo.lower().split("+")
    if "" in parts:
        raise LibError(f"tecla com '+' sobrando: {combo!r} (ex.: ctrl+c)")
    if len(parts) > len(MODIFIERS) + 1:
        raise LibError(f"tecla demais em {combo!r} (no máximo {len(MODIFIERS)} modificadores e uma tecla)")
    unknown = [p for p in parts if p not in KEYCODES]
    if unknown:
        raise LibError(f"tecla fora da lista: {unknown[0]!r} (veja o README do redemoinho vm)")
    tail = parts[-1]
    if tail in MODIFIERS:
        raise LibError(f"{tail!r} só vale como modificador (ex.: {tail}+c)")
    mods = parts[:-1]
    if len(mods) != len(set(mods)):
        raise LibError(f"modificador repetido em {combo!r}")
    if any(p not in MODIFIERS for p in mods):
        raise LibError(f"tecla no meio do combo: {combo!r} (modificadores no começo, uma tecla no fim)")
    return [KEYCODES[p] for p in parts]


def _send_key_message(qcodes, hold_ms):
    """Mensagem QMP `send-key` para os qcodes dados; qualquer qcode fora do mapa é recusado."""
    if not qcodes or any(q not in QCODES for q in qcodes):
        raise LibError(f"qcode fora do mapa fechado: {qcodes!r}")
    return {
        "execute": "send-key",
        "arguments": {
            "keys": [{"type": "qcode", "data": q} for q in qcodes],
            "hold-time": hold_ms,
        },
    }


def key_message(combo):
    """Mensagem QMP `send-key`: uma tecla (ou combo de modificadores + tecla final)."""
    return _send_key_message(parse_key_combo(combo), KEY_HOLD_MS)


def type_messages(text, layout="us"):
    """Mensagens QMP `send-key` para texto ASCII imprimível (sem acento), no layout do guest.

    `layout` é a tabela de teclado do guest: `us` (padrão, comportamento histórico) ou `br`
    (ABNT2). Um caractere pode virar mais de uma mensagem quando usa tecla morta (no br,
    `^`, `` ` `` e `~` fecham com espaço).
    A mensagem de erro nunca repete o caractere: o texto pode vir de `type --stdin`
    (senha do cofre) e não deve aparecer em log nem na tela.
    """
    table = LAYOUTS.get(layout) if isinstance(layout, str) else None
    if table is None:
        raise LibError(f"layout desconhecido (us ou br): {layout!r}")
    if not isinstance(text, str) or not text:
        raise LibError('texto vazio: use redemoinho vm type "texto"')
    messages = []
    for position, ch in enumerate(text, 1):
        groups = table.get(ch)
        if groups is None:
            raise LibError(
                f"caractere fora do ASCII imprimível (sem acento), posição {position}"
            )
        messages.extend(_send_key_message(group, TYPE_HOLD_MS) for group in groups)
    return messages
