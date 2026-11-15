"""`at-deploy` — the WebApp's container, as a second artifact (, ).

`at-cli` is a file that gives its word about privilege, and the word was weaker
than it could be: it *can* ask for elevation. The environment half of the product
— the WebApp's container and the Podman that runs it — is a DEPLOYMENT concern, and
it is the half that needs the machine. Splitting it away leaves a file whose whole
privilege story can be read by looking at what it is: **`at-cli` has no elevation
code path at all**.

**The boundary between the two is the folder's STATE and not an API.** Both
artifacts read the same Working Folder; this one is the one that WRITES the
environment's state — the pin in `App/services/images.json` — and `at-cli` is the one
that serves the folder.

**Caddy and the identity provider are not in this artifact** (): they are
infrastructure of the instance, and the gate's secret is delivered from outside.
This deploy hands the WebApp only where that file is (`AT_GATE_FILE`).

**The shared core is one source, not two.** `paths`, `i18n`, `files` and the
table engine live in `at/`, and this package imports them. The direction is one-way
— `at_deploy` imports `at`, and `at` imports nothing of this package.
"""

from at import __version__

# The deploy is the same product's second artifact, and it wears the same
# version: there is one release, and it publishes both files (§3, ).
__all__ = ["__version__"]
