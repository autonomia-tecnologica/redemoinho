"""The permission catalogue — the closed list of what may be done (§4).

A permission is `object:action`. A role is a row of `role` carrying a set of
them, and the actor points at the role. A role that names a permission that does
not exist **does not take AT down**: it says so, and the saying is what gets
read (§4) — which is why this module answers `is_known`, and whoever reads a role
asks here instead of trusting the row.

**What the catalogue is FOR is `carries`.** Every route of the API demands a
permission, and the ceiling of that route is the answer this module gives about
the role the acting actor points at: the entry IS the grant, there is no
hierarchy and no wildcard, and a permission the role does not name is one the
route is refused for. Resolving the actor into its role is the ACTOR's question
and lives beside it (`actors.may`); what lives here is what a role carries.

**Where the closed list lives.** A table's actions are the ENGINE's
(`tables.ACTIONS`): an action the engine does not have is not a permission that
exists, and writing the six of them here again would be the second copy that
drifts. The objects that ARE a table come from the DECLARED tables, for the same
reason the help reads them from there (`tree.table_nodes`): declaring a table is
what makes it one. What is not a table — the settings, today, and the services,
the plugins and the interpreter's vocabulary with  — is declared HERE,
because there is no other place where it exists.

**An object may narrow itself, and it does it in its own declaration.** The six
are the engine's, and a table whose rows are not CRUD'd has no business offering
all six as permissions: `secret` declares `read` and `edit`, its listing is
`secret:read` and its write is `secret:edit`, and a closing and a deletion are
not permissions it has. An object that is not a table declares the same thing in
the same shape, one shelf up (`NARROWED`), because it has no schema to write it
in — the settings answer `read` and `edit` there, and their `list` and `view` are
the one read. **And `NARROWED` is also where an ACT of the object's own is
declared** — one the engine does not have, which a declaration could never name
because it is held to the engine's six: the `job`'s run and its two answers live
there, and so does the `secret`'s scan, which reads the folder and writes no row.
What the narrowing is FOR is that the ceiling is read from one place — `needed`
is what the route, the interpreter and the role all ask — so an object cannot
declare itself narrow for the help and wide for a route.

The labels are `i18n` keys like everything else (§3): this module writes no
sentence, and a permission without a label of its own is composed out of the
object's and the action's.
"""

from __future__ import annotations

from typing import NamedTuple

from at.core import reminder, tables
from at.data import schema
from at.i18n import tr

# The key a declaration narrows itself with, and the whole of what it may say:
# the permission `object:permission` the table answers, and the engine actions
# that reach it. A table that declares none answers the engine's six
# (`tables.ACTIONS`) under their own names — `task:list`, `task:edit`. A table
# that declares one answers exactly what it names and nothing else: `secret`
# answers `read` and `edit`, so its listing is `secret:read` and its write is
# `secret:edit`, and the two actions the table does not answer — a closing and a
# deletion — are not permissions it has.
#
# The actions are held to `tables.ACTIONS` both ways, and that is the point of
# reading them here: a name the ENGINE does not have is not a permission that
# exists (§4), and an action the declaration forgot is one the table does not
# answer any more.
DECLARED = "permissions"

# The name of the settings OBJECT. It is not a table — the word names what
# `setting:read` and `setting:edit` are about — and it is here, once, because
# the catalogue, the tree and the risk all spell it.
SETTING = "setting"

# The name of the `job` object — the table the demand that could not run becomes
# ('s fourth slice). It is here for the reason `SETTING` is: the schema,
# the tree, the risk and the door all spell it, and a second spelling would be
# the one that drifts.
JOB = "job"

# The name of the `secret` object — the table that carries what AT USES, sealed
# (§4, ). It is here for the reason `JOB` is: the schema, the catalogue
# and the dispatch all spell it, and a second spelling would be the one that
# drifts.
SECRET = "secret"

# The act that is the SECRET's OWN — `at-cli secret scan` (). It is not
# one of the engine's six: the word reads the FOLDER and rewrites no row of any
# table, so it is not a `create`, an `edit` nor a `cancel`, and it is declared in
# `NARROWED` and nowhere else, exactly as the `job`'s own three acts are.
SCAN = "scan"

