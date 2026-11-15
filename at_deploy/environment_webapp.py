"""The WebApp as a container (§7c): the artifact it runs and what it is told.
"""

from __future__ import annotations

import sys

from at.core import paths, strongbox
from at.core.gate_secret import GATE_PATH_ENV, gate_path
from at.ui.webapp import keys as webapp_keys
from at_deploy.environment_base import WEBAPP, WEBAPP_PORT
from at_deploy.environment_secrets import derived_b64


def binary() -> str:
    """The artifact the WebApp container runs — `at-cli`, the app's own (§7c).

    The binary IS the WebApp, so a container that ran another artifact would be a
    second product. What runs inside is `at-cli`, never `at-deploy`, which is the
    tool that put the container there.

    It is reached through the folder both of them see at the same path. Frozen, the
    app sits beside the deploy at the folder's root; run from a checkout, it is
    `dist/at-cli`, which is inside the folder too.
    """
    if getattr(sys, "frozen", False):
        return str(paths.working_folder() / paths.artifact_file())
    return str(paths.working_folder() / "dist" / paths.artifact_file())


def _webapp_command() -> tuple[str, ...]:
    """What §7c's container runs: the artifact, serving the WebApp on its port.

    **No `--host`.** The address is the one the folder holds (`chosen_host`), which is
    the loop by default; the container shares the host's network namespace
    (`NETWORK_MODE`), so that loopback is the one the person reaches.
    """
    return (binary(), "webapp", "--port", str(WEBAPP_PORT))


def _webapp_env(key: bytes | None) -> tuple[tuple[str, str], ...]:
    """What §7c's WebApp is TOLD: its folder, its gate's file, and its derived keys.

    The FOLDER, because an artifact run from a checkout sits in `<folder>/dist`.

    The GATE's file, and only when it exists: `AT_GATE_FILE` is the variable
    `at.core.gate_secret` reads first. The folder is mounted at its own path, so the
    `App/gate` the infrastructure wrote is already visible inside. The deploy never
    draws, seals or copies the secret.

    The DERIVED keys, when this boot has the Main Key (`key`): the WebApp's own and
    the Vault's (the `cofre` scope). The Main Key itself never travels, only what it
    derives, one scope at a time.
    """
    env = [(paths.ROOT_ENV, str(paths.working_folder()))]
    where = gate_path()
    if where.is_file():
        env.append((GATE_PATH_ENV, str(where)))
    if key is not None:
        env.append((webapp_keys.WEBAPP_KEY_ENV, derived_b64(key, WEBAPP)))
        env.append((webapp_keys.STRONGBOX_KEY_ENV, derived_b64(key, strongbox.SCOPE)))
    return tuple(env)
