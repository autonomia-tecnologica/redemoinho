"""The manifest's vocabulary (§7a): Image, Mirror and Service.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from at.core import paths
from at_deploy.environment_base import NETWORK_MODE, PIN_DIGITS, PIN_PREFIX


@dataclass(frozen=True)
class Image:
    """One image at the pin: the repository, the version and the digest.

    **Two readings, because there are two readers, and they were one.** A tag
    moves and a digest does not (§3), so the digest is what pins — and what pins
    is what `podman run` takes and what the folder records, and neither can do
    without it. That is `.reference()`. A PERSON reading a status line has no
    use for sixty-four characters of hexadecimal: what they need is which image
    and which release, and that is `.shown()`.
    """

    repo: str
    version: str
    digest: str

    def reference(self) -> str:
        """`repo:version@digest` — the machine's reading: what runs, and what is
        recorded. A tag moves, a digest does not."""
        return f"{self.repo}:{self.version}@{self.digest}"

    def shown(self) -> str:
        """`repo:version` — the person's reading, without the pin."""
        return f"{self.repo}:{self.version}"

    def at_the_pin(self) -> bool:
        """Whether this is a pin at all, in the shape §3 demands.

        An image with no digest, or with a digest that is not one, is an image
        that would move under the person's feet — and what §3 says cannot move is
        exactly that.
        """
        body = self.digest[len(PIN_PREFIX):]
        return (
            bool(self.version)
            and self.digest.startswith(PIN_PREFIX)
            and len(body) == PIN_DIGITS
            and all(character in "0123456789abcdef" for character in body)
        )


@dataclass(frozen=True)
class Mirror:
    """The Working Folder, mounted at the SAME absolute path it has outside.

    §7a's measured contract: the app's own database stores the absolute path, so
    the same path has to exist inside the container or every row of the library
    points at nothing. It is also where the binary lives, so what the container
    runs is what the folder is, and nothing of the machine beyond that mount is
    reachable from inside.
    """

    def volume(self) -> str:
        root = paths.working_folder()
        return f"{root}:{root}:Z"


@dataclass(frozen=True)
class Service:
    """A service of the environment: its image at the pin, and how it runs.

    `command` is what the container RUNS after its image, and `None` means the
    image's own entrypoint. `env` is what the service is TOLD, resolved when the
    environment comes up — a path is a value that is only true at run time.
    """

    name: str
    label: str
    image: Image
    mounts: tuple[Mirror, ...] = ()
    command: Callable[[], tuple[str, ...]] | None = None
    env: (Callable[[bytes | None], tuple[tuple[str, str], ...]]
          | tuple[tuple[str, str], ...]) = ()
    network: str = NETWORK_MODE
