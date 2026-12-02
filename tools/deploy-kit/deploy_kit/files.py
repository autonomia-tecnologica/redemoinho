"""Arquivos, units, drop-ins e symlinks: check e aplicacao byte a byte."""

from __future__ import annotations

import posixpath
from typing import Callable

from deploy_kit.manifest import FileSpec, RepoSpec, SymlinkSpec
from deploy_kit.report import ACTION, DRIFT, ERROR, OK, Item
from deploy_kit.runner import Result

Run = Callable[..., Result]
SECTIONS = {"unit": "units", "dropin": "drop-ins", "file": "files"}


def section_of(spec: FileSpec) -> str:
    return SECTIONS[spec.kind]


class FileOps:
    def __init__(self, run: Run, local: object) -> None:
        self._run = run
        self._local = local

    def read_source(
        self, repo: RepoSpec, source: str, rev: str | None
    ) -> bytes | None:
        if rev:
            result = self._local.run(
                ["git", "-C", str(repo.local), "show", f"{rev}:{source}"]
            )
            return result.stdout if result.ok else None
        try:
            return (repo.local / source).read_bytes()
        except OSError:
            return None

    def remote_state(self, path: str, root: bool) -> tuple[bytes | None, str | None]:
        content = self._run(["cat", path], root=root)
        if not content.ok:
            return None, None
        attrs = self._run(["stat", "-c", "%a %U %G", path], root=root)
        return content.stdout, attrs.text.strip() if attrs.ok else None

    @staticmethod
    def attrs_ok(spec: FileSpec, attrs: str | None) -> bool:
        if attrs is None or spec.mode is None:
            return False
        parts = attrs.split()
        if len(parts) != 3:
            return False
        mode, owner, group = parts
        try:
            same_mode = int(mode, 8) == int(spec.mode, 8)
        except ValueError:
            same_mode = False
        return same_mode and owner == spec.owner and group == spec.group

    def check_file(self, spec: FileSpec, source_rev: str | None) -> list[Item]:
        section = section_of(spec)
        source = self.read_source(spec.repo, spec.source, source_rev)
        if source is None:
            return [
                Item(section, spec.dest, ERROR, f"fonte ausente no repo local: {spec.source}")
            ]
        if spec.link:
            link = self._run(["readlink", spec.dest], root=spec.root)
            if not link.ok:
                return [Item(section, spec.dest, DRIFT, f"link ausente -> {spec.target}")]
            if link.text.strip() != spec.target:
                return [
                    Item(section, spec.dest, DRIFT, f"link aponta para {link.text.strip()}")
                ]
            if not self._run(["test", "-e", spec.target], root=spec.root).ok:
                return [Item(section, spec.dest, DRIFT, "alvo do link nao existe")]
            return [Item(section, spec.dest, OK, spec.target)]
        content, attrs = self.remote_state(spec.dest, spec.root)
        if content is None:
            if self._run(["test", "-e", spec.dest], root=spec.root).ok:
                return [Item(section, spec.dest, ERROR, "sem leitura (sudo -n)")]
            return [Item(section, spec.dest, DRIFT, "arquivo ausente")]
        if content != source:
            return [Item(section, spec.dest, DRIFT, f"conteudo difere ({spec.source})")]
        if not self.attrs_ok(spec, attrs):
            return [
                Item(
                    section,
                    spec.dest,
                    DRIFT,
                    f"modo/dono difere ({spec.mode} {spec.owner}:{spec.group})",
                )
            ]
        return [Item(section, spec.dest, OK, attrs or "")]

    def check_symlink(self, spec: SymlinkSpec, source_rev: str | None) -> list[Item]:
        if self.read_source(spec.repo, spec.source, source_rev) is None:
            return [Item("symlinks", spec.dest, ERROR, f"fonte ausente: {spec.source}")]
        link = self._run(["readlink", spec.dest], root=spec.root)
        if not link.ok:
            return [Item("symlinks", spec.dest, DRIFT, f"link ausente -> {spec.target}")]
        if link.text.strip() != spec.target:
            return [
                Item("symlinks", spec.dest, DRIFT, f"link aponta para {link.text.strip()}")
            ]
        if not self._run(["test", "-e", spec.target], root=spec.root).ok:
            return [Item("symlinks", spec.dest, DRIFT, "alvo do link nao existe")]
        return [Item("symlinks", spec.dest, OK, spec.target)]

    def install_file(self, spec: FileSpec, source: bytes) -> Result:
        argv = ["install", "-D", "-m", spec.mode or "0644"]
        if spec.root:
            argv += ["-o", spec.owner, "-g", spec.group]
        argv += ["/dev/stdin", spec.dest]
        return self._run(argv, root=spec.root, stdin=source)

    def fix_attrs(self, spec: FileSpec) -> None:
        if spec.root:
            self._run(["chown", f"{spec.owner}:{spec.group}", spec.dest], root=True)
        if spec.mode:
            self._run(["chmod", spec.mode, spec.dest], root=spec.root)

    def link_install(self, dest: str, target: str, root: bool) -> bool:
        parent = posixpath.dirname(dest)
        if not self._run(["mkdir", "-p", parent], root=root).ok:
            return False
        return self._run(["ln", "-sfn", target, dest], root=root).ok

    @staticmethod
    def path_changed(
        repo: RepoSpec, source: str, changed_paths: dict[str, set[str] | None]
    ) -> bool:
        changed = changed_paths.get(repo.name, set())
        return changed is None or source in changed

    def apply_file(
        self,
        spec: FileSpec,
        source_rev: str | None,
        changed_paths: dict[str, set[str] | None],
        force_all: bool,
    ) -> tuple[bool, Item | None]:
        section = section_of(spec)
        source = self.read_source(spec.repo, spec.source, source_rev)
        if source is None:
            return False, Item(section, spec.dest, ERROR, f"fonte ausente: {spec.source}")
        source_changed = force_all or self.path_changed(
            spec.repo, spec.source, changed_paths
        )
        if spec.link:
            link = self._run(["readlink", spec.dest], root=spec.root)
            if link.ok and link.text.strip() == spec.target:
                return source_changed, None
            if not self.link_install(spec.dest, spec.target, spec.root):
                return False, Item(section, spec.dest, ERROR, "falhei ao criar o link")
            return True, Item(section, spec.dest, ACTION, f"link -> {spec.target}")
        content, attrs = self.remote_state(spec.dest, spec.root)
        if content is None:
            result = self.install_file(spec, source)
            if not result.ok:
                return False, Item(section, spec.dest, ERROR, result.err.strip())
            return True, Item(section, spec.dest, ACTION, "instalado")
        if content != source:
            result = self.install_file(spec, source)
            if not result.ok:
                return False, Item(section, spec.dest, ERROR, result.err.strip())
            return True, Item(section, spec.dest, ACTION, "conteudo atualizado")
        if not self.attrs_ok(spec, attrs):
            self.fix_attrs(spec)
            return True, Item(section, spec.dest, ACTION, "modo/dono corrigido")
        return source_changed, None

    def apply_symlink(
        self, spec: SymlinkSpec, source_rev: str | None
    ) -> Item | None:
        if self.read_source(spec.repo, spec.source, source_rev) is None:
            return Item("symlinks", spec.dest, ERROR, f"fonte ausente: {spec.source}")
        link = self._run(["readlink", spec.dest], root=spec.root)
        if link.ok and link.text.strip() == spec.target:
            return None
        if not self.link_install(spec.dest, spec.target, spec.root):
            return Item("symlinks", spec.dest, ERROR, "falhei ao criar o link")
        return Item("symlinks", spec.dest, ACTION, f"link -> {spec.target}")
