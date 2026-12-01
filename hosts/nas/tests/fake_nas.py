"""NAS e git locais falsos para testar o deploy sem ssh, root ou Docker."""

from __future__ import annotations

import json
from pathlib import Path

from deploy_runners import Result


def _rc(ok: bool, stdout: bytes = b"", stderr: bytes = b"") -> Result:
    return Result(0 if ok else 1, stdout, stderr)


class FakeLocal:
    """Responde só o que o deploy pergunta ao git local."""

    def __init__(self, heads: dict[str, str] | None = None) -> None:
        self.heads = heads or {}
        self.revs: dict[str, set[str]] = {}
        self.blobs: dict[tuple[str, str], bytes] = {}

    def run(self, argv, *, stdin=None, root=False, tty=False, interactive=False) -> Result:
        argv = [str(a) for a in argv]
        if argv[:2] != ["git", "-C"]:
            raise AssertionError(f"local nao simulado: {argv}")
        path, sub = argv[2], argv[3:]
        if sub == ["rev-parse", "--verify", "HEAD"]:
            head = self.heads.get(str(Path(path)))
            return _rc(head is not None, (head or "").encode())
        if sub[0] == "cat-file":
            rev = sub[-1].removesuffix("^{commit}")
            return _rc(rev in self.revs.get(str(Path(path)), set()))
        if sub[0] == "show":
            rev, source = sub[1].split(":", 1)
            data = self.blobs.get((rev, source))
            return _rc(data is not None, data or b"")
        raise AssertionError(f"git local nao simulado: {sub}")


