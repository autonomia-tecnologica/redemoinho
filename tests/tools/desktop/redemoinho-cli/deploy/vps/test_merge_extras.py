"""O guest da mídia entra no Authelia: o merge das regras e dos clientes da extensão no núcleo.

O Authelia não lê include, e o `configuration.yml` do núcleo só traz a regra curinga (admins, 2FA).
Sem o merge, o convidado do Jellyfin cai no curinga e toma 403 (o que aconteceu quando o passo foi
removido junto com o deploy.sh antigo). O teste usa o núcleo e os fragmentos reais do repo.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps/test_merge_extras.py
"""

from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SCRIPT = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "vps" / "merge_extras.py"
CORE = ROOT / "services" / "local-server" / "authelia" / "configuration.yml"
MEDIA = ROOT / "extras" / "media" / "authelia"
ACCESS = MEDIA / "access_control.yml"
CLIENTS = MEDIA / "oidc-clients.yml"

spec = importlib.util.spec_from_file_location("merge_extras", SCRIPT)
merge_extras = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge_extras)

HAVE_MEDIA = ACCESS.exists() and CLIENTS.exists()


@unittest.skipUnless(HAVE_MEDIA, "extras/media não está no checkout")
class RealFragments(unittest.TestCase):
    def merged(self) -> str:
        return merge_extras.merge(CORE.read_text(encoding="utf-8"), str(ACCESS), str(CLIENTS))

    def test_core_alone_has_no_media_guest_rule(self):
        """O único guest do núcleo é a página apps. (NAS, arch-328); o da mídia vem do fragmento."""
        core = CORE.read_text(encoding="utf-8")
        rules = core.split("\naccess_control:", 1)[1].split("\nidentity_providers:", 1)[0]
        guest = [block for block in rules.split("- domain:")[1:] if "group:guest" in block]
        self.assertEqual(len(guest), 1, "se o núcleo passar a declarar mídia, o merge vira no-op e este teste muda")
        self.assertIn("'apps.{{ env \"VPN_DOMAIN\" }}'", guest[0])

    def test_every_fragment_rule_reaches_authelia_before_the_wildcard(self):
        text = self.merged()
        wildcard = text.index("- '*.{{ env \"VPN_DOMAIN\" }}'")
        for domain in re.findall(r"^\s+- '([a-z]+\.\{\{ env \"VPN_DOMAIN\" \}\})'", ACCESS.read_text(encoding="utf-8"), re.M):
            self.assertIn(domain, text)
            self.assertLess(text.index(domain), wildcard, f"{domain} precisa vir antes do curinga")

    def test_guest_can_reach_jellyfin_and_calibre_with_one_factor(self):
        text = self.merged()
        for host in ("jellyfin", "calibre"):
            rule = text[text.index(f"'{host}.{{{{ env"):]
            rule = rule[: rule.index("policy:") + 30]
            self.assertIn("group:guest", rule, host)
            self.assertIn("one_factor", rule, host)

    def test_every_oidc_client_reaches_authelia(self):
        text = self.merged()
        for client in re.findall(r"client_id:\s*(\S+)", CLIENTS.read_text(encoding="utf-8")):
            self.assertIn(f"client_id: {client}", text)

    def test_merge_is_idempotent(self):
        once = self.merged()
        twice = merge_extras.merge(once, str(ACCESS), str(CLIENTS))
        self.assertEqual(once, twice)


class FailClosed(unittest.TestCase):
    def test_core_without_wildcard_fails_instead_of_guessing(self):
        with tempfile.TemporaryDirectory() as tmp:
            access = Path(tmp) / "a.yml"
            clients = Path(tmp) / "c.yml"
            access.write_text("rules:\n  - domain:\n      - 'x.example'\n    policy: one_factor\n", encoding="utf-8")
            clients.write_text("clients: []\n", encoding="utf-8")
            core = "access_control:\n  rules:\n    - domain:\n        - 'a.example'\n      policy: deny\n"
            with self.assertRaises(merge_extras.MergeError):
                merge_extras.merge(core, str(access), str(clients))


if __name__ == "__main__":
    unittest.main()
