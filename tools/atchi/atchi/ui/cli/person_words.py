"""A palavra que fala com a pessoa: `assist`."""

from __future__ import annotations

from atchi.core import assist
from atchi.i18n import tr
from atchi.ui import ask as door
from atchi.ui.ask import REFUSED
from atchi.ui.cli.common import reject as _reject


def _assist(rest: list[str]) -> int:
    """`atchi assist "<frase>"` — o que o Jev proporia, sem rodar nada.

    A frase é UM argumento, a mesma regra que `ask` já segue: uma frase que o
    shell partiu em duas são duas frases.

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
