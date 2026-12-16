"""Lista de revogação da CA do Redemoinho (`revoked.txt`).

Arquivo ilegível ou série inválida falha fechado: a API recusa o aparelho em
vez de aceitar por ausência de prova. O arquivo é relido quando `mtime` ou
tamanho mudam, sem restart.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

REVOKED_RE = re.compile(r"^[0-9A-Fa-f]+$")


class RevocationError(Exception):
    """Lista de revogação ilegível: a API recusa em vez de aceitar."""


class Revocations:
    """`revoked.txt` da CA do Redemoinho, relido quando `mtime`/tamanho mudam."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._stamp: tuple[int, int] | None = None
        self._serials: set[int] = set()
        self._lock = threading.Lock()

    def serials(self) -> set[int]:
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return set()
        except OSError as exc:
            raise RevocationError(f"não consegui ler {self.path}: {exc.strerror}") from exc
        stamp = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if stamp == self._stamp:
                return self._serials
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except OSError as exc:
                raise RevocationError(f"não consegui ler {self.path}: {exc.strerror}") from exc
            serials: set[int] = set()
            for line in lines:
                value = line.strip()
                if not value or value.startswith("#"):
                    continue
                if not REVOKED_RE.match(value):
                    raise RevocationError(f"série inválida em {self.path}: {value!r}")
                serials.add(int(value, 16))
            self._stamp = stamp
            self._serials = serials
            return serials

    def is_revoked(self, serial: int) -> bool:
        return serial in self.serials()
