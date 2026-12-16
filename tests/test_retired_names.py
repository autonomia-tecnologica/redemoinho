"""Um nome trocado some do repo inteiro: nome velho que volta quebra este teste.

Cada entrada é específica do que mudou de nome. A palavra solta continua livre, porque
"painel" também é o painel da VPS, o do Kuma e o de detalhe do mapa.
"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RETIRED = {
    "apps/" + "panel": "apps/redemoinho",
    "roles/" + "panel": "ansible/roles/api",
    "stream.redemoinho." + "panel": "stream.redemoinho.app",
    "panel" + "-api": "api",
    "painel" + ".apk": "redemoinho.apk",
    "X-" + "Painel-": "X-Redemoinho-",
    "PAINEL" + "_": "REDEMOINHO_API_",
    "https://" + "painel.": "https://api.",
    "/srv/" + "painel": "/srv/redemoinho-api",
}
HISTORY = ("decisions/archive/", "backlog/")


class RetiredNamesTest(unittest.TestCase):
    def test_no_retired_name_in_content_or_path(self):
        pattern = "|".join(re.escape(name) for name in RETIRED)
        listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
        found = []
        for rel in listed.stdout.splitlines():
            path = ROOT / rel
            if rel.startswith(HISTORY) or not path.is_file():
                continue
            text = rel + "\n" + path.read_bytes().decode("utf-8", errors="ignore")
            for old in sorted(set(re.findall(pattern, text))):
                found.append(f"{rel}: {old} agora é {RETIRED[old]}")
        self.assertEqual([], found, "\n".join(found))


if __name__ == "__main__":
    unittest.main()
