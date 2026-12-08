"""Freio de local da suíte: todo teste mora em `tests/` na raiz, espelhando a pasta
testada (item 485).

A pasta `tests/` fora da raiz é dívida declarada, com motivo, e a allowlist só
encolhe: quando a suíte migra, a linha sai no mesmo commit. `extras/` é outro
repo e fica fora pela lista de pasta ignorada, como `instance/`. Só `unittest` e
stdlib.
"""

from __future__ import annotations

import os
from pathlib import Path

from test_architecture import IGNORED_PARTS

# Suíte que ainda não migrou para `tests/` na raiz, com o motivo declarado.
TESTS_ALLOWLIST: dict[str, str] = {
    "ansible/scripts/desktop/tests": "item 485, fatia 3 (scripts vão para tools)",
    "ansible/scripts/nas/tests": "item 485, fatia 3 (scripts vão para tools)",
    "ansible/scripts/vps/tests": "item 485, fatia 3 (scripts vão para tools)",
    "apps/panel/tests": "item 485, fatia 2 (camada apps)",
    "apps/panel/backend/tests": "item 485, fatia 2 (camada apps)",
    "apps/shared/tests": "item 485, fatia 2 (camada apps)",
    "brand/apps/tests": "item 485, fatia 2 (camada brand)",
    "brand/desktop/tests": "item 485, fatia 2 (camada brand)",
    "brand/identity/tests": "item 485, fatia 2 (camada brand)",
    "brand/lib/tests": "item 485, fatia 2 (camada brand)",
    "brand/services/tests": "item 485, fatia 2 (camada brand)",
    "brand/theme/tests": "item 485, fatia 2 (camada brand)",
    "brand/ui/tests": "item 485, fatia 2 (camada brand)",
    "dotfiles/bin/tests": "item 485, fatia 2 (camada dotfiles)",
    "dotfiles/home/.local/bin/tests": "item 485, fatia 2 (camada dotfiles)",
    "tools/atchi/atchi/tests": "item 485, fatia 2 (camada tools)",
    "tools/bitwarden-helper/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/3d/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/emulation/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/pii-scan/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/vm/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/waydroid-helper/tests": "item 485, fatia 2 (camada tools)",
    "tools/desktop/redemoinho-cli/web-helper/tests": "item 485, fatia 2 (camada tools)",
    "tools/threat-model/tests": "item 485, fatia 2 (camada tools)",
}


def misplaced_tests_dirs(base: Path) -> set[str]:
    """Pastas `tests/` fora da raiz do repo, em caminho relativo POSIX.

    A caminhada poda cache, ambiente e o `extras/` (outro repo); a própria pasta
    `tests/` da raiz é o lugar certo e não entra.
    """
    found: set[str] = set()
    for current, dirs, _files in os.walk(base):
        keep: list[str] = []
        for name in sorted(dirs):
            if name in IGNORED_PARTS:
                continue
            if name == "tests":
                found.add((Path(current) / name).relative_to(base).as_posix())
                continue
            keep.append(name)
        dirs[:] = keep
    found.discard("tests")
    return found


def tests_location_problems(
    base: Path,
    allowlist: dict[str, str] | None = None,
) -> list[str]:
    """Suíte fora de `tests/` na raiz sem allowlist, motivo ou com entrada obsoleta."""
    if allowlist is None:
        allowlist = TESTS_ALLOWLIST
    problems: list[str] = []
    present = misplaced_tests_dirs(base)
    for relative in sorted(present - set(allowlist)):
        parent = relative.rpartition("/")[0]
        target = f"tests/{parent}" if parent else "tests"
        problems.append(f"{relative}: suíte fora de tests/ na raiz; mova para {target}/")
    for relative, reason in sorted(allowlist.items()):
        if relative not in present:
            problems.append(
                f"{relative}: allowlist de local de teste sem pasta; remova a entrada"
            )
        if not reason.strip():
            problems.append(f"{relative}: allowlist de local de teste sem motivo")
    return problems