class FakeNas:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.attrs: dict[str, tuple[str, str, str]] = {}
        self.links: dict[str, str] = {}
        self.dirs: set[str] = set()
        self.repos: dict[str, dict] = {}
        self.units: dict[tuple[str, str], tuple[bool, bool]] = {}
        self.stack_services: dict[str, dict[str, bool]] = {}
        self.clone_heads: dict[str, str] = {}
        self.clone_files: dict[str, dict[str, bytes]] = {}
        self.clone_revs: dict[str, set[str]] = {}
        self.repo_targets: dict[str, str] = {}
        self.changed: dict[str, set[str]] = {}
        self.git_remotes: set[str] = set()
        self.commands: list[tuple[list[str], bool]] = []
        self.writes: list[list[str]] = []

    # -- semeadura ---------------------------------------------------------

    def put_file(self, path: str, data: bytes, mode="0644", owner="root", group="root"):
        self.files[path] = data
        self.attrs[path] = (mode, owner, group)

    def add_repo(
        self,
        path: str,
        head: str,
        origin: str,
        *,
        branch: str = "main",
        dirty: str = "",
        revs: set[str] | None = None,
        files: dict[str, bytes] | None = None,
        ssh_command: str | None = None,
    ) -> None:
        self.repos[path] = {
            "head": head,
            "origin": origin,
            "branch": branch,
            "dirty": dirty,
            "config": ({"core.sshCommand": ssh_command} if ssh_command else {}),
        }
        self.changed.setdefault(path, set())
        self.repo_targets.setdefault(path, head)
        for name, data in (files or {}).items():
            self.put_file(name, data, "0644", "nas", "nas")
        for rev in revs or {head}:
            self.revs_of(path).add(rev)

    def revs_of(self, path: str) -> set[str]:
        self.repos.setdefault(path, {})
        return self.repos[path].setdefault("revs", set())

    def set_unit(self, scope: str, unit: str, *, enabled=False, active=False) -> None:
        self.units[(scope, unit)] = (enabled, active)

    def set_stack(self, project: str, services: dict[str, bool]) -> None:
        self.stack_services[project] = dict(services)

    # -- comandos ----------------------------------------------------------

    def run(self, argv, *, stdin=None, root=False, tty=False, interactive=False) -> Result:
        argv = [str(a) for a in argv]
        self.commands.append((argv, root))
        handler = {
            "true": self._true,
            "cat": self._cat,
            "stat": self._stat,
            "install": self._install,
            "mkdir": self._mkdir,
            "chown": self._chown,
            "chmod": self._chmod,
            "ln": self._ln,
            "readlink": self._readlink,
            "test": self._test,
            "git": self._git,
            "systemctl": self._systemctl,
            "docker": self._docker,
        }.get(argv[0])
        if handler is None:
            raise AssertionError(f"comando nao simulado: {argv}")
        return handler(argv, stdin)

    def _write(self, argv: list[str]) -> None:
        self.writes.append(argv)

    def _true(self, argv, stdin) -> Result:
        return _rc(True)

    def _cat(self, argv, stdin) -> Result:
        data = self.files.get(argv[1])
        return _rc(data is not None, data or b"", b"cat: ausente")

    def _stat(self, argv, stdin) -> Result:
        path = argv[-1]
        if path not in self.attrs:
            return _rc(False, b"", b"stat: ausente")
        return _rc(True, (" ".join(self.attrs[path])).encode())

    def _install(self, argv, stdin) -> Result:
        if "-d" in argv:
            path = argv[-1]
            self.dirs.add(path)
            self._write(argv)
            return _rc(True)
        dest = argv[-1]
        mode = argv[argv.index("-m") + 1] if "-m" in argv else "0644"
        owner = argv[argv.index("-o") + 1] if "-o" in argv else "nas"
        group = argv[argv.index("-g") + 1] if "-g" in argv else "nas"
        self.put_file(dest, stdin or b"", mode, owner, group)
        self.dirs.add(str(Path(dest).parent))
        self._write(argv)
        return _rc(True)

    def _mkdir(self, argv, stdin) -> Result:
        for path in argv[1:]:
            if not path.startswith("-"):
                self.dirs.add(path)
        self._write(argv)
        return _rc(True)

    def _chown(self, argv, stdin) -> Result:
        owner, group = argv[1].split(":", 1)
        mode = self.attrs.get(argv[2], ("0644", "", ""))[0]
        self.attrs[argv[2]] = (mode, owner, group)
        self._write(argv)
        return _rc(True)

    def _chmod(self, argv, stdin) -> Result:
        _, owner, group = self.attrs.get(argv[2], ("0644", "root", "root"))
        self.attrs[argv[2]] = (argv[1], owner, group)
        self._write(argv)
        return _rc(True)

    def _ln(self, argv, stdin) -> Result:
        self.links[argv[-1]] = argv[-2]
        self._write(argv)
        return _rc(True)

    def _readlink(self, argv, stdin) -> Result:
        target = self.links.get(argv[1])
        return _rc(target is not None, (target or "").encode())

    def _test(self, argv, stdin) -> Result:
        flag, path = argv[1], argv[2]
        if flag == "-d":
            return _rc(path in self.dirs)
        exists = path in self.files or path in self.links or path in self.dirs
        return _rc(exists)

    def _git(self, argv, stdin) -> Result:
        if argv[1] == "clone":
            return self._git_clone(argv)
        if argv[1] == "-c":
            sub = argv[3:]
            if sub[:2] == ["ls-remote", "--exit-code"]:
                remote = sub[2]
                return _rc(remote in self.git_remotes, b"0" * 40 + b"\trefs/heads/main\n")
            raise AssertionError(f"git -c nao simulado: {sub}")
        path, sub = argv[2], argv[3:]
        repo = self.repos.get(path)
        if repo is None:
            return _rc(False, b"", b"git: repo ausente")
        if sub == ["rev-parse", "--verify", "HEAD"]:
            return _rc(True, repo["head"].encode())
        if sub == ["rev-parse", "--abbrev-ref", "HEAD"]:
            return _rc(True, repo["branch"].encode())
        if sub == ["status", "--porcelain"]:
            return _rc(True, repo["dirty"].encode())
        if sub[:2] == ["remote", "get-url"]:
            return _rc(True, repo["origin"].encode())
        if sub[:2] == ["remote", "set-url"]:
            repo["origin"] = sub[3]
            self._write(argv)
            return _rc(True)
        if sub[:1] == ["config"]:
            config = repo.setdefault("config", {})
            if len(sub) == 3 and sub[1] == "--get":
                value = config.get(sub[2])
                return _rc(
                    value is not None,
                    ((value or "") + ("\n" if value else "")).encode(),
                )
            if len(sub) == 3:
                config[sub[1]] = sub[2]
                self._write(argv)
                return _rc(True)
            raise AssertionError(f"git config nao simulado: {sub}")
        if sub[0] == "pull":
            target = self.repo_targets.get(path, repo["head"])
            if target != repo["head"]:
                repo["head"] = target
                self._write(argv)
            return _rc(True)
        if sub[0] == "diff":
            return _rc(True, "\n".join(sorted(self.changed.get(path, set()))).encode())
        if sub[0] == "checkout":
            rev = sub[-1]
            if rev not in self.revs_of(path):
                return _rc(False, b"", b"git: rev desconhecida")
            repo["head"] = rev
            repo["branch"] = "HEAD"
            self._write(argv)
            return _rc(True)
        if sub[0] == "cat-file":
            rev = sub[-1].removesuffix("^{commit}")
            return _rc(rev in self.revs_of(path))
        raise AssertionError(f"git nao simulado: {sub}")

    def _git_clone(self, argv: list[str]) -> Result:
        # git clone --branch BRANCH [-c KEY=VALUE] REMOTE PATH
        args = argv[2:]
        branch = args[args.index("--branch") + 1]
        config: dict[str, str] = {}
        if "-c" in args:
            key, value = args[args.index("-c") + 1].split("=", 1)
            config[key] = value
        remote, path = args[-2], args[-1]
        if path in self.repos:
            return _rc(False, b"", b"git: destino existe")
        head = self.clone_heads.get(path)
        if head is None:
            return _rc(False, b"", b"git: clone sem origem simulada")
        self.repos[path] = {
            "head": head,
            "origin": remote,
            "branch": branch,
            "dirty": "",
            "revs": set(self.clone_revs.get(path, {head})),
            "config": config,
        }
        self.repo_targets.setdefault(path, head)
        for name, data in self.clone_files.get(path, {}).items():
            self.put_file(name, data, "0644", "nas", "nas")
        self._write(["git", "clone", path])
        return _rc(True)

    def _systemctl(self, argv, stdin) -> Result:
        args = argv[1:]
        scope = "system"
        if args[0] == "--user":
            scope, args = "user", args[1:]
        command, unit = args[0], (args[1] if len(args) > 1 else "")
        key = (scope, unit)
        enabled, active = self.units.get(key, (False, False))
        if command == "daemon-reload":
            self._write(argv)
            return _rc(True)
        if command == "is-active":
            return _rc(active, b"active" if active else b"inactive")
        if command == "is-enabled":
            return _rc(enabled, b"enabled" if enabled else b"disabled")
        if command == "enable":
            self.units[key] = (True, active)
            self._write(argv)
            return _rc(True)
        if command == "start":
            self.units[key] = (enabled, True)
            self._write(argv)
            return _rc(True)
        if command == "restart":
            self.units[key] = (enabled, True)
            self._write(argv)
            return _rc(True)
        raise AssertionError(f"systemctl nao simulado: {args}")

    def _docker(self, argv, stdin) -> Result:
        if argv[1] != "compose":
            raise AssertionError(f"docker nao simulado: {argv}")
        args = argv[2:]
        project = None
        index = 0
        while index < len(args):
            if args[index] in ("-f", "-p", "--env-file"):
                if args[index] == "-p":
                    project = args[index + 1]
                index += 2
            else:
                break
        action = args[index]
        if project is None:
            raise AssertionError("docker compose sem -p")
        if action == "ps":
            records = [
                {"Service": name, "State": "running" if up else "exited"}
                for name, up in self.stack_services.get(project, {}).items()
            ]
            return _rc(True, "\n".join(json.dumps(r) for r in records).encode())
        if action == "up":
            for name in self.stack_services.get(project, {}):
                self.stack_services[project][name] = True
            self._write(argv)
            return _rc(True)
        raise AssertionError(f"docker compose nao simulado: {args}")
