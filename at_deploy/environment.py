"""The container environment (§7a): the pinned image of the WebApp, and how it runs.

**The environment is the WebApp's container and nothing else** (, decided
2026-11-14 and the poll that followed it). The Caddy and the identity provider are
infrastructure of the instance and not of the product: nothing here installs,
generates or supervises them. The gate's secret is not drawn here either — it is
delivered from outside, and the WebApp reads it (`at.core.gate_secret`).

**The manifest is this file's table, and the folder has its own pin.** `SERVICES`
is what the binary carries: the service of §7c, with the image it runs —
repository, version and digest. The folder records the pin it IS at in
`App/services/images.json`, and the difference between the two is §3's sentence
about updating: the pin only moves forward, and an instance AHEAD of the binary's
pin warns and proceeds, because it is not downgraded.

**Every decision about the service is one argv.** `run_argv` is the whole of what
AT decides about a container: its name, its network, its mounts, its variables and
the image at the pin. The container shares the host's network namespace, so the
WebApp answers on the loopback the person reaches, and nothing is published.

**Without Podman, AT says how to install it and stops.** Installing a package is an
act of the person's machine, and §3 spends elevation only on an explicit request —
so AT does not install it, and does not ask for anything it would have to spend.
"""

from __future__ import annotations

from at.core import paths
from at.i18n import tr
from at.ui import words
from at_deploy import podman
from at_deploy.environment_base import (
    ABSENT,
    AHEAD,
    CURRENT,
    FAILED,
    INSTALL,
    NO_ANSWER,
    OUTDATED,
    PROVISIONED,
    RUNNING,
    UNREADABLE,
    UP,
    UPDATED,
    WEBAPP,
    WEBAPP_PORT,
    Ask,
)
from at_deploy.environment_models import Image, Mirror, Service
from at_deploy.environment_paths import container, pin_file
from at_deploy.environment_pins import _record, decide, held, order, running
from at_deploy.environment_probe import _shown_state, _state_of
from at_deploy.environment_run import run_argv
from at_deploy.environment_secrets import unlock
from at_deploy.environment_webapp import _webapp_command, _webapp_env, binary

# ruff: noqa: F401 — the facade: the names the deploy reads from here, kept in one place

# The WebApp's pinned image: a base with nothing of AT's in it. The Working Folder
# is mounted, and the container's reach is that mount. **The base has to be one the
# artifact RUNS on**: a frozen binary links against the glibc of the machine that
# BUILT it, so the base needs a glibc at least as new as the release's floor.
# Its `latest` is the vendor's own word: the DIGEST is what pins it (§3), and
# moving it is a release act.
WEBAPP_IMAGE = Image(
    repo="docker.io/library/archlinux",
    version="latest",
    digest="sha256:f3691b4dde62ba4c4b6f0ae2c1fbf28e8c0c8c4b9a35c7e06dc1f70e21aa29f6",
)

# The manifest of pinned images: §7c's WebApp, the only service of the environment.
SERVICES: tuple[Service, ...] = (
    Service(
        name=WEBAPP,
        label=f"services.{WEBAPP}.name",
        image=WEBAPP_IMAGE,
        # The folder, at its own path: the app stores absolute paths, so the same
        # path has to exist inside (`Mirror`, §7a's measured contract).
        mounts=(Mirror(),),
        command=_webapp_command,
        env=_webapp_env,
    ),
)


def _service(name: str) -> Service | None:
    """A service of the manifest by its name, or `None` — the manifest is the list."""
    return next((service for service in SERVICES if service.name == name), None)


def up(secret: Ask | None = None) -> str:
    """`up` — the FIRST time only (2026-09-28): bring a folder's environment up.

    §3's word for a folder with none yet. A folder that already has one — this
    folder's own pin says so (`held`) — is not `up`'s to touch again: it is told
    which word is (`update`), and returns `PROVISIONED`, an outcome and not a
    failure. The work of bringing the service up is `bring_up`, shared with
    `update`: this function's whole job is deciding WHICH of the two may call it.
    """
    if not podman.present():
        return ways_out()
    if held():
        print(tr("services.up.provisioned"))
        return PROVISIONED
    return bring_up(secret)


