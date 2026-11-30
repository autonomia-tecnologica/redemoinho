"""The words that talk to a person: `lang`, `assist`."""

from __future__ import annotations

from atchi import i18n
from atchi.core import assist, boot
from atchi.i18n import tr
from atchi.ui import ask as door
from atchi.ui.ask import OK, REFUSED, USAGE
from atchi.ui.cli.common import reject as _reject


def _lang(rest: list[str]) -> int:
    """`atchi lang` — the language Atchi speaks, and the choice of it.

    With no argument it SHOWS the active code and where it came from, which the
    resolution already knows (`i18n.active_origin`): a person who sees the wrong
    language reads why it is that one before choosing another.

    With a code it CHOOSES: the file the folder keeps is written, and every
    surface answers in it from then on — this process at once, the WebApp on the
    next request — because neither the `cli` nor the server holds a language of
    its own.
    """
    words = list(rest)
    if len(words) > 1:
        return _reject("lang")
    if not words:
        print(tr(
            "cli.lang.line",
            code=i18n.active_code(),
            origin=tr(f"cli.lang.origin.{i18n.active_origin()}"),
        ))
        return OK

    code = words[0]
    if code not in i18n.SUPPORTED:
        # Refused, never ignored: a code nobody speaks would otherwise write the
        # file and change nothing, which is the answer that teaches nobody.
        print(tr("cli.lang.error.unsupported", code=code, codes=", ".join(i18n.SUPPORTED)))
        return USAGE

    boot.ensure_working_folder()
    i18n.write_active(code)
    print(tr("cli.lang.chosen", code=code))
    return OK

def _assist(rest: list[str]) -> int:
    """`atchi assist "<frase>"` — what Jev would propose, without running it.

    The sentence is ONE argument, the same rule `ask` already holds to: a
    phrase the shell split in two is two phrases.

    A credencial vem de `atchi.core.credentials`: `ATCHI_JEV_API_KEY` quando
    existe, senão `App/jev.key`. Sem ela, o assist responde que não tem o que
    mostrar, e nada muda na pasta.
    """
    if len(rest) != 1:
        return _reject("assist")
    if not assist.enabled():
        print(tr("assist.preview.off"))
        return REFUSED
    code, answer = door.assist_preview(rest[0])
    print(answer)
    return code
