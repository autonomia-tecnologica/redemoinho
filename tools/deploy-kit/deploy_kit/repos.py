"""Clones do host: estado, preflight e garantia (clone/pull)."""

from __future__ import annotations

import shlex
from typing import Callable, Sequence

from deploy_kit.manifest import RepoSpec
from deploy_kit.runner import Result

Run = Callable[..., Result]


def ssh_command(repo: RepoSpec) -> str | None:
    """Comando SSH fixado no clone quando o remote e URL git com deploy key."""
    if not repo.ssh_key:
        return None
    return f"ssh -i {shlex.quote(repo.ssh_key)} -o IdentitiesOnly=yes"


def is_local_remote(repo: RepoSpec) -> bool:
    return bool(repo.remote and repo.remote.startswith("/"))


class RepoManager:
    def __init__(self, run: Run, repos: Sequence[RepoSpec]) -> None:
        self._run = run
        self.repos = tuple(repo for repo in repos if repo.manage)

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
            if is_local_remote(repo):
                if not exists and not self._run(["test", "-d", repo.remote]).ok:
                    problems.append(f"{repo.path}: remote inacessivel ({repo.remote})")
            elif repo.ssh_key and not self._run(["test", "-f", repo.ssh_key]).ok:
                problems.append(f"{repo.path}: deploy key ausente ({repo.ssh_key})")
            elif exists:
                origin = self._run(
                    ["git", "-C", repo.path, "remote", "get-url", "origin"]
                )
                if not origin.ok or origin.text.strip() != repo.remote:
                    problems.append(
                        f"{repo.path}: origin difere; rode "
                        "ansible/scripts/nas/bin/migrate-public-remote.sh antes do apply"
                    )
        return problems

    def _pin_ssh(self, repo: RepoSpec) -> bool:
        """Mantem `core.sshCommand` apontando para a deploy key do manifesto."""
        command = ssh_command(repo)
        if command is None:
            return True
        current = self._run(
            ["git", "-C", repo.path, "config", "--get", "core.sshCommand"]
        )
        if current.ok and current.text.strip() == command:
            return True
        return self._run(
            ["git", "-C", repo.path, "config", "core.sshCommand", command]
        ).ok

    def _remote_reachable(self, repo: RepoSpec) -> bool:
        """Confere a URL git antes de mexer no clone, para nao trocar o origin a toa."""
        if is_local_remote(repo):
            return True
        argv = ["git"]
        command = ssh_command(repo)
        if command is not None:
            argv += ["-c", f"core.sshCommand={command}"]
        argv += [
            "ls-remote",
            "--exit-code",
            str(repo.remote),
            f"refs/heads/{repo.branch}",
        ]
        return self._run(argv).ok

    def ensure(
        self, repo: RepoSpec
    ) -> tuple[bool, str | None, str | None, set[str] | None]:
        exists, old, dirty = self.state(repo)
        if repo.remote is None:
            return False, old, old, None
        if not self._remote_reachable(repo):
            return False, old, old, None
        command = ssh_command(repo)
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
            clone = ["git", "clone", "--branch", repo.branch]
            if command is not None:
                clone += ["-c", f"core.sshCommand={command}"]
            clone += [repo.remote, repo.path]
            cloned = self._run(clone)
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
        if not self._pin_ssh(repo):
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