# The SECRET's second own act — `at-cli secret install_hooks`: the varredura
# becomes the `pre-commit`/`pre-push` of a repository's own `.git/hooks/`
# (`core.hooks`). It writes two files and reads nothing of any table, so it is
# an act of its own exactly the way `SCAN` is, and not one of the engine's six.
INSTALL_HOOKS = "install_hooks"

# The name of the `reminder` object, and the act that is its OWN — `at-cli
# reminder due` ('s first slice). `REMINDER` is read off the table
# module and not spelled a second time here, because the two constants this
# object needs (`REMINDER`, `DUE`) already live where the recurrence they name
# is decided. `DUE` reads the store and rewrites no row, so it is not one of the
# engine's six either, for the reason `SCAN` is not.
REMINDER = reminder.REMINDER
DUE = reminder.DUE

# The objects whose acts are THEIR OWN, narrowed here in the same shape a table
# writes in its own declaration — permission → the actions it answers.
#
# The settings are an object that is not a table: `list` and `view` are the one
# read, `edit` is the one write, and the three are the words the `cli` offers
# under `setting`.
#
# **The `job` is a table, and it narrows itself here all the same**, because its
# acts are not the engine's six. §4 fixes the closed list of objects and actions,
# and the engine's six are a row's: `run` performs the act the job holds,
# `approve` releases it and `refuse` ends it — none of the three rewrites a field
# of the row, and none of them is a `create`, an `edit` or a `cancel`. A
# declaration cannot name them, because `narrowed` holds a table's own
# declaration to the engine's list and drops what the engine does not have; so
# they are declared HERE, once, and read by the same door every other narrowing
# is — so the help, the route, the dispatch and the role cannot disagree about
# what the object answers: a second mapping beside this one would be the second
# home this module refuses.
#
# **A table that keeps its declaration AND has an act of its own writes both**,
# and `secret` is the case (): its declaration narrows it to the engine's
# `read` and `edit`, and the ONE act the engine does not have — its `scan` — is
# named here. The two are COMPOSED and not one-or-the-other (`narrowed`), which
# is what lets a table that answers two of the six keep reading its declaration
# and still declare the seventh act under its own word.
NARROWED: dict[str, dict[str, tuple[str, ...]]] = {
    SETTING: {"read": ("list", "view"), "edit": ("edit",)},
    JOB: {
        "read": ("list", "view"),
        "run": ("run",),
        "approve": ("approve",),
        "refuse": ("refuse",),
        # 's /3: `declare` writes the row born `scheduled` — a
        # write like `run`'s, and not the person's word over a demand that
        # already waited, which is what the two above are. `disable` IS that
        # word, over a round instead of a demand, so it is priced and guarded
        # beside `approve`/`refuse` and not beside `declare`.
        "declare": ("declare",),
        "disable": ("disable",),
    },
    # `secret scan` reads the folder and reports what it found — it writes no
    # row, so it is a read on §4's scale and it is nobody's approval but the
    # administrator's. `secret install_hooks` WRITES — two files, in a
    # repository's own `.git/hooks/` — so it sits beside `scan` as the
    # object's second own act, and a closing and a deletion stay the two
    # permissions the table does not have.
    SECRET: {SCAN: (SCAN,), INSTALL_HOOKS: (INSTALL_HOOKS,)},
    # `reminder` keeps every one of the engine's six under its own name — the
    # table does not narrow itself, so this is the identity a table with no
    # declaration of its own already answers with — and adds `due`, the one act
    # the engine does not have. Read off `tables.ACTIONS` rather than spelled
    # out here, so a sixth action the engine grows is a sixth permission this
    # object already answers for, and not a silent gap.
    REMINDER: {**{action: (action,) for action in tables.ACTIONS}, DUE: (DUE,)},
}

