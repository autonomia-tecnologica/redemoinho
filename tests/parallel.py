"""Roda uma pasta de testes pytest em vários processos, sem dependência além do pytest.

Uso: python tests/parallel.py <pasta> [processos]
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def collect(folder: str) -> list[str]:
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", folder],
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise SystemExit(done.stdout + done.stderr)
    return [line for line in done.stdout.splitlines() if "::" in line]


def shards(ids: list[str], count: int) -> list[list[str]]:
    """Intercala os testes: os lentos de um mesmo arquivo caem em processos diferentes."""
    return [ids[start::count] for start in range(min(count, len(ids)))]


def main(argv: list[str]) -> int:
    folder = argv[0]
    count = int(argv[1]) if len(argv) > 1 else os.cpu_count() or 1
    running = []
    for ids in shards(collect(folder), count):
        log = tempfile.TemporaryFile("w+")
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--durations=5", *ids]
        running.append((subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT), log))
    status = 0
    for process, log in running:
        code = process.wait()
        log.seek(0)
        output = log.read()
        log.close()
        print(output if code else "\n".join(output.splitlines()[-8:]))
        status = status or code
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
