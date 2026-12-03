"""Manifesto de deploy comum: leitura e validacao do `deploy.yaml` do host.

O schema nasceu no NAS e vale para os tres hosts: repos, units, drop-ins,
symlinks, arquivos, stacks e pacotes. Segredo nao entra no manifesto: so o
caminho (ex.: `env_file` ou `ssh_key`).

Caminho no host comeca em `/` ou, so com `transport: local`, em `~/`: o `~` vira a home de
quem roda (`$HOME`), para o manifesto publico nao fixar o usuario da maquina.
"""

from __future__ import annotations

import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml

MANIFEST = "deploy.yaml"
GIT_URL = re.compile(
    r"^(?:https?|ssh)://[^\s]+$|^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+:[^\s]+$"
)
TRANSPORTS = ("ssh", "local")
PACKAGE_MANAGERS = ("apt", "pacman", "none")


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class RepoSpec:
    name: str
    local: Path
    path: str
    remote: str | None
    branch: str
    owner: str
    group: str
    ssh_key: str | None = None
    manage: bool = True


@dataclass(frozen=True)
class FileSpec:
    kind: str
    name: str
    repo: RepoSpec
    source: str
    dest: str
    scope: str
    owner: str
    group: str
    mode: str | None
    link: bool = False
    enable: bool = False
    start: bool = False
    restart: bool = True
    restart_target: str | None = None

    @property
    def root(self) -> bool:
        return self.scope == "system"

    @property
    def target(self) -> str:
        return posixpath.join(self.repo.path, self.source)


@dataclass(frozen=True)
class SymlinkSpec:
    name: str
    repo: RepoSpec
    source: str
    dest: str
    scope: str

    @property
    def root(self) -> bool:
        return self.scope == "system"

    @property
    def target(self) -> str:
        return posixpath.join(self.repo.path, self.source)


@dataclass(frozen=True)
class StackSpec:
    name: str
    repo: RepoSpec
    file: str
    project: str
    up: bool = True
    env_file: str | None = None
    build: bool = False

    @property
    def target(self) -> str:
        return posixpath.join(self.repo.path, self.file)


@dataclass(frozen=True)
class PackageSpec:
    name: str
    manager: str
    optional: bool = False


@dataclass(frozen=True)
class Manifest:
    transport: str
    ssh: str
    package_manager: str
    repos: tuple[RepoSpec, ...]
    units: tuple[FileSpec, ...]
    dropins: tuple[FileSpec, ...]
    symlinks: tuple[SymlinkSpec, ...]
    files: tuple[FileSpec, ...]
    stacks: tuple[StackSpec, ...]
    packages: tuple[PackageSpec, ...]
    root: Path

    def repo(self, name: str) -> RepoSpec:
        for item in self.repos:
            if item.name == name:
                return item
        raise ManifestError(f"repo desconhecido: {name}")

    def systemd_specs(self) -> tuple[FileSpec, ...]:
        return self.units + self.dropins


def _fail(where: str, message: str) -> ManifestError:
    return ManifestError(f"{where}: {message}")


def _text(mapping: dict, key: str, where: str, default: str | None = None) -> str:
    value = mapping.get(key, default)
    if not isinstance(value, str) or not value.strip():
        raise _fail(where, f"`{key}` precisa ser texto nao vazio")
    return value


def _bool(mapping: dict, key: str, where: str, default: bool) -> bool:
    value = mapping.get(key, default)
    if not isinstance(value, bool):
        raise _fail(where, f"`{key}` precisa ser booleano")
    return value


