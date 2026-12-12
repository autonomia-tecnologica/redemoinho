"""Reviewed false positives (`.pii-scan-allow.json`): bound to the exact line, never to a whole file."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCAN = ROOT / "tools" / "desktop" / "redemoinho-cli" / "pii-scan" / "pii_scan.py"
FAKE = "value: ENC" + "[AES256_GCM,fake]"     # split so this file is not itself a finding


class ExceptionTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.write(FAKE)

    def write(self, text):
        (self.repo / "a.txt").write_text(text + "\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "a.txt"], check=True)

    def scan(self, *args):
        return subprocess.run([sys.executable, str(SCAN), "--no-history", *args, str(self.repo)],
                              capture_output=True, text=True,
                              env={"HOME": str(self.repo), "PATH": "/usr/bin:/bin"})

    def test_excepted_line_passes_until_it_changes(self):
        self.assertEqual(self.scan().returncode, 1)
        added = self.scan("--except", "a.txt:1", "--category", "sops", "--reason", "fake of a test")
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(self.scan().returncode, 0)
        self.write(FAKE.replace("fake", "other"))
        self.assertEqual(self.scan().returncode, 1)

    def test_reason_is_required(self):
        self.assertEqual(self.scan("--except", "a.txt:1", "--category", "sops").returncode, 2)
        (self.repo / ".pii-scan-allow.json").write_text(json.dumps([{"path": "a.txt"}]))
        self.assertEqual(self.scan().returncode, 2)

    def test_entries_of_this_repo_point_to_existing_files(self):
        allow = ROOT / ".pii-scan-allow.json"
        for entry in json.loads(allow.read_text()) if allow.exists() else []:
            self.assertTrue((ROOT / entry["path"]).is_file(), entry["path"])


if __name__ == "__main__":
    unittest.main()
