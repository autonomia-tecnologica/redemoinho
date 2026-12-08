"""Fuzzer do validador de SVG, rodado pelo `make -C apps/brand-generator check`.

O fuzzer de verdade fica em `fuzz/fuzz_svg.py`; aqui só o contrato curto para o
CI: semente fixa, N pequeno, falha fechada e resultado reprodutível.
"""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CODE = HERE.parents[2] / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(HERE / "fuzz"))

from desktop import make_icon_theme as mi  # noqa: E402
import fuzz_svg  # noqa: E402


class SvgFuzzerTests(unittest.TestCase):
    def test_hostile_tokens_are_rejected(self):
        for payload in fuzz_svg.HOSTILE:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    mi.check_vector(payload, "fuzz")

    def test_fuzzer_runs_n_iterations_and_fails_closed(self):
        result = fuzz_svg.run(iterations=120, seed=194)
        self.assertEqual(result.iterations, 120)
        self.assertEqual(result.accepted + result.rejected, 120)
        self.assertGreater(result.accepted, 0)
        self.assertGreater(result.rejected, 0)

    def test_fuzzer_is_deterministic(self):
        first = fuzz_svg.run(iterations=90, seed=194)
        second = fuzz_svg.run(iterations=90, seed=194)
        self.assertEqual(first, second)

    def test_fuzzer_accepts_another_seed(self):
        result = fuzz_svg.run(iterations=60, seed=7)
        self.assertEqual(result.accepted + result.rejected, 60)

    def test_missing_corpus_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(fuzz_svg.FuzzFailure):
                fuzz_svg.run(iterations=1, corpus_dir=pathlib.Path(tmp))


if __name__ == "__main__":
    unittest.main()
