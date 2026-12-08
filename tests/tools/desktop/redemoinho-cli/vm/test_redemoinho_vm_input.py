"""Testes sem root do ponteiro e do teclado pelo QMP.

Coordenada, botão, tecla e layout saem de listas fechadas; os testes provam a conversão, a
recusa do que está fora e o texto digitado.
"""
import sys
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TOOL = REPO / "tools" / "desktop" / "redemoinho-cli" / "vm"
sys.path.insert(0, str(TOOL))
import redemoinho_vm_lib as lib  # noqa: E402



class Ponteiro(unittest.TestCase):
    def events(self, message):
        return message["arguments"]["events"]

    def test_move_so_eixos_absolutos(self):
        message = lib.pointer_message("move", 0, 0)
        self.assertEqual(message["execute"], "input-send-event")
        self.assertEqual(self.events(message), [
            {"type": "abs", "data": {"axis": "x", "value": 0}},
            {"type": "abs", "data": {"axis": "y", "value": 0}},
        ])

    def test_click_em_tres_mensagens_com_hold(self):
        messages, pauses = lib.pointer_plan("click", 10, 20)
        self.assertEqual(len(messages), 3)
        self.assertEqual(self.events(messages[0]), [
            {"type": "abs", "data": {"axis": "x", "value": 171}},
            {"type": "abs", "data": {"axis": "y", "value": 607}},
        ])
        self.assertEqual(self.events(messages[1]), [
            {"type": "btn", "data": {"down": True, "button": "left"}},
        ])
        self.assertEqual(self.events(messages[2]), [
            {"type": "btn", "data": {"down": False, "button": "left"}},
        ])
        # o up (índice 2) só sai depois do hold; a posição e o down não esperam
        self.assertEqual(pauses, {2: lib.CLICK_HOLD_MS})
        self.assertGreater(lib.CLICK_HOLD_MS, 0)
        last = self.events(lib.pointer_message("move", 1919, 1079))
        self.assertEqual([e["data"]["value"] for e in last], [32767, 32767])

    def test_botao_direito_e_meio(self):
        for button in ("right", "middle"):
            messages, _ = lib.pointer_plan("click", 10, 10, button=button)
            self.assertEqual(self.events(messages[1]), [
                {"type": "btn", "data": {"down": True, "button": button}},
            ])
            self.assertFalse(self.events(messages[2])[0]["data"]["down"])

    def test_conversao_arredonda_e_aceita_texto(self):
        events = self.events(lib.pointer_message("move", 960, 540, "1920x1080"))
        self.assertEqual([e["data"]["value"] for e in events], [16392, 16399])
        events = self.events(lib.pointer_message("move", "640", "360", "1280x720"))
        self.assertEqual([e["data"]["value"] for e in events], [16396, 16406])
        events = self.events(lib.pointer_message("move", 0, 0, "16384x16384"))
        self.assertEqual([e["data"]["value"] for e in events], [0, 0])

    def test_coordenada_fora_ou_ruim_recusa(self):
        for x, y in ((-1, 0), (1920, 0), (0, 1080), (0, -1)):
            with self.assertRaises(lib.LibError, msg=f"{x},{y}"):
                lib.pointer_message("click", x, y)
        for bad in ("abc", "10.5", "", None, True):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.pointer_message("move", bad, 0)

    def test_output_fechado(self):
        for bad in ("1920", "1920x", "x1080", "0x1080", "1920x0", "1920X1080",
                    "1920 x 1080", "16385x1080", "", None):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.pointer_message("move", 0, 0, bad)
        self.assertEqual(lib.parse_output("1280x720"), (1280, 720))
        self.assertEqual(lib.parse_output("16384x16384"), (16384, 16384))

    def test_acao_e_botao_fechados(self):
        with self.assertRaises(lib.LibError):
            lib.pointer_message("tap", 0, 0)
        for bad in ("wheel-up", "", None, "LEFT", "right; quit"):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.pointer_message("click", 0, 0, button=bad)


