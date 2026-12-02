"""Pacotes declarados: presenca por gerenciador, sem instalar.

O manifesto so diz o nome; a instalacao continua decisao da pessoa. O plano
mostra o que falta e o apply nunca roda `apt`/`pacman`.
"""

from __future__ import annotations

from typing import Callable

from deploy_kit.manifest import PackageSpec
from deploy_kit.report import ACTION, DRIFT, OK, Item
from deploy_kit.runner import Result

Run = Callable[..., Result]


class PackageOps:
    def __init__(self, run: Run) -> None:
        self._run = run

    def present(self, package: PackageSpec) -> bool | None:
        if package.manager == "none":
            return None
        if package.manager == "apt":
            result = self._run(
                ["dpkg-query", "-W", "-f=${Status}", package.name]
            )
            return result.ok and "install ok installed" in result.text
        if package.manager == "pacman":
            return self._run(["pacman", "-Q", package.name]).ok
        return None

    def check(self, packages: tuple[PackageSpec, ...]) -> list[Item]:
        items: list[Item] = []
        for package in packages:
            present = self.present(package)
            if present is None:
                items.append(Item("packages", package.name, OK, "declarado"))
            elif present:
                items.append(Item("packages", package.name, OK, "instalado"))
            else:
                detail = "ausente" + (" (opcional)" if package.optional else "")
                items.append(Item("packages", package.name, DRIFT, detail))
        return items

    def manual_changes(self, packages: tuple[PackageSpec, ...]) -> list[Item]:
        """Apply nao instala: o que falta vira acao manual, nao erro."""
        items: list[Item] = []
        for item in self.check(packages):
            if item.status != OK and "opcional" not in item.detail:
                items.append(
                    Item("packages", item.label, ACTION, "instalar a mao (pacote declarado)")
                )
        return items
