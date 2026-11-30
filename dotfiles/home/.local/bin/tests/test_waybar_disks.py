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
import tempfile
import unittest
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


class WaybarDisksTest(unittest.TestCase):
    def test_dois_internos_sem_nome_e_pendrive_com_nome(self):
        out = render(real_devices())

        self.assertEqual(out["text"].count(mod.ICON), 3)
        # Interno mostra só ícone + uso; o modelo fica no tooltip.
        self.assertIn(f"{mod.ICON_MARKUP} 71%", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP} 15%", out["text"])
        self.assertNotIn("Kingston", out["text"])
        self.assertNotIn("Samsung", out["text"])
        # Removível conserva o nome curto.
        self.assertIn(f"{mod.ICON_MARKUP} Cruzer 7,5G", out["text"])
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
                    # Exatamente um espaço entre o ícone e o primeiro valor.
                    self.assertRegex(rest, r"^ \S")
                    self.assertNotIn("  ", rest)

    def test_modo_internal_so_internos_sem_nome(self):
        out = render(real_devices(), mode="internal")

        self.assertEqual(out["text"].count(mod.ICON), 2)
        self.assertNotIn("Cruzer", out["text"])
        self.assertNotIn("KINGSTON", out["text"])
        self.assertNotIn("Kingston", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP} 71%", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP} 15%", out["text"])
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

        self.assertIn(f"{mod.ICON_MARKUP} 95%", out["text"])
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
        self.assertIn(f"{mod.ICON_MARKUP} 932G", out["text"])
        self.assertIn(f"{mod.ICON_MARKUP} 466G", out["text"])
        self.assertIn("Tamanho: 932G", out["tooltip"])

    def test_human_size_pt_br(self):
        self.assertEqual(mod.human_size(SIZE_USB), "7,5G")
        self.assertEqual(mod.human_size(SIZE_500GB), "466G")
        self.assertEqual(mod.human_size(655106048), "625M")
        self.assertEqual(mod.human_size(0), "0B")

    def test_disco_sem_modelo_usa_o_device(self):
        out = render([disk("sdb", SIZE_USB, None, tran="usb", hotplug=True)])

        self.assertIn(f"{mod.ICON_MARKUP} sdb 7,5G", out["text"])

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
        self.assertIn(f"{mod.ICON_MARKUP} 15%", out["text"])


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