# The objects that are not a table, and the actions each one accepts. §4 names
# the settings with all the letters; the other two are what the WebApp's routes
# reach and no table answers for — `prose` is the layer that manages every file
# that is not structured data, and `nlu` is the interpreter's door, which
# proposes and never writes. They are named here because there is no other place
# where they exist.
#
# **The last three are reached by NO route yet, and they are declared all the
# same.** §4 lists them among the objects — "the settings, the services, the
# plugins and the interpreter's vocabulary" — and the screens that move them
# (items 13, 15 and 16) are what will demand them. Declaring them here is not
# anticipation: the catalogue is the CLOSED list a role is written against, and a
# role that names `service:edit` today names a permission that EXISTS that
# nothing has yet been refused for — which is a different thing, and the
# difference is the whole of `is_known`. Leaving them out would have the screens
# arrive into a catalogue that has to grow under a live role.
EXTRA: dict[str, tuple[str, ...]] = {
    SETTING: ("read", "edit"),
    "prose": ("read", "edit"),
    "nlu": ("ask",),
    "service": ("read", "edit"),
    "plugin": ("read", "edit"),
    "vocabulary": ("read", "edit"),
    # TASK-180: o assist (`at.core.assist`) é o ato de perguntar ao Jev o que
    # a frase significa — uma chamada a um serviço externo, e por isso um ato
    # próprio, com o risco já declarado para `ask` (`RISK_BY_ACTION`) em vez de
    # um número inventado aqui: a dúvida sobre gíria não é maior nem menor do
    # que a do `nlu:ask` que já estava reservado para a porta do interpretador.
    "assist": ("ask",),
    # TASK-156: a seção lê a lista dos `.enc` — nada aqui edita nada, porque o
    # que entra em `Cofre/` sela sozinho (o vigia, TASK-154), e não por um
    # gesto da página. O objeto é `strongbox` e não `cofre`: o nome do código
    # é inglês como todo o resto desta lista, e uma migração (vinte e cinco)
    # renomeia o que já estava escrito em papéis existentes.
    "strongbox": ("read",),
    # TASK-176, /3: o WebApp lê o TÓPICO do notificador por dentro e é
    # disso que esta entrada é o teto — `notifier:read` é a rota que consome o
    # tópico, e nada mais. **O `read` é o ato inteiro dela**, e o objeto é o
    # serviço e não a marca: o dia em que outro servir o papel, a permissão não
    # se muda. O que publica no tópico não está aqui porque não é uma rota —
    # quem publica é o relógio (`at.core.notifier.publish`), e ele não pede
    # licença a esta lista para falar com o serviço que o próprio ambiente subiu.
    "notifier": ("read",),
    # TASK-186, /4: as palavras não-tabela que `tree.WORDS` já expõe e
    # que o catálogo, até aqui, ficava em silêncio sobre (o motor de Actions
    # centralizado). `webapp` e `backup` são objeto+verbo de fato — a página
    # sobe (`run`) e a cópia se faz ou se restaura (`make`, `restore`) —, e
    # `cli` é o terceiro: os verbos SOLTOS, sem objeto próprio, que ainda assim
    # mudam a pasta — `admin` nasce o primeiro administrador, `lang` escolhe o
    # idioma, `convert` escreve em `Convertidos/`. `help`, `version`,
    # `license`, `install` e `uninstall` ficam de fora: são a própria
    # interface, não um ato sobre a pasta, e `at/tests/test_permissions.py`
    # escreve o porquê de cada um.
    "webapp": ("run",),
    "backup": ("make", "restore"),
    "cli": ("admin", "lang", "convert"),
    # TASK-186, /4: `help` É um objeto e um verbo (a pessoa, ao decidir
    # esta fatia) — ao contrário de `admin`/`lang`/`convert`, que são verbos
    # SOLTOS sem objeto próprio e por isso compartilham `cli`, `help` tem os
    # dois: o objeto é a própria ajuda, e `show` é o único ato que ela
    # responde. Deixa de ser um dos cinco nomes de `NAMED_EXCEPTIONS`
    # (`test_permissions.py`) — `version`, `license`, `install` e `uninstall`
    # continuam de fora, sem decisão nova sobre eles.
    "help": ("show",),
}

# --------------------------------------------------------------- modifiers ---
#
# TASK-186, /4: o motor de Actions centralizado. Até aqui o catálogo
# dizia qual permissão um ato demanda; o que ele calava é que vários desses
# atos aceitam um FLAG ou um ARGUMENTO que muda o que o ato faz — `webapp run
# --port`, `backup make <destino>`, `job run <id>` — e essa forma só existia
# no código do despacho (`at/ui/cli/__init__.py`), sem nenhuma declaração ao
# lado de `NARROWED`/`EXTRA` que uma página pudesse ler.