def update(secret: Ask | None = None) -> str:
    """`update` — every time AFTER the first (2026-09-28): the infra at the pin the
    BINARY in this folder carries.

    The image is re-verified and re-pinned against the manifest this artifact
    carries, the container is recreated (`podman rm --force`, like `up`), and the
    same engine does it (`bring_up`). **A instância à frente do pin avisa e segue**
    — não é rebaixada (`decide`, `_start`).

    The folder's own state is not touched by this: `App/` and the Cofre stay where
    they are. A folder that never came up has no pin to update, and the word for it
    is `up`, which the refusal says.
    """
    if not podman.present():
        return ways_out()
    if not held():
        print(tr("services.update.unprovisioned"))
        return FAILED
    outcome = bring_up(secret)
    if outcome == UP:
        print(tr("services.update.done"))
        return UPDATED
    return outcome


def bring_up(secret: Ask | None = None) -> str:
    """The one engine `up` and `update` share — or the way out of a machine without
    Podman (§7a).

    **A service that does not come up is said**, and what did come up stays up for
    whoever wants to look. The environment is not a switch: there is no other path
    for a folder to be on.
    """
    if not podman.present():
        return ways_out()
    # §4: the Main Key comes before any container, and it is what derives the keys
    # the WebApp is handed. A boot that does not have it does not start.
    key, refusal = unlock(secret)
    if refusal is not None:
        return refusal
    pins = held()
    for service in SERVICES:
        if not _start(service, pins, key):
            return FAILED
    return UP


def _start(service: Service, pins: dict[str, dict], key: bytes | None) -> bool:
    """Put one service on its feet. `False` when it did not get there."""
    name = tr(service.label)

    image = running(service, pins)
    if decide(service, pins) == AHEAD:
        # §3: an instance ahead of the binary's pin warns and proceeds. It keeps
        # running what it has — the pin does not move backward.
        print(tr("services.up.ahead", service=name,
                 held=image.version, pin=service.image.version))

    if podman.run(["pull", image.reference()]).returncode != 0:
        print(tr("services.up.failed", service=name, image=image.shown()))
        return False

    # Whatever carries that name is AT's and is about to be replaced: the name is
    # the service, and two containers cannot share one.
    podman.run(["rm", "--force", container(service.name)])
    if podman.run(run_argv(service, image, key)).returncode != 0:
        print(tr("services.up.failed", service=name, image=image.shown()))
        return False

    _record(service, image)
    print(tr("services.up.service", service=name, image=image.shown(),
             where=paths.working_folder()))
    return True


def ways_out() -> str:
    """What to do on a machine without Podman (§7a): say how to install it, and stop.

    AT does not install anything — that is the person's machine — and it does not
    ask a question it has no second answer to. The environment is not up, so the
    outcome is `INSTALL` and the exit code says so; without a terminal nothing is
    asked and the same sentence is printed.
    """
    print(tr("services.no_podman.install"))
    return INSTALL


def down(say: bool = True) -> None:
    """Take the environment down: AT's containers.

    The FOLDER stays exactly where it is — what comes down is what AT started, and
    nothing that lives in the folder moves (§3, the backup promise).
    """
    if not podman.present():
        if say:
            print(tr("services.no_podman.down"))
        return
    for service in SERVICES:
        podman.run(["rm", "--force", container(service.name)])
    if say:
        print(tr("services.down.done", where=paths.services_dir()))


def status() -> None:
    """What is standing: each service, as a table.

    **This artifact is the CONTAINERS'**, and this report is the containers' state
    and nothing else. The AT served locally — `at-cli webapp` — is not this
    binary's to bring up, take down or report on.
    """
    if not podman.present():
        print(tr("services.no_podman.status"))
        return

    # The services are a TABLE — always. The drawing is `ui/words.table`'s: the
    # same one the `cli`'s listing uses.
    pins = held()
    rows = [[
        tr("services.status.head.service"),
        tr("services.status.head.state"),
        tr("services.status.head.image"),
    ]]
    for service in SERVICES:
        image = running(service, pins)
        rows.append([
            tr(service.label),
            tr(f"services.status.{_shown_state(service, image)}"),
            image.shown(),
        ])
    print(words.table(rows))


def standing() -> bool:
    """Whether the environment is on its feet: every service's container running.

    It is the question §7a's checks end at, and the one thing an exit code cannot
    carry: a machine without Podman exits with the install sentence and leaves the
    environment standing nowhere. So it is asked of the CONTAINERS.
    """
    if not podman.present():
        return False
    return all(_state_of(service) == RUNNING for service in SERVICES)
