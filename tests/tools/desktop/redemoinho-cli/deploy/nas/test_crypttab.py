"""Testes da preparação da cifra do NVMe do NAS.

Sem NAS, root, disco real ou `cryptsetup`: leem o espelho e o README e conferem
que o `crypttab` é seguro, que o runbook combina com ele e que nenhum arquivo
de `ansible/files/local-server/` carrega passphrase ou chave privada.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

HOSTS_NAS = ROOT / "ansible" / "files" / "local-server"
README = HOSTS_NAS.parents[2] / "docs" / "ansible" / "nas.md"
CRYPTTAB = HOSTS_NAS / "etc" / "crypttab"
SELF = Path(__file__).resolve()

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"AGE-SECRET-KEY-" + r"1[0-9A-Z]+"),
    re.compile(r"(?i)\b(?:luks[_-]?)?passphrase\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bpassword\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bsecret\s*[:=]\s*\S+"),
)


def crypttab_entries() -> list[tuple[str, str, str, str]]:
    entries: list[tuple[str, str, str, str]] = []
    for raw in CRYPTTAB.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 4:
            raise AssertionError(f"linha do crypttab com {len(fields)} campos: {line!r}")
        entries.append((fields[0], fields[1], fields[2], fields[3]))
    return entries


def iter_host_files():
    for path in HOSTS_NAS.rglob("*"):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if path.resolve() == SELF:
            continue
        yield path


class CrypttabTests(unittest.TestCase):
    def test_nvme_is_luks_without_key_file(self) -> None:
        entries = crypttab_entries()
        self.assertEqual(len(entries), 1, "o crypttab deve ter só a linha do NVMe")
        name, source, key, options = entries[0]
        self.assertEqual(name, "nvme_crypt")
        self.assertTrue(
            source.startswith("UUID="),
            "a origem deve ser UUID (o nome /dev/nvme0n1p3 muda de máquina)",
        )
        self.assertEqual(key, "none", "sem keyfile: a senha vem do console do KVM")
        opts = options.split(",")
        self.assertIn("luks", opts)
        self.assertIn("initramfs", opts, "a linha precisa ser aberta no initramfs")
        self.assertNotIn("keyscript", options)
        self.assertNotIn("keyfile", options)

    def test_uuid_is_placeholder_until_install(self) -> None:
        source = crypttab_entries()[0][1]
        self.assertIn("SUBSTITUIR-PELO-UUID-DO-LUKS", source)

    def test_backup_hdd_is_not_an_entry(self) -> None:
        names = [entry[0] for entry in crypttab_entries()]
        self.assertNotIn("backup", " ".join(names).lower())
        text = CRYPTTAB.read_text(encoding="utf-8").lower()
        self.assertIn("hd de backup não entra", text)
        self.assertIn("backup-mount", text)


class ReadmeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = README.read_text(encoding="utf-8")
        self.lower = self.text.lower()

    def test_runbook_has_the_six_sections_in_order(self) -> None:
        letters = re.findall(r"^### ([a-f])\)", self.text, flags=re.MULTILINE)
        self.assertEqual(letters, ["a", "b", "c", "d", "e", "f"])

    def test_mapper_and_fstab_match_crypttab(self) -> None:
        target = crypttab_entries()[0][0]
        self.assertIn(f"/dev/mapper/{target}", self.text)
        self.assertIn("/dev/nas/system", self.text)
        self.assertIn("/dev/nas/protected", self.text)
        self.assertRegex(
            self.text,
            r"UUID=\$ROOT_UUID\s+/\s+ext4\s+defaults,noatime\s+0 1",
        )
        self.assertRegex(
            self.text,
            r"UUID=\$PROT_UUID\s+/mnt/Protected\s+ext4\s+defaults,noatime\s+0 2",
        )

    def test_boot_is_clear_because_grub_cannot_open_luks2_argon2(self) -> None:
        self.assertIn("/boot", self.text)
        self.assertIn("em claro", self.lower)
        self.assertIn("argon2id", self.lower)
        self.assertIn("grub", self.lower)

    def test_readme_does_not_promise_auto_unlock(self) -> None:
        for phrase in (
            "abre sozinho",
            "destrava sozinho",
            "sem digitar a senha",
            "sem senha digitada",
            "abre sem senha",
        ):
            self.assertNotIn(phrase, self.lower)
        for phrase in (
            "para no prompt",
            "deixa de valer",
            "kvm",
            "nobreak",
            "backup-mount",
        ):
            self.assertIn(phrase, self.lower)

    def test_recovery_slot_lives_outside_the_nas(self) -> None:
        self.assertIn("fora do nas", self.lower)
        self.assertIn("papel lacrado", self.lower)
        self.assertIn("não dependa do nas", self.lower)
        self.assertIn("slot 1", self.lower)
        self.assertIn("luksaddkey", self.lower)

    def test_initramfs_explains_why_there_is_no_conf_hook(self) -> None:
        self.assertIn("conf-hook", self.lower)
        self.assertIn("keyfile_pattern", self.lower)
        self.assertIn("não há", self.lower)


class NoSecretTests(unittest.TestCase):
    def test_no_private_key_or_passphrase_value_in_hosts_nas(self) -> None:
        found: list[str] = []
        for path in iter_host_files():
            text = path.read_bytes().decode("utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                if pattern.search(text):
                    found.append(f"{path.relative_to(HOSTS_NAS)}: {pattern.pattern}")
        self.assertEqual(found, [], "arquivo de ansible/files/local-server/ com cara de segredo")

    def test_no_key_material_file_names(self) -> None:
        bad = [
            str(path.relative_to(HOSTS_NAS))
            for path in iter_host_files()
            if path.suffix in {".key", ".pem"} or path.name.startswith("id_")
        ]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
