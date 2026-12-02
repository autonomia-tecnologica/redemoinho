"""Schema e motor de deploy comuns aos hosts (`hosts/<maquina>/deploy.yaml`).

LEGADO: o Ansible (`redemoinho deploy`) vai substituir este motor.

Mora em `tools/deploy-kit/deploy_kit/` (e nao em `hosts/deploy/`) para o nome do pacote nao
colidir com o script `hosts/nas/deploy.py`, que roda como modulo `__main__` e e
importado pelos testes como `deploy`. O pacote nao importa nenhuma outra camada:
so biblioteca padrao e PyYAML.
"""

from __future__ import annotations

__all__ = [
    "manifest",
    "report",
    "runner",
    "repos",
    "files",
    "compose",
    "systemd",
    "packages",
    "ops",
    "plan",
]