def _relative(value: str, where: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise _fail(where, f"caminho relativo invalido: {value}")
    return str(path)


def _remote_path(value: str, where: str) -> str:
    if not value.startswith("/") or ".." in PurePosixPath(value).parts:
        raise _fail(where, f"caminho remoto invalido: {value}")
    return posixpath.normpath(value)


def _host_path(value: str, where: str, home: str | None) -> str:
    """Caminho absoluto no host; `~` ou `~/...` so quando ha home (transporte local)."""
    if value.partition("/")[0] == "~":
        if home is None:
            raise _fail(where, f"`~` so vale com transport: local: {value}")
        value = home + value[1:]
    return _remote_path(value, where)


def _remote(value: object, where: str) -> str | None:
    """Remote local (caminho absoluto no host) ou URL git (pull pela rede)."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise _fail(where, "`remote` precisa caminho absoluto, URL git ou null")
    if value.startswith("/"):
        return _remote_path(value, where)
    if not GIT_URL.match(value):
        raise _fail(where, "`remote` precisa caminho absoluto, URL git ou null")
    return value


def _ssh_key(value: object, where: str) -> str | None:
    if value is None:
        return None
    if (
        not isinstance(value, str)
        or not value.startswith("/")
        or ".." in PurePosixPath(value).parts
    ):
        raise _fail(where, "`ssh_key` precisa caminho absoluto no host")
    return posixpath.normpath(value)


def _mode(mapping: dict, where: str, *, required: bool) -> str | None:
    value = mapping.get("mode")
    if value is None:
        if required:
            raise _fail(where, "`mode` e obrigatorio")
        return None
    text = str(value)
    try:
        number = int(text, 8)
    except ValueError:
        raise _fail(where, f"modo octal invalido: {text}") from None
    if not text.isdigit() or len(text) not in (3, 4) or number > 0o7777:
        raise _fail(where, f"modo octal invalido: {text}")
    return text


def _choice(raw: dict, key: str, allowed: tuple[str, ...], default: str) -> str:
    value = raw.get(key, default)
    if value not in allowed:
        raise _fail("topo", f"`{key}` precisa um de: {', '.join(allowed)}")
    return value


def load_manifest(
    path: Path, *, base: Path | None = None, home: str | None = None
) -> Manifest:
    """Le e valida o manifesto; nao toca em ssh nem no host de destino.

    `home` substitui o `~` dos caminhos (padrao: `$HOME`); so vale com `transport: local`.
    """
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ManifestError(f"nao li {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ManifestError(f"YAML invalido em {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ManifestError(f"{path}: topo precisa ser mapa")
    if raw.get("version") != 1:
        raise ManifestError(f"{path}: `version` precisa ser 1")

    if base is not None:
        root = Path(base)
    else:
        parents = path.resolve().parents
        root = parents[2] if len(parents) > 2 else path.resolve().parent
    transport = _choice(raw, "transport", TRANSPORTS, "ssh")
    host_home: str | None = None
    if transport == "local":
        host_home = home if home is not None else os.environ.get("HOME") or str(Path.home())
        host_home = _remote_path(host_home, "home")
    repos: list[RepoSpec] = []
    for index, item in enumerate(raw.get("repos") or []):
        where = f"repos[{index}]"
        if not isinstance(item, dict):
            raise _fail(where, "precisa ser mapa")
        name = _text(item, "name", where)
        local = Path(_text(item, "local", where))
        if not local.is_absolute():
            local = root / local
        remote = _remote(item.get("remote"), where)
        ssh_key = _ssh_key(item.get("ssh_key"), where)
        if ssh_key is not None and (remote is None or remote.startswith("/")):
            raise _fail(where, "`ssh_key` so acompanha `remote` com URL git")
        repos.append(
            RepoSpec(
                name=name,
                local=local,
                path=_host_path(_text(item, "path", where), where, host_home),
                remote=remote,
                branch=_text(item, "branch", where, "main"),
                owner=_text(item, "owner", where, "nas"),
                group=_text(item, "group", where, "nas"),
                ssh_key=ssh_key,
                manage=_bool(item, "manage", where, True),
            )
        )
    names = [r.name for r in repos]
    if not names or len(set(names)) != len(names):
        raise ManifestError("`repos` precisa de nomes unicos e nao vazio")
    by_name = {r.name: r for r in repos}

    def repo(name: str, where: str) -> RepoSpec:
        if name not in by_name:
            raise _fail(where, f"repo desconhecido: {name}")
        return by_name[name]

    def file_spec(item: object, index: int, kind: str) -> FileSpec:
        where = f"{kind}[{index}]"
        if not isinstance(item, dict):
            raise _fail(where, "precisa ser mapa")
        name = _text(item, "name", where)
        link = _bool(item, "link", where, False)
        scope = _text(item, "scope", where, "system")
        if scope not in ("system", "user"):
            raise _fail(where, "`scope` precisa ser system ou user")
        return FileSpec(
            kind=kind,
            name=name,
            repo=repo(_text(item, "repo", where), where),
            source=_relative(_text(item, "source", where), where),
            dest=_host_path(_text(item, "dest", where), where, host_home),
            scope=scope,
            owner=_text(item, "owner", where, "root" if scope == "system" else "nas"),
            group=_text(item, "group", where, "root" if scope == "system" else "nas"),
            mode=_mode(item, where, required=not link),
            link=link,
            enable=_bool(item, "enable", where, False),
            start=_bool(item, "start", where, False),
            restart=_bool(item, "restart", where, kind == "unit"),
            restart_target=item.get("restart_target"),
        )

    units = tuple(file_spec(i, n, "unit") for n, i in enumerate(raw.get("units") or []))
    dropins = tuple(
        file_spec(i, n, "dropin") for n, i in enumerate(raw.get("dropins") or [])
    )
    files = tuple(file_spec(i, n, "file") for n, i in enumerate(raw.get("files") or []))

    symlinks: list[SymlinkSpec] = []
    for index, item in enumerate(raw.get("symlinks") or []):
        where = f"symlinks[{index}]"
        if not isinstance(item, dict):
            raise _fail(where, "precisa ser mapa")
        scope = _text(item, "scope", where, "system")
        if scope not in ("system", "user"):
            raise _fail(where, "`scope` precisa ser system ou user")
        symlinks.append(
            SymlinkSpec(
                name=_text(item, "name", where),
                repo=repo(_text(item, "repo", where), where),
                source=_relative(_text(item, "source", where), where),
                dest=_host_path(_text(item, "dest", where), where, host_home),
                scope=scope,
            )
        )

    stacks: list[StackSpec] = []
    for index, item in enumerate(raw.get("stacks") or []):
        where = f"stacks[{index}]"
        if not isinstance(item, dict):
            raise _fail(where, "precisa ser mapa")
        env_file = item.get("env_file")
        if env_file is not None:
            env_file = _host_path(str(env_file), where, host_home)
        stacks.append(
            StackSpec(
                name=_text(item, "name", where),
                repo=repo(_text(item, "repo", where), where),
                file=_relative(_text(item, "file", where), where),
                project=_text(item, "project", where),
                up=_bool(item, "up", where, True),
                env_file=env_file,
                build=_bool(item, "build", where, False),
            )
        )

    manager = _choice(raw, "package_manager", PACKAGE_MANAGERS, "none")
    packages: list[PackageSpec] = []
    for index, item in enumerate(raw.get("packages") or []):
        where = f"packages[{index}]"
        optional = False
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = _text(item, "name", where)
            optional = _bool(item, "optional", where, False)
        else:
            raise _fail(where, "precisa texto ou mapa")
        if not name.strip():
            raise _fail(where, "`name` precisa texto nao vazio")
        packages.append(PackageSpec(name=name, manager=manager, optional=optional))
    package_names = [p.name for p in packages]
    if len(set(package_names)) != len(package_names):
        raise ManifestError("`packages` precisa de nomes unicos")

    dests = [s.dest for s in units + dropins + files + tuple(symlinks)]
    if len(dests) != len(set(dests)):
        raise ManifestError("destino repetido em units/dropins/files/symlinks")
    return Manifest(
        transport=transport,
        ssh=_text(raw, "ssh", "topo", "nas"),
        package_manager=manager,
        repos=tuple(repos),
        units=units,
        dropins=dropins,
        symlinks=tuple(symlinks),
        files=files,
        stacks=tuple(stacks),
        packages=tuple(packages),
        root=root,
    )
