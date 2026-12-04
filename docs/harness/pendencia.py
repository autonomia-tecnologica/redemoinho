#!/usr/bin/env python3
"""Template padrão dos scripts de pendência (`pending/pendencia-<slug>.sh` na raiz do checkout).

Só biblioteca padrão. O script da sessão é fino: declara título, sessão, resumo, o que já foi feito,
decisões e comandos, e chama `main`. A pessoa abre tudo com `redemoinho pending` (a tela lê o
estado com `--json`, que não roda nada); o script sozinho também funciona como CLI. Cor só com TTY e
sem `NO_COLOR`; o log é sempre puro.

A pasta `pending/` (gitignorada, modo 0700) guarda o script, o log (`pendencia.log`) e as decisões
(`pendencia.decisoes`), nunca `/tmp`, que é público. O invólucro passa a pasta do script em
`PENDING_DIR`; sem ela, o script recusa. Log e decisões nascem com modo 0600.

Exemplo de script (`pending/pendencia-assunto-20261202.sh`, modo 0600):

    #!/usr/bin/env bash
    export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)
    exec python3 - "$@" <<'PY'
    import os, sys
    sys.path.insert(0, os.path.expanduser("~/.local/share/ai-workspace/harness"))
    from pendencia import Pending

    p = Pending("Assunto da sessão", "assunto-20261202")
    p.summary("Uma ou duas frases do que a conversa decidiu.")
    p.done("o que a sessão já fez", ref="abc1234")
    p.decision("revisao", "O scan está limpo?", ["revisei, pode seguir", "parar"],
               recommended="revisei, pode seguir", risk="seguranca",
               consequence="Sem revisar, um segredo pode entrar no histórico.")
    p.task("check", "lê o que vai mudar", ["python3", "deploy.py", "--check"], cwd="~/Repos/redemoinho",
           label="Confere o que o deploy muda")
    p.task("aplica", "aplica (pede senha)", ["sudo", "cp", "a", "/etc/a"], admin=True,
           needs="revisao=revisei, pode seguir")
    p.task("apaga", "apaga o original (irreversível)", ["rm", "-r", "/caminho/original"],
           danger=True, needs="revisao=revisei, pode seguir")
    p.main()
    PY

Uso: sem argumento lista; `<tarefa>` roda uma; `todas` roda na ordem; `decisoes` lista; `responder`
pergunta e grava (ou `responder <key> <valor>` grava direto); `--json` imprime o estado e não roda nada.
`label` é o nome que a pessoa lê na tela (curto, com verbo no começo: "Cria repositório de extras no NAS");
o `name` é o id estável do log e do comando e nunca aparece sozinho na tela. Sucesso grava no log só `ok`; falha grava a linha `error` com `saida=<arquivo>` e a saída inteira da
tarefa em `pending/saida-<sessão>-<tarefa>.txt` (0600), para a sessão ler sem a pessoa colar nada.
Tarefa de perigo (`danger=True`) só roda depois de a pessoa digitar `confirmar` (a tela pede no popup
e passa `PENDENCIA_CONFIRMADA=<tarefa>`; pelo terminal, o script pergunta); `todas` não a roda.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path



def _pending_dir() -> Path | None:
    """A pasta do script (`PENDING_DIR`, caminho absoluto), onde ficam log e decisões."""
    raw = os.environ.get("PENDING_DIR", "")
    return Path(raw) if raw and os.path.isabs(raw) else None


_DIR = _pending_dir()
# Sem PENDING_DIR (invólucro antigo) os caminhos ficam vazios e main() recusa: nunca /tmp.
LOG = _DIR / "pendencia.log" if _DIR else Path()
DECISOES = _DIR / "pendencia.decisoes" if _DIR else Path()
SCHEMA = 1
RISKS = ("normal", "seguranca")
_ELEVATION = {"sudo", "doas", "pkexec", "run0", "su"}
CONFIRM_WORD = "confirmar"
CONFIRMED_ENV = "PENDENCIA_CONFIRMADA"  # a tela grava o nome da tarefa depois do popup de perigo
# Escapes de terminal (cor, cursor, título) que não servem num arquivo de texto.
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")


def _color_on() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _keyboard():
    """Teclado para a tarefa: o invólucro bash entrega o script pelo stdin (heredoc), então a tarefa
    que lê do teclado recebe o terminal (`/dev/tty`); sem terminal, herda o stdin. None = herda."""
    if sys.stdin.isatty():
        return None
    try:
        return open("/dev/tty", "rb")
    except OSError:
        return None


def _read_line(prompt: str) -> str:
    """Uma linha digitada no terminal (o stdin do script é o heredoc); sem terminal, vazio."""
    if sys.stdin.isatty():
        try:
            return input(prompt)
        except EOFError:
            return ""
    try:
        with open("/dev/tty", "r+", encoding="utf-8") as tty:
            tty.write(prompt)
            tty.flush()
            return tty.readline()
    except OSError:
        return ""


def _clean_output(raw: str) -> str:
    """Texto puro da saída de uma tarefa: sem o cabeçalho/rodapé do `script`, sem cor e, em linha que
    foi reescrita com retorno de carro (barra de progresso), só a última versão."""
    lines = [ln for ln in raw.replace("\r\n", "\n").split("\n")
             if not ln.startswith(("Script started on ", "Script done on "))]
    text = _ANSI.sub("", "\n".join(lines))
    return "\n".join(ln.rsplit("\r", 1)[-1] for ln in text.split("\n")).strip("\n")


def _append(path: Path, line: str) -> None:
    """Anexa uma linha; o arquivo nasce só para o dono (0600)."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(line)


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
    needs: str | None = None  # "key=valor": só roda com essa resposta gravada
    danger: bool = False  # perigo (destrutiva, irreversível): só roda com `confirmar` digitado
    label: str = ""  # nome para a pessoa (verbo no começo); o `name` é o id usado no log e no comando


