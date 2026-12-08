"""Testes sem root do catálogo do quickget e do override do Tails.

A leitura é só do texto: nomes, releases, edições, URLs e o ISO do Tails com sha256.
"""
import json
import sys
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TOOL = REPO / "tools" / "desktop" / "redemoinho-cli" / "vm"
sys.path.insert(0, str(TOOL))
import redemoinho_vm_lib as lib  # noqa: E402



class Catalogo(unittest.TestCase):
    """Catálogo do quickget: leitura estática, releases e URLs; nada de rede."""

    SCRIPT = """
function os_info() {
    local SIMPLE_NAME=""
    SIMPLE_NAME="${1}"
    case ${SIMPLE_NAME} in
        archlinux)        INFO="Arch Linux|-|https://archlinux.org/|Lightweight and flexible.";;
        crunchbang++)     INFO="Crunchbangplusplus|-|https://www.crunchbangplusplus.org/|The classic.";;
        tails)            INFO="Tails|-|https://tails.net/|Portable operating system.";;
    esac
    echo "${INFO}"
}
"""

    def test_lista_os_nome_e_homepage(self):
        entries = lib.catalog_os(self.SCRIPT)
        self.assertEqual([e[0] for e in entries], ["archlinux", "crunchbang++", "tails"])
        self.assertEqual(entries[0][1], "Arch Linux")
        self.assertEqual(entries[2][2], "https://tails.net/")

    def test_script_sem_os_info_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.catalog_os("function outra() { :; }\n")

    def test_details_com_releases_edicoes_e_archs(self):
        text = """Tails
 - Homepage: https://tails.net/
 - Releases: stable
 - Archs: amd64
"""
        fields = lib.catalog_details(text)
        self.assertEqual(fields["releases"], ["stable"])
        self.assertEqual(fields["archs"], ["amd64"])

    def test_details_continua_lista_quebrada(self):
        text = """AlmaLinux
 - Releases: 9 8
 - Editions: boot minimal dvd
   live
 - Archs: x86_64 aarch64
ERROR! You must specify a release.
"""
        fields = lib.catalog_details(text)
        self.assertEqual(fields["editions"], ["boot", "minimal", "dvd", "live"])
        self.assertEqual(fields["archs"], ["x86_64", "aarch64"])

    def test_urls_uma_por_linha(self):
        text = "archlinux-latest:                    https://exemplo/arch.iso\n"
        self.assertEqual(lib.catalog_urls(text), ["https://exemplo/arch.iso"])

    def test_urls_recusa_sem_url(self):
        with self.assertRaises(lib.LibError):
            lib.catalog_urls("sem url\n")

    def test_tails_escolhe_o_iso_e_o_sha256(self):
        text = json.dumps({"installations": [{"installation-paths": [
            {"type": "img", "target-files": [{"url": "https://x/tails.img", "sha256": "a" * 64}]},
            {"type": "iso", "target-files": [{"url": "https://x/tails.iso", "sha256": "b" * 64}]},
        ]}]})
        self.assertEqual(lib.tails_iso(text), ("https://x/tails.iso", "b" * 64))

    def test_tails_sem_iso_recusa(self):
        text = json.dumps({"installations": [{"installation-paths": [
            {"type": "img", "target-files": [{"url": "https://x/tails.img", "sha256": "a" * 64}]},
        ]}]})
        with self.assertRaises(lib.LibError):
            lib.tails_iso(text)

    def test_nomes_e_valores_do_catalogo_sao_fechados(self):
        self.assertEqual(lib.check_catalog_os("tails"), "tails")
        self.assertEqual(lib.check_catalog_value("2026.12.01", "release"), "2026.12.01")
        for bad in ("--force", "a b", "a;rm", ""):
            with self.assertRaises(lib.LibError):
                lib.check_catalog_os(bad)
            with self.assertRaises(lib.LibError):
                lib.check_catalog_value(bad, "release")

    def test_tag_de_snapshot_fechada(self):
        self.assertEqual(lib.check_snapshot_tag("antes-do-teste"), "antes-do-teste")
        for bad in ("", "Antes", "a b", "../x", "a" * 33):
            with self.assertRaises(lib.LibError):
                lib.check_snapshot_tag(bad)

    def test_qemu_ephemeral_usa_snapshot(self):
        args = lib.qemu_args("/home/u/a.iso", "/run/user/1000/redemoinho-vm/spice.sock",
                             ephemeral=True)
        self.assertIn("-snapshot", args)
        args = lib.qemu_args("/home/u/a.iso", "/run/user/1000/redemoinho-vm/spice.sock")
        self.assertNotIn("-snapshot", args)



if __name__ == "__main__":
    unittest.main()