class Modifier(NamedTuple):
    """Um flag ou argumento que o ato de uma permissão aceita — METADADO, não
    código que o despacho lê. `name` é a palavra que a pessoa digita (`--port`,
    `destino`, `id`); `key` é a chave i18n do rótulo; `kind` é `FLAG` ou
    `ARGUMENT`, para a página (/4) desenhar os dois de jeito diferente.

    Não é parser nem validador: a CLI (`_webapp`, `_backup`, `_job`, em
    `at/ui/cli/__init__.py`) já decide à mão o que cada um FAZ, e continua
    sendo o único lugar que decide. Um modificador que o código deixa de
    aceitar, ou um que ele passa a aceitar e este dicionário não acompanha, é
    uma inconsistência para a auditoria (/4) ou um teste futuro
    pegarem — não esta declaração, que só é lida, nunca checada contra o
    código que ela descreve.
    """

    name: str
    key: str
    kind: str


# As duas formas que um modificador toma, hoje: um FLAG é digitado pelo
# próprio nome (`--port`, `--no-caddy`), com ou sem valor depois; um ARGUMENT
# é digitado no lugar, sem nome próprio (`backup make <destino>`, `job run
# <id>`). A página é quem desenha os dois de jeito diferente; nada aqui força
# uma terceira forma a existir.
FLAG = "flag"
ARGUMENT = "argument"

# Os modificadores que o ato de cada entrada aceita — o MÍNIMO que o prompt
# desta fatia nomeou (backup sem flag, `webapp run`, `secret scan`, as três
# palavras do `job`), não o catálogo inteiro: cobrir toda ação é o ideal, e
# fica para quando a página (/4) expuser a lacuna.
#
# `secret:scan` está DENTRO deste dicionário, com nada: `scan` não aceita
# flag nem argumento (`at.ui.cli._table` recusa qualquer `args` que receba), e
# a tupla vazia diz exatamente isso — ausente do dicionário diria a mesma
# coisa por um segundo caminho, que é o segundo lar que este módulo já recusa
# em outro lugar (`narrowed`'s own docstring).
MODIFIERS: dict[str, tuple[Modifier, ...]] = {
    "webapp:run": (
        Modifier("--port", "permission.modifier.webapp.port", FLAG),
        Modifier("--public-port", "permission.modifier.webapp.public_port", FLAG),
        Modifier("--host", "permission.modifier.webapp.host", FLAG),
        Modifier("--no-caddy", "permission.modifier.webapp.no_caddy", FLAG),
    ),
    "backup:make": (
        Modifier("destino", "permission.modifier.backup.destination", ARGUMENT),
    ),
    "backup:restore": (
        Modifier("destino", "permission.modifier.backup.destination", ARGUMENT),
    ),
    f"{SECRET}:{SCAN}": (),
    f"{SECRET}:{INSTALL_HOOKS}": (
        Modifier("--repo", "permission.modifier.secret.install_hooks.repo", FLAG),
    ),
    "job:run": (Modifier("id", "permission.modifier.job.id", ARGUMENT),),
    "job:approve": (Modifier("id", "permission.modifier.job.id", ARGUMENT),),
    "job:refuse": (Modifier("id", "permission.modifier.job.id", ARGUMENT),),
    "job:disable": (Modifier("id", "permission.modifier.job.id", ARGUMENT),),
    "job:declare": (
        Modifier("--when", "permission.modifier.job.when", FLAG),
    ),
}


def modifiers(permission: str) -> tuple[Modifier, ...]:
    """Os flags/argumentos que o ato desta permissão aceita, lidos para a
    página (/4) do mesmo jeito que `narrowed`/`actions` já são.

    `()` tanto quando a entrada não está em `MODIFIERS` quanto quando ela
    está lá sem nada (`secret:scan`) — a forma não distingue os dois, do
    mesmo jeito que `carried` não distingue um papel sem permissões de um que
    nunca existiu. Separar os dois casos, se um dia importar, é pergunta da
    página (`permission in MODIFIERS`), não desta função.
    """
    return MODIFIERS.get(permission, ())


