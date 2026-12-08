"""Model of a VM on the host: hardware, Surfshark pick, paths, mounts and vm.json.

The `redemoinho vm` scripts and the root helper both read this model; it validates before writing
anything. The catalog, the input (pointer/keyboard) and the QEMU/QMP transport live in their own
modules.
"""
import json
import os
import re

from redemoinho_vm_common import (
    B64_KEY,
    CC,
    CPUS,
    CPUS_MAX,
    CPUS_MIN,
    DEFAULT_CPUS,
    DEFAULT_MEM_MB,
    DEFAULT_MOUNT_TAG,
    HOSTNAME,
    MEM_MAX_MB,
    MEM_MIN_MB,
    MOUNT_TAG,
    RAM,
    RESERVED_TAGS,
    VM_NAME,
    WG_PORT,
    LibError,
)

def check_mem(mb):
    """RAM da VM em MB: inteiro de 1G a 32G (valor já convertido)."""
    if not isinstance(mb, int) or isinstance(mb, bool) or not MEM_MIN_MB <= mb <= MEM_MAX_MB:
        raise LibError(f"RAM fora da faixa (1G a 32G): {mb!r}")


def check_cpus(n):
    """CPUs da VM: inteiro de 1 a 16."""
    if not isinstance(n, int) or isinstance(n, bool) or not CPUS_MIN <= n <= CPUS_MAX:
        raise LibError(f"CPUs fora da faixa (1 a 16): {n!r}")


def parse_ram(text):
    """`--ram`: <N>G ou <N>M, inteiro. Devolve MB, já na faixa."""
    m = RAM.match(text or "")
    if not m:
        raise LibError(f"--ram no formato <N>G ou <N>M (ex.: 8G, 6144M): {text!r}")
    n = int(m.group(1))
    mb = n * 1024 if m.group(2) == "G" else n
    check_mem(mb)
    return mb


def parse_cpus(text):
    """`--cpus`: inteiro de 1 a 16."""
    if not CPUS.match(text or ""):
        raise LibError(f"--cpus precisa ser inteiro de 1 a 16: {text!r}")
    n = int(text)
    check_cpus(n)
    return n


def hw(ram=None, cpus=None):
    """RAM (MB) e CPUs da VM; sem valor, o padrão (8G e 4)."""
    mem = DEFAULT_MEM_MB if ram is None else parse_ram(ram)
    ncpus = DEFAULT_CPUS if cpus is None else parse_cpus(cpus)
    return mem, ncpus


def pick_server(clusters, country):
    """Escolhe o servidor genérico de menor carga no país. Devolve (endpoint, pubkey)."""
    if not CC.match(country or ""):
        raise LibError(f"código de país inválido: {country!r}")
    wanted = country.upper()
    candidates = [
        c for c in clusters
        if isinstance(c, dict)
        and c.get("countryCode") == wanted
        and c.get("type") == "generic"
        and HOSTNAME.match(str(c.get("connectionName", "")))
        and B64_KEY.match(str(c.get("pubKey", "")))
    ]
    if not candidates:
        raise LibError(f"nenhum servidor genérico do Surfshark em {wanted}")
    best = min(candidates, key=lambda c: c.get("load", 100))
    return f"{best['connectionName']}:{WG_PORT}", best["pubKey"]


QEMU_BIN = "qemu-system-x86_64"


def check_name(name):
    """Nome da VM: é usado em nomes de arquivo, então é formato fechado."""
    if not isinstance(name, str) or not VM_NAME.match(name):
        raise LibError(f"nome de VM inválido (use a-z, 0-9 e hífen, até 32): {name!r}")


def check_path(path, what):
    """Caminho absoluto sem vírgula (o QEMU lê vírgula como separador de opção)."""
    if not isinstance(path, str) or not path.startswith("/"):
        raise LibError(f"{what} precisa de caminho absoluto")
    if "," in path or "\0" in path:
        raise LibError(f"vírgula no caminho de {what}: recuso")


