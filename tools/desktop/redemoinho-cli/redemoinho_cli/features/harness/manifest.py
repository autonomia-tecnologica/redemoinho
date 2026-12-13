"""What install touched, with backups, and how remove restores it."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from redemoinho_cli.features.harness import common


MANIFEST_VERSION = 1


# --- manifest and backup -----------------------------------------------------------------------

class Manifest:
    """What install touched, in the order it was touched, with a backup of the previous state."""

    def __init__(self, directory, entries=None, state_dirs=None):
        self.directory = Path(directory)
        self.path = self.directory / "manifest.json"
        self.backup_dir = self.directory / "backup"
        self.entries = entries or []
        self.state_dirs_created = state_dirs or []
        self._by_path = {entry["path"]: entry for entry in self.entries}

    @classmethod
    def create(cls, directory):
        directory = Path(directory)
        if (directory / "manifest.json").exists():
            existing = cls.load(directory)
            if existing is None:
                raise common.ManifestError(str(directory / "manifest.json"))
            return existing
        created, probe = [], directory
        while not probe.exists():
            created.append(str(probe))
            if probe.parent == probe:
                break
            probe = probe.parent
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "backup").mkdir(exist_ok=True)
        manifest = cls(directory, state_dirs=created)
        manifest.save()
        return manifest

    @classmethod
    def load(cls, directory):
        path = Path(directory) / "manifest.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise common.ManifestError(str(error))
        if not isinstance(data, dict) or data.get("version") != MANIFEST_VERSION:
            raise common.ManifestError("unsupported manifest")
        entries = data.get("entries")
        if not isinstance(entries, list):
            raise common.ManifestError("invalid entries")
        return cls(directory, entries, data.get("state_dirs_created") or [])

    def save(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        data = {"version": MANIFEST_VERSION, "entries": self.entries,
                "state_dirs_created": self.state_dirs_created}
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def _next_backup(self):
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        index = 0
        while (self.backup_dir / str(index)).exists():
            index += 1
        return self.backup_dir / str(index)

    def record(self, path, tree=False):
        """Record the state before the first touch of this path; later touches keep the original."""
        key = str(Path(path))
        if key in self._by_path:
            return
        entry = {"path": key}
        target = Path(path)
        if target.is_symlink():
            entry.update(kind="symlink", target=os.readlink(target))
        elif target.is_dir():
            backup = self._next_backup()
            shutil.copytree(target, backup, symlinks=True)
            entry.update(kind="dir", backup=str(backup))
        elif target.exists():
            backup = self._next_backup()
            shutil.copy2(target, backup)
            entry.update(kind="file", backup=str(backup))
        else:
            entry["kind"] = "absent_tree" if tree else "absent"
        self.entries.append(entry)
        self._by_path[key] = entry
        self.save()

    def drop(self, path):
        key = str(Path(path))
        entry = self._by_path.pop(key, None)
        if entry is None:
            return
        self.entries.remove(entry)
        self.save()

    def cleanup(self):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        shutil.rmtree(self.backup_dir, ignore_errors=True)
        for directory in self.state_dirs_created:      # deepest first
            try:
                Path(directory).rmdir()
            except OSError:
                pass
        try:
            self.directory.rmdir()
        except OSError:
            pass


def restore_clone(path, url):
    path = Path(path)
    if not url:
        raise common.Skip("clone_url")
    if path.is_symlink() or not path.exists():
        return
    if not path.is_dir():
        raise common.Skip("not_empty")
    git = shutil.which("git")
    if not git:
        raise common.Skip("clone_dirty")
    origin = subprocess.run([git, "-C", str(path), "remote", "get-url", "origin"],
                            capture_output=True, text=True)
    if origin.returncode != 0 or url not in origin.stdout:
        raise common.Skip("clone_url")
    status = subprocess.run([git, "-C", str(path), "status", "--porcelain"],
                            capture_output=True, text=True)
    if status.returncode != 0 or status.stdout.strip():
        raise common.Skip("clone_dirty")
    shutil.rmtree(path)


def restore_entry(entry):
    path = Path(entry["path"])
    kind = entry["kind"]
    if kind == "symlink":
        if path.is_dir() and not path.is_symlink():
            raise common.Skip("not_empty")
        common.remove_path(path)
        os.symlink(entry["target"], path)
    elif kind == "file":
        if path.is_dir() and not path.is_symlink():
            raise common.Skip("not_empty")
        common.remove_path(path)
        shutil.copy2(entry["backup"], path)
    elif kind == "dir":
        common.remove_path(path)
        shutil.copytree(entry["backup"], path, symlinks=True)
    elif kind == "absent":
        if path.is_dir() and not path.is_symlink():
            try:
                path.rmdir()
            except OSError:
                raise common.Skip("not_empty")
        elif path.is_symlink() or path.exists():
            path.unlink()
    elif kind == "absent_tree":
        if path.is_symlink() or path.exists():
            common.remove_path(path)
    elif kind == "clone":
        restore_clone(path, entry.get("url"))
    else:
        raise ValueError(f"unknown manifest kind: {kind}")


def entry_allowed(entry):
    """Only restore inside HOME or the configured config path; the manifest is not an order."""
    path = os.path.abspath(entry["path"])
    config = os.path.abspath(str(common.config_path()))
    if common.within(path, common.HOME) or path == config:
        return True
    # A parent directory created only for an AT_WS_CONFIG outside HOME: restore is rmdir, never recursive.
    return entry["kind"] == "absent" and common.within(config, path)
