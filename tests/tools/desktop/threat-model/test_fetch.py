"""Download is idempotent, verifies the hash and never overwrites a divergent file."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from helpers import STIX, deps_text, sha256

from threatmodel import fetch
from threatmodel.pins import parse_pins

DATA = STIX.read_bytes()


class Opener:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.calls: list[str] = []

    def __call__(self, url: str):
        self.calls.append(url)
        return io.BytesIO(self.payload)


class Fetch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.frameworks = Path(self.tmp.name)
        self.pins = parse_pins(deps_text(sha256(DATA)))
        self.dest = self.frameworks / "mitre-attack" / "v20.1"

    def tearDown(self):
        self.tmp.cleanup()

    def test_downloads_into_version_folder_and_writes_sums(self):
        opener = Opener(DATA)
        report = fetch.fetch_all(self.pins, self.frameworks, opener)
        self.assertEqual(opener.calls, [self.pins[0].url])
        self.assertEqual((self.dest / "minimal-attack.json").read_bytes(), DATA)
        sums = (self.dest / "SHA256SUMS").read_text(encoding="utf-8")
        self.assertEqual(sums, f"{sha256(DATA)}  minimal-attack.json\n")
        self.assertIn("baixado", report[0])

    def test_second_run_does_not_download(self):
        fetch.fetch_all(self.pins, self.frameworks, Opener(DATA))
        opener = Opener(DATA)
        report = fetch.fetch_all(self.pins, self.frameworks, opener)
        self.assertEqual(opener.calls, [])
        self.assertIn("já presente", report[0])

    def test_divergent_download_is_discarded_with_computed_hash(self):
        bad = DATA + b" "
        with self.assertRaises(fetch.FetchError) as caught:
            fetch.fetch_all(self.pins, self.frameworks, Opener(bad))
        self.assertIn(sha256(bad), str(caught.exception))
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), [])

    def test_present_divergent_file_is_refused_and_kept(self):
        self.dest.mkdir(parents=True)
        (self.dest / "minimal-attack.json").write_bytes(b"other")
        opener = Opener(DATA)
        with self.assertRaisesRegex(fetch.FetchError, "divergente"):
            fetch.fetch_all(self.pins, self.frameworks, opener)
        self.assertEqual(opener.calls, [])
        self.assertEqual((self.dest / "minimal-attack.json").read_bytes(), b"other")

    def test_default_opener_refuses_plain_http(self):
        with self.assertRaises(fetch.FetchError):
            fetch.default_opener("http://example.invalid/x.json")


if __name__ == "__main__":
    unittest.main()
