"""O segredo do portão — só LIDO (ARCH §7b).

O AT não sorteia mais o segredo que o identity provider e a borda dividem com
ele: quem o desenha é a infra da instância, e o AT só confere o que recebe. A
leitura tem uma casa só, aqui, e sem nome de serviço no caminho:

- `AT_GATE_FILE` (caminho) quando o ambiente entrega uma cópia — o container
  monta o portão materializado fora da pasta ();
- senão, `App/gate` da Pasta de Trabalho.

**Falha fechado**: sem arquivo, ou com arquivo vazio, não há segredo
(`gate_secret` responde `None`), e quem chama recusa a identidade que o cabeçalho
diz trazer. Nada aqui cria o arquivo.
"""

from __future__ import annotations

import os
from pathlib import Path

from at.core import paths

# O cabeçalho que a borda põe nas requisições que carregam uma identidade, e o
# arquivo do segredo dentro de `App/`.
GATE_HEADER = "X-AT-Gate"
GATE_FILE = "gate"

# A variável com que o AMBIENTE diz onde está a cópia do portão, quando o
# arquivo da pasta não é o que se lê ().
GATE_PATH_ENV = "AT_GATE_FILE"


def gate_path() -> Path:
    """`App/gate` — o arquivo do segredo na Pasta de Trabalho."""
    return paths.app_dir() / GATE_FILE


def gate_handed() -> Path | None:
    """A cópia do portão que o AMBIENTE entregou — ou `None`, fora do container."""
    handed = os.environ.get(GATE_PATH_ENV, "").strip()
    return Path(handed) if handed else None


def gate_secret() -> str | None:
    """O segredo que a borda carrega, ou `None` quando não há como conferi-lo.

    Lê a cópia entregue pelo ambiente quando há uma, e `App/gate` quando não há.
    Qualquer falha de leitura é "sem segredo": a conta é fechada.
    """
    where = gate_handed() or gate_path()
    try:
        secret = where.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return secret or None
