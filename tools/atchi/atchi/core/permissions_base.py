"""The declarations of the permission catalogue: names, NARROWED, EXTRA and the word map.

Corte de `atchi.core.permissions` (a fachada); ver o docstring de lá.
"""

from __future__ import annotations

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

# The name of the `secret` object — the table that carries what Atchi USES, sealed
# (§4, ). The schema, the catalogue and the dispatch all spell it.
SECRET = "secret"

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
    "plugin": ("read", "edit"),
    "vocabulary": ("read", "edit"),
    # O assist (`atchi.core.assist`) é o ato de perguntar ao Jev o que a frase
    # significa.
    "assist": ("ask",),
    # A seção lê a lista dos `.enc`; o que entra em `Cofre/` sela sozinho.
    "strongbox": ("read",),
    "webapp": ("run",),
    "cli": ("admin", "lang", "search"),
    "help": ("show",),
}


# Every other non-table word, mapped to the permission(s) it carries — the
# proof `atchi/tests/test_permissions.py` walks, and the data the audit
# (`atchi.core.actions_audit`) reads for the CLI side of the words that are not a
# table. `admin` and `lang` are verbs with no object of their own, so they
# share one, `cli`.
WORD_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "webapp": ("webapp:run",),
    "search": ("cli:search",),
    "admin": ("cli:admin",),
    "lang": ("cli:lang",),
    "assist": ("assist:ask",),
    SETTING: ("setting:read", "setting:edit"),
    "help": ("help:show",),
}