# ------------------------------------------------------------------- risk ---
#
# The risk each entry DECLARES (§4, ), and the whole of the scale: the
# four numbers below are the ones the item closed, and the product declares
# nothing at `1` — the top of the ruler is a demand nobody may leave to an
# automatic act.
#
# **The number belongs to the ACTION**, with the objects that change what the
# SYSTEM allows lifted above them: a read is `0`, creating or editing a row is
# `0.2`, and overwriting or removing what existed is `0.5`. Changing the ceiling
# itself — the settings, the roles, the actors, and the services, plugins and
# vocabulary that decide what AT understands and does — is `0.8`, and it is
# where  puts `setting:edit` by name: "the bar does not lower itself".
#
# **This is not the filter, and it is not the whole of the rule.** The demand's
# risk is the highest among the action and the arguments it carries, and a FIELD
# may raise it ('s second slice): what is declared here is the floor every
# demand of this entry starts from, which is what the ruler on the page draws.
RISK_READ = 0.0
RISK_WRITE = 0.2
RISK_REMOVE = 0.5
RISK_ALLOW = 0.8

RISK_BY_ACTION: dict[str, float] = {
    "list": RISK_READ,
    "view": RISK_READ,
    "read": RISK_READ,
    "create": RISK_WRITE,
    "edit": RISK_WRITE,
    "ask": RISK_WRITE,
    "run": RISK_WRITE,
    # The scan READS the folder: it reports what it found and corrects nothing
    # (`secrets scan`), so it is a read like a listing and it moves no ceiling.
    "scan": RISK_READ,
    # `secret install_hooks` WRITES two files into a repository's own
    # `.git/hooks/` — the same reason `make`/`convert` sit at this number, and
    # not above it: it changes nothing of what the system ALLOWS.
    "install_hooks": RISK_WRITE,
    # `due` READS the store: it says which reminders a day is about and writes
    # no row, the same reason `scan` is a read and not a write.
    "due": RISK_READ,
    # `backup make` CIFRA a pasta inteira e manda a cópia ao destino — nada
    # que já existia é sobrescrito, o mesmo porquê de um `create`.
    "make": RISK_WRITE,
    # `backup restore` SUBSTITUI a pasta vigente pelo que o backup guardava —
    # é a frase da própria régua, "overwriting... what existed", e não o
    # `create` de quem apenas junta algo novo.
    "restore": RISK_REMOVE,
    # `cli admin` nasce o primeiro administrador: a pasta não tinha governança
    # até este ato, e é exatamente "o que o sistema permite" que ele muda — a
    # mesma razão de `role:create` e `actor:create` nesta régua (§4, ).
    "admin": RISK_ALLOW,
    # `cli lang` escolhe o idioma: muda um arquivo da pasta, e não o teto do
    # que ela permite.
    "lang": RISK_WRITE,
    # `cli convert` escreve um arquivo novo em `Convertidos/`, a partir de um
    # que já existia em `Arquivos/` — o mesmo porquê de um `create`.
    "convert": RISK_WRITE,
    # `help show` lê o que o binário oferece e não muda nada da pasta — o
    # mesmo porquê de `list`/`view`/`read`.
    "show": RISK_READ,
    "cancel": RISK_REMOVE,
    "delete": RISK_REMOVE,
    # The two halves of the approval are ONE act with two outcomes, and they are
    # priced together on purpose: releasing a demand the bar held is changing
    # what the system allows, and refusing is the same word over the same demand
    # — pricing them apart would make the cheaper one a way to learn about the
    # dearer, which is the reason §3 keeps `audit:read` from a machine.
    "approve": RISK_ALLOW,
    "refuse": RISK_ALLOW,
    # `declare` WRITES a row, the same way `create`/`run` do — it does not
    # itself bypass the filter: a round the clock rounds under it still faces
    # the bar, every time, exactly as any other round does.
    "declare": RISK_WRITE,
    # `disable` REMOVES what existed — not the row (it stays, `refused`, for
    # the reason a refusal never deletes), but the schedule's only reason to
    # be: the rounds it would still have had. The same number `restore`
    # carries for the same reason, and the one above `declare`'s on purpose —
    # undoing a schedule is not priced like making one.
    "disable": RISK_REMOVE,
}

# The objects whose change is "what the system allows". A read of one of them is
# a read like any other — knowing what the ceiling is, is not moving it.
ALLOWING = ("setting", "role", "actor", "service", "plugin", "vocabulary")


