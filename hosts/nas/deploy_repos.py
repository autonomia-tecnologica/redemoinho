"""Clones do NAS: estado, preflight e garantia (clone/pull)."""

from __future__ import annotations

from typing import Callable, Sequence

from deploy_manifest import RepoSpec
from deploy_runners import Result

Run = Callable[..., Result]


class RepoManager:
    def __init__(self, run: Run, repos: Sequence[RepoSpec]) -> None:
        self._run = run
        self.repos = tuple(repos)

    def state(self, repo: RepoSpec) -> tuple[bool, str | None, bool]:
        head = self._run(["git", "-C", repo.path, "rev-parse", "--verify", "HEAD"])
        if not head.ok:
            return False, None, False
        dirty = self._run(["git", "-C", repo.path, "status", "--porcelain"])
        return True, head.text.strip(), bool(dirty.ok and dirty.text.strip())

    def preflight(self) -> list[str]:
        """Problemas que impedem o apply antes de qualquer escrita."""
        problems: list[str] = []
        for repo in self.repos:
            if repo.remote is None:
                problems.append(f"{repo.path}: remote nao declarado (bare pendente)")
                continue
            exists, _old, dirty = self.state(repo)
            if exists and dirty:
                problems.append(f"{repo.path}: clone sujo")
            if not exists and not self._run(["test", "-d", repo.remote]).ok:
                problems.append(f"{repo.path}: remote inacessivel ({repo.remote})")
        return problems

    def ensure(
        self, repo: RepoSpec
    ) -> tuple[bool, str | None, str | None, set[str] | None]:
        exists, old, dirty = self.state(repo)
        if repo.remote is None:
            return False, old, old, None
        if not exists:
            made = self._run(
                [
                    "install",
                    "-d",
                    "-m",
                    "0755",
                    "-o",
                    repo.owner,
                    "-g",
                    repo.group,
                    repo.path,
                ],
                root=True,
            )
            if not made.ok:
                return False, None, None, None
            cloned = self._run(
                ["git", "clone", "--branch", repo.branch, repo.remote, repo.path]
            )
            if not cloned.ok:
                return False, None, None, None
            head = self._run(["git", "-C", repo.path, "rev-parse", "--verify", "HEAD"])
            return True, None, head.text.strip() if head.ok else None, None
        if dirty:
            return False, old, old, None
        branch = self._run(["git", "-C", repo.path, "rev-parse", "--abbrev-ref", "HEAD"])
        if branch.ok and branch.text.strip() != repo.branch:
            back = self._run(["git", "-C", repo.path, "checkout", repo.branch])
            if not back.ok:
                return False, old, old, None
        origin = self._run(["git", "-C", repo.path, "remote", "get-url", "origin"])
        if not origin.ok or origin.text.strip() != repo.remote:
            changed = self._run(
                ["git", "-C", repo.path, "remote", "set-url", "origin", repo.remote]
            )
            if not changed.ok:
                return False, old, old, None
        pulled = self._run(
            ["git", "-C", repo.path, "pull", "--ff-only", "origin", repo.branch]
        )
        if not pulled.ok:
            return False, old, old, None
        head = self._run(["git", "-C", repo.path, "rev-parse", "--verify", "HEAD"])
        new = head.text.strip() if head.ok else None
        changed_paths: set[str] = set()
        if old and new and old != new:
            diff = self._run(["git", "-C", repo.path, "diff", "--name-only", old, new])
            if diff.ok:
                changed_paths = set(diff.text.splitlines())
        return True, old, new, changed_paths
