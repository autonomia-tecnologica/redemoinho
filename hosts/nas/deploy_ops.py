"""Operacoes do deploy do NAS: check, apply e rollback (sem CLI)."""

from __future__ import annotations

import json
import posixpath
from dataclasses import replace
from typing import Sequence

import yaml

from deploy_manifest import FileSpec, Manifest, RepoSpec, StackSpec, SymlinkSpec
from deploy_report import ACTION, DRIFT, ERROR, OK, Item, Report
from deploy_repos import RepoManager, ssh_command
from deploy_runners import LocalRunner, Result


class Deploy:
    def __init__(
        self, manifest: Manifest, *, remote: object, local: object | None = None
    ) -> None:
        self.manifest = manifest
        self.remote = remote
        self.local = local or LocalRunner()
        self.repos = RepoManager(self._run, manifest.repos)

    # -- utilidades ---------------------------------------------------------

    def _run(
        self,
        argv: Sequence[str],
        *,
        root=False,
        stdin=None,
        tty=False,
        interactive=False,
    ) -> Result:
        return self.remote.run(
            argv, root=root, stdin=stdin, tty=tty, interactive=interactive
        )

    def _local(self, argv: Sequence[str]) -> Result:
        return self.local.run(argv)

    def _local_head(self, repo: RepoSpec) -> str | None:
        result = self._local(
            ["git", "-C", str(repo.local), "rev-parse", "--verify", "HEAD"]
        )
        return result.text.strip() if result.ok else None

    def _read_source(self, repo: RepoSpec, source: str, rev: str | None) -> bytes | None:
        if rev:
            result = self._local(
                ["git", "-C", str(repo.local), "show", f"{rev}:{source}"]
            )
            return result.stdout if result.ok else None
        try:
            return (repo.local / source).read_bytes()
        except OSError:
            return None

    def _remote_state(self, path: str, root: bool) -> tuple[bytes | None, str | None]:
        content = self._run(["cat", path], root=root)
        if not content.ok:
            return None, None
        attrs = self._run(["stat", "-c", "%a %U %G", path], root=root)
        return content.stdout, attrs.text.strip() if attrs.ok else None

    def _attrs_ok(self, spec: FileSpec, attrs: str | None) -> bool:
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

    # -- check --------------------------------------------------------------

    def _repo_check(
        self, repo: RepoSpec, expected: str | None, *, allow_detached: bool = False
    ) -> list[Item]:
        items: list[Item] = []
        head = self._run(["git", "-C", repo.path, "rev-parse", "--verify", "HEAD"])
        if not head.ok:
            items.append(Item("clones", repo.path, DRIFT, "clone ausente"))
            if repo.remote is None:
                items.append(
                    Item("clones", repo.path, ERROR, "remote nao declarado (bare pendente)")
                )
            return items
        current = head.text.strip()
        detail = current[:12]
        status = OK
        if expected is None:
            items.append(
                Item("clones", repo.path, ERROR, f"HEAD local indisponivel ({repo.local})")
            )
            return items
        if current != expected:
            status = DRIFT
            detail = f"NAS {current[:12]}, local {expected[:12]}"
        dirty = self._run(["git", "-C", repo.path, "status", "--porcelain"])
        if not dirty.ok or dirty.text.strip():
            status = DRIFT
            detail = f"{detail}; clone sujo"
        branch = self._run(
            ["git", "-C", repo.path, "rev-parse", "--abbrev-ref", "HEAD"]
        )
        branch_name = branch.text.strip() if branch.ok else "?"
        if not allow_detached and branch_name != repo.branch:
            status = DRIFT
            detail = f"{detail}; branch {branch_name or '?'}"
        if repo.remote is None:
            items.append(
                Item("clones", repo.path, ERROR, "remote nao declarado (bare pendente)")
            )
        else:
            origin = self._run(
                ["git", "-C", repo.path, "remote", "get-url", "origin"]
            )
            if not origin.ok or origin.text.strip() != repo.remote:
                status = DRIFT
                detail = f"{detail}; origin difere"
                items.append(Item("clones", repo.path, status, detail))
                return items
            command = ssh_command(repo)
            if command is not None:
                pinned = self._run(
                    ["git", "-C", repo.path, "config", "--get", "core.sshCommand"]
                )
                if not pinned.ok or pinned.text.strip() != command:
                    status = DRIFT
                    detail = f"{detail}; core.sshCommand difere"
        items.append(Item("clones", repo.path, status, detail))
        return items

    def _file_check(self, spec: FileSpec, source_rev: str | None) -> list[Item]:
        section = "units" if spec.kind == "unit" else "drop-ins"
        source = self._read_source(spec.repo, spec.source, source_rev)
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
        content, attrs = self._remote_state(spec.dest, spec.root)
        if content is None:
            if self._run(["test", "-e", spec.dest], root=spec.root).ok:
                return [Item(section, spec.dest, ERROR, "sem leitura (sudo -n)")]
            return [Item(section, spec.dest, DRIFT, "arquivo ausente")]
        if content != source:
            return [Item(section, spec.dest, DRIFT, f"conteudo difere ({spec.source})")]
        if not self._attrs_ok(spec, attrs):
            return [
                Item(
                    section,
                    spec.dest,
                    DRIFT,
                    f"modo/dono difere ({spec.mode} {spec.owner}:{spec.group})",
                )
            ]
        return [Item(section, spec.dest, OK, attrs or "")]

    def _symlink_check(self, spec: SymlinkSpec, source_rev: str | None) -> list[Item]:
        if self._read_source(spec.repo, spec.source, source_rev) is None:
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

    def _stack_services(self, stack: StackSpec, source_rev: str | None) -> list[str]:
        raw = self._read_source(stack.repo, stack.file, source_rev)
        if raw is None:
            return []
        data = yaml.safe_load(raw.decode("utf-8")) or {}
        services = data.get("services") or {}
        return list(services) if isinstance(services, dict) else []

    def _compose(self, stack: StackSpec, *args: str) -> Result:
        argv = ["docker", "compose", "-f", stack.target, "-p", stack.project]
        if stack.env_file:
            argv += ["--env-file", stack.env_file]
        argv += list(args)
        return self._run(argv)

    @staticmethod
    def _parse_ps(raw: str) -> list[dict]:
        text = raw.strip()
        if not text:
            return []
        try:
            data = json.loads(text)
            return data if isinstance(data, list) else [data]
        except json.JSONDecodeError:
            return [json.loads(line) for line in text.splitlines() if line.strip()]

    def _stack_check(self, stack: StackSpec, source_rev: str | None) -> list[Item]:
        if not stack.up:
            return [Item("stacks", stack.name, OK, "declarado (sem up)")]
        services = self._stack_services(stack, source_rev)
        if not services:
            return [
                Item("stacks", stack.name, ERROR, f"compose local ausente/vazio: {stack.file}")
            ]
        if not self._run(["test", "-f", stack.target]).ok:
            return [
                Item("stacks", stack.name, DRIFT, f"compose ausente no NAS: {stack.target}")
            ]
        if stack.env_file and not self._run(["test", "-r", stack.env_file]).ok:
            return [
                Item("stacks", stack.name, DRIFT, f"env_file ausente: {stack.env_file}")
            ]
        result = self._compose(stack, "ps", "--format", "json")
        if not result.ok:
            detail = result.err.strip().splitlines()[-1] if result.err.strip() else "ps falhou"
            return [Item("stacks", stack.name, ERROR, detail)]
        try:
            records = self._parse_ps(result.text)
        except json.JSONDecodeError:
            return [Item("stacks", stack.name, ERROR, "docker compose ps: JSON invalido")]
        running = {
            record.get("Service") for record in records if record.get("State") == "running"
        }
        missing = [service for service in services if service not in running]
        if missing:
            return [Item("stacks", stack.name, DRIFT, "fora do ar: " + ", ".join(missing))]
        return [Item("stacks", stack.name, OK, f"{len(services)} servico(s) rodando")]

    def check(
        self,
        *,
        expected_heads: dict[str, str] | None = None,
        source_rev: str | None = None,
    ) -> Report:
        report = Report("check", [])
        if not self._ensure_sudo():
            report.add("root", "sudo", ERROR, "sem sudo no NAS; rode num terminal")
            return report
        heads = expected_heads or {
            repo.name: self._local_head(repo) for repo in self.manifest.repos
        }
        for repo in self.manifest.repos:
            report.items.extend(
                self._repo_check(
                    repo,
                    heads.get(repo.name),
                    allow_detached=source_rev is not None,
                )
            )
        for spec in self.manifest.units:
            report.items.extend(self._file_check(spec, source_rev))
        for spec in self.manifest.dropins:
            report.items.extend(self._file_check(spec, source_rev))
        for spec in self.manifest.symlinks:
            report.items.extend(self._symlink_check(spec, source_rev))
        for stack in self.manifest.stacks:
            report.items.extend(self._stack_check(stack, source_rev))
        return report

    # -- apply --------------------------------------------------------------

    def _ensure_sudo(self) -> bool:
        if self._run(["true"], root=True).ok:
            return True
        if not self._run(["true"], root=True, tty=True, interactive=True).ok:
            return False
        # Confere que o `sudo -v` liberou o `sudo -n` da próxima sessão (timestamp global).
        return self._run(["true"], root=True).ok

    def _install_file(self, spec: FileSpec, source: bytes) -> Result:
        argv = ["install", "-D", "-m", spec.mode or "0644"]
        if spec.root:
            argv += ["-o", spec.owner, "-g", spec.group]
        argv += ["/dev/stdin", spec.dest]
        return self._run(argv, root=spec.root, stdin=source)

    def _fix_attrs(self, spec: FileSpec) -> None:
        if spec.root:
            self._run(["chown", f"{spec.owner}:{spec.group}", spec.dest], root=True)
        if spec.mode:
            self._run(["chmod", spec.mode, spec.dest], root=spec.root)

    def _link_install(self, dest: str, target: str, root: bool) -> bool:
        parent = posixpath.dirname(dest)
        if not self._run(["mkdir", "-p", parent], root=root).ok:
            return False
        return self._run(["ln", "-sfn", target, dest], root=root).ok

    @staticmethod
    def _path_changed(
        repo: RepoSpec, source: str, changed_paths: dict[str, set[str] | None]
    ) -> bool:
        changed = changed_paths.get(repo.name, set())
        return changed is None or source in changed

    def _apply_file(
        self,
        spec: FileSpec,
        source_rev: str | None,
        changed_paths: dict[str, set[str] | None],
        force_all: bool,
    ) -> tuple[bool, Item | None]:
        section = "units" if spec.kind == "unit" else "drop-ins"
        source = self._read_source(spec.repo, spec.source, source_rev)
        if source is None:
            return False, Item(section, spec.dest, ERROR, f"fonte ausente: {spec.source}")
        source_changed = force_all or self._path_changed(
            spec.repo, spec.source, changed_paths
        )
        if spec.link:
            link = self._run(["readlink", spec.dest], root=spec.root)
            if link.ok and link.text.strip() == spec.target:
                return source_changed, None
            if not self._link_install(spec.dest, spec.target, spec.root):
                return False, Item(section, spec.dest, ERROR, "falhei ao criar o link")
            return True, Item(section, spec.dest, ACTION, f"link -> {spec.target}")
        content, attrs = self._remote_state(spec.dest, spec.root)
        if content is None:
            result = self._install_file(spec, source)
            if not result.ok:
                return False, Item(section, spec.dest, ERROR, result.err.strip())
            return True, Item(section, spec.dest, ACTION, "instalado")
        if content != source:
            result = self._install_file(spec, source)
            if not result.ok:
                return False, Item(section, spec.dest, ERROR, result.err.strip())
            return True, Item(section, spec.dest, ACTION, "conteudo atualizado")
        if not self._attrs_ok(spec, attrs):
            self._fix_attrs(spec)
            return True, Item(section, spec.dest, ACTION, "modo/dono corrigido")
        return source_changed, None

    def _systemctl(self, scope: str, *args: str) -> Result:
        argv = ["systemctl"] + (["--user"] if scope == "user" else []) + list(args)
        return self._run(argv, root=scope == "system")

    def _is_active(self, scope: str, unit: str) -> bool:
        return self._systemctl(scope, "is-active", unit).ok

    def _is_enabled(self, scope: str, unit: str) -> bool:
        result = self._systemctl(scope, "is-enabled", unit)
        return result.ok and result.text.strip() in (
            "enabled", "enabled-runtime", "static", "alias"
        )

    def _apply_systemd(
        self,
        changed_units: list[FileSpec],
        changed_dropins: list[FileSpec],
    ) -> list[Item]:
        items: list[Item] = []
        scopes = {spec.scope for spec in changed_units + changed_dropins}
        for scope in sorted(scopes):
            if not self._systemctl(scope, "daemon-reload").ok:
                items.append(Item("systemd", scope, ERROR, "daemon-reload falhou"))
        restarted: set[tuple[str, str]] = set()
        for spec in changed_units:
            if not spec.restart:
                continue
            target = spec.restart_target or spec.name
            if not self._is_active(spec.scope, target):
                continue
            if (spec.scope, target) in restarted:
                continue
            if self._systemctl(spec.scope, "restart", target).ok:
                items.append(Item("systemd", target, ACTION, "reiniciado"))
                restarted.add((spec.scope, target))
            else:
                items.append(Item("systemd", target, ERROR, "restart falhou"))
        for spec in changed_dropins:
            if not spec.restart or not spec.restart_target:
                continue
            if (spec.scope, spec.restart_target) in restarted:
                continue
            if self._is_active(spec.scope, spec.restart_target):
                if self._systemctl(spec.scope, "restart", spec.restart_target).ok:
                    items.append(Item("systemd", spec.restart_target, ACTION, "reiniciado"))
                    restarted.add((spec.scope, spec.restart_target))
        for spec in self.manifest.units:
            if spec.enable and not self._is_enabled(spec.scope, spec.name):
                result = self._systemctl(spec.scope, "enable", spec.name)
                items.append(
                    Item(
                        "systemd",
                        spec.name,
                        ACTION if result.ok else ERROR,
                        "habilitado" if result.ok else "enable falhou",
                    )
                )
            if spec.start and not self._is_active(spec.scope, spec.name):
                result = self._systemctl(spec.scope, "start", spec.name)
                items.append(
                    Item(
                        "systemd",
                        spec.name,
                        ACTION if result.ok else ERROR,
                        "iniciado" if result.ok else "start falhou",
                    )
                )
        return items

    @staticmethod
    def _stack_changed(
        stack: StackSpec, changed_paths: dict[str, set[str] | None]
    ) -> bool:
        changed = changed_paths.get(stack.repo.name, set())
        if changed is None:
            return True
        directory = posixpath.dirname(stack.file)
        return any(
            path == stack.file or path.startswith(directory + "/") for path in changed
        )

    def _apply_stack(
        self,
        stack: StackSpec,
        source_rev: str | None,
        changed_paths: dict[str, set[str] | None],
        force_all: bool,
    ) -> tuple[bool, Item | None]:
        if not stack.up:
            return False, None
        if not self._stack_services(stack, source_rev):
            return False, Item("stacks", stack.name, ERROR, f"compose local ausente: {stack.file}")
        changed = force_all or self._stack_changed(stack, changed_paths)
        healthy = all(item.status == OK for item in self._stack_check(stack, source_rev))
        if not changed and healthy:
            return False, None
        args = ["up", "-d"] + (["--build"] if stack.build else [])
        result = self._compose(stack, *args)
        if not result.ok:
            detail = result.err.strip().splitlines()[-1] if result.err.strip() else "up -d falhou"
            return False, Item("stacks", stack.name, ERROR, detail)
        return True, Item("stacks", stack.name, ACTION, "up -d")

    def apply(
        self,
        *,
        update_repos: bool = True,
        source_rev: str | None = None,
        force_all: bool = False,
        final_check: bool = True,
        expected_heads: dict[str, str] | None = None,
    ) -> Report:
        report = Report("apply", [])
        if update_repos:
            problems = self.repos.preflight()
            if problems:
                for problem in problems:
                    report.add("clones", problem.split(":", 1)[0], ERROR, problem)
                return report
        if not self._ensure_sudo():
            report.add("root", "sudo", ERROR, "sem sudo no NAS; rode num terminal")
            return report
        changed_paths: dict[str, set[str] | None] = {}
        if update_repos:
            for repo in self.manifest.repos:
                ok, old, new, changed = self.repos.ensure(repo)
                if not ok:
                    detail = (
                        "remote nao declarado (bare pendente)"
                        if repo.remote is None
                        else "nao garanti o clone"
                    )
                    report.add("clones", repo.path, ERROR, detail)
                    return report
                changed_paths[repo.name] = changed
                if old is None:
                    report.add(
                        "clones", repo.path, ACTION,
                        f"clonado em {new[:12] if new else '?'}",
                    )
                elif old != new:
                    report.add("clones", repo.path, ACTION, f"{old[:12]} -> {new[:12]}")
                else:
                    report.add("clones", repo.path, OK, old[:12])
        else:
            for repo in self.manifest.repos:
                changed_paths[repo.name] = None if force_all else set()

        changed_units: list[FileSpec] = []
        changed_dropins: list[FileSpec] = []
        for spec in self.manifest.units:
            changed, item = self._apply_file(spec, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
            if changed:
                changed_units.append(spec)
        for spec in self.manifest.dropins:
            changed, item = self._apply_file(spec, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
            if changed:
                changed_dropins.append(spec)
        for spec in self.manifest.symlinks:
            if self._read_source(spec.repo, spec.source, source_rev) is None:
                report.add("symlinks", spec.dest, ERROR, f"fonte ausente: {spec.source}")
                continue
            link = self._run(["readlink", spec.dest], root=spec.root)
            if link.ok and link.text.strip() == spec.target:
                continue
            if not self._link_install(spec.dest, spec.target, spec.root):
                report.add("symlinks", spec.dest, ERROR, "falhei ao criar o link")
            else:
                report.add("symlinks", spec.dest, ACTION, f"link -> {spec.target}")

        report.items.extend(self._apply_systemd(changed_units, changed_dropins))
        for stack in self.manifest.stacks:
            _, item = self._apply_stack(stack, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
        if final_check:
            final = self.check(expected_heads=expected_heads, source_rev=source_rev)
            report.items.extend(
                replace(item, section="final:" + item.section) for item in final.items
            )
        return report

    # -- rollback -----------------------------------------------------------

    def _rev_exists(self, repo: RepoSpec, rev: str) -> bool:
        local = self._local(
            ["git", "-C", str(repo.local), "cat-file", "-e", f"{rev}^{{commit}}"]
        )
        remote = self._run(
            ["git", "-C", repo.path, "cat-file", "-e", f"{rev}^{{commit}}"]
        )
        return local.ok and remote.ok

    def rollback(self, rev: str) -> Report:
        report = Report("rollback", [])
        missing = [
            repo.name for repo in self.manifest.repos if not self._rev_exists(repo, rev)
        ]
        if missing:
            report.add("rollback", rev, ERROR, "rev ausente em: " + ", ".join(missing))
            return report
        dirty = [repo.path for repo in self.manifest.repos if self.repos.state(repo)[2]]
        if dirty:
            report.add("rollback", rev, ERROR, "clone sujo: " + ", ".join(dirty))
            return report
        if not self._ensure_sudo():
            report.add("root", "sudo", ERROR, "sem sudo no NAS")
            return report
        for repo in self.manifest.repos:
            result = self._run(["git", "-C", repo.path, "checkout", "--detach", rev])
            if not result.ok:
                report.add("rollback", repo.path, ERROR, "checkout falhou")
                return report
            report.add("rollback", repo.path, ACTION, f"checkout {rev[:12]}")
        applied = self.apply(
            update_repos=False, source_rev=rev, force_all=True, final_check=False
        )
        report.items.extend(applied.items)
        final = self.check(
            expected_heads={repo.name: rev for repo in self.manifest.repos},
            source_rev=rev,
        )
        report.items.extend(final.items)
        return report
