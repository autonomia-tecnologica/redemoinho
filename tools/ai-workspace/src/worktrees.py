"""Worktrees: create, list and remove through Herdr; merge stays git.

`herdr worktree` owns the checkout and the workspace. This module resolves a repo name, validates the
branch and prints what Herdr returned; it runs no `git worktree` itself. `merge` uses git because Herdr
does not merge. `.workspace.yaml` preparation (include, shared, setup) is not applied here: Herdr does
not cover it and the repository owns its own setup (see README).
"""
import os
import subprocess
import sys
from pathlib import Path

import herdr
import lib
from i18n import t

GIT_TIMEOUT = 120


class WorktreeError(RuntimeError):
    """A worktree operation cannot proceed; the message is already user-facing (i18n)."""

    def __init__(self, message, stderr=""):
        super().__init__(message)
        self.stderr = stderr


class MergeConflict(WorktreeError):
    """`git merge` stopped with conflicts; nothing was aborted or cleaned up."""


def _expand(value):
    return os.path.realpath(os.path.expanduser(value))


def _entry_path(entry):
    if isinstance(entry, str) and entry.strip():
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("path"), str) and entry["path"].strip():
        return entry["path"]
    return ""


def configured_repos():
    """(path, name) pairs the config names: main, groups, extras and the direct repos of the folder."""
    config = lib.read_config()
    found = []
    main = config.get("main")
    if isinstance(main, str) and main.strip():
        found.append(_expand(main))
    for section in ("groups", "relations"):
        groups = config.get(section)
        if isinstance(groups, dict):
            for entries in groups.values():
                if isinstance(entries, list):
                    found.extend(_expand(path) for path in map(_entry_path, entries) if path)
    extras = config.get("repos_extra")
    if isinstance(extras, list):
        found.extend(_expand(path) for path in map(_entry_path, extras) if path)
    folder = config.get("repos_folder")
    if isinstance(folder, str) and folder.strip():
        folder = _expand(folder)
        if os.path.isdir(folder):
            try:
                for entry in sorted(os.listdir(folder)):
                    path = os.path.join(folder, entry)
                    if os.path.isdir(os.path.join(path, ".git")):
                        found.append(path)
            except OSError:
                pass
    seen, result = set(), []
    for path in found:
        if path not in seen:
            seen.add(path)
            result.append(path)
    return [(path, os.path.basename(path.rstrip(os.sep))) for path in result]


def resolve_repo(value):
    """Path of a repo given as a path or as a name listed in the workspace config."""
    path = _expand(value)
    if os.path.isdir(path):
        return path
    for repo, name in configured_repos():
        if value in (name, os.path.basename(repo)):
            return repo
    raise WorktreeError(t("worktree.not_a_repo", repo=value))


def _require_repo(repo):
    try:
        run = subprocess.run(["git", "-C", repo, "rev-parse", "--is-inside-work-tree"],
                             capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        raise WorktreeError(t("worktree.not_a_repo", repo=repo))
    if run.returncode != 0:
        raise WorktreeError(t("worktree.not_a_repo", repo=repo))
    return repo


def validate_branch(branch):
    """Branch names that read as git/CLI options are refused before reaching Herdr."""
    parts = branch.replace("\\", "/").split("/") if isinstance(branch, str) else []
    if not isinstance(branch, str) or not branch or branch.startswith("-") \
            or any(c.isspace() for c in branch) or ".." in branch \
            or branch.startswith(("/", "\\")) or any(part in ("", ".", "..") for part in parts):
        raise WorktreeError(t("worktree.bad_branch", branch=str(branch)))
    return branch


def _git(repo, *args):
    """(rc, stdout, stderr) of `git -C repo *args`; exceptions become rc 1 with the message."""
    try:
        run = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                             timeout=GIT_TIMEOUT)
        return run.returncode, run.stdout, run.stderr
    except (OSError, subprocess.SubprocessError) as error:
        return 1, "", str(error)


def merge(repo, branch):
    """Merge `branch` into the main checkout with `--no-ff`; a conflict raises MergeConflict with
    git's stderr and leaves the repo as is (no abort, no cleanup). Returns git's stdout."""
    repo = _require_repo(resolve_repo(repo))
    rc, out, err = _git(repo, "merge", "--no-ff", branch)
    if rc != 0:
        detail = (err or out or "").strip()
        raise MergeConflict(t("worktree.merge_conflict", branch=branch, error=detail), stderr=detail)
    return out.strip()


def new(repo, branch, base=None, target=None):
    """Create and open the worktree through Herdr; return its checkout path."""
    repo = _require_repo(resolve_repo(repo))
    validate_branch(branch)
    return Path(herdr.worktree_create(repo, branch, base, target=target)["path"])


def list_worktrees(repo, target=None):
    """[{"path": ..., "branch": ..., "open_workspace_id": ...}] as Herdr reports them."""
    return herdr.worktree_list(_require_repo(resolve_repo(repo)), target=target)


def _find_worktree(repo, branch, target=None):
    for entry in list_worktrees(repo, target=target):
        if entry.get("branch") == branch:
            return entry
    raise WorktreeError(t("worktree.not_found", branch=branch))


def remove(repo, branch, force=False, target=None):
    """Remove the checkout through Herdr; `force` is passed only when the caller asked for it.

    Herdr removes a worktree by workspace id, so the worktree must be open as a Herdr workspace.
    Returns {"path": ..., "forced": bool}; the branch is left as Herdr leaves it.
    """
    repo = _require_repo(resolve_repo(repo))
    validate_branch(branch)
    entry = _find_worktree(repo, branch, target=target)
    workspace = entry.get("open_workspace_id") or ""
    if not workspace:
        raise WorktreeError(t("worktree.not_open", branch=branch, path=entry.get("path", "")))
    result = herdr.worktree_remove(workspace, force=force, target=target)
    return {"path": result["path"] or entry.get("path", ""), "forced": result["forced"]}


def _usage():
    print(t("worktree.usage"), file=sys.stderr)
    return 2


def main(argv):
    """CLI: new <repo> <branch> [base] · list <repo> · remove <repo> <branch> [--force] ·
    merge <repo> <branch>. Global Herdr options (`--machine`, `--session`, `--remote`) apply to
    the commands that talk to Herdr; `merge` is local git."""
    try:
        target, argv = herdr.Target.parse(argv)
    except ValueError:
        return _usage()
    if not argv:
        return _usage()
    command, args = argv[0], argv[1:]
    try:
        if command == "new" and len(args) in (2, 3):
            print(new(args[0], args[1], args[2] if len(args) > 2 else None, target=target))
        elif command == "list" and len(args) == 1:
            for entry in list_worktrees(args[0], target=target):
                print(f"{entry.get('branch') or '(detached)'}\t{entry.get('path', '')}")
        elif command == "remove" and len(args) in (2, 3) and args[2:] in ([], ["--force"]):
            result = remove(args[0], args[1], force=args[2:] == ["--force"], target=target)
            print(t("worktree.removed", path=result["path"]))
        elif command == "merge" and len(args) == 2:
            merge(args[0], args[1])
            print(t("worktree.merged", branch=args[1]))
        else:
            return _usage()
    except (WorktreeError, herdr.HerdrError) as error:
        print(error, file=sys.stderr)
        if getattr(error, "stderr", "") and str(error).find(error.stderr.strip()) < 0:
            print(error.stderr.strip(), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
