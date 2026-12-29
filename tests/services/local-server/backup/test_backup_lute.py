"""O tar do Lute roda na imagem do Lute, que tem ENTRYPOINT próprio: o comando precisa trocá-lo. Só stdlib."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SERVICES = ROOT / "services" / "local-server"


class BackupLute(unittest.TestCase):
    def test_tar_replaces_the_image_entrypoint(self):
        self.assertIn("ENTRYPOINT", (SERVICES / "lute" / "Dockerfile").read_text(encoding="utf-8"))
        script = (SERVICES / "backup" / "bin" / "backup-lute.sh").read_text(encoding="utf-8")
        self.assertIn('--entrypoint tar infra/lute:3.10.3 -czf - -C /data . > "$OUT/$name.partial"', script)
