"""Testes do módulo custom da Waybar (waybar-disks): render, modo e tamanho.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
As fixtures (`lsblk` e `statvfs` falsos, `Recorder`) moram em
`waybar_disks_fixtures.py`; ejetar, abrir e menu têm módulo próprio.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import unittest
from unittest import mock

from waybar_disks_fixtures import (
    GB,
    SIZE_1TB,
    SIZE_500GB,
    SIZE_USB,
    disk,
    fake_statvfs,
    mod,
    partition,
    real_devices,
    render,
    value,
)


class WaybarDisksTest(unittest.TestCase):
    def test_dois_internos_sem_nome_e_pendrive_com_nome(self):
        out = render(real_devices())

        self.assertEqual(out["text"].count(mod.ICON), 3)
        # Interno mostra só ícone + uso; o modelo fica no tooltip.
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 71%')}", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 15%')}", out["text"])
        self.assertNotIn("Kingston", out["text"])
        self.assertNotIn("Samsung", out["text"])
        # Removível conserva o nome curto.
        self.assertIn(f"{mod.ICON_MARKUP}{value(' Cruzer 7,5G')}", out["text"])
        self.assertEqual(out["class"], "")
        self.assertNotIn("#f87171", out["text"])

        self.assertIn("KINGSTON SNV3S1000G", out["tooltip"])
        self.assertIn("nvme0n1 (interno)", out["tooltip"])
        self.assertIn("Cruzer Blade", out["tooltip"])
        self.assertIn("sda (removível)", out["tooltip"])
        self.assertIn("Sem filesystem montado", out["tooltip"])

    @staticmethod
    def _chunks(text: str):
        """Cada disco do texto, sem o span vermelho do disco crítico."""
        wrapper = '<span foreground="#f87171">'
        for chunk in text.split("   "):
            if chunk.startswith(wrapper) and chunk.endswith("</span>"):
                chunk = chunk[len(wrapper):-len("</span>")]
            yield chunk

    def test_glifo_no_span_da_propo_com_um_espaco_ate_o_valor(self):
        markup = mod.ICON_MARKUP
        self.assertIn("font='Hack Nerd Font Propo 19px'", markup)
        self.assertIn(mod.ICON, markup)
        critico = [
            disk(
                "nvme2n1",
                SIZE_1TB,
                "KINGSTON SNV3S1000G",
                children=[partition("nvme2n1p2", SIZE_1TB, mounts=["/crit"])],
            )
        ]
        for out in (
            render(real_devices()),
            render(real_devices(with_usb=False)),
            render(critico, {"/crit": (100 * GB, 95 * GB, 5 * GB)}),
        ):
            for chunk in self._chunks(out["text"]):
                with self.subTest(chunk=chunk):
                    self.assertTrue(chunk.startswith(markup))
                    rest = chunk[len(markup):]
                    # O valor sobe 2px no span de rise, na mesma linha de base.
                    prefix = "<span rise='2048'>"
                    self.assertTrue(rest.startswith(prefix))
                    self.assertTrue(rest.endswith("</span>"))
                    inner = rest[len(prefix):-len("</span>")]
                    # Exatamente um espaço entre o ícone e o primeiro valor.
                    self.assertRegex(inner, r"^ \S")
                    self.assertNotIn("  ", inner)

    def test_modo_internal_so_internos_sem_nome(self):
        out = render(real_devices(), mode="internal")

        self.assertEqual(out["text"].count(mod.ICON), 2)
        self.assertNotIn("Cruzer", out["text"])
        self.assertNotIn("KINGSTON", out["text"])
        self.assertNotIn("Kingston", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 71%')}", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 15%')}", out["text"])
        # O tooltip mantém o modelo e a montagem de cada interno.
        self.assertIn("KINGSTON SNV3S1000G", out["tooltip"])
        self.assertIn(
            "Montagens: /, /boot/efi, /home, /mnt/Data, /tmp, /var/cache, /var/log",
            out["tooltip"],
        )
        self.assertNotIn("sda", out["tooltip"])

    def test_modo_removable_so_removiveis_com_nome(self):
        out = render(real_devices(), mode="removable")

        self.assertEqual(out["text"].count(mod.ICON), 1)
        self.assertIn("Cruzer 7,5G", out["text"])
        self.assertNotIn("Kingston", out["text"])
        self.assertNotIn("Samsung", out["text"])
        self.assertIn("sda (removível)", out["tooltip"])
        self.assertIn("Clique para abrir opções", out["tooltip"])
        self.assertNotIn("nvme0n1", out["tooltip"])

    def test_modos_vazios_devolvem_texto_vazio(self):
        only_internal = real_devices(with_usb=False)
        only_removable = [entry for entry in real_devices() if entry["kname"] == "sda"]
        empty = {"text": "", "tooltip": "", "class": ""}

        self.assertEqual(render(only_internal, mode="removable"), empty)
        self.assertEqual(render(only_removable, mode="internal"), empty)
        self.assertNotEqual(render(only_removable, mode="removable")["text"], "")

    def test_btrfs_com_varios_mountpoints_conta_uma_vez(self):
        out = render(real_devices())
        # p2 = 699G + p3 = 233G + EFI, nunca 3x o mesmo btrfs.
        self.assertIn("931G", out["tooltip"])
        self.assertIn(
            "Montagens: /, /boot/efi, /home, /mnt/Data, /tmp, /var/cache, /var/log",
            out["tooltip"],
        )

    def test_sem_pendrive(self):
        out = render(real_devices(with_usb=False))

        self.assertEqual(out["text"].count(mod.ICON), 2)
        self.assertNotIn("Cruzer", out["text"])
        self.assertEqual(out["class"], "")

    def test_pendrive_montado_nao_fica_vermelho_mesmo_cheio(self):
        devices = [
            disk(
                "sda",
                SIZE_USB,
                "Cruzer Blade",
                tran="usb",
                hotplug=True,
                children=[
                    partition("sda1", SIZE_USB, fstype="vfat", mounts=["/media/usb"])
                ],
            )
        ]
        out = render(devices, {"/media/usb": (SIZE_USB, SIZE_USB, 0)})

        self.assertIn("Cruzer 100%", out["text"])
        self.assertNotIn("#f87171", out["text"])
        self.assertEqual(out["class"], "")

    def test_interno_critico_fica_vermelho(self):
        devices = [
            disk(
                "nvme2n1",
                SIZE_1TB,
                "KINGSTON SNV3S1000G",
                children=[partition("nvme2n1p2", SIZE_1TB, mounts=["/crit"])],
            )
        ]
        out = render(devices, {"/crit": (100 * GB, 95 * GB, 5 * GB)})

        self.assertIn(f"{mod.ICON_MARKUP}{value(' 95%')}", out["text"])
        self.assertNotIn("Kingston", out["text"])
        self.assertIn('<span foreground="#f87171">', out["text"])
        self.assertTrue(out["text"].endswith("</span>"))
        self.assertEqual(out["class"], "critical")

    def test_critico_por_livre_abaixo_de_10(self):
        devices = [
            disk(
                "nvme3n1",
                SIZE_1TB,
                "WD Blue",
                children=[partition("nvme3n1p1", SIZE_1TB, mounts=["/wd"])],
            )
        ]
        out = render(devices, {"/wd": (100 * GB, 91 * GB, 9 * GB)})

        self.assertEqual(out["class"], "critical")
        self.assertIn("#f87171", out["text"])

    def test_nomes_duplicados_desambiguam_pelo_tamanho(self):
        devices = [
            disk("nvme4n1", SIZE_1TB, "KINGSTON SNV3S1000G"),
            disk("nvme5n1", SIZE_500GB, "KINGSTON SNV3S1000G"),
        ]
        out = render(devices)
        names = [entry["name"] for entry in mod.collect(devices, fake_statvfs({}))]

        self.assertEqual(names, ["Kingston 932G", "Kingston 466G"])
        # Interno não mostra nome; o desambiguado continua no tooltip.
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 932G')}", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 466G')}", out["text"])
        self.assertIn("Tamanho: 932G", out["tooltip"])

    def test_human_size_pt_br(self):
        self.assertEqual(mod.human_size(SIZE_USB), "7,5G")
        self.assertEqual(mod.human_size(SIZE_500GB), "466G")
        self.assertEqual(mod.human_size(655106048), "625M")
        self.assertEqual(mod.human_size(0), "0B")

    def test_disco_sem_modelo_usa_o_device(self):
        out = render([disk("sdb", SIZE_USB, None, tran="usb", hotplug=True)])

        self.assertIn(f"{mod.ICON_MARKUP}{value(' sdb 7,5G')}", out["text"])

    def test_lsblk_falhando_devolve_json_vazio(self):
        buffer = io.StringIO()
        with mock.patch.object(mod, "get_devices", side_effect=RuntimeError("falhou")):
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(mod.main(), 0)

        out = json.loads(buffer.getvalue())
        self.assertEqual(out, {"text": "", "tooltip": "", "class": ""})

    def test_arredondamento_de_porcentagem_igual_df(self):
        # df arredonda a porcentagem para cima: 14,31% aparece como 15%.
        out = render(real_devices(with_usb=False))
        self.assertEqual(
            math.ceil(71406284800 * 100 / (71406284800 + 427586326528)), 15
        )
        self.assertIn(f"{mod.ICON_MARKUP}{value(' 15%')}", out["text"])


if __name__ == "__main__":
    unittest.main()