def risk(permission: str) -> float:
    """The number this catalogue entry declares (§4, ).

    An entry the catalogue does not name answers with nothing — a role a hand
    edited is read by the screen that shows it, and this is asked about the same
    names `is_known` is. The value is never a refusal: it is what the demand
    filter compares against the threshold, and the screen draws it.
    """
    obj, _, action = permission.partition(":")
    if not is_known(permission):
        return RISK_READ
    if obj in ALLOWING and RISK_BY_ACTION.get(action, RISK_READ) > RISK_READ:
        return RISK_ALLOW
    return RISK_BY_ACTION.get(action, RISK_READ)


def narrowed(table: str) -> dict[str, tuple[str, ...]]:
    """The permissions this object's declaration narrows it to, or `{}`.

    TWO SOURCES, and they are composed. The declaration is the TABLE's own
    (`data/schema/<table>.json`), and what it names is held to the engine's six
    — an action the engine does not have is not a permission that exists (§4).
    `NARROWED` carries the rest: the objects that are not a table at all (the
    settings), and the acts an object declares of its OWN — the ones the engine
    does not have, like the `job`'s run and its two answers and the `secret`'s
    scan. A table that has both writes both, and this is where they meet, so a
    word, a route and a role never read two answers.

    It is read the way every other declaration is, and answered the way every
    other read of a declaration answers: what is not there, or is not shaped the
    way the declaration is, is nothing — a hand-edited file is a table the
    catalogue answers for with the engine's six, never a read that raises. What
    `NARROWED` names is taken as it stands, and it wins a name both sources
    spell: it is the object's own word for an act, and the one place the act
    exists.
    """
    found: dict[str, tuple[str, ...]] = {}
    declared = schema.of(table) or {}
    stated = declared.get(DECLARED)
    if isinstance(stated, dict):
        for permission, actions in stated.items():
            if not isinstance(permission, str) or not isinstance(actions, list):
                continue
            kept = tuple(action for action in tables.ACTIONS if action in actions)
            if kept:
                found[permission] = kept
    held = NARROWED.get(table)
    if held is not None:
        for permission, actions in held.items():
            found[permission] = tuple(actions)
    return found


def actions(table: str) -> tuple[str, ...]:
    """The words this object answers, in the order a surface offers them.

    It is what the help offers and what the dispatch accepts (`tree`), so a word
    the object does not answer is a word no surface spells. The engine's six come
    FIRST, in the engine's order, because the six are the engine's and a
    declaration does not reorder them; what the object declares of its own — the
    acts the engine does not have, like the `job`'s run and its two answers, and
    the `secret`'s scan — comes after, in the order its narrowing names them. It
    answers for a table and for an object that is not one alike, which is how the
    `setting` word is declared: the tree reads its children from here and does
    not write them down.
    """
    found = narrowed(table)
    if not found:
        return tables.ACTIONS
    declared = [action for actions in found.values() for action in actions]
    own = [action for action in declared if action not in tables.ACTIONS]
    return tuple(
        [action for action in tables.ACTIONS if action in declared] + own
    )


def needed(table: str, action: str) -> str:
    """The permission an engine action demands of `table`.

    A table that declares nothing demands the action's own name, which is what
    every table did before a declaration could narrow it; one that declares a
    permission over the action demands THAT, so the route, the interpreter's
    ceiling and the role are all reading the same name.
    """
    for permission, actions in narrowed(table).items():
        if action in actions:
            return f"{table}:{permission}"
    return f"{table}:{action}"


def catalogue() -> dict[str, tuple[str, ...]]:
    """Every object and the permissions it accepts, in the catalogue's order."""
    found: dict[str, tuple[str, ...]] = {}
    for declared in schema.declared():
        table = declared.get("id")
        if not isinstance(table, str):
            continue
        found[table] = tuple(narrowed(table)) or tables.ACTIONS
    found.update(EXTRA)
    return found


def all_permissions() -> list[str]:
    """The whole closed list, `object:action`, in the catalogue's order."""
    return [
        f"{obj}:{action}" for obj, actions in catalogue().items() for action in actions
    ]


def is_known(permission: str) -> bool:
    """Whether the catalogue names this permission. Never raises: a role a hand
    edited is a row this door has to answer about, and an exception would take
    down the read that found it."""
    obj, _, action = permission.partition(":")
    return action in catalogue().get(obj, ())