SUN_PATH_MAX = 107  # sockaddr_un.sun_path tem 108 bytes, com o NUL no fim


def check_sock(path, what):
    """Socket unix: caminho como check_path, e curto o bastante para o kernel (107 bytes no máximo)."""
    check_path(path, what)
    if len(path.encode()) > SUN_PATH_MAX:
        raise LibError(f"{what} com caminho longo demais para socket unix (máximo {SUN_PATH_MAX} bytes)")


def check_shared(path):
    """Pasta shared da VM (9p): caminho absoluto de diretório, sem vírgula e sem '..'.

    O QEMU expõe essa pasta ao guest como `hostshare`; ela é sempre `<vmdir>/shared`,
    montada pelo lançador. O caminho não pode ter vírgula (separador de opção do QEMU)
    nem '..' (fuga da pasta da VM).
    """
    check_path(path, "a pasta shared")
    if "/../" in f"/{path}/" or path.endswith("/.."):
        raise LibError("'..' no caminho da pasta shared: recuso")
    if not os.path.isdir(path):
        raise LibError(f"a pasta shared não existe ou não é diretório: {path}")


def default_mount_tag(host):
    """Tag padrão de uma pasta extra: o nome da pasta, em a-z, 0-9, '.', '_' e '-'."""
    name = os.path.basename(host.rstrip("/")) or DEFAULT_MOUNT_TAG
    name = re.sub(r"[^a-z0-9._-]+", "-", name.lower()).strip("-.")
    if not name:
        name = DEFAULT_MOUNT_TAG
    if not name[0].isalnum():
        name = f"m-{name}"
    return name[:32]


def parse_mount_spec(spec):
    """`HOST[:TAG[:ro]]` -> (host, tag, ro). O caminho não pode ter ':' (o separador é da spec)."""
    if not isinstance(spec, str) or not spec:
        raise LibError("pasta extra vazia: use HOST[:TAG][:ro]")
    parts = spec.split(":")
    if len(parts) > 3:
        raise LibError(f"pasta extra com ':' demais (HOST[:TAG][:ro]): {spec!r}")
    host = parts[0]
    tag = parts[1] if len(parts) >= 2 else ""
    ro = False
    if len(parts) == 3:
        if parts[2] != "ro":
            raise LibError(f"o terceiro campo de --mount só aceita 'ro': {spec!r}")
        ro = True
    return host, tag, ro


def check_mount(host, tag, ro, stat=True):
    """Pasta extra: caminho absoluto de diretório, sem vírgula nem '..', tag fechada e livre.

    O QEMU roda como o usuário que chamou, então a permissão do host continua valendo; a
    pasta shared padrão (`hostshare`, `<vmdir>/shared`) não se repete aqui. `stat=False`
    pula o `isdir` local: o helper roda como root e um sshfs do usuário pode não ser
    visível para root; nesse caso quem confere o diretório é o `setpriv` do helper.
    """
    check_path(host, "a pasta extra do host")
    if ":" in host:
        raise LibError(f"':' no caminho da pasta extra: recuso ({host!r})")
    if "/../" in f"/{host}/" or host.endswith("/.."):
        raise LibError("'..' no caminho da pasta extra: recuso")
    if stat and not os.path.isdir(host):
        raise LibError(f"a pasta extra não existe ou não é diretório: {host}")
    if not isinstance(ro, bool):
        raise LibError(f"o estado de somente leitura precisa ser booleano: {ro!r}")
    tag = tag or default_mount_tag(host)
    if not isinstance(tag, str) or not MOUNT_TAG.match(tag) or tag in RESERVED_TAGS:
        raise LibError(
            f"tag de pasta extra inválida (a-z, 0-9, '.', '_', '-', até 32; "
            f"'hostshare' é reservada): {tag!r}"
        )
    return host, tag, ro


