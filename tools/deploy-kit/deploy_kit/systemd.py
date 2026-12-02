"""systemd: daemon-reload, enable/start e restart do que mudou."""

from __future__ import annotations

from typing import Callable, Sequence

from deploy_kit.manifest import FileSpec
from deploy_kit.report import ACTION, ERROR, Item
from deploy_kit.runner import Result

Run = Callable[..., Result]


class SystemdOps:
    def __init__(self, run: Run) -> None:
        self._run = run

    def systemctl(self, scope: str, *args: str) -> Result:
        argv = ["systemctl"] + (["--user"] if scope == "user" else []) + list(args)
        return self._run(argv, root=scope == "system")

    def is_active(self, scope: str, unit: str) -> bool:
        return self.systemctl(scope, "is-active", unit).ok

    def is_enabled(self, scope: str, unit: str) -> bool:
        result = self.systemctl(scope, "is-enabled", unit)
        return result.ok and result.text.strip() in (
            "enabled",
            "enabled-runtime",
            "static",
            "alias",
        )

    def apply(
        self,
        changed_units: Sequence[FileSpec],
        changed_dropins: Sequence[FileSpec],
        units: Sequence[FileSpec],
    ) -> list[Item]:
        items: list[Item] = []
        scopes = {spec.scope for spec in list(changed_units) + list(changed_dropins)}
        for scope in sorted(scopes):
            if not self.systemctl(scope, "daemon-reload").ok:
                items.append(Item("systemd", scope, ERROR, "daemon-reload falhou"))
        restarted: set[tuple[str, str]] = set()
        for spec in changed_units:
            if not spec.restart:
                continue
            target = spec.restart_target or spec.name
            if not self.is_active(spec.scope, target):
                continue
            if (spec.scope, target) in restarted:
                continue
            if self.systemctl(spec.scope, "restart", target).ok:
                items.append(Item("systemd", target, ACTION, "reiniciado"))
                restarted.add((spec.scope, target))
            else:
                items.append(Item("systemd", target, ERROR, "restart falhou"))
        for spec in changed_dropins:
            if not spec.restart or not spec.restart_target:
                continue
            if (spec.scope, spec.restart_target) in restarted:
                continue
            if self.is_active(spec.scope, spec.restart_target):
                if self.systemctl(spec.scope, "restart", spec.restart_target).ok:
                    items.append(Item("systemd", spec.restart_target, ACTION, "reiniciado"))
                    restarted.add((spec.scope, spec.restart_target))
        for spec in units:
            if spec.enable and not self.is_enabled(spec.scope, spec.name):
                result = self.systemctl(spec.scope, "enable", spec.name)
                items.append(
                    Item(
                        "systemd",
                        spec.name,
                        ACTION if result.ok else ERROR,
                        "habilitado" if result.ok else "enable falhou",
                    )
                )
            if spec.start and not self.is_active(spec.scope, spec.name):
                result = self.systemctl(spec.scope, "start", spec.name)
                items.append(
                    Item(
                        "systemd",
                        spec.name,
                        ACTION if result.ok else ERROR,
                        "iniciado" if result.ok else "start falhou",
                    )
                )
        return items
