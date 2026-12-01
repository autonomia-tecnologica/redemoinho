"""Runners de comando do deploy: local (desktop) e remoto (NAS por ssh)."""

from __future__ import annotations

import shlex
import subprocess
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: bytes = b""
    stderr: bytes = b""

    @property
    def text(self) -> str:
        return self.stdout.decode("utf-8", "replace")

    @property
    def err(self) -> str:
        return self.stderr.decode("utf-8", "replace")

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class LocalRunner:
    """Executa no desktop (git local, leitura das fontes)."""

    def run(
        self,
        argv: Sequence[str],
        *,
        stdin: bytes | None = None,
        root: bool = False,
        tty: bool = False,
        interactive: bool = False,
    ) -> Result:
        if root or tty:  # o runner local nunca eleva privilegio
            return Result(126, b"", b"local runner nao eleva privilegio")
        proc = subprocess.run(
            [str(a) for a in argv], input=stdin, capture_output=True, check=False
        )
        return Result(proc.returncode, proc.stdout, proc.stderr)


class SshRunner:
    """Executa no NAS por `ssh`; `root` vira `sudo -n` e `tty` vira `-t`."""

    def __init__(self, host: str, *, connect_timeout: int = 10) -> None:
        self.host = host
        self.connect_timeout = connect_timeout

    def run(
        self,
        argv: Sequence[str],
        *,
        stdin: bytes | None = None,
        root: bool = False,
        tty: bool = False,
        interactive: bool = False,
    ) -> Result:
        remote = [str(a) for a in argv]
        if root:
            remote = (["sudo"] if tty else ["sudo", "-n"]) + remote
        command = ["ssh", "-o", "BatchMode=yes"]
        command += ["-o", f"ConnectTimeout={self.connect_timeout}"]
        if tty:
            command.append("-t")
        command += [self.host, shlex.join(remote)]
        if interactive or tty:
            # `sudo -v` precisa do terminal: o prompt e a senha passam direto, sem captura.
            proc = subprocess.run(command, check=False)
            return Result(proc.returncode)
        proc = subprocess.run(command, input=stdin, capture_output=True, check=False)
        return Result(proc.returncode, proc.stdout, proc.stderr)
