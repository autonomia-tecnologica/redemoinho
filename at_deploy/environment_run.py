"""The `podman run` that IS the service, made from one list (§7a).
"""

from __future__ import annotations

from at_deploy.environment_base import LABEL, NETWORK_MODE
from at_deploy.environment_models import Image, Service
from at_deploy.environment_paths import container


def run_argv(service: Service, image: Image, key: bytes | None = None) -> list[str]:
    """The `podman run` that IS the service: every decision about it, in one list.

    Detached, named, labeled, on its network, mounting what it mounts — and then the
    image at the pin, and the command when the service has one. There is no restart
    policy on purpose: §3 says AT has no watchdog and does not propose to have one.

    `key` is the derived master key of this boot, or `None`: only the WebApp reads it.

    **Every container drops every capability** (`--cap-drop=ALL`). The WebApp publishes
    no port: it shares the host's network namespace (`NETWORK_MODE`), and its loopback
    is the one the person reaches.
    """
    argv = [
        "run",
        "--detach",
        "--name", container(service.name),
        "--label", f"{LABEL}={service.name}",
        "--network", service.network or NETWORK_MODE,
        "--cap-drop=ALL",
    ]
    for mount in service.mounts:
        argv += ["--volume", mount.volume()]
    for name, value in _env_of(service, key):
        argv += ["--env", f"{name}={value}"]
    argv.append(image.reference())
    if service.command is not None:
        argv += list(service.command())
    return argv


def _env_of(service: Service, key: bytes | None) -> tuple[tuple[str, str], ...]:
    """The variables a service is handed, resolved NOW (a callable is read here)."""
    return service.env(key) if callable(service.env) else service.env
