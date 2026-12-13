"""`FakeContext`: the test double an extension uses without touching the person's state or config."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Mapping

from redemoinho_cli.base.colors import Theme
from redemoinho_cli.ext import api


class FakeOut:
    """Collects what the extension would print or ask."""

    def __init__(self, answer: bool = False):
        self.said: list[str] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.questions: list[str] = []
        self.answer = answer

    def say(self, message: str = "") -> None:
        self.said.append(message)

    def ok(self, message: str) -> None:
        self.said.append(f"✓ {message}")

    def heading(self, message: str) -> None:
        self.said.append(message)

    def row(self, label: str, value: str, style: str = "text", width: int = 14) -> None:
        self.said.append(f"  {label.ljust(width)}{value}")

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def err(self, message: str = "") -> None:
        self.errors.append(message)

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


class FakeContext:
    """A `Context` with temporary-looking paths, in-memory output and a literal translator."""

    def __init__(
        self,
        root: Path | str,
        *,
        extension_id: str = "fixture",
        repo: Path | str | None = None,
        config: Mapping[str, Any] | None = None,
        strings: Mapping[str, str] | None = None,
        answer: bool = False,
    ):
        root = Path(root)
        repo = Path(repo or root)
        self.id = extension_id
        self.paths = api.Paths(
            repo=repo,
            instance=repo / "instance",
            state=root / "state",
            root=root,
        )
        self.config = dict(config or {})
        self.out = FakeOut(answer=answer)
        self.logs: list[str] = []
        self.theme = Theme(io.StringIO(), environ={})
        self._strings = dict(strings or {})

    def t(self, key: str, **kw: Any) -> str:
        template = self._strings.get(key, key)
        try:
            return template.format(**kw) if kw else template
        except (KeyError, IndexError, ValueError):
            return template

    def log(self, message: str) -> None:
        self.logs.append(message)
