"""Lint de portas do render.py: porta publicada em services/<local>/<stack> ou ansible/files/<host>
sem entrada no catálogo do desktop (`render.py --lint`).

Saiu do render.py pelo freio de tamanho (600 linhas); o render.py continua sendo a entrada
(`render.lint`, `--lint`) e importa este módulo da mesma pasta só quando o lint roda. Só biblioteca
padrão e PyYAML.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

import yaml

# Pastas que o lint não olha (da VPS).
LINT_EXCLUDED = {"border-server"}

PORT_FLAG_RE = re.compile(r"--port=(\d+)")


def _compose_published_ports(path: Path) -> list[tuple[str, str, str]]:
    """Portas publicadas de um compose: (rótulo, IP de bind, porta do host, como texto).
    IP de bind vazio = sem IP no compose (publica em todas as interfaces)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    found: list[tuple[str, str, str]] = []
    for svc_name, svc in (data.get("services") or {}).items():
        for entry in (svc or {}).get("ports") or []:
            if isinstance(entry, dict):
                host_part = str(entry.get("published", ""))
                host_ip = str(entry.get("host_ip", ""))
            elif isinstance(entry, int):
                continue  # só porta do container, não publica
            else:
                text = str(entry).split("/")[0]
                parts = text.split(":")
                if len(parts) == 1:
                    continue
                host_part = parts[-2]
                host_ip = ":".join(parts[:-2])
            if not host_part:
                continue
            found.append((f"{svc_name}: {entry}", host_ip, host_part))
    return found


def _is_loopback(host_ip: str) -> bool:
    """Vazio, nome ou IP que não é loopback (127.0.0.0/8, ::1) conta como não-loopback."""
    try:
        return ipaddress.ip_address(host_ip.strip("[]")).is_loopback
    except ValueError:
        return False


def lint(catalog_ports: set[int], infra_dirs: Path | list[Path],
         internal_ports: set[int] | frozenset[int] = frozenset()) -> list[str]:
    """Problemas: porta publicada em services/<local>/<stack> ou ansible/files/<host> sem entrada no catálogo do desktop.
    `internal_ports` (catálogo: internal_ports) só passa quando o compose publica a porta em loopback."""
    if isinstance(infra_dirs, Path):
        infra_dirs = [infra_dirs]
    problems: list[str] = []
    for infra_dir in infra_dirs:
        problems += _lint_dir(catalog_ports, infra_dir, internal_ports)
    return problems


def _lint_dir(catalog_ports: set[int], infra_dir: Path,
              internal_ports: set[int] | frozenset[int] = frozenset()) -> list[str]:
    problems: list[str] = []
    for stack in sorted(infra_dir.iterdir()):
        if not stack.is_dir() or stack.name in LINT_EXCLUDED:
            continue
        for path in sorted(stack.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = path.relative_to(infra_dir.parent)
            if path.name in ("compose.yaml", "docker-compose.yml"):
                for label, host_ip, raw in _compose_published_ports(path):
                    try:
                        port = int(raw)
                    except ValueError:
                        problems.append(f"{rel}: porta não resolvida ({label})")
                        continue
                    if port in internal_ports:
                        if not _is_loopback(host_ip):
                            problems.append(
                                f"{rel}: porta {port} é interna (internal_ports) e só pode ser "
                                f"publicada em 127.0.0.1 ({label})"
                            )
                        continue
                    if port in catalog_ports:
                        continue
                    problems.append(f"{rel}: porta {port} sem entrada no catálogo ({label})")
            elif path.suffix == ".service":
                for match in PORT_FLAG_RE.finditer(path.read_text(encoding="utf-8")):
                    port = int(match.group(1))
                    if port not in catalog_ports:
                        problems.append(f"{rel}: porta {port} sem entrada no catálogo (--port)")
    return problems
