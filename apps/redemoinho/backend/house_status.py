#!/usr/bin/env python3
"""Coletor do estado da casa: roda no NAS como root (timer) e grava o que a aba Início mostra.

A API não ganha o socket do Docker nem o systemd: ela só lê este arquivo. Uso:
house_status.py SAIDA.json
"""
import json
import os
import shutil
import subprocess
import sys
import time

BACKUP_UNIT = "nas-backup.service"
BACKUP_MAX_AGE = 26 * 3600
DISK_FULL = 90


def output(*argv):
    """Saída do comando, ou None se ele não rodou: ausência não vira "tudo bem"."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def item(name, ok):
    return {"name": name[:64], "state": "up" if ok else "down"}


def age(seconds):
    hours = int(seconds // 3600)
    return f"{hours} h" if hours < 48 else f"{hours // 24} dias"


def backup(now, journal):
    """`journal` é o JSON da última mensagem "Finished" da unit (só o systemd a escreve)."""
    try:
        done = int(json.loads(journal.strip().splitlines()[-1])["__REALTIME_TIMESTAMP"]) / 1e6
    except (AttributeError, ValueError, KeyError, IndexError, TypeError):
        return item("backup: nenhuma execução completa registrada", False)
    return item(f"backup: completo há {age(now - done)}", now - done < BACKUP_MAX_AGE)


def label(container, service):
    """Nome que a pessoa reconhece. O `*-state` ao lado de um app só confere usuários: não é o app."""
    name = service or container
    if name.endswith("-state"):
        return f"verificação de usuários do {name[:-6]}"
    return name


def containers(listing):
    """`nome\testado\tstatus\tserviço` por linha: um resumo e, além dele, só o que está com problema."""
    if listing is None:
        return [item("containers: não consegui ler", False)]
    total, bad = 0, []
    for line in listing.splitlines():
        name, state, status, service = (line.split("\t") + ["", "", ""])[:4]
        if not name or status.startswith("Exited (0)"):
            continue
        total += 1
        if state != "running" or "(unhealthy)" in status:
            bad.append(item(label(name, service), False))
    return bad + [item(f"containers: {total - len(bad)} de {total} no ar", not bad)]


def services_up(listing):
    """Cada container em pé ou não, com o projeto dele: é o que o mapa agrupa."""
    result = []
    for line in (listing or "").splitlines():
        name, state, status, service, project = (line.split("\t") + [""] * 5)[:5]
        if not name or status.startswith("Exited (0)"):
            continue
        result.append({"name": label(name, service)[:64], "project": project or name,
                       "state": "up" if state == "running" and "(unhealthy)" not in status else "down"})
    return result


def failed_units(listing):
    if listing is None:
        return [item("units: não consegui ler", False)]
    names = [line.split()[0] for line in listing.splitlines() if line.split()]
    return [item(f"unit {name} falhou", False) for name in names]


def disks(mounts, usage=shutil.disk_usage):
    result, seen = [], set()
    for line in mounts.splitlines():
        device, point = (line.split() + ["", ""])[:2]
        if not device.startswith("/dev/") or device in seen or point.startswith(("/boot", "/var/lib/docker")):
            continue
        seen.add(device)
        try:
            found = usage(point)
        except OSError:
            result.append(item(f"disco {point}: não consegui ler", False))
            continue
        percent = round(100 * found.used / (found.used + found.free))
        result.append(item(f"disco {point}: {percent}%", percent < DISK_FULL))
    return result


def house_items(path, now):
    """O que o coletor do servidor (house_status.py) gravou; sem arquivo, nada a dizer."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        late = now - float(document["at"])
        items = [{"name": str(i["name"])[:64], "state": "up" if i["state"] == "up" else "down"}
                 for i in document["items"] if isinstance(i, dict) and "name" in i and "state" in i]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        return [{"name": "monitor da casa ilegível", "state": "down"}]
    if late > 600:
        return [{"name": f"monitor da casa parado há {int(late // 60)} min", "state": "down"}]
    return items


def docker_listing():
    return output("docker", "ps", "-a", "--format", "{{.Names}}\t{{.State}}\t{{.Status}}\t"
                  "{{.Label \"com.docker.compose.service\"}}\t{{.Label \"com.docker.compose.project\"}}")


def collect(now, listing):
    with open("/proc/mounts", encoding="utf-8") as handle:
        mounts = handle.read()
    items = [backup(now, output("journalctl", "-u", BACKUP_UNIT, "_PID=1", "--grep=^Finished ",
                                "-n", "1", "-o", "json", "--no-pager"))]
    items += failed_units(output("systemctl", "--failed", "--no-legend", "--plain"))
    items += containers(listing)
    items += disks(mounts)
    # O que está com problema vem primeiro; dentro de cada grupo, a ordem de coleta.
    return sorted(items, key=lambda entry: entry["state"] == "up")


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    now = time.time()
    target = argv[1]
    listing = docker_listing()
    items = collect(now, listing)
    down = [entry["name"] for entry in items if entry["state"] != "up"]
    # Vai para o journal: `redemoinho logs redemoinho-house-status.service --unit` mostra sem o celular.
    print(f"{len(items)} itens; com problema: {'; '.join(down) or 'nenhum'}")
    with open(f"{target}.tmp", "w", encoding="utf-8") as handle:
        json.dump({"at": now, "items": items, "containers": services_up(listing)}, handle, ensure_ascii=False)
    os.chmod(f"{target}.tmp", 0o644)
    os.replace(f"{target}.tmp", target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
