"""The environment's vocabulary: outcomes, constants, names and injected types.

Everything here is a value and nothing is a step. The facade (`environment`)
re-exports the names the rest of the deploy reads from there.

**The environment is the WebApp's container and nothing else** (ARCH §7, ):
the Caddy and the identity provider left with the product, and so did the edge,
the gate's secret and the low-port elevation that only the edge needed. The
WebApp's own secret is read, never drawn here: `at.core.gate_secret` reads
`AT_GATE_FILE` or `App/gate`, and this deploy only hands the variable over.
"""

from __future__ import annotations

from collections.abc import Callable

# What a person answers with, injected the way `boot` and `lang` take theirs: a
# test asks the same question without a terminal.
Ask = Callable[[str], str]

# The outcomes of `up` and `update`, and the CLI is what turns them into an
# exit code.
UP = "up"                    # the environment is standing
UPDATED = "updated"          # `update` re-pinned and recreated, over a folder that
                             # already had an environment
PROVISIONED = "provisioned"  # `up` refused: this folder already has one — the
                             # word for a second time is `update`
INSTALL = "install"          # the person installs the Podman; AT said how
NO_ANSWER = "no_answer"      # no terminal to ask in: neither way was taken
UNREADABLE = "unreadable"    # the Main Key does not open what the folder keeps
FAILED = "failed"            # a service did not come up (or `update` on a folder
                             # with no environment yet — the word for that is `up`)

# The WebApp as a container (§7c). It answers on the container's own loop, which
# is the host's loop too: the container runs with `--network host`, so the
# `127.0.0.1:<port>` the WebApp listens on is the one the person reaches. No
# `--host` is passed and no port is published — there is no second door.
WEBAPP = "webapp"
WEBAPP_PORT = 12345

# The network mode the WebApp runs under. It is the only one this environment
# has, and it is the reason the loopback is enough (, aceite 1).
NETWORK_MODE = "host"

# The prefix of every container AT creates. A container is named for the
# service it runs, and the name is AT's: `down` removes what the name says,
# and another AT on this machine has other names.
PREFIX = "at-"

# The label every container of this environment carries, for whoever reads the
# runtime by hand and wants to know whose it is.
LABEL = "at.service"

# The pin, as §3 spells it: a version and a digest. `sha256:` is the digest the
# registry publishes, and 64 hex characters after it.
PIN_PREFIX = "sha256:"
PIN_DIGITS = 64

# What the folder's pin says about one service, against the binary's (§3).
CURRENT = "current"
OUTDATED = "outdated"
AHEAD = "ahead"

# The three states a container is in, for `status`.
RUNNING = "running"
STOPPED = "stopped"
ABSENT = "absent"

# WHAT A PERSON IS ASKED, and the three words are all of it: is it on this
# machine, and is it on. The container's life — created, stopped, removed — is
# the RUNTIME's vocabulary, and a report that answers in it is answering a
# question nobody asked. The three are checked, not inferred: the image is in
# the machine's store, and the container is running.
INSTALLED = "installed"  # the image is here, and nothing is running
MISSING = "missing"      # the image is not here — it was never brought
