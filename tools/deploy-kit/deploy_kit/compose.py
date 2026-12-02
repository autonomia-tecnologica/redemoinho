"""Stacks Compose: estado dos servicos e `up -d`."""

from __future__ import annotations

import json
import posixpath
from typing import Callable

import yaml

from deploy_kit.files import FileOps
from deploy_kit.manifest import StackSpec
from deploy_kit.report import ACTION, DRIFT, ERROR, OK, Item
from deploy_kit.runner import Result

Run = Callable[..., Result]


class ComposeOps:
    def __init__(self, run: Run, files: FileOps) -> None:
        self._run = run
        self._files = files

    def services(self, stack: StackSpec, source_rev: str | None) -> list[str]:
        raw = self._files.read_source(stack.repo, stack.file, source_rev)
        if raw is None:
            return []
        data = yaml.safe_load(raw.decode("utf-8")) or {}
        services = data.get("services") or {}
        return list(services) if isinstance(services, dict) else []

    def compose(self, stack: StackSpec, *args: str) -> Result:
        argv = ["docker", "compose", "-f", stack.target, "-p", stack.project]
        if stack.env_file:
            argv += ["--env-file", stack.env_file]
        argv += list(args)
        return self._run(argv)

    @staticmethod
    def parse_ps(raw: str) -> list[dict]:
        text = raw.strip()
        if not text:
            return []
        try:
            data = json.loads(text)
            return data if isinstance(data, list) else [data]
        except json.JSONDecodeError:
            return [json.loads(line) for line in text.splitlines() if line.strip()]

    def check(self, stack: StackSpec, source_rev: str | None) -> list[Item]:
        if not stack.up:
            return [Item("stacks", stack.name, OK, "declarado (sem up)")]
        services = self.services(stack, source_rev)
        if not services:
            return [
                Item("stacks", stack.name, ERROR, f"compose local ausente/vazio: {stack.file}")
            ]
        if not self._run(["test", "-f", stack.target]).ok:
            return [
                Item("stacks", stack.name, DRIFT, f"compose ausente no host: {stack.target}")
            ]
        if stack.env_file and not self._run(["test", "-r", stack.env_file]).ok:
            return [
                Item("stacks", stack.name, DRIFT, f"env_file ausente: {stack.env_file}")
            ]
        result = self.compose(stack, "ps", "--format", "json")
        if not result.ok:
            detail = result.err.strip().splitlines()[-1] if result.err.strip() else "ps falhou"
            return [Item("stacks", stack.name, ERROR, detail)]
        try:
            records = self.parse_ps(result.text)
        except json.JSONDecodeError:
            return [Item("stacks", stack.name, ERROR, "docker compose ps: JSON invalido")]
        running = {
            record.get("Service") for record in records if record.get("State") == "running"
        }
        missing = [service for service in services if service not in running]
        if missing:
            return [Item("stacks", stack.name, DRIFT, "fora do ar: " + ", ".join(missing))]
        return [Item("stacks", stack.name, OK, f"{len(services)} servico(s) rodando")]

    @staticmethod
    def changed(stack: StackSpec, changed_paths: dict[str, set[str] | None]) -> bool:
        changed = changed_paths.get(stack.repo.name, set())
        if changed is None:
            return True
        directory = posixpath.dirname(stack.file)
        return any(
            path == stack.file or path.startswith(directory + "/") for path in changed
        )

    def apply(
        self,
        stack: StackSpec,
        source_rev: str | None,
        changed_paths: dict[str, set[str] | None],
        force_all: bool,
    ) -> tuple[bool, Item | None]:
        if not stack.up:
            return False, None
        if not self.services(stack, source_rev):
            return False, Item(
                "stacks", stack.name, ERROR, f"compose local ausente: {stack.file}"
            )
        changed = force_all or self.changed(stack, changed_paths)
        healthy = all(item.status == OK for item in self.check(stack, source_rev))
        if not changed and healthy:
            return False, None
        args = ["up", "-d"] + (["--build"] if stack.build else [])
        result = self.compose(stack, *args)
        if not result.ok:
            detail = result.err.strip().splitlines()[-1] if result.err.strip() else "up -d falhou"
            return False, Item("stacks", stack.name, ERROR, detail)
        return True, Item("stacks", stack.name, ACTION, "up -d")
