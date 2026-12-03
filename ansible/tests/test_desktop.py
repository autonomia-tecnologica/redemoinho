"""Dono de cada entrada do hosts/desktop/deploy.yaml: estrutura do manifesto contra os roles `desktop_*`.

Mantem o nome `test_desktop.py` de proposito: o doc do desktop e o proprio deploy.yaml apontam para ele.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_helpers import DEPLOY, ROLES, ROOT, SYSTEM  # noqa: E402

DOC = ROOT / "docs" / "hosts" / "desktop.md"

# Dono de cada entrada do deploy.yaml (chave `tipo:nome`). Papel = role que aplica; ver o doc.
OWNERS = {
    **{f"unit:{n}": "desktop_services" for n in (
        "caddy.service", "caddy-sync.service", "caddy-sync.timer", "alerts-daemon.service",
        "backup-mount.service", "spotdl-meta.service", "torrents-mount.service",
        "torrent-client-tunnel.service", "opencode.service")},
    "unit:gamer-session.service": SYSTEM,
    "unit:sunshine.service": SYSTEM,
    "file:nftables": "desktop_firewall",
    "file:grub": SYSTEM,
    "file:gamer-session-wrapper": SYSTEM,
    "file:sunshine-conf": SYSTEM,
    "file:sunshine-apps": SYSTEM,
    **{f"pkg:{n}": "desktop_packages" for n in (
        "docker", "openssh", "tailscale", "sshfs", "fuse3", "python", "syncthing", "gamescope")},
    "stack:beszel": "desktop_stack",
}
# Fora do playbook, de proposito: tem de aparecer no doc numa linha com "fora do playbook, de propósito".
FORA = {"repo:core", "stack:caddy", "pkg:steam", "pkg:sunshine-bin"}
# Pendencias abertas (pergunta ao dono): sem dono ainda, listadas para o teste nao esconder. Vazia agora.
PENDENTE: set[str] = set()


def _manifest_keys() -> set[str]:
    data = yaml.safe_load(DEPLOY.read_text(encoding="utf-8"))
    assert not data.get("dropins") and not data.get("symlinks"), "tipo novo no manifesto: estender o teste"
    keys = {f"repo:{r['name']}" for r in data["repos"]}
    keys |= {f"unit:{u['name']}" for u in data["units"]}
    keys |= {f"file:{f['name']}" for f in data["files"]}
    keys |= {f"stack:{s['name']}" for s in data["stacks"]}
    for pkg in data["packages"]:
        name = pkg if isinstance(pkg, str) else pkg["name"]
        keys.add(f"pkg:{name}")
    return keys


class ManifestOwnership(unittest.TestCase):
    """Cada entrada do hosts/desktop/deploy.yaml tem dono no Ansible ou esta marcada como fora."""

    def test_every_entry_has_owner_or_is_marked_out(self):
        keys = _manifest_keys()
        covered = set(OWNERS) | FORA | PENDENTE
        self.assertEqual(sorted(keys - covered), [], "entrada do deploy.yaml sem dono")

    def test_no_stale_keys_and_no_overlap(self):
        keys = _manifest_keys()
        self.assertEqual(sorted((set(OWNERS) | FORA | PENDENTE) - keys), [], "chave antiga, sem entrada")
        self.assertFalse(set(OWNERS) & FORA)
        self.assertFalse(set(OWNERS) & PENDENTE)
        self.assertFalse(FORA & PENDENTE)

    def test_owners_are_roles_that_exist(self):
        for key, role in OWNERS.items():
            self.assertTrue((ROLES / role / "tasks" / "main.yml").is_file(), f"{key}: role {role} nao existe")

    def test_out_of_playbook_is_written_in_doc(self):
        text = DOC.read_text(encoding="utf-8")
        for key in FORA:
            name = key.split(":", 1)[1]
            lines = [ln for ln in text.splitlines() if f"`{name}`" in ln and "fora do playbook, de propósito" in ln]
            self.assertTrue(lines, f"{key}: falta a linha 'fora do playbook, de propósito' no doc")

    def test_system_owned_entries_are_named_in_role(self):
        text = "\n".join(p.read_text(encoding="utf-8") for p in (ROLES / SYSTEM).rglob("*.yml"))
        citado = {
            "unit:gamer-session.service": "gamer-session.service",
            "unit:sunshine.service": "sunshine.service",
            "file:grub": "default/grub",
            "file:gamer-session-wrapper": "bin/gamer-session",
            "file:sunshine-conf": "sunshine.conf",
            "file:sunshine-apps": "apps.json",
        }
        for key, role in OWNERS.items():
            if role == SYSTEM:
                self.assertIn(citado[key], text, f"{key}: o role {SYSTEM} nao cita {citado[key]}")

    def test_pending_is_real_and_still_open(self):
        keys = _manifest_keys()
        self.assertTrue(PENDENTE <= keys)
        self.assertFalse(PENDENTE & set(OWNERS))


if __name__ == "__main__":
    unittest.main()
