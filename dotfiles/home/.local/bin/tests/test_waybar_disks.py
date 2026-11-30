"""Testes do módulo custom da Waybar (waybar-disks), sem depender do hardware.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import math
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "waybar-disks"
loader = importlib.machinery.SourceFileLoader("waybar_disks", str(SCRIPT))
spec = importlib.util.spec_from_loader("waybar_disks", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)

GB = 1024**3
SIZE_1TB = 1000204886016
SIZE_500GB = 500107862016
SIZE_USB = 8004304896


class Stats:
    def __init__(self, total: int, used: int, avail: int):
        block = 4096
        self.f_frsize = block
        self.f_blocks = total // block
        self.f_bfree = (total - used) // block
        self.f_bavail = avail // block


def fake_statvfs(usage: dict[str, tuple[int, int, int]]):
    def statvfs(path: str):
        return Stats(*usage[path])

    return statvfs


def partition(name, size, fstype="btrfs", mounts=()):
    return {
        "name": name,
        "kname": name,
        "type": "part",
        "size": size,
        "fstype": fstype,
        "mountpoints": list(mounts),
        "tran": "nvme",
        "rm": False,
        "hotplug": False,
        "model": None,
        "pkname": name.rstrip("0123456789"),
    }


def disk(name, size, model, *, tran="nvme", rm=False, hotplug=False,
         fstype=None, mounts=(), children=()):
    return {
        "name": name,
        "kname": name,
        "type": "disk",
        "size": size,
        "fstype": fstype,
        "mountpoints": list(mounts),
        "tran": tran,
        "rm": rm,
        "hotplug": hotplug,
        "model": model,
        "pkname": None,
        "children": list(children),
    }


def real_devices(with_usb=True):
    devices = [
        disk(
            "nvme1n1",
            SIZE_500GB,
            "Samsung SSD 970 EVO Plus 500GB",
            fstype="btrfs",
            mounts=["/home/fulano"],
        ),
        disk(
            "nvme0n1",
            SIZE_1TB,
            "KINGSTON SNV3S1000G",
            children=[
                partition("nvme0n1p1", 16759808, fstype=None),
                partition(
                    "nvme0n1p2",
                    749483223040,
                    mounts=["/tmp", "/mnt/Data", "/home"],
                ),
                partition(
                    "nvme0n1p3",
                    250048355840,
                    mounts=["/var/log", "/var/cache", "/"],
                ),
                partition("nvme0n1p4", 656408576, fstype="vfat", mounts=["/boot/efi"]),
            ],
        ),
    ]
    if with_usb:
        devices.append(
            disk(
                "sda",
                SIZE_USB,
                "Cruzer Blade",
                tran="usb",
                hotplug=True,
                children=[partition("sda1", 1385676800, fstype="iso9660")],
            )
        )
    return devices


REAL_USAGE = {
    "/tmp": (749483220992, 589556088832, 155577516032),
    "/home": (749483220992, 589556088832, 155577516032),
    "/var/log": (250048352256, 112537317376, 131520729088),
    "/boot/efi": (655106048, 737280, 654368768),
    "/home/fulano": (500107862016, 71406284800, 427586326528),
}


def render(devices, usage=REAL_USAGE, mode="all"):
    return mod.render(devices, fake_statvfs(usage), mode=mode)


def value(text):
    """Texto ao lado do glifo no span de rise (2px acima da linha de base)."""
    return mod.text_markup(text)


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


class Recorder:
    """Runner falso: guarda os argv e falha nos comandos que contêm `fail`."""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = tuple(fail)

    def __call__(self, argv):
        self.calls.append(list(argv))
        joined = " ".join(argv)
        return not any(marker in joined for marker in self.fail)


class WaybarDisksEjectTest(unittest.TestCase):
    def usb_devices(self, mounted=True):
        mounts = ["/media/usb"] if mounted else []
        return [
            disk(
                "nvme0n1",
                SIZE_1TB,
                "KINGSTON SNV3S1000G",
                children=[partition("nvme0n1p2", SIZE_1TB, mounts=["/home"])],
            ),
            disk(
                "sda",
                SIZE_USB,
                "Cruzer Blade",
                tran="usb",
                hotplug=True,
                children=[
                    partition("sda1", SIZE_USB, fstype="vfat", mounts=mounts),
                    partition("sda2", 1024, fstype="iso9660"),
                ],
            ),
        ]

    def test_eject_desmonta_cada_particao_e_desliga_o_disco(self):
        runner = Recorder()
        with mock.patch.object(mod, "get_devices", return_value=self.usb_devices()):
            self.assertEqual(mod.main(["eject"], run=runner), 0)

        self.assertEqual(
            runner.calls,
            [
                ["udisksctl", "unmount", "-b", "/dev/sda1"],
                ["udisksctl", "power-off", "-b", "/dev/sda"],
                ["pkill", "-RTMIN+10", "-x", "waybar"],
            ],
        )
        self.assertNotIn(
            "/dev/nvme0n1",
            " ".join(" ".join(call) for call in runner.calls),
        )

    def test_eject_sem_removivel_nao_faz_nada(self):
        runner = Recorder()
        devices = self.usb_devices()[:1]
        with mock.patch.object(mod, "get_devices", return_value=devices):
            self.assertEqual(mod.main(["eject"], run=runner), 0)

        self.assertEqual(runner.calls, [])

    def test_eject_nao_desliga_quando_uma_desmontagem_falha(self):
        runner = Recorder(fail=("/dev/sda1",))
        with mock.patch.object(mod, "get_devices", return_value=self.usb_devices()):
            self.assertEqual(mod.main(["eject"], run=runner), 0)

        self.assertEqual(runner.calls, [["udisksctl", "unmount", "-b", "/dev/sda1"]])
        flat = " ".join(" ".join(call) for call in runner.calls)
        self.assertNotIn("power-off", flat)
        self.assertNotIn("pkill", flat)

    def test_eject_com_udisks_ausente_nao_quebra(self):
        runner = Recorder(fail=("udisksctl",))
        with mock.patch.object(mod, "get_devices", return_value=self.usb_devices()):
            self.assertEqual(mod.main(["eject"], run=runner), 0)
        self.assertNotIn("power-off", " ".join(" ".join(call) for call in runner.calls))

    def test_run_command_com_binario_ausente_devolve_false(self):
        with mock.patch.object(mod.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(
                mod.run_command(["udisksctl", "unmount", "-b", "/dev/sda1"])
            )


class WaybarDisksOpenTest(unittest.TestCase):
    """Abrir o primeiro removível montado (menu nativo da Waybar chama `open`)."""

    def usb(self, kname, model, mount, *, mounted=True):
        mounts = [mount] if mounted else []
        return disk(
            kname,
            SIZE_USB,
            model,
            tran="usb",
            hotplug=True,
            children=[
                partition(f"{kname}1", SIZE_USB, fstype="vfat", mounts=mounts)
            ],
        )

    @staticmethod
    def internal():
        return disk(
            "nvme0n1",
            SIZE_1TB,
            "KINGSTON SNV3S1000G",
            children=[partition("nvme0n1p2", SIZE_1TB, mounts=["/home"])],
        )

    def test_open_abre_o_primeiro_removivel_montado(self):
        devices = [self.internal(), self.usb("sda", "Cruzer Blade", "/media/usb")]
        calls = []
        code = mod.open_removable(
            devices,
            fake_statvfs(
                {
                    "/home": (SIZE_1TB, GB, SIZE_1TB - GB),
                    "/media/usb": (SIZE_USB, GB, SIZE_USB - GB),
                }
            ),
            launch=calls.append,
        )

        self.assertEqual(code, 0)
        self.assertEqual(calls, [["ghostty", "-e", "yazi", "/media/usb"]])

    def test_open_ignora_interno_e_removivel_desmontado(self):
        devices = [
            self.internal(),
            self.usb("sdb", "SanDisk Ultra", "/media/usb2", mounted=False),
        ]
        calls = []
        code = mod.open_removable(
            devices,
            fake_statvfs({"/home": (SIZE_1TB, GB, SIZE_1TB - GB)}),
            launch=calls.append,
        )

        self.assertEqual(code, 0)
        self.assertEqual(calls, [])

    def test_open_escolhe_o_primeiro_entre_dois_removiveis(self):
        devices = [
            self.usb("sdb", "SanDisk Ultra", "/media/usb2"),
            self.usb("sda", "Cruzer Blade", "/media/usb"),
        ]
        usage = {
            "/media/usb": (SIZE_USB, GB, SIZE_USB - GB),
            "/media/usb2": (SIZE_USB, GB, SIZE_USB - GB),
        }
        calls = []
        mod.open_removable(devices, fake_statvfs(usage), launch=calls.append)

        # A ordem é por device: sda vem antes de sdb.
        self.assertEqual(calls, [["ghostty", "-e", "yazi", "/media/usb"]])

    def test_open_sem_removivel_nao_lanca_nada(self):
        calls = []
        code = mod.open_removable(
            [self.internal()],
            fake_statvfs({"/home": (SIZE_1TB, GB, SIZE_1TB - GB)}),
            launch=calls.append,
        )

        self.assertEqual(code, 0)
        self.assertEqual(calls, [])

    def test_spawn_detached_com_binario_ausente_devolve_false(self):
        with mock.patch.object(mod.subprocess, "Popen", side_effect=FileNotFoundError):
            self.assertFalse(mod.spawn_detached(["ghostty", "-e", "yazi", "/media/usb"]))

    def test_main_open_usa_get_devices_e_nao_espera_terminal(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb")]
        launcher = Recorder()
        with mock.patch.object(mod, "get_devices", return_value=devices), \
             mock.patch.object(mod, "spawn_detached", launcher), \
             mock.patch.object(
                 mod,
                 "collect",
                 return_value=[
                     {
                         "removable": True,
                         "mounted": True,
                         "mounts": ["/media/usb"],
                     }
                 ],
             ):
            self.assertEqual(mod.main(["open"]), 0)

        self.assertEqual(
            launcher.calls, [["ghostty", "-e", "yazi", "/media/usb"]]
        )


class WaybarDisksMenuConfigTest(unittest.TestCase):
    """O menu é o nativo da Waybar, ancorado no módulo (sem Rofi)."""

    CONFIG = SCRIPT.parents[2] / ".config/waybar/config.jsonc"
    XML = SCRIPT.parents[2] / ".config/waybar/disk-menu.xml"

    def module_block(self) -> str:
        text = self.CONFIG.read_text(encoding="utf-8")
        match = re.search(
            r'"custom/disk-removable": \{.*?^\s*\},', text, re.S | re.M
        )
        self.assertIsNotNone(match)
        return match.group(0)

    def test_modulo_usa_o_menu_nativo_da_waybar(self):
        block = self.module_block()

        self.assertIn('"menu": "on-click"', block)
        self.assertIn(
            '"menu-file": "~/.config/waybar/disk-menu.xml"', block
        )
        self.assertIn('"yazi": "~/.local/bin/waybar-disks open"', block)
        self.assertIn('"eject": "~/.local/bin/waybar-disks eject"', block)
        self.assertNotIn("waybar-disks menu", block)
        self.assertNotIn("rofi", block)

    def test_texto_com_icone_sobe_dois_pixels_e_cpu_fechado(self):
        text = self.CONFIG.read_text(encoding="utf-8")

        def block(name):
            match = re.search(
                rf'"{re.escape(name)}": \{{.*?^\s*\}},', text, re.S | re.M
            )
            self.assertIsNotNone(match, name)
            return match.group(0)

        # Os quatro formatos com glifo + valor sobem o valor 2px (rise).
        for name in ("custom/memory", "custom/cpu", "custom/temp", "pulseaudio"):
            with self.subTest(module=name):
                self.assertIn("<span rise='2048'>", block(name))
        self.assertIn("{volume}%", block("pulseaudio"))
        # Clock não tem glifo, mas divide a linha de base; sobe junto.
        self.assertIn(
            '"format": "<span rise=\'2048\'>{:%H:%M}</span>"', block("clock")
        )
        # O speedometer aberto (󰓅) parecia cortado; o gauge fechado (󰊚) não.
        cpu = block("custom/cpu")
        self.assertIn("󰊚", cpu)
        self.assertNotIn("󰓅", cpu)

    def test_xml_tem_abrir_no_yazi_e_ejetar(self):
        root = ET.parse(self.XML).getroot()

        menus = [obj for obj in root.iter("object") if obj.get("id") == "menu"]
        self.assertEqual(len(menus), 1)
        self.assertEqual(menus[0].get("class"), "GtkMenu")

        items = {}
        for obj in root.iter("object"):
            if obj.get("id") in {"yazi", "eject"}:
                label = obj.find("property[@name='label']")
                self.assertIsNotNone(label, obj.get("id"))
                items[obj.get("id")] = label.text
        self.assertEqual(items, {"yazi": "Abrir no Yazi", "eject": "Ejetar"})


if __name__ == "__main__":
    unittest.main()
