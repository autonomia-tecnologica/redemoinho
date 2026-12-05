"""Spaces: the person's own repos that `redemoinho backlog` covers, each with its backlog and its sessions.

A space is one repo: the core checkout (this repo) and every own repo in `instance/repos/<name>/`. Only
those enter: a repo is the person's when it sits directly in `instance/repos/` (the place the repo's
`ARCH.md` reserves for her own projects), is a real folder (no symlink), belongs to her and is a git
checkout. A third-party clone lives elsewhere and is never read, so its text never reaches a session as
if it were a task (prompt injection).

Each space has two files of its own:

- its backlog: `<repo>/BACKLOG.md` (gitignored in the repo; never created here for another repo);
- its session folder: `backlog/` for the core, and `backlog/repos/<name>/` inside the core checkout for
  any other repo, so no private folder is ever created inside another repo and nothing can be committed
  there by mistake. Every folder of that chain is 0700 and the person's (`sessions.folder_problem`).

Nothing here writes, except `ensure_sessions`, which creates the space's session folder (0700) on demand.
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path

import session as sessions
from i18n import t

BACKLOG_NAME = "BACKLOG.md"
OWN_REPOS = Path("instance", "repos")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


@dataclass(frozen=True)
class Space:
    name: str
    root: Path
    backlog: Path
    sessions: Path
    core: bool = False


def core_root():
    """The core checkout: the folder that holds `backlog/` (patched with `sessions.BASE` in the tests)."""
    return Path(os.path.abspath(sessions.BASE)).parent


def _own(folder, uid):
    try:
        info = os.lstat(folder)
    except OSError:
        return False
    return (not folder.is_symlink() and folder.is_dir() and info.st_uid == uid
            and NAME.match(folder.name) is not None and (folder / ".git").exists())


def discover(uid=None):
    """[Space]: the core first, then the own repos by name."""
    uid = os.getuid() if uid is None else uid
    root = core_root()
    base = Path(os.path.abspath(sessions.BASE))
    found = [Space(root.name, root, root / BACKLOG_NAME, base, core=True)]
    repos = root / OWN_REPOS
    if repos.is_dir() and not repos.is_symlink():
        for folder in sorted(repos.iterdir(), key=lambda p: p.name.lower()):
            if _own(folder, uid) and folder.name != root.name:
                found.append(Space(folder.name, folder, folder / BACKLOG_NAME,
                                   base / sessions.REPOS / folder.name))
    for space in found:              # one cycle: the old pending/ names become backlog/ (see sessions.migrate)
        sessions.migrate(space.sessions)
    return found


def select(spaces, name=None, cwd=None):
    """(space, error message): the space named by `--repo`, else the one whose folder holds `cwd`
    (the deepest, so `instance/repos/x` wins over the core), else the core."""
    if name:
        match = next((s for s in spaces if s.name == name), None)
        if match is None:
            return None, t("backlog.repo.unknown", name=name, known=", ".join(s.name for s in spaces))
        return match, None
    here = Path(os.path.abspath(cwd or os.getcwd()))
    inside = [s for s in spaces if here == s.root or s.root in here.parents]
    if inside:
        return max(inside, key=lambda s: len(s.root.parts)), None
    return spaces[0], None


def ensure_sessions(space):
    """Creates the space's session folder (and `backlog/repos/`) with mode 0700 when missing; returns
    the problem message when a folder of the chain cannot be trusted, else None."""
    chain = [space.sessions] if space.core else [space.sessions.parent.parent, space.sessions.parent,
                                                 space.sessions]
    for folder in chain:
        if not folder.exists() and not folder.is_symlink():
            folder.mkdir(mode=sessions.FOLDER_MODE)
            os.chmod(folder, sessions.FOLDER_MODE)
    return sessions.folder_problem(space.sessions)
