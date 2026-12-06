"""Freio: servidor não clona repo; o desktop é a única fonte de clone.

O `checkout` só pode estar nas features do desktop. VPS e NAS recebem os
artefatos do deploy (`vps_sync`), nunca um `git clone` próprio. O teste lê a
instância; no clone público sem `instance/`, ele é pulado.
"""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
INSTANCE = ROOT / "instance"


class ServersDoNotCloneRepos(unittest.TestCase):
    def features(self, host):
        path = INSTANCE / "ansible" / "inventory" / "host_vars" / host / "features.yml"
        if not path.is_file():
            return None
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return data.get("redemoinho_features") or []

    def test_server_features_have_no_checkout(self):
        if not INSTANCE.is_dir():
            self.skipTest("instância ausente")
        for host in ("vps", "nas"):
            features = self.features(host)
            if features is None:
                continue
            with self.subTest(host=host):
                self.assertNotIn(
                    "checkout", features,
                    f"{host}: servidor não clona repo; o deploy envia com vps_sync; "
                    "o checkout é só do desktop",
                )

    def test_vps_syncs_from_the_desktop(self):
        if not INSTANCE.is_dir():
            self.skipTest("instância ausente")
        features = self.features("vps")
        if features is None:
            self.skipTest("features da vps ausentes")
        self.assertIn("vps_sync", features)


if __name__ == "__main__":
    unittest.main()
