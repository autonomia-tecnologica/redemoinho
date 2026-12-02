"""Config dos builds Android: o modelo público e o real na instância.

`apps/<app>/config.example.json` é o modelo público, com placeholders (`example.org`). O valor real
fica em `instance/apps/<app>/config.json`, privado e fora do git público. O build acha a config nesta
ordem: `--config`, a variável `REDEMOINHO_<APP>_CONFIG`, `instance/apps/<app>/config.json`. Se nenhuma
existir, sai com erro dizendo o caminho e o modelo.

Valores que variam por máquina (`sdk_dir`, `keystore_dir`, `topic_file`, `ca_file`) são escritos com
`~` ou `$VAR` na config e expandidos aqui; nenhum caminho pessoal entra no repo.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def env_name(app: str) -> str:
    return f"REDEMOINHO_{app.upper()}_CONFIG"


def find(app: str, explicit: Path | None) -> Path:
    """Caminho da config do app: argumento, variável de ambiente, depois a instância."""
    if explicit is not None:
        return explicit
    from_env = os.environ.get(env_name(app))
    if from_env:
        return Path(from_env)
    real = ROOT / "instance" / "apps" / app / "config.json"
    if real.is_file():
        return real
    sys.exit(
        f"falta a config do app {app}: copie apps/{app}/config.example.json para {real} "
        f"e preencha os valores reais (ou aponte com --config ou ${env_name(app)})"
    )


def _expand(value: object) -> object:
    if isinstance(value, str):
        return os.path.expandvars(os.path.expanduser(value))
    if isinstance(value, list):
        return [_expand(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    return value


def load(path: Path) -> dict:
    """Lê a config e expande `~` e `$VAR` em todos os textos. Erro não mostra o conteúdo."""
    if not path.is_file():
        sys.exit(f"config ausente: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        sys.exit(f"config ilegível: {path} ({type(exc).__name__})")
    if not isinstance(data, dict):
        sys.exit(f"config deve ser um objeto JSON: {path}")
    return _expand(data)  # type: ignore[return-value]