def carried(role: object) -> list[str]:
    """The permissions a role row carries, as the row declares them.

    The row is READ and never trusted: `permissions` is a list by declaration
    (§4), and a row a hand edited to something else carries nothing — a read is
    not the place to raise about it, and no surface is left with a screen it
    cannot draw. What a NAME means is `is_known`'s question and not this one: a
    role may name a permission the catalogue does not have, and it is the read
    that shows the role which ones those are. Here they carry exactly what they
    say, which is nothing a route demands.
    """
    declared = role.get("permissions") if isinstance(role, dict) else None
    if not isinstance(declared, list):
        return []
    return [entry for entry in declared if isinstance(entry, str)]


def carries(role: object, permission: str) -> bool:
    """Whether this role carries a permission — the ceiling of the actor that
    points at it (§4).

    A plain membership, and the whole of it: the catalogue entry IS the grant,
    the row names them one by one, and a permission the role does not name is
    one it does not carry. A `task:*` shape is not a permission the catalogue
    names, and the day one is wanted it will be a decision taken here and not a
    guess made by whoever reads a role.

    **A role that is not there carries nothing**, and that is the rule failing
    CLOSED: an actor whose row points at no role — or at a number nobody wears —
    reaches nothing at all, instead of everything. The `engine`'s row is the
    one born that way, and it is right for it: it does not enter, and its
    ceiling is the engine's own (§4).
    """
    return permission in carried(role)


def label(permission: str) -> str:
    """The display name: a key of its own when one exists, and the object and the
    action composed when it does not.

    `tr` answers the key itself when the catalog lacks it, so an absent label is
    the signal to compose — the same way the engine falls back to the field's
    name.
    """
    key = f"permission.{permission.replace(':', '.')}"
    written = tr(key)
    if written != key:
        return written
    obj, _, action = permission.partition(":")
    return tr("permission.line", object=object_label(obj), action=action_label(action))


def object_label(name: str) -> str:
    """The word for the OBJECT of a permission — `Tarefas`, `Configurações`.

    A table is named the way every surface names it; anything else answers with
    its own key, and with the raw word when there is not even that. It is public
    because the screen that moves a role GROUPS the closed list by object, and a
    second reading of the same key would be the second home this module refuses.
    """
    if schema.of(name) is not None:
        return tables.table_name(name, many=True)
    key = f"permission.object.{name}"
    written = tr(key)
    return written if written != key else name


def action_key(name: str) -> str:
    """The i18n key of an action's display name — the engine's own block for the
    engine's six, and the catalogue's for the acts an object declares of itself
    (`run`, `approve`, `refuse`).

    It is public because the TREE needs the key and not the text (`Node.about` is
    an i18n key, never the sentence), and a surface that composed the key its own
    way would be the second home for the convention.
    """
    return f"table.action.{name}" if name in tables.ACTIONS else f"permission.action.{name}"


def action_label(name: str) -> str:
    """The word for the ACTION of a permission — `Ler`, `Criar`."""
    key = action_key(name)
    written = tr(key)
    return written if written != key else name


# Every other non-table word, mapped to the permission(s) it carries — the
# proof `at/tests/test_permissions.py` walks, and the data the audit
# (`at.core.actions_audit`, /4) reads for the CLI side of the words
# that are not a table: a second mapping of the same words would be the
# second home the catalogue already refuses elsewhere (`permissions.py`'s own
# docstring). Most words ARE their own object (`webapp:run`,
# `backup:make`/`backup:restore`) — the clear object+verb cases. `admin`,
# `lang` and `convert` are verbs left SOLTOS, with no object of their own, so
# the three share one, `cli`. `assist` and `setting` were catalogued already
# (`EXTRA`, before /4). `help` joined in /4: it IS an object
# and a verb (the person's own call, unlike the three SOLTOS above), so it
# gets its own — `help:show`.
WORD_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "webapp": ("webapp:run",),
    "backup": ("backup:make", "backup:restore"),
    "convert": ("cli:convert",),
    "admin": ("cli:admin",),
    "lang": ("cli:lang",),
    "assist": ("assist:ask",),
    SETTING: ("setting:read", "setting:edit"),
    "help": ("help:show",),
}
