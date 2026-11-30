"""The `nlu` layer: a sentence becomes one proposal, and nothing else (§4).

It is a **resource, not a surface**: any surface reaches it, and the reading
is `nlu`'s. Inside it, the glossary's three names hold —
`nlu` is this layer, the **interpreter** is whoever works in it, and the
**vocabulary** is the dictionary it consults. The vocabulary is data; the
grammar, which is code, is one module, in Portuguese.

What the layer answers is a **reading**: a value, a residue, a question, or a
refusal (§4, and the item's own rule — what does not resolve is residue, never a
guess). It does not write, does not decide and has no ceiling of its own.

Three doors open into it. `resolve` reads a date, a time or a number in the
grammar; `canonical` names the machine word a person's word means, however it
was typed; and `propose` takes the whole of a sentence — the action, the table,
the values and the residue — through the **matcher**.

The interpreter always exists: there is no switch to turn it off, and no
setting that removes the word from the tree. It is the core's own reading, and
the surfaces that print a proposal read it directly.

**One invocation is one sentence.** The layer keeps no conversation between
calls: a question that lists rows is answered in the same request (by the row's
number or identifier), never by a bare number typed into a later invocation.
The command line is not a session, and a second run starts from nothing.
"""

from __future__ import annotations

from datetime import datetime

from atchi import i18n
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


def propose(
    text: str,
    *,
    language: str | None = None,
    now: datetime | None = None,
    confirmed: bool = False,
) -> Proposal | Question | Intent:
    """What a sentence proposes, or the question it comes back as.

    This is the door of the **core API**, and it is the only one the surfaces
    use: the matcher below it does the reading. A sentence outside the catalogue
    raises `Refused` with the reason's `i18n` key — the surface answers in the
    active language without owning the words.

    **O JEV LÊ PRIMEIRO** (TASK-180, invertido a pedido da pessoa,
    03/10/2026): quando há uma credencial, é o Jev quem lê a frase — a leitura
    primária. O matcher determinístico é o APOIO: responde quando o Jev não tem
    o que dizer (sem chave, Jev fora do ar, ou um palpite abaixo do piso), e é
    ele que executa o ato sobre o rewrite que o Jev propôs. O import é preguiçoso
    porque `match`, a gramática e o vocabulário não carregam palavra do
    assist — a leitura determinística inteira continua aqui.

    **`confirmed` é a frase canônica que o "Confirmar" reenvia**: com a marca,
    o Jev NÃO é consultado de novo — a frase é lida pelo matcher, direto. É o
    que fecha o "Confirmar" sem um loop de re-perguntar ao Jev para sempre.
    """
    if not confirmed:
        from atchi.core import assist

        decided = assist.decide(
            text,
            language=language or i18n.active_code(),
            now=now,
        )
        if decided is not None:
            return decided

    return match(text, language=language, now=now)
