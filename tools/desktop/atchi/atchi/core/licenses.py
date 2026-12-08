"""O que o artefato carrega de fora, e sob quais termos (§3, item 27).

A regra que este módulo responde é uma do §3: um terceiro só viaja dentro de um
artefato se a licença permitir, e **o que a licença exigir viaja junto**. O
Atchi é entregue como UM arquivo (sem pasta ao lado para pôr um aviso), então
os avisos viajam dentro dele e saem pela palavra `license`. É a razão de este
módulo existir: sem ele o artefato carrega Python e o bootloader do PyInstaller
sem os termos deles, que é exatamente o que as licenças proíbem.

**A declaração é UMA, e é dado.** `atchi/vendor/licenses/manifest.json` diz, por
componente, o nome, a versão, o identificador SPDX, qual artefato o carrega e
ONDE está o texto dele. Nada aqui inventa um fato e nada é escrito em dois
lugares: o SBOM gera as linhas de licença deste mesmo arquivo, e a suíte prende
cada afirmação ao que a árvore realmente tem (`tests/tools/desktop/atchi/test_licenses.py`).
Os textos são o arquivo de cada fornecedor, nunca uma paráfrase.

**O artefato diz o que carrega.** O `atchi` carrega o app: o interpretador
Python e o bootloader do PyInstaller. `declared` filtra pelo artefato que está
PERGUNTANDO, então o binário não reivindica um componente que não tem.

**Nothing here reads the folder, and that is on purpose.** Reading a licence is
about the FILE and not about the folder, the same way `version` and `help` are:
it is answered before anything of the person's is touched, and nothing gates it.

**What it does not do: it does not read the licence back off a binary.** The
declaration is written by whoever embeds a component, and the suite checks it
against the payload lists: a scan for strings inside a frozen artifact would be
a guess about a format, and the manifest is a fact somebody states.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from atchi import __version__
from atchi.i18n import tr

# Where the notices travel: `atchi/vendor/licenses/`, the arithmetic `_common.py` uses
# for its payload: the frozen loader sets `__file__` to
# `<sys._MEIPASS>/atchi/core/licenses.py`, so `parents[1]` is `atchi/` in both worlds
# and `parents[2]` is the tree's root, which the build also collects as the
# bundle's root (`("LICENSE", ".")` no spec).
ROOT = Path(__file__).resolve().parents[2]
PAYLOAD = Path(__file__).resolve().parents[1] / "vendor" / "licenses"

# The declaration, and the product's own licence. The second is OUTSIDE the
# payload folder on purpose: the repository carries it at its root, where a
# person looks for it, and the build collects that one file into the artifact.
MANIFEST = PAYLOAD / "manifest.json"
PRODUCT = ROOT / "LICENSE"


@dataclass(frozen=True)
class Component:
    """One third party the artifact carries, as the declaration states it.

    `version` é `None` para o componente cuja versão não cabe ao Atchi nomear:
    o que o interpretador publica de si vem da própria base, e a resposta
    honesta é a nota da declaração, não um número inventado aqui. `text` é
    relativo ao repositório, e `note` é a observação da própria declaração.
    """

    key: str
    name: str
    version: str | None
    license: str
    artifacts: tuple[str, ...]
    text: str
    note: str = ""

    def spelled(self) -> str:
        """The component as one line: `Python 3.14: PSF-2.0`."""
        named = f"{self.name} {self.version}" if self.version else self.name
        return f"{named}: {self.license}"


def declared(artifact: str) -> tuple[Component, ...]:
    """Every component `artifact` carries, in the declaration's order.

    An empty answer means the declaration did not travel with the build: the
    state a spec that forgot the payload produces. It is not silent: the suite
    reads the same file and refuses a build that would answer nothing
    (`tests/tools/desktop/atchi/test_licenses.py`).
    """
    return tuple(entry for entry in _entries() if artifact in entry.artifacts)


def _entries() -> tuple[Component, ...]:
    """The declaration read whole, whatever artifact is asking."""
    try:
        loaded = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ()
    components = loaded.get("components") if isinstance(loaded, dict) else None
    if not isinstance(components, dict):
        return ()
    return tuple(
        Component(
            key=key,
            name=_text(said.get("name")) or key,
            version=_text(said.get("version")) or None,
            license=_text(said.get("license")),
            artifacts=tuple(
                one for one in said.get("artifacts") or () if isinstance(one, str)
            ),
            text=_text(said.get("text")),
            note=_text(said.get("note")),
        )
        for key, said in components.items()
        if isinstance(said, dict)
    )


def _text(value: object) -> str:
    """A field of the declaration as the string it is, and `""` for anything else."""
    return value.strip() if isinstance(value, str) else ""


def notice(component: Component) -> str | None:
    """The component's licence text, or `None` when it does not travel here.

    The path comes from the declaration and is resolved against the tree's root,
    which is the repository from a checkout and the bundle from a frozen
    artifact: the same arithmetic, so the answer is the same in both.
    """
    try:
        return (ROOT / component.text).read_text(encoding="utf-8")
    except OSError:
        return None


def product() -> str | None:
    """The Atchi's own licence: the MIT that `LICENSE` spells at the root."""
    try:
        return PRODUCT.read_text(encoding="utf-8")
    except OSError:
        return None


def report(artifact: str, texts: bool = False) -> str:
    """The whole answer of the `license` word, in the active language.

    The shape is the product's and not a lawyer's: what the Atchi is licensed as,
    what THIS artifact carries, and, when asked, each third party's own text.
    The texts stay behind `texts` because they are the vendors' whole legalese,
    tens of kilobytes of it, and a person asking what the binary carries is not
    usually asking to read them; the flag is how whoever needs them reaches them,
    and it is named in the help like every other flag of the product.
    """
    lines = [tr("licenses.title", version=__version__), ""]
    own = product()
    lines.append(tr("licenses.product"))
    lines.append(own if own is not None else tr("licenses.no_product"))
    carried = declared(artifact)
    lines += ["", tr("licenses.carried", count=len(carried))]
    for component in carried:
        lines.append(f"  {component.spelled()}")
        if texts:
            body = notice(component)
            if body is not None:
                lines += ["", body.rstrip("\n"), ""]
    return "\n".join(lines)
