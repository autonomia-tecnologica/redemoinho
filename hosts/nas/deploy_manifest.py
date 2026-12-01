"""Manifesto do deploy do NAS: leitura e validacao do `deploy.yaml`."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml

MANIFEST = "deploy.yaml"
GIT_URL = re.compile(
    r"^(?:https?|ssh)://[^\s]+$|^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+:[^\s]+$"
)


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
class Manifest:
    ssh: str
    repos: tuple[RepoSpec, ...]
    units: tuple[FileSpec, ...]
    dropins: tuple[FileSpec, ...]
    symlinks: tuple[SymlinkSpec, ...]
    stacks: tuple[StackSpec, ...]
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


def _remote(value: object, where: str) -> str | None:
    """Remote local (caminho absoluto no NAS) ou URL git (pull pela rede)."""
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
        raise _fail(where, "`ssh_key` precisa caminho absoluto no NAS")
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


def load_manifest(path: Path, *, base: Path | None = None) -> Manifest:
    """Le e valida o manifesto; nao toca em ssh nem no NAS."""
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
                path=_remote_path(_text(item, "path", where), where),
                remote=remote,
                branch=_text(item, "branch", where, "main"),
                owner=_text(item, "owner", where, "nas"),
                group=_text(item, "group", where, "nas"),
                ssh_key=ssh_key,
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
            dest=_remote_path(_text(item, "dest", where), where),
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
                dest=_remote_path(_text(item, "dest", where), where),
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
            env_file = _remote_path(str(env_file), where)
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

    dests = [s.dest for s in units + dropins + tuple(symlinks)]
    if len(dests) != len(set(dests)):
        raise ManifestError("destino repetido em units/dropins/symlinks")
    return Manifest(
        ssh=_text(raw, "ssh", "topo", "nas"),
        repos=tuple(repos),
        units=units,
        dropins=dropins,
        symlinks=tuple(symlinks),
        stacks=tuple(stacks),
        root=root,
    )
