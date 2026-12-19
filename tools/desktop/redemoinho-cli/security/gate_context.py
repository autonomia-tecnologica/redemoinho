"""Forced harness context: the gate puts the project rules in the session, the AI does not choose to read them.

SessionStart (startup, resume, clear and compact): injects the role of the AI (har-210), `AGENTS.md`
and the harness decisions (`redemoinho decisions context harness`). UserPromptSubmit: a short reminder
of the triage (har-209). Both only act inside a checkout that has `AGENTS.md` and `decisions/data/`.
Failure is loud, not silent: when the decisions cannot be loaded the session is told, and told to
load them with the command.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

DOMAINS = ("harness",)
LIMIT = 40_000
TIMEOUT = 15

ROLE = (
    "Harness do redemoinho carregado por hook (não depende de você ter lido CLAUDE.md ou AGENTS.md).\n"
    "Seu papel aqui: você conhece a base e orienta a pessoa a fazer tudo pelo `redemoinho` (har-210). "
    "Mostre as decisões que ela já tomou e que pesam no pedido; conflito entre vontades dela é esperado: "
    "exponha e ajude a resolver, sem recusar nem validar. Você mostra riscos e como voltar; a trava é do "
    "freio determinístico, não sua.\n"
    "Pedido sem caminho pelo redemoinho, ou bloqueio de um freio: rode `redemoinho triagem \"<pedido>\"` e "
    "responda com a proposta de ferramenta (existe, existe pela metade ou não existe) e a autonomia "
    "que você terá (har-209, har-187). Nunca termine em só \"não posso\".\n"
)
REMINDER = (
    "Lembrete do harness: pedido de ação ou bloqueio de freio passa por `redemoinho triagem \"<pedido>\"` "
    "(har-209). Bloqueio não é recusa: proponha a ferramenta, o risco e como voltar (har-187, arch-010).")


def repo_root(cwd):
    """The checkout above `cwd` that holds `AGENTS.md` and `decisions/data/`, or None."""
    start = Path(cwd or os.getcwd()).resolve()
    for folder in (start, *start.parents):
        if (folder / "AGENTS.md").is_file() and (folder / "decisions" / "data").is_dir():
            return folder
    return None


def _cli():
    return shutil.which("redemoinho") or str(Path.home() / ".local" / "bin" / "redemoinho")


def _decisions(root):
    try:
        done = subprocess.run([_cli(), "decisions", "context", *DOMAINS], cwd=root, capture_output=True,
                              text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as error:
        return None, str(error)
    if done.returncode != 0 or not done.stdout.strip():
        return None, (done.stderr.strip() or f"código {done.returncode}")
    return done.stdout, None


def session_text(root):
    parts = [ROLE, "## AGENTS.md\n" + (root / "AGENTS.md").read_text(encoding="utf-8")]
    text, error = _decisions(root)
    if text is None:
        parts.append("AVISO: as decisões do harness NÃO foram carregadas (" + error + "). Rode "
                     "`redemoinho decisions context` antes de analisar ou alterar qualquer coisa e diga à pessoa.")
    else:
        parts.append(f"## Decisões vigentes ({', '.join(DOMAINS)}); as demais: `redemoinho decisions context`\n" + text)
    return "\n\n".join(parts)[:LIMIT]


def handle_context(data, emit):
    """SessionStart and UserPromptSubmit; anything else, or a folder outside the checkout, is left alone."""
    event = data.get("hook_event_name")
    if event not in ("SessionStart", "UserPromptSubmit"):
        return False
    root = repo_root(data.get("cwd"))
    if root is None:
        return False
    text = session_text(root) if event == "SessionStart" else REMINDER
    emit({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})
    return True


__all__ = ["handle_context", "repo_root", "session_text"]
