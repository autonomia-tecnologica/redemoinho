"""Where the environment's names and files are: the container's name and the pin file.
"""

from __future__ import annotations

from pathlib import Path

from at.core import paths
from at_deploy.environment_base import PREFIX


def container(name: str) -> str:
    """The name of the container AT runs for that service.

    It is declared here because it is a NAME and not a step: the service's
    container and what `down` removes are the same word said once.
    """
    return f"{PREFIX}{name}"


def pin_file() -> Path:
    """`App/services/images.json` — the pin this folder IS at, per service."""
    return paths.services_dir() / "images.json"
