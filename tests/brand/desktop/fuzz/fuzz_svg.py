#!/usr/bin/env python3
"""Fuzzer determinístico do validador de SVG do tema de ícones.

Lê o corpus pequeno em `corpus/` e muta com semente fixa. O contrato é falhar
fechado: todo token hostil injetado precisa ser recusado, e exceção que não seja
`ValueError` conta como crash. Rodar:

    python3 tests/brand/desktop/fuzz/fuzz_svg.py --iterations 1000 --seed 194

A saída é resumida e reprodutível: mesmo corpus, semente e N dão o mesmo
resultado. Nada é escrito em disco.
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import random
import sys
from dataclasses import dataclass

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CODE = ROOT / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))

from desktop import make_icon_theme as mi  # noqa: E402

CORPUS = HERE / "corpus"
DEFAULT_SEED = 194
DEFAULT_ITERATIONS = 300
HOSTILE = (
    "<script>alert(1)</script>",
    '<rect onload="alert(1)"/>',
    '<use href="https://example.invalid/x.svg"/>',
    '<use href="//example.invalid/x.svg"/>',
    '<use href="file:///etc/passwd"/>',
    '<image href="x.png"/>',
    '<use href="data:image/png;base64,AAAA"/>',
    '<style>@import url("https://example.invalid/x.css");</style>',
    "<style>div{background:url(https://example.invalid/x.png)}</style>",
    '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>',
    '<?xml-stylesheet href="https://example.invalid/x.css"?>',
    '<foreignObject width="1" height="1"/>',
    '<a href="https://example.invalid">x</a>',
    "<style>div{width:expression(alert(1))}</style>",
)


class FuzzFailure(Exception):
    """Crash ou quebra do contrato de falha fechada."""


@dataclass(frozen=True)
class Result:
    iterations: int
    accepted: int
    rejected: int
    digest: str

    def summary(self) -> str:
        return (
            f"{self.iterations} iterações, {self.accepted} aceitas, "
            f"{self.rejected} recusadas, resultado {self.digest}"
        )


def load_corpus(directory: pathlib.Path = CORPUS) -> list[str]:
    files = sorted(pathlib.Path(directory).glob("*.svg"))
    if not files:
        raise FuzzFailure(f"corpus vazio em {directory}")
    texts = []
    for path in files:
        try:
            texts.append(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            raise FuzzFailure(f"corpus ilegível: {path.name}: {exc}") from exc
    return texts


def classify(text: str) -> str:
    """Único resultado esperado além do aceite é `ValueError` (recusa)."""
    try:
        mi.check_vector(text, "fuzz")
    except ValueError:
        return "rejected"
    return "accepted"


def _random_text(rng: random.Random) -> str:
    return rng.randbytes(rng.randrange(0, 513)).decode("latin-1")


def _case(base: str, corpus: list[str], rng: random.Random) -> tuple[str, bool]:
    """Devolve o texto e se ele precisa ser recusado."""
    kind = rng.randrange(5)
    if kind == 0:
        token = rng.choice(HOSTILE)
        position = rng.randrange(len(base) + 1)
        return base[:position] + token + base[position:], True
    if kind == 1:
        return _random_text(rng), False
    if kind == 2:
        return base[: rng.randrange(len(base) + 1)], False
    if kind == 3:
        start = rng.randrange(len(base) + 1)
        return base[:start] + rng.choice(corpus) + base[start:], False
    position = rng.randrange(len(base) + 1)
    replacement = rng.choice('<>"/=;:#&aA0 \t\n')
    return base[:position] + replacement + base[position + 1:], False


def run(iterations: int = DEFAULT_ITERATIONS, seed: int = DEFAULT_SEED,
        corpus_dir: pathlib.Path = CORPUS) -> Result:
    if iterations < 0:
        raise FuzzFailure("iterations não pode ser negativo")
    corpus = load_corpus(corpus_dir)
    for payload in HOSTILE:
        try:
            verdict = classify(payload)
        except Exception as exc:  # noqa: BLE001 - qualquer outra exceção é crash
            raise FuzzFailure(f"partida: crash {type(exc).__name__}: {exc}") from exc
        if verdict != "rejected":
            raise FuzzFailure("token hostil aceito na partida: o validador não recusa")
    rng = random.Random(seed)
    accepted = rejected = 0
    digest = hashlib.sha256()
    for index in range(iterations):
        text, must_reject = _case(rng.choice(corpus), corpus, rng)
        try:
            verdict = classify(text)
            again = classify(text)
        except Exception as exc:  # noqa: BLE001 - qualquer outra exceção é crash
            raise FuzzFailure(f"caso {index}: crash {type(exc).__name__}: {exc}") from exc
        if verdict != again:
            raise FuzzFailure(f"caso {index}: veredito instável")
        if must_reject and verdict != "rejected":
            raise FuzzFailure(f"caso {index}: hostil aceito, falhou fechado")
        if verdict == "accepted":
            accepted += 1
            digest.update(b"a")
        else:
            rejected += 1
            digest.update(b"r")
    return Result(iterations, accepted, rejected, digest.hexdigest()[:16])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fuzzer do validador de SVG.")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--corpus", type=pathlib.Path, default=CORPUS)
    args = parser.parse_args(argv)
    try:
        result = run(args.iterations, args.seed, args.corpus)
    except FuzzFailure as exc:
        print(f"fuzz: falhou: {exc}", file=sys.stderr)
        return 1
    print(f"fuzz: ok, {result.summary()} (seed {args.seed})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