@dataclass
class Decision:
    key: str
    question: str
    options: list[str] = field(default_factory=list)
    recommended: str | None = None
    risk: str = "normal"
    consequence: str = ""
    after: list[str] = field(default_factory=list)  # tarefas que precisam de resultado ok antes


@dataclass
class Done:
    text: str
    ref: str = ""


class Pending:
    def __init__(self, title: str, session: str):
        self.title, self.session = title, session
        self.summaries: list[str] = []
        self.done_items: list[Done] = []
        self.tasks: list[Task] = []
        self.decisions: list[Decision] = []
        self.s = _Style(_color_on())

    # -- declaração ------------------------------------------------------------------------
    def summary(self, text):
        self.summaries.append(str(text).strip())

    def done(self, text, ref=""):
        self.done_items.append(Done(str(text), str(ref or "")))

    def task(self, name, description, argv, cwd=None, admin=False, tolerate_failure=False,
             needs=None, manual=False, danger=False, label=None):
        # manual=True é o apelido antigo de danger=True: antes só mostrava, agora roda com confirmação.
        if needs is not None and "=" not in needs:
            raise ValueError(f"needs deve ser 'key=valor': {needs!r}")
        self.tasks.append(Task(name, description, list(argv), cwd, admin, tolerate_failure,
                               needs, bool(danger or manual), str(label or "").strip()))

    def decision(self, key, question, options=(), recommended=None, risk="normal", consequence="",
                 *, recomendada=None, risco=None, consequencia=None, after=()):
        # Os nomes em pt-BR (recomendada, risco, consequencia) são apelidos aceitos.
        # after: nomes de tarefas que precisam ter resultado ok no log antes da decisão valer.
        recommended = recomendada if recomendada is not None else recommended
        risk = risco if risco is not None else risk
        consequence = consequencia if consequencia is not None else consequence
        if risk not in RISKS:
            raise ValueError(f"risk deve ser um de {RISKS}: {risk!r}")
        options = list(options)
        if recommended is not None and options and recommended not in options:
            raise ValueError(f"recomendada {recommended!r} não está nas opções de {key}")
        if isinstance(after, str):
            raise ValueError(f"after é uma lista de nomes de tarefas, não um texto: {key}")
        after = [str(name) for name in after]
        if len(set(after)) != len(after):
            raise ValueError(f"after repete tarefa em {key}: {after}")
        self.decisions.append(Decision(key, question, options, recommended, risk, consequence, after))

    # -- estado (log e decisões) -----------------------------------------------------------
    def _raw_answers(self) -> dict[str, tuple[str, str | None]]:
        """Última linha de cada key desta sessão: (valor, timestamp; None em linha sem timestamp)."""
        found: dict[str, tuple[str, str | None]] = {}
        if not DECISOES.is_file():
            return found
        for line in DECISOES.read_text(encoding="utf-8", errors="replace").splitlines():
            session, _, rest = line.partition(" ")
            if session != self.session or "=" not in rest:
                continue
            rest, _, ts = rest.partition("\t")
            key, _, value = rest.partition("=")
            found[key] = (value, ts or None)
        return found

    @staticmethod
    def _waiting(d: Decision, results: dict[str, dict]) -> list[str]:
        """Tarefas de `after` sem resultado ok no log: a decisão fica travada enquanto houver."""
        return [name for name in d.after if not results.get(name, {}).get("ok")]

    @staticmethod
    def _valid(d: Decision, ts: str | None, results: dict[str, dict]) -> bool:
        """Sem `after`, qualquer resposta vale. Com `after`, só vale a gravada depois (timestamp
        estrito) do último resultado ok de cada tarefa; resposta sem timestamp não vale."""
        if not d.after:
            return True
        if Pending._waiting(d, results) or ts is None:
            return False
        return all(ts > results[name]["at"] for name in d.after)

    def answers(self) -> dict[str, str]:
        """Resposta válida por key, desta sessão (a que está travada ou velha não conta)."""
        raw, results, by = self._raw_answers(), self.results(), {d.key: d for d in self.decisions}
        return {key: value for key, (value, ts) in raw.items()
                if key not in by or self._valid(by[key], ts, results)}

    def results(self) -> dict[str, dict]:
        """Último resultado no log por tarefa, desta sessão."""
        found: dict[str, dict] = {}
        if not LOG.is_file():
            return found
        for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = line.split(" ")
            if len(parts) < 6 or parts[2] != self.session or not parts[-1].startswith("exit="):
                continue
            try:
                code = int(parts[-1][5:])
            except ValueError:
                continue
            found[parts[3]] = {"at": parts[0], "exit": code, "ok": code == 0}
        return found

    @staticmethod
    def _label(t: Task) -> str:
        """Nome para a pessoa; sem `label`, o próprio id da tarefa."""
        return t.label or t.name

    def _labels(self, names: list[str]) -> list[str]:
        by = {t.name: self._label(t) for t in self.tasks}
        return [by.get(n, n) for n in names]

    @staticmethod
    def _is_admin(t: Task) -> bool:
        """admin=True, ou um programa de elevação no comando (a sessão pode esquecer a marca)."""
        words = set(re.split(r"[\s;&|()'\"]+", " ".join(t.argv)))
        return t.admin or bool(words & _ELEVATION)

    def _blocked(self, t: Task, answers: dict[str, str]) -> bool:
        if not t.needs:
            return False
        key, _, value = t.needs.partition("=")
        return answers.get(key) != value

    def ordered_decisions(self) -> list[Decision]:
        """Risco de segurança primeiro; o resto na ordem em que foi declarado."""
        return sorted(self.decisions, key=lambda d: d.risk != "seguranca")

    def state(self) -> dict:
        answers, results = self.answers(), self.results()
        return {
            "schema": SCHEMA,
            "title": self.title,
            "session": self.session,
            "summary": "\n\n".join(self.summaries),
            "done": [{"text": d.text, "ref": d.ref} for d in self.done_items],
            "decisions": [
                {"key": d.key, "question": d.question, "options": d.options,
                 "recommended": d.recommended, "risk": d.risk, "consequence": d.consequence,
                 "answer": answers.get(d.key), "after": d.after,
                 "waiting": self._waiting(d, results), "locked": bool(self._waiting(d, results)),
                 "waiting_labels": self._labels(self._waiting(d, results))}
                for d in self.decisions
            ],
            "tasks": [
                {"name": t.name, "label": self._label(t), "description": t.description, "argv": t.argv,
                 "command": shlex.join(t.argv), "cwd": t.cwd, "admin": self._is_admin(t),
                 "tolerate_failure": t.tolerate_failure, "needs": t.needs, "danger": t.danger,
                 "manual": t.danger,  # compatível: a tela antiga recusa rodar
                 "blocked": self._blocked(t, answers), "result": results.get(t.name)}
                for t in self.tasks
            ],
            "log": str(LOG),
            "decisions_file": str(DECISOES),
        }

    # -- saída -----------------------------------------------------------------------------
    def _output_file(self, task: str) -> Path:
        return LOG.parent / f"saida-{self.session}-{task}.txt"

    def _call(self, t: Task, keyboard) -> tuple[int, str | None]:
        """Roda a tarefa com a saída ao vivo no terminal e devolve (código, saída em texto puro).
        A cópia vem de um pty (`script`), então cor, barra de progresso e pedido de senha continuam
        como sempre; sem `script`, a saída não é copiada (None)."""
        cwd = os.path.expanduser(t.cwd) if t.cwd else None
        if shutil.which("script") is None:
            return subprocess.call(t.argv, cwd=cwd, stdin=keyboard), None
        fd, tmp = tempfile.mkstemp(prefix=".saida-", suffix=".tmp", dir=LOG.parent)  # 0600
        os.close(fd)
        try:
            code = subprocess.call(["script", "-qfe", "-c", shlex.join(t.argv), tmp], cwd=cwd,
                                   stdin=keyboard)
            # bytes, não read_text: o modo texto troca o `\r` solto por `\n` e a limpeza perderia a barra de progresso
            return code, _clean_output(Path(tmp).read_bytes().decode("utf-8", errors="replace"))
        finally:
            os.unlink(tmp)

    def _keep_output(self, task: str, text: str | None) -> str:
        """Falha: guarda a saída inteira ao lado do log (0600) e devolve a marca para a linha do log."""
        if text is None:
            return ""
        path = self._output_file(task)
        path.unlink(missing_ok=True)  # o arquivo nasce 0600 mesmo se havia um antigo mais aberto
        _append(path, (text or "(a tarefa não escreveu nada)") + "\n")
        return f" saida={path.name}"

    def _log(self, level: str, task: str, message: str, code: int) -> None:
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        _append(LOG, f"{ts} {level} {self.session} {task} {message} exit={code}\n")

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
        print(s.dim("\nMais fácil: redemoinho pending"))
        if self.summaries:
            print(s.bold("\nResumo"))
            for text in self.summaries:
                print(f"  {text}")
        if self.done_items:
            print(s.bold("\nJá feito"))
            for d in self.done_items:
                print(f"  {s.ok('✔')} {d.text}" + (s.dim(f"  ({d.ref})") if d.ref else ""))
        answers, results = self.answers(), self.results()
        if self.decisions:
            print(s.bold("\nDecisões") + s.dim("  (decisoes | responder)"))
            for d in self.ordered_decisions():
                tag = s.err(" [SEGURANÇA]") if d.risk == "seguranca" else ""
                print(f"  • {s.bold(d.key)}{tag}: {d.question}")
                if d.consequence:
                    print(f"    {s.dim(d.consequence)}")
                if d.recommended:
                    print(f"    recomendada: {d.recommended}")
                waiting = self._waiting(d, results)
                if waiting:
                    print(f"    {s.warn('espera:')} {', '.join(self._labels(waiting))}")
                elif d.key in answers:
                    print(f"    {s.ok('respondida:')} {answers[d.key]}")
        print(s.bold("\nComandos") + s.dim("  (<este-script> <tarefa> | todas)"))
        for i, t in enumerate(self.tasks, 1):
            flag = s.warn(" [admin]") if self._is_admin(t) else ""
            flag += s.err(" [PERIGO]") if t.danger else ""
            shown = self._label(t)
            tag = s.dim(f"  [{t.name}]") if shown != t.name else ""
            print(f"  {s.dim(str(i) + '.')} {s.bold(shown)}{flag}{tag}\n     {t.description}")
            print(f"     {s.dim('$')} {s.cmd(shlex.join(t.argv))}")
            if self._blocked(t, answers):
                print(f"     {s.warn('espera a decisão')} {t.needs}")
        print()
        return 0

    def run_task(self, t: Task, step: str = "") -> int:
        s = self.s
        print(s.bold(f"\n▶ {step}{self._label(t)}") + s.dim(f"  {t.description}"))
        if self._blocked(t, self.answers()):
            print(s.warn(f"  ! espera a decisão {t.needs}; responda antes (responder)"))
            self._log("warn", t.name, "bloqueada", 3)
            return 3
        if t.danger and not self._confirmed(t):
            print(s.warn("  cancelada: nada rodou"))
            return 4
        if self._is_admin(t):
            print(s.warn("  ! comando privilegiado: confira antes; pode pedir senha"))
        print(f"  {s.dim('$')} {s.cmd(shlex.join(t.argv))}")
        t0 = time.monotonic()
        keyboard = _keyboard()
        output: str | None = None
        try:
            code, output = self._call(t, keyboard)
        except OSError as e:  # programa ou pasta que não existe: nada rodou
            print(s.err(f"  {e}"))
            code, output = 127, str(e)
        finally:
            if keyboard is not None:
                keyboard.close()
        dt = time.monotonic() - t0
        if code == 0:
            print(s.ok(f"✔ {self._label(t)} ok") + s.dim(f"  ({dt:.1f}s)"))
            self._output_file(t.name).unlink(missing_ok=True)  # a saída de uma falha antiga não vale mais
            self._log("info", t.name, "ok", 0)
        else:
            print(s.err(f"✘ {self._label(t)} falhou") + s.dim(f"  exit={code} ({dt:.1f}s)"))
            self._log("error", t.name, "falhou" + self._keep_output(t.name, output), code)
        return code

    def _confirmed(self, t: Task) -> bool:
        """Perigo: vale a confirmação da tela (variável com o nome da tarefa) ou `confirmar` digitado."""
        if os.environ.get(CONFIRMED_ENV) == t.name:
            return True
        s = self.s
        print(s.err("  ⚠ PERIGO: irreversível, não tem como desfazer"))
        print(f"  {s.dim('$')} {s.cmd(shlex.join(t.argv))}")
        return _read_line(f"  Digite {CONFIRM_WORD} para rodar: ").strip() == CONFIRM_WORD

    def run_all(self) -> int:
        self._banner()
        res: dict[str, int] = {}
        runnable = [t for t in self.tasks if not t.danger]
        for i, t in enumerate(runnable, 1):
            res[t.name] = self.run_task(t, f"[{i}/{len(runnable)}] ")
            if res[t.name] and not t.tolerate_failure:
                break
        self._summary(res)
        return 1 if any(res.values()) else 0

    def _summary(self, res: dict[str, int]) -> None:
        s = self.s
        print(s.bold("\nResumo"))
        for name, code in res.items():
            print(f"  {s.ok('✔') if code == 0 else s.err('✘')} {self._labels([name])[0]}")
        pend = [t for t in self.tasks if t.name not in res]
        for t in pend:
            print(f"  {s.dim('·')} {self._label(t)} {s.dim('(não rodou)')}")
        print(s.dim(f"\nDiga \"pronto\" à sessão: ela lê {LOG} e valida.\n"))

    def list_decisions(self) -> int:
        for d in self.ordered_decisions():
            tag = " [SEGURANÇA]" if d.risk == "seguranca" else ""
            print(f"{d.key}{tag}: {d.question}" + (f"  [{'/'.join(d.options)}]" if d.options else ""))
        return 0

    def record(self, key: str, value: str) -> int:
        """Grava uma resposta; com opções, só aceita uma delas."""
        by = {d.key: d for d in self.decisions}
        value = " ".join(str(value).split())
        if key not in by:
            print(self.s.err(f"decisão desconhecida: {key}"), file=sys.stderr)
            return 2
        if not value or (by[key].options and value not in by[key].options):
            print(self.s.err(f"resposta inválida para {key}: {value!r}"), file=sys.stderr)
            return 2
        waiting = self._waiting(by[key], self.results())
        if waiting:
            print(self.s.err(f"decisão {key} travada, espera: {', '.join(waiting)}"), file=sys.stderr)
            return 2
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        _append(DECISOES, f"{self.session} {key}={value}\t{ts}\n")
        return 0

    def answer(self) -> int:
        for d in self.ordered_decisions():
            op = f" [{'/'.join(d.options)}]" if d.options else ""
            val = input(f"{self.s.bold(d.key)}: {d.question}{op} ").strip()
            if val:
                self.record(d.key, val)
        return 0

    def main(self, argv: list[str] | None = None) -> None:
        args = sys.argv[1:] if argv is None else argv
        alvo = args[0] if args else ""
        if Path() in (LOG, DECISOES):
            print(self.s.err("PENDING_DIR ausente: o invólucro deve exportar a pasta do script "
                             "(export PENDING_DIR=$(cd \"$(dirname \"$0\")\" && pwd))"), file=sys.stderr)
            sys.exit(2)
        by = {t.name: t for t in self.tasks}
        bad = [f"{d.key} -> {n}" for d in self.decisions for n in d.after if n not in by]
        if bad:
            print(self.s.err("after aponta tarefa desconhecida: " + ", ".join(bad)),
                  file=sys.stderr)
            sys.exit(2)
        if alvo == "":
            code = self.show_list()
        elif alvo == "--json":
            print(json.dumps(self.state(), ensure_ascii=False))
            code = 0
        elif alvo == "todas":
            code = self.run_all()
        elif alvo == "decisoes":
            code = self.list_decisions()
        elif alvo == "responder" and len(args) >= 3:
            code = self.record(args[1], " ".join(args[2:]))
        elif alvo == "responder":
            code = self.answer()
        elif alvo in by:
            code = self.run_task(by[alvo])
        else:
            print(self.s.err(f"alvo desconhecido: {alvo}"), file=sys.stderr)
            code = 2
        sys.exit(code)