def _normalize_mounts(entries, stat=True):
    """Valida (host, tag, ro) e recusa tag repetida. Devolve a lista na ordem dada."""
    out, seen = [], set()
    for host, tag, ro in entries:
        host, tag, ro = check_mount(host, tag, ro, stat)
        if tag in seen:
            raise LibError(f"tag de pasta extra repetida: {tag!r} (use HOST:TAG para diferenciar)")
        seen.add(tag)
        out.append((host, tag, ro))
    return out


def mount_specs(specs, stat=True):
    """Lista de specs `HOST[:TAG[:ro]]` -> [(host, tag, ro)], já validada e sem tag repetida."""
    if specs is None:
        return []
    if isinstance(specs, str):
        specs = [specs]
    return _normalize_mounts((parse_mount_spec(spec) for spec in specs), stat)


def format_mount(host, tag, ro):
    """(host, tag, ro) -> spec `HOST:TAG[:ro]` para a linha de comando e o vm.json."""
    return f"{host}:{tag}" + (":ro" if ro else "")


def config_json(name, disk, mem=DEFAULT_MEM_MB, cpus=DEFAULT_CPUS, mounts=None):
    """Conteúdo de <base>/<nome>/vm.json: nome, disco, RAM (MB), CPUs e pastas extras da VM."""
    check_name(name)
    check_path(disk, "o disco")
    check_mem(mem)
    check_cpus(cpus)
    data = {"name": name, "disk": disk, "ram_mb": mem, "cpus": cpus}
    extra = mount_specs(mounts)
    if extra:
        data["mounts"] = [{"host": host, "tag": tag, "ro": ro} for host, tag, ro in extra]
    return json.dumps(data, indent=2) + "\n"


def base_json(directory):
    """Conteúdo de ~/.config/redemoinho-vm/config.json: a pasta base das VMs."""
    check_path(directory, "a pasta base")
    return json.dumps({"base": directory}, indent=2) + "\n"


def base_dir(text):
    """Lê o config.json e devolve a pasta base, já validada."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LibError(f"config.json inválido: {e}")
    base = data.get("base") if isinstance(data, dict) else None
    check_path(base, "a pasta base")
    return base


def config_vm(text):
    """Lê o JSON de uma VM e devolve (disco, MB, CPUs), já validados.

    vm.json antigo, sem ram_mb ou cpus: usa o padrão (8G e 4).
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LibError(f"config da VM inválida: {e}")
    if not isinstance(data, dict):
        raise LibError("config da VM inválida: não é um objeto")
    disk = data.get("disk")
    check_path(disk, "o disco")
    mem = data.get("ram_mb", DEFAULT_MEM_MB)
    ncpus = data.get("cpus", DEFAULT_CPUS)
    check_mem(mem)
    check_cpus(ncpus)
    return disk, mem, ncpus


def config_mounts(text):
    """Lê o vm.json e devolve [(host, tag, ro)] das pastas extras, já validadas.

    O `mounts` é opcional: vm.json antigo, sem ele, devolve lista vazia.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LibError(f"config da VM inválida: {e}")
    if not isinstance(data, dict):
        raise LibError("config da VM inválida: não é um objeto")
    raw = data.get("mounts", [])
    if not isinstance(raw, list):
        raise LibError("config da VM inválida: mounts precisa ser uma lista")
    entries = []
    for position, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise LibError(f"config da VM inválida: mounts[{position}] não é um objeto")
        host = item.get("host")
        tag = item.get("tag", "")
        ro = item.get("ro", False)
        if not isinstance(host, str):
            raise LibError(f"config da VM inválida: mounts[{position}].host precisa de texto")
        if tag is not None and not isinstance(tag, str):
            raise LibError(f"config da VM inválida: mounts[{position}].tag precisa de texto")
        if not isinstance(ro, bool):
            raise LibError(f"config da VM inválida: mounts[{position}].ro precisa ser booleano")
        entries.append((host, tag or "", ro))
    return _normalize_mounts(entries)