class WaybarDisksMenuTest(unittest.TestCase):
    """Menu do disco removível: lista, cancelamento, abrir e ejetar."""

    def setUp(self):
        self.runner = Recorder()
        self.launcher = Recorder()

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

    def entries(self, devices, usage):
        collected = mod.collect(devices, fake_statvfs(usage))
        return [entry for entry in collected if entry["removable"]]

    def test_um_disco_montado_oferece_abrir_e_ejetar(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb")]
        options = mod.menu_options(
            self.entries(devices, {"/media/usb": (SIZE_USB, GB, SIZE_USB - GB)})
        )

        self.assertEqual(
            [(label, action) for label, action, _ in options],
            [("Abrir no Yazi", "open"), ("Ejetar", "eject")],
        )

    def test_um_disco_desmontado_so_oferece_ejetar(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb", mounted=False)]
        options = mod.menu_options(self.entries(devices, {}))

        self.assertEqual(
            [(label, action) for label, action, _ in options],
            [("Ejetar", "eject")],
        )

    def test_varios_discos_desambiguam_pelo_nome_curto(self):
        devices = [
            self.usb("sda", "Cruzer Blade", "/media/usb"),
            self.usb("sdb", "SanDisk Ultra", "/media/usb2"),
        ]
        usage = {
            "/media/usb": (SIZE_USB, GB, SIZE_USB - GB),
            "/media/usb2": (SIZE_USB, GB, SIZE_USB - GB),
        }
        options = mod.menu_options(self.entries(devices, usage))

        self.assertEqual(
            [label for label, _, _ in options],
            [
                "Abrir Cruzer no Yazi",
                "Ejetar Cruzer",
                "Abrir Sandisk no Yazi",
                "Ejetar Sandisk",
            ],
        )

    def test_cancelar_o_menu_nao_faz_nada(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb")]
        with mock.patch.object(mod, "rofi_choose") as rofi:
            rofi.return_value = None
            code = mod.menu(
                devices,
                choose=rofi,
                run=self.runner,
                launch=self.launcher,
                statvfs_fn=fake_statvfs({"/media/usb": (SIZE_USB, GB, SIZE_USB - GB)}),
            )

        self.assertEqual(code, 0)
        self.assertEqual(self.runner.calls, [])
        self.assertEqual(self.launcher.calls, [])

    def test_abrir_no_yazi_usa_o_mountpoint_do_disco_escolhido(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb")]
        code = mod.menu(
            devices,
            choose=lambda options: 0,
            run=self.runner,
            launch=self.launcher,
            statvfs_fn=fake_statvfs({"/media/usb": (SIZE_USB, GB, SIZE_USB - GB)}),
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            self.launcher.calls, [["ghostty", "-e", "yazi", "/media/usb"]]
        )
        self.assertEqual(self.runner.calls, [])

    def test_ejetar_age_so_no_disco_escolhido_e_atualiza_a_waybar(self):
        devices = [
            self.usb("sda", "Cruzer Blade", "/media/usb"),
            self.usb("sdb", "SanDisk Ultra", "/media/usb2"),
        ]
        usage = {
            "/media/usb": (SIZE_USB, GB, SIZE_USB - GB),
            "/media/usb2": (SIZE_USB, GB, SIZE_USB - GB),
        }
        code = mod.menu(
            devices,
            choose=lambda options: 3,  # "Ejetar Sandisk", o segundo disco
            run=self.runner,
            launch=self.launcher,
            statvfs_fn=fake_statvfs(usage),
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            self.runner.calls,
            [
                ["udisksctl", "unmount", "-b", "/dev/sdb1"],
                ["udisksctl", "power-off", "-b", "/dev/sdb"],
                ["pkill", "-RTMIN+10", "-x", "waybar"],
            ],
        )
        flat = " ".join(" ".join(call) for call in self.runner.calls)
        self.assertNotIn("/dev/sda", flat)
        self.assertEqual(self.launcher.calls, [])

    def test_ejetar_disco_desmontado_desliga_sem_desmontar(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb", mounted=False)]
        code = mod.menu(
            devices,
            choose=lambda options: 0,
            run=self.runner,
            launch=self.launcher,
            statvfs_fn=fake_statvfs({}),
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            self.runner.calls,
            [
                ["udisksctl", "power-off", "-b", "/dev/sda"],
                ["pkill", "-RTMIN+10", "-x", "waybar"],
            ],
        )

    def test_sem_removivel_nao_abre_o_menu(self):
        devices = [
            disk(
                "nvme0n1",
                SIZE_1TB,
                "KINGSTON SNV3S1000G",
                children=[partition("nvme0n1p2", SIZE_1TB, mounts=["/home"])],
            )
        ]
        choices = []
        code = mod.menu(
            devices,
            choose=lambda options: choices.append(options),
            run=self.runner,
            launch=self.launcher,
            statvfs_fn=fake_statvfs({"/home": (SIZE_1TB, GB, SIZE_1TB - GB)}),
        )

        self.assertEqual(code, 0)
        self.assertEqual(choices, [])
        self.assertEqual(self.runner.calls, [])
        self.assertEqual(self.launcher.calls, [])

    def test_main_menu_despacha_para_o_menu_sem_rofi_real(self):
        devices = [self.usb("sda", "Cruzer Blade", "/tmp")]
        with mock.patch.object(mod, "get_devices", return_value=devices), \
             mock.patch.object(mod, "rofi_choose", return_value=0), \
             mock.patch.object(mod, "launch_detached", self.launcher):
            self.assertEqual(mod.main(["menu"], run=self.runner), 0)

        self.assertEqual(
            self.launcher.calls, [["ghostty", "-e", "yazi", "/tmp"]]
        )
        self.assertEqual(self.runner.calls, [])

    def test_rofi_choose_le_o_indice_e_trata_cancelamento(self):
        options = [("Abrir no Yazi", "open", {}), ("Ejetar", "eject", {})]
        completed = mock.Mock(returncode=0, stdout="1\n")
        with mock.patch.object(mod.subprocess, "run", return_value=completed) as run:
            self.assertEqual(
                mod.rofi_choose(options, theme=Path("/nao/existe.rasi")), 1
            )

        self.assertEqual(run.call_args.kwargs["input"], "Abrir no Yazi\nEjetar\n")
        cancelled = mock.Mock(returncode=1, stdout="")
        with mock.patch.object(mod.subprocess, "run", return_value=cancelled):
            self.assertIsNone(mod.rofi_choose(options))

    def test_rofi_command_usa_o_menu_rasi_quando_existe(self):
        with tempfile.TemporaryDirectory() as tmp:
            theme = Path(tmp) / "menu.rasi"
            command = mod.rofi_command(theme)
            self.assertNotIn("-theme", command)
            theme.write_text("* {}\n", encoding="utf-8")
            command = mod.rofi_command(theme)

        self.assertIn("-dmenu", command)
        self.assertIn("-no-custom", command)
        self.assertEqual(command[command.index("-format") + 1], "i")
        self.assertEqual(command[command.index("-theme") + 1], str(theme))

    def test_on_click_do_modulo_abre_o_menu(self):
        config = SCRIPT.parents[2] / ".config/waybar/config.jsonc"
        text = config.read_text(encoding="utf-8")
        match = re.search(
            r'"custom/disk-removable": \{.*?^\s*\},', text, re.S | re.M
        )
        self.assertIsNotNone(match)
        block = match.group(0)

        self.assertIn('"on-click": "~/.local/bin/waybar-disks menu"', block)


if __name__ == "__main__":
    unittest.main()
