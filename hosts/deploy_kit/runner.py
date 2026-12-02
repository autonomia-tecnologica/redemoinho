"""Runners (transportes) do deploy: local e remoto por `ssh`.

O manifesto declara o transporte (`transport: local|ssh`); nenhum comando vem
dele. O runner so executa argv que o motor monta.
"""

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
    """Executa na propria maquina (fonte local, sem ssh).

    `allow_root` liga `sudo -n` para escrita de sistema; nunca pede senha. O
    default continua recusando elevacao, como o runner antigo do NAS.
    """

    def __init__(self, *, allow_root: bool = False) -> None:
        self.allow_root = allow_root

    def run(
        self,
        argv: Sequence[str],
        *,
        stdin: bytes | None = None,
        root: bool = False,
        tty: bool = False,
        interactive: bool = False,
    ) -> Result:
        if tty or interactive:  # runner local nao abre terminal
            return Result(126, b"", b"local runner nao abre terminal")
        command = [str(a) for a in argv]
        if root:
            if not self.allow_root:
                return Result(126, b"", b"local runner nao eleva privilegio")
            command = ["sudo", "-n"] + command
        proc = subprocess.run(command, input=stdin, capture_output=True, check=False)
        return Result(proc.returncode, proc.stdout, proc.stderr)


class SshRunner:
    """Executa no host por `ssh`; `root` vira `sudo -n` e `tty` vira `-t`."""

    def __init__(
        self, host: str, *, connect_timeout: int = 10, identity: str | None = None
    ) -> None:
        self.host = host
        self.connect_timeout = connect_timeout
        self.identity = identity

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
        if self.identity:
            command += ["-i", self.identity, "-o", "IdentitiesOnly=yes"]
        if tty:
            command.append("-t")
        command += [self.host, shlex.join(remote)]
        if interactive or tty:
            # `sudo -v` precisa do terminal: o prompt e a senha passam direto, sem captura.
            proc = subprocess.run(command, check=False)
            return Result(proc.returncode)
        proc = subprocess.run(command, input=stdin, capture_output=True, check=False)
        return Result(proc.returncode, proc.stdout, proc.stderr)


def transport_for(manifest) -> LocalRunner | SshRunner:
    """Runner do manifesto; `transport: local` nao fala com outra maquina."""
    if manifest.transport == "local":
        return LocalRunner(allow_root=True)
    return SshRunner(manifest.ssh)