class Teclado(unittest.TestCase):
    def keys(self, message):
        return [k["data"] for k in message["arguments"]["keys"]]

    def test_teclas_simples_viram_qcode(self):
        cases = {
            "enter": "ret", "return": "ret", "tab": "tab", "esc": "esc",
            "backspace": "backspace", "space": "spc", "up": "up", "down": "down",
            "left": "left", "right": "right", "home": "home", "end": "end",
            "f1": "f1", "f12": "f12", "a": "a", "z": "z", "0": "0", "9": "9",
        }
        for name, qcode in cases.items():
            message = lib.key_message(name)
            self.assertEqual(message["execute"], "send-key")
            self.assertEqual(self.keys(message), [qcode], msg=name)
            self.assertEqual(message["arguments"]["hold-time"], lib.KEY_HOLD_MS)

    def test_modificadores_no_comeco(self):
        self.assertEqual(self.keys(lib.key_message("ctrl+shift+t")), ["ctrl", "shift", "t"])
        self.assertEqual(self.keys(lib.key_message("Ctrl+Alt+Esc")), ["ctrl", "alt", "esc"])
        self.assertEqual(self.keys(lib.key_message("super+return")), ["meta_l", "ret"])

    def test_tecla_fora_da_lista_recusa(self):
        for bad in ("", "ctrl", "ctrl+ctrl+c", "ctrl+", "+c", "a+b", "ctrl+c+d",
                    "f13", "delete", "super", "ç", "enter ", None):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.key_message(bad)

    def test_type_letras_numeros_e_espaco(self):
        messages = lib.type_messages("aZ 09")
        self.assertEqual([self.keys(m) for m in messages],
                         [["a"], ["shift", "z"], ["spc"], ["0"], ["9"]])
        self.assertTrue(all(m["execute"] == "send-key" for m in messages))
        self.assertTrue(all(m["arguments"]["hold-time"] == lib.TYPE_HOLD_MS
                            for m in messages))

    def test_type_pontuacao(self):
        cases = {
            "!": ["shift", "1"], "?": ["shift", "slash"], "@": ["shift", "2"],
            "-": ["minus"], "[": ["bracket_left"], "_": ["shift", "minus"],
            "{": ["shift", "bracket_left"], '"': ["shift", "apostrophe"],
            "\\": ["backslash"], ":": ["shift", "semicolon"],
        }
        for ch, qcodes in cases.items():
            self.assertEqual(self.keys(lib.type_messages(ch)[0]), qcodes, msg=ch)

    def test_type_cobre_todo_o_ascii_imprimivel(self):
        text = "".join(chr(c) for c in range(0x20, 0x7f))
        self.assertEqual(len(lib.type_messages(text)), len(text))

    def test_type_layout_us_continua_o_padrao(self):
        self.assertEqual(lib.type_messages("Oi! /'\"|~^_`"),
                         lib.type_messages("Oi! /'\"|~^_`", "us"))
        self.assertEqual(self.keys(lib.type_messages("/")[0]), ["slash"])
        self.assertEqual(self.keys(lib.type_messages("'")[0]), ["apostrophe"])
        self.assertEqual(self.keys(lib.type_messages("|")[0]), ["shift", "backslash"])
        self.assertEqual(self.keys(lib.type_messages("^")[0]), ["shift", "6"])
        self.assertEqual(self.keys(lib.type_messages("~")[0]), ["shift", "grave_accent"])

    def expected_br(self):
        """Tabela ABNT2 esperada: posição física do qcode, não o nome US da tecla."""
        table = {ch: ((ch,),) for ch in "abcdefghijklmnopqrstuvwxyz0123456789"}
        table.update({ch: (("shift", ch.lower()),) for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
        table.update({
            " ": (("spc",),), "-": (("minus",),), "=": (("equal",),),
            ",": (("comma",),), ".": (("dot",),), "/": (("ro",),),
            ";": (("slash",),), "[": (("bracket_right",),), "]": (("backslash",),),
            "\\": (("less",),), "'": (("grave_accent",),),
            '"': (("shift", "grave_accent"),), "_": (("shift", "minus"),),
            "+": (("shift", "equal"),), "!": (("shift", "1"),),
            "@": (("shift", "2"),), "#": (("shift", "3"),), "$": (("shift", "4"),),
            "%": (("shift", "5"),), "&": (("shift", "7"),), "*": (("shift", "8"),),
            "(": (("shift", "9"),), ")": (("shift", "0"),),
            ":": (("shift", "slash"),), "<": (("shift", "comma"),),
            ">": (("shift", "dot"),), "?": (("shift", "ro"),),
            "{": (("shift", "bracket_right"),), "}": (("shift", "backslash"),),
            "|": (("shift", "less"),),
            # tecla morta + espaço que a fecha: duas mensagens.
            "^": (("shift", "apostrophe"), ("spc",)),
            "`": (("shift", "bracket_left"), ("spc",)),
            "~": (("apostrophe",), ("spc",)),
        })
        return table

    def groups(self, messages):
        return tuple(tuple(k["data"] for k in m["arguments"]["keys"]) for m in messages)

    def test_type_layout_br_cobre_todo_ascii_imprimivel(self):
        expected = self.expected_br()
        self.assertEqual(set(expected), {chr(c) for c in range(0x20, 0x7f)})
        for code in range(0x20, 0x7f):
            ch = chr(code)
            self.assertEqual(self.groups(lib.type_messages(ch, "br")), expected[ch],
                             msg=f"0x{code:02x} {ch!r}")

    def test_type_layout_br_pontuacao_do_item(self):
        cases = {
            "/": (("ro",),), "'": (("grave_accent",),),
            '"': (("shift", "grave_accent"),), "|": (("shift", "less"),),
            "~": (("apostrophe",), ("spc",)),
            "^": (("shift", "apostrophe"), ("spc",)),
            "_": (("shift", "minus"),),
        }
        for ch, groups in cases.items():
            self.assertEqual(self.groups(lib.type_messages(ch, "br")), groups, msg=ch)

    def test_type_layout_br_sao_qcodes_fechados(self):
        self.assertIn("ro", lib.QCODES)
        self.assertIn("less", lib.QCODES)

    def test_type_layout_invalido_recusa(self):
        for bad in ("abnt2", "BR", "", None, 1):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.type_messages("a", bad)

    def test_type_recusa_fora_do_ascii(self):
        for bad in ("", "á", "ç", "Ação", "\n", "\t", "ok\x00", "€"):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.type_messages(bad)
        with self.assertRaises(lib.LibError):
            lib.type_messages(None)

    def test_type_erro_nao_repete_o_caractere(self):
        with self.assertRaises(lib.LibError) as cm:
            lib.type_messages("abcá")
        self.assertIn("posição 4", str(cm.exception))
        self.assertNotIn("á", str(cm.exception))



if __name__ == "__main__":
    unittest.main()
