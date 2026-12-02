"""Motor comum do deploy: check, plan, apply e rollback (sem CLI)."""

from __future__ import annotations

import sys
from dataclasses import replace
from typing import Sequence

from deploy_kit.compose import ComposeOps
from deploy_kit.files import FileOps
from deploy_kit.manifest import FileSpec, Manifest, RepoSpec
from deploy_kit.packages import PackageOps
from deploy_kit.report import ACTION, DRIFT, ERROR, OK, Item, Report
from deploy_kit.repos import RepoManager, ssh_command
from deploy_kit.runner import LocalRunner, Result
from deploy_kit.systemd import SystemdOps


class Deploy:
    def __init__(
        self,
        manifest: Manifest,
        *,
        remote: object,
        local: object | None = None,
        require_root: bool = True,
    ) -> None:
        self.manifest = manifest
        self.remote = remote
        self.local = local or LocalRunner()
        self.require_root = require_root
        self.repos = RepoManager(self._run, manifest.repos)
        self.files = FileOps(self._run, self.local)
        self.compose = ComposeOps(self._run, self.files)
        self.systemd = SystemdOps(self._run)
        self.packages = PackageOps(self._run)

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
            detail = f"host {current[:12]}, local {expected[:12]}"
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

    def check(
        self,
        *,
        expected_heads: dict[str, str] | None = None,
        source_rev: str | None = None,
        include_packages: bool = True,
    ) -> Report:
        report = Report("check", [])
        if self.require_root and not self._ensure_sudo():
            report.add("root", "sudo", ERROR, "sem sudo no host; rode num terminal")
            return report
        heads = expected_heads or {
            repo.name: self._local_head(repo)
            for repo in self.manifest.repos
            if repo.manage
        }
        for repo in self.manifest.repos:
            if not repo.manage:
                continue
            report.items.extend(
                self._repo_check(
                    repo,
                    heads.get(repo.name),
                    allow_detached=source_rev is not None,
                )
            )
        for spec in self.manifest.units:
            report.items.extend(self.files.check_file(spec, source_rev))
        for spec in self.manifest.dropins:
            report.items.extend(self.files.check_file(spec, source_rev))
        for spec in self.manifest.files:
            report.items.extend(self.files.check_file(spec, source_rev))
        for spec in self.manifest.symlinks:
            report.items.extend(self.files.check_symlink(spec, source_rev))
        for stack in self.manifest.stacks:
            report.items.extend(self.compose.check(stack, source_rev))
        if include_packages:
            report.items.extend(self.packages.check(self.manifest.packages))
        return report

    def plan(
        self,
        *,
        expected_heads: dict[str, str] | None = None,
        source_rev: str | None = None,
    ) -> Report:
        report = self.check(
            expected_heads=expected_heads, source_rev=source_rev, include_packages=True
        )
        report.mode = "plan"
        return report

    # -- apply --------------------------------------------------------------

    def _ensure_sudo(self) -> bool:
        if self._run(["true"], root=True).ok:
            return True
        if not sys.stdin.isatty():
            return False
        if not self._run(["true"], root=True, tty=True, interactive=True).ok:
            return False
        # Confere que o `sudo -v` liberou o `sudo -n` da próxima sessão (timestamp global).
        return self._run(["true"], root=True).ok

    def _apply_systemd(
        self,
        changed_units: list[FileSpec],
        changed_dropins: list[FileSpec],
    ) -> list[Item]:
        return self.systemd.apply(changed_units, changed_dropins, self.manifest.units)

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
        managed = [repo for repo in self.manifest.repos if repo.manage]
        # Repo nao gerenciado e fonte local: tudo pode ter mudado, mas sem restart em massa.
        changed_paths: dict[str, set[str] | None] = {
            repo.name: (None if force_all else set())
            for repo in self.manifest.repos
            if not repo.manage
        }
        if update_repos and managed:
            problems = self.repos.preflight()
            if problems:
                for problem in problems:
                    report.add("clones", problem.split(":", 1)[0], ERROR, problem)
                return report
        if self.require_root and not self._ensure_sudo():
            report.add("root", "sudo", ERROR, "sem sudo no host; rode num terminal")
            return report
        if update_repos and managed:
            for repo in managed:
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

        changed_units: list[FileSpec] = []
        changed_dropins: list[FileSpec] = []
        for spec in self.manifest.units:
            changed, item = self.files.apply_file(spec, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
            if changed:
                changed_units.append(spec)
        for spec in self.manifest.dropins:
            changed, item = self.files.apply_file(spec, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
            if changed:
                changed_dropins.append(spec)
        for spec in self.manifest.files:
            _, item = self.files.apply_file(spec, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
        for spec in self.manifest.symlinks:
            item = self.files.apply_symlink(spec, source_rev)
            if item:
                report.items.append(item)

        report.items.extend(self._apply_systemd(changed_units, changed_dropins))
        for stack in self.manifest.stacks:
            _, item = self.compose.apply(stack, source_rev, changed_paths, force_all)
            if item:
                report.items.append(item)
        report.items.extend(self.packages.manual_changes(self.manifest.packages))
        if final_check:
            final = self.check(
                expected_heads=expected_heads,
                source_rev=source_rev,
                include_packages=False,
            )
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
        managed = [repo for repo in self.manifest.repos if repo.manage]
        if not managed:
            report.add("rollback", rev, ERROR, "nenhum repo gerenciado no manifesto")
            return report
        missing = [repo.name for repo in managed if not self._rev_exists(repo, rev)]
        if missing:
            report.add("rollback", rev, ERROR, "rev ausente em: " + ", ".join(missing))
            return report
        dirty = [repo.path for repo in managed if self.repos.state(repo)[2]]
        if dirty:
            report.add("rollback", rev, ERROR, "clone sujo: " + ", ".join(dirty))
            return report
        if not self._ensure_sudo():
            report.add("root", "sudo", ERROR, "sem sudo no host")
            return report
        for repo in managed:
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
            expected_heads={repo.name: rev for repo in managed},
            source_rev=rev,
        )
        report.items.extend(final.items)
        return report
