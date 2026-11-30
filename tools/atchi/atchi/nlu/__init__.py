"""The `nlu` layer: a sentence becomes one proposal, and nothing else (§4).

It is a **resource, not a surface**: the WebApp and the `cli` reach it, the actor
is the person and the via is `nlu`. Inside it, the glossary's three names hold —
`nlu` is this layer, the **interpreter** is whoever works in it, and the
**vocabulary** is the dictionary it consults per language. The vocabulary is data
and lands in slice 5; the grammar, which is code and lives one module per
language, is what exists here.

What the layer answers is a **reading**: a value, a residue, a question, or a
refusal (§4, and the item's own rule — what does not resolve is residue, never a
guess). It does not write, does not decide and has no ceiling of its own.

Three doors open into it. `resolve` reads a date, a time or a number in the
active language's grammar; `canonical` names the machine word a person's word
means, however it was typed; and `propose` takes the whole of a sentence — the
action, the table, the values and the residue — through the **matcher**.

The layer has a **switch**, and it is named after the interpreter rather than
after the `agent` of §4, because two names that would touch each other do not
coexist (glossary). It is born ON, and turning it off is a subtraction: the word
leaves the tree, `propose` refuses, and nothing else changes — the tables, the
page and the `cli` keep working, which is what §5 means by the language layer
being a resource and not a surface.
"""

from __future__ import annotations

from datetime import datetime

from atchi import i18n
from atchi.core import settings
from atchi.nlu import pending
from atchi.nlu.interpreter import KINDS, resolve
from atchi.nlu.matcher import match
from atchi.nlu.normalizer import canonical
from atchi.nlu.proposal import Proposal
from atchi.nlu.reading import Intent, Question, Reading, Refused, Residue, Value

# The package's public face: these names are imported here to be reached as
# `nlu.KINDS`, `nlu.Reading`, ... and not for use in this module.
__all__ = [
    "KINDS", "Intent", "Proposal", "Question", "Reading", "Refused", "Residue", "Value",
    "canonical", "match", "resolve",
]

# The key of the switch in `app/settings.json`. Turning the interpreter off takes
# it out of the core API and the word out of the tree, and takes nothing else.
SWITCH = "interpreter"


def enabled() -> bool:
    """Whether the interpreter's function is on. Born on, for a folder that
    never chose — a folder that has no settings at all runs with it."""
    return bool(settings.get(SWITCH, True))


def propose(
    text: str,
    *,
    language: str | None = None,
    now: datetime | None = None,
    main_key: str | None = None,
    confirmed: bool = False,
) -> Proposal | Question | Intent:
    """What a sentence proposes, or the question it comes back as.

    This is the door of the **core API**, and it is the only one the surfaces
    use: the matcher below it does the reading, and the switch is checked here,
    where the API begins. A sentence outside the catalogue raises `Refused` with
    the reason's `i18n` key — the surface answers in the active language without
    owning the words.

    **O JEV LÊ PRIMEIRO** (TASK-180, invertido a pedido da pessoa,
    03/10/2026): quando o assist está ligado e uma Chave chega para abrir a
    credencial, é o Jev quem lê a frase — a leitura primária. O matcher
    determinístico é o APOIO: responde quando o Jev não tem o que dizer (sem
    chave, switch desligado, Jev fora do ar, ou um palpite abaixo do piso), e
    é ele que executa o ato sobre o rewrite que o Jev propôs. O import é
    preguiçoso porque `match`, a gramática e o vocabulário não carregam palavra
    do assist — a leitura determinística inteira continua aqui. `main_key` é
    aceito de quem chama; sem ele, o Jev não é consultado e o matcher responde
    como sempre respondeu.

    **`confirmed` é a frase canônica que o "Confirmar" reenvia**: com a marca,
    o Jev NÃO é consultado de novo — a frase é lida pelo matcher, direto. É o
    que fecha o "Confirmar" sem um loop de re-perguntar ao Jev para sempre.
    """
    if not enabled():
        raise Refused("nlu.error.interpreter_off")

    chosen = None if confirmed else pending.answer(text)
    if chosen is not None:
        # "2" to a "which one?": the previous request again, pinned to that row.
        previous, table, number = chosen
        token = pending.pin(table, number)
        try:
            return match(previous, language=language, now=now)
        finally:
            pending.unpin(token)

    if not confirmed:
        from atchi.core import assist

        decided = assist.decide(
            text,
            language=language or i18n.active_code(),
            now=now,
            main_key=main_key,
        )
        if decided is not None:
            return decided

    pending.begin()
    result = match(text, language=language, now=now)
    if isinstance(result, Question):
        pending.remember(text)
    else:
        pending.forget()
    return result
