#!/usr/bin/env python3
"""Template padrão dos scripts de pendência (`~/.pendencia-<slug>.sh`).

Só biblioteca padrão. O script da sessão é fino: declara título, sessão e tarefas, e chama `main`.
A saída é de CLI de verdade (banner, steps numerados, comando destacado, status colorido, resumo),
temporária: o script é apagado depois do "pronto". Cor só com TTY e sem `NO_COLOR`; o log é sempre puro.

Exemplo de script (primeira linha do arquivo: `#!/usr/bin/env python3`):

    import sys, os
    sys.path.insert(0, os.path.expanduser("~/.local/share/ai-workspace/harness"))
    from pendencia import Pending

    p = Pending("Assunto da sessão", "assunto-20261202")
    p.task("deploy_check", "lê o que vai mudar no NAS", ["python3", "hosts/nas/deploy.py", "--check"], cwd="~/Repos/redemoinho")
    p.task("kuma", "copia o token (pede senha)", ["ssh", "-t", "nas", "sudo install ..."], admin=True)
    p.decision("modo", "Aplicar agora ou depois?", ["agora", "depois"])
    p.main()

Uso: sem argumento lista; `<tarefa>` roda uma; `todas` roda na ordem; `decisoes` lista; `responder` grava.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

LOG = Path.home() / ".pendencia.log"
DECISOES = Path.home() / ".pendencia.decisoes"


def _color_on() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


class _Style:
    def __init__(self, on: bool):
        self.on = on

    def _w(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.on else text

    bold = lambda self, t: self._w("1", t)  # noqa: E731
    dim = lambda self, t: self._w("2", t)  # noqa: E731
    cmd = lambda self, t: self._w("36", t)  # noqa: E731  ciano: comando que a pessoa vai rodar
    ok = lambda self, t: self._w("32", t)  # noqa: E731
    warn = lambda self, t: self._w("33", t)  # noqa: E731
    err = lambda self, t: self._w("31", t)  # noqa: E731


@dataclass
class Task:
    name: str
    description: str
    argv: list[str]
    cwd: str | None = None
    admin: bool = False
    tolerate_failure: bool = False


@dataclass
class Decision:
    key: str
    question: str
    options: list[str] = field(default_factory=list)


class Pending:
    def __init__(self, title: str, session: str):
        self.title, self.session = title, session
        self.tasks: list[Task] = []
        self.decisions: list[Decision] = []
        self.s = _Style(_color_on())

    def task(self, name, description, argv, cwd=None, admin=False, tolerate_failure=False):
        self.tasks.append(Task(name, description, list(argv), cwd, admin, tolerate_failure))

    def decision(self, key, question, options=()):
        self.decisions.append(Decision(key, question, list(options)))

    # -- saída -----------------------------------------------------------------------------
    def _log(self, level: str, task: str, message: str, code: int) -> None:
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"{ts} {level} {self.session} {task} {message} exit={code}\n")

    def _banner(self) -> None:
        s = self.s
        line = "─" * 60
        print(s.bold(f"╭{line}"))
        print(s.bold(f"│ PENDÊNCIA  {self.title}"))
        print(s.dim(f"│ sessão: {self.session}   log: {LOG}"))
        print(s.bold(f"╰{line}"))

    def show_list(self) -> int:
        s = self.s
        self._banner()
        print(s.bold("\nTarefas") + s.dim("  (<este-script> <tarefa> | todas)"))
        for i, t in enumerate(self.tasks, 1):
            flag = s.warn(" [admin]") if t.admin else ""
            print(f"  {s.dim(str(i) + '.')} {s.bold(t.name)}{flag}\n     {t.description}")
            print(f"     {s.dim('$')} {s.cmd(shlex.join(t.argv))}")
        if self.decisions:
            print(s.bold("\nDecisões") + s.dim("  (decisoes | responder)"))
            for d in self.decisions:
                print(f"  • {d.key}: {d.question}")
        print()
        return 0

    def run_task(self, t: Tarefa, step: str = "") -> int:
        s = self.s
        print(s.bold(f"\n▶ {step}{t.name}") + s.dim(f"  {t.description}"))
        if t.admin:
            print(s.warn("  ! comando privilegiado: confira antes; pode pedir senha"))
        print(f"  {s.dim('$')} {s.cmd(shlex.join(t.argv))}")
        t0 = time.monotonic()
        try:
            code = subprocess.call(t.argv, cwd=os.path.expanduser(t.cwd) if t.cwd else None)
        except FileNotFoundError as e:
            print(s.err(f"  {e}"))
            code = 127
        dt = time.monotonic() - t0
        if code == 0:
            print(s.ok(f"✔ {t.name} ok") + s.dim(f"  ({dt:.1f}s)"))
            self._log("info", t.name, "ok", 0)
        else:
            print(s.err(f"✘ {t.name} falhou") + s.dim(f"  exit={code} ({dt:.1f}s)"))
            self._log("error", t.name, "falhou", code)
        return code

    def run_all(self) -> int:
        self._banner()
        res: dict[str, int] = {}
        for i, t in enumerate(self.tasks, 1):
            res[t.name] = self.run_task(t, f"[{i}/{len(self.tasks)}] ")
            if res[t.name] and not t.tolerate_failure:
                break
        self._summary(res)
        return 1 if any(res.values()) else 0

    def _summary(self, res: dict[str, int]) -> None:
        s = self.s
        print(s.bold("\nResumo"))
        for name, code in res.items():
            print(f"  {s.ok('✔') if code == 0 else s.err('✘')} {name}")
        pend = [t.name for t in self.tasks if t.name not in res]
        for name in pend:
            print(f"  {s.dim('·')} {name} {s.dim('(não rodou)')}")
        print(s.dim(f"\nDiga \"pronto\" à sessão: ela lê {LOG} e valida.\n"))

    def list_decisions(self) -> int:
        for d in self.decisions:
            print(f"{d.key}: {d.question}" + (f"  [{'/'.join(d.options)}]" if d.options else ""))
        return 0

    def answer(self) -> int:
        for d in self.decisions:
            op = f" [{'/'.join(d.options)}]" if d.options else ""
            val = input(f"{self.s.bold(d.key)}: {d.question}{op} ").strip()
            if val:
                with DECISOES.open("a", encoding="utf-8") as fh:
                    fh.write(f"{self.session} {d.key}={val}\n")
        return 0

    def main(self, argv: list[str] | None = None) -> None:
        args = sys.argv[1:] if argv is None else argv
        alvo = args[0] if args else ""
        by = {t.name: t for t in self.tasks}
        if alvo == "":
            code = self.show_list()
        elif alvo == "todas":
            code = self.run_all()
        elif alvo == "decisoes":
            code = self.list_decisions()
        elif alvo == "responder":
            code = self.answer()
        elif alvo in by:
            code = self.run_task(by[alvo])
        else:
            print(self.s.err(f"alvo desconhecido: {alvo}"), file=sys.stderr)
            code = 2
        sys.exit(code)
