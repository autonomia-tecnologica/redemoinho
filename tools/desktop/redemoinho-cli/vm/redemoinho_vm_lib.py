#!/usr/bin/env python3
"""Funções puras do lançador `redemoinho vm` (sem root, sem rede, sem segredo).

Subcomandos (usados pelos scripts bash e pelos testes):
  pick-server --country CC   lê o JSON de /v4/server/clusters/generic do Surfshark na entrada;
                             imprime endpoint (host:porta) e chave pública do peer, uma por linha.
  hw [--ram N<G|M>] [--cpus N]
                             valida a RAM e as CPUs (padrão 8G e 4); imprime MB e CPUs, uma por linha.
  qemu-args --sock S [--qmp Q] [--iso I] [--disk D] [--shared DIR] [--mount M]... [--mem MB]
            [--cpus N] [--headless] [--ephemeral] [--no-stat]
                             imprime o argv do QEMU separado por NUL (lido com mapfile -d '').
                             Precisa de ISO, de disco ou dos dois. --qmp: socket do QMP.
                             --shared: pasta 9p da VM (tag hostshare); sem ela, sem -virtfs.
                             --mount HOST[:TAG[:ro]]: pasta extra do host, uma tag 9p por
                             pasta (security_model=none); pode repetir.
                             --no-stat: não confere o diretório da pasta extra aqui (o helper
                             roda como root e um sshfs do usuário pode não ser visível; o
                             setpriv do helper confere como o usuário).
                             --headless: sem display local (-display none); o servidor SPICE fica.
                             --ephemeral: -snapshot do QEMU (as mudanças do disco não persistem).
  catalog-os                  lê o script quickget na entrada e imprime os, nome e homepage,
                             um por linha (separados por TAB); é a parte estática do catálogo.
  catalog-details             lê a saída de `quickget <os>` e imprime releases/editions/archs.
  catalog-urls                lê a saída de `quickget --url` e imprime as URLs, uma por linha.
  tails-iso                   lê o latest.json do Tails e imprime URL e sha256 do ISO.
  snapshot-tag --tag T        valida a tag de snapshot (a-z, 0-9, . _ -; até 32).
  catalog-check-os --os N     valida o nome de sistema do catálogo.
  catalog-check-value --value V --what W
                             valida release/edição do catálogo.
  qmp --sock Q --cmd C [--filename F]
                             manda C (system_powerdown, quit ou screendump, lista fechada) pelo QMP
                             do socket Q. screendump exige --filename (caminho absoluto .ppm).
  pointer --sock Q --action move|click --x N --y N [--output WxH] [--button left|right|middle]
                             ponteiro absoluto (usb-tablet) pelo QMP: move ou clique em pixel do
                             output do guest (padrão 1920x1080; convertido para 0..32767).
                             O clique segura o botão CLICK_HOLD_MS entre down e up.
  key --sock Q --key NOME    tecla (ou combo ctrl+shift+t) pelo QMP; nomes e qcodes fechados.
  type --sock Q [--layout us|br] (--text T | --stdin)
                             texto ASCII imprimível pelo QMP, uma tecla por caractere (sem
                             acento); --layout escolhe a tabela de teclado do guest (padrão us;
                             br é ABNT2 e fecha as teclas mortas com espaço); --stdin lê o
                             texto da entrada padrão (senha nunca em argv).
  config-json --name N --disk D [--mem MB] [--cpus N] [--mount M]...
                             imprime o JSON de <base>/<N>/vm.json.
  config-vm                  lê esse JSON na entrada e imprime disco, MB e CPUs, uma por linha
                             (campos ausentes: padrão, para vm.json antigo).
  config-mounts              lê esse JSON na entrada e imprime as pastas extras, uma por linha
                             (`HOST:TAG[:ro]`; vm.json antigo, sem mounts, não imprime nada).
  base-json --dir D          imprime o JSON de ~/.config/redemoinho-vm/config.json (pasta base).
  base-dir                   lê esse JSON na entrada e imprime a pasta base.

Roda com `python3 -I`: não importa módulo do diretório de trabalho.
"""
import argparse
import json
import os
import re
import socket
import sys
import time

WG_PORT = 51820
B64_KEY = re.compile(r"^[A-Za-z0-9+/]{43}=$")
HOSTNAME = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")
CC = re.compile(r"^[A-Za-z]{2}$")
VM_NAME = re.compile(r"^[a-z0-9-]{1,32}$")
RAM = re.compile(r"^([1-9][0-9]{0,4})([GM])$")
CPUS = re.compile(r"^[1-9][0-9]?$")
MEM_MIN_MB, MEM_MAX_MB = 1024, 32768
CPUS_MIN, CPUS_MAX = 1, 16
DEFAULT_MEM_MB, DEFAULT_CPUS = 8192, 4

# Pasta extra do host exposta ao guest (9p, uma tag por pasta). A tag vira o nome do
# ponto de montagem no guest (`/mnt/<tag>`), então é formato fechado e `hostshare` é
# reservada para a pasta shared padrão da VM.
MOUNT_TAG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")
RESERVED_TAGS = frozenset(("hostshare",))
DEFAULT_MOUNT_TAG = "mount"

# Ponteiro absoluto e teclado pelo QMP (`input-send-event` e `send-key`). Tudo é fechado:
# nome, qcode, botão e faixa de coordenada saem de lista/mapa daqui, nunca de string crua.
DEFAULT_OUTPUT = "1920x1080"  # mesmo output do Sway do guest (docs/tools/redemoinho-vm-guest.md)
OUTPUT = re.compile(r"^[1-9][0-9]{1,4}x[1-9][0-9]{1,4}$")
OUTPUT_MAX = 16384           # por lado; acima disso é erro de digitação, não tela de VM
POINTER_MAX = 32767          # eixo absoluto do QMP: 0..32767
COORD = re.compile(r"^[0-9]{1,5}$")
BUTTONS = ("left", "right", "middle")
KEY_HOLD_MS = 50             # `key`: tecla segurada (send-key)
TYPE_HOLD_MS = 20            # `type`: por caractere, para não emendar uma tecla na outra
CLICK_HOLD_MS = 0.05         # `click`: segundos entre down e up; duração zero não chega ao Waybar
MODIFIERS = ("ctrl", "shift", "alt", "super")

# Nome do usuário -> QKeyCode do QEMU. Fechado de propósito: o QMP recebe o qcode, não o texto.
KEYCODES = {
    "enter": "ret",
    "return": "ret",  # apelido, pelo nome da tecla no teclado
    "tab": "tab",
    "esc": "esc",
    "backspace": "backspace",
    "space": "spc",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "home": "home",
    "end": "end",
    "ctrl": "ctrl",
    "shift": "shift",
    "alt": "alt",
    "super": "meta_l",  # Super do Sway = meta_l no guest
}
KEYCODES.update({c: c for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
KEYCODES.update({f"f{n}": f"f{n}" for n in range(1, 13)})

# `type`: caractere ASCII -> grupos de qcodes. Cada grupo vira uma mensagem `send-key` e as
# teclas do grupo são pressionadas juntas (é assim que Shift+tecla funciona). Um caractere
# ocupa mais de um grupo quando precisa de duas mensagens em sequência, como a tecla morta
# seguida do espaço que a fecha.
TYPED = {c: [[c]] for c in "abcdefghijklmnopqrstuvwxyz0123456789"}
TYPED.update({c: [["shift", c.lower()]] for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
TYPED.update({
    " ": [["spc"]], "-": [["minus"]], "=": [["equal"]],
    "[": [["bracket_left"]], "]": [["bracket_right"]], "\\": [["backslash"]],
    ";": [["semicolon"]], "'": [["apostrophe"]], "`": [["grave_accent"]],
    ",": [["comma"]], ".": [["dot"]], "/": [["slash"]],
    "!": [["shift", "1"]], "@": [["shift", "2"]], "#": [["shift", "3"]], "$": [["shift", "4"]],
    "%": [["shift", "5"]], "^": [["shift", "6"]], "&": [["shift", "7"]], "*": [["shift", "8"]],
    "(": [["shift", "9"]], ")": [["shift", "0"]], "_": [["shift", "minus"]],
    "+": [["shift", "equal"]], "{": [["shift", "bracket_left"]], "}": [["shift", "bracket_right"]],
    "|": [["shift", "backslash"]], ":": [["shift", "semicolon"]], '"': [["shift", "apostrophe"]],
    "~": [["shift", "grave_accent"]], "<": [["shift", "comma"]], ">": [["shift", "dot"]],
    "?": [["shift", "slash"]],
})

# `type --layout br`: posições físicas do ABNT2 (xkb `br(abnt2)`), não os nomes US dos qcodes.
# ABNT2 muda a posição da pontuação: `'`/`"` ficam na tecla do TLDE, `/` no `ro` (AB11),
# `;` no `slash` (AB10), `[`/`{` no `bracket_right` (AD12), `]`/`}` no `backslash` (BKSL),
# `\`/`|` no `less` (LSGT) e `~`/`^` no `apostrophe` (AC11), como teclas mortas.
TYPED_BR = {c: keys for c, keys in TYPED.items() if c.isalnum()}
TYPED_BR.update({
    " ": [["spc"]], "-": [["minus"]], "=": [["equal"]],
    ",": [["comma"]], ".": [["dot"]], "/": [["ro"]],
    ";": [["slash"]], "[": [["bracket_right"]], "]": [["backslash"]],
    "\\": [["less"]], "'": [["grave_accent"]], '"': [["shift", "grave_accent"]],
    "_": [["shift", "minus"]], "+": [["shift", "equal"]], "!": [["shift", "1"]],
    "@": [["shift", "2"]], "#": [["shift", "3"]], "$": [["shift", "4"]],
    "%": [["shift", "5"]], "&": [["shift", "7"]], "*": [["shift", "8"]],
    "(": [["shift", "9"]], ")": [["shift", "0"]], ":": [["shift", "slash"]],
    "<": [["shift", "comma"]], ">": [["shift", "dot"]], "?": [["shift", "ro"]],
    "{": [["shift", "bracket_right"]], "}": [["shift", "backslash"]],
    "|": [["shift", "less"]],
    # teclas mortas do ABNT2: a tecla e o espaço que a fecha, em duas mensagens.
    "^": [["shift", "apostrophe"], ["spc"]],
    "`": [["shift", "bracket_left"], ["spc"]],
    "~": [["apostrophe"], ["spc"]],
})
LAYOUTS = {"us": TYPED, "br": TYPED_BR}
QCODES = (frozenset(KEYCODES.values())
          | frozenset(q for table in LAYOUTS.values()
                      for groups in table.values() for group in groups for q in group))


class LibError(Exception):
    pass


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


# Catálogo do quickget (MIT, release fixada em deps/pins/quickget.txt): só leitura do script e da saída
# dele. O quickget é a fonte dos nomes, releases, edições e URLs; o download e o checksum
# ficam com ele (ou com o override do Tails, que usa a API atual do tails.net).
QUICKGET_OS = re.compile(
    r'^\s+([a-z0-9+._-]+)\)\s+INFO="([^"|]*)\|([^"|]*)\|([^"|]*)\|')
QUICKGET_FIELD = re.compile(
    r"^\s*-\s*(Releases|Editions|Archs|Languages):\s*(.*)$")
QUICKGET_URL = re.compile(r"^\S.*?:\s+(https?://\S+)\s*$")
CATALOG_OS = re.compile(r"^[a-z0-9][a-z0-9+._-]{0,63}$")
CATALOG_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+@-]{0,63}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SNAP_TAG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")


def catalog_os(text):
    """Lista [(os, nome, homepage)] do bloco `os_info` do script quickget.

    É a parte estática do catálogo (nomes e páginas), sem rede: o quickget lista os
    releases consultando cada projeto, o que é lento para o catálogo inteiro.
    """
    entries = []
    inside = False
    for line in text.splitlines():
        if line.startswith("function os_info()"):
            inside = True
            continue
        if not inside:
            continue
        if line.startswith("}"):
            break
        match = QUICKGET_OS.match(line)
        if match:
            os_name, display, _credentials, homepage = match.groups()
            entries.append((os_name, display, homepage))
    if not entries:
        raise LibError("não achei o catálogo no quickget (bloco os_info vazio)")
    return sorted(entries)


def catalog_details(text):
    """Campos `- Releases:`, `- Editions:` e `- Archs:` da saída de `quickget <os>`.

    Devolve um dict com as listas; a saída pode quebrar os valores em várias linhas
    (`fmt -w 80`), então a linha seguinte ao campo, se indentada, continua a lista.
    """
    fields = {"releases": [], "editions": [], "archs": [], "languages": []}
    current = None
    for line in text.splitlines():
        if line.startswith("ERROR!"):
            break
        match = QUICKGET_FIELD.match(line)
        if match:
            current = match.group(1).lower()
            fields[current].extend(match.group(2).split())
            continue
        if current and line.startswith(" ") and line.strip():
            fields[current].extend(line.split())
        else:
            current = None
    return fields


def catalog_urls(text):
    """URLs da saída de `quickget --url <os> <release> [edition]` (uma por linha)."""
    urls = [match.group(1) for line in text.splitlines()
            if (match := QUICKGET_URL.match(line.strip()))]
    if not urls:
        raise LibError("quickget não devolveu URL para essa imagem")
    for url in urls:
        if not url.startswith(("https://", "http://")):
            raise LibError(f"URL fora de http(s): {url!r}")
    return urls


def tails_iso(text):
    """(url, sha256) do ISO do Tails no `latest.json` atual.

    O quickget 4.9.10 ainda aponta para tails.boum.org, que não resolve; o override
    usa `https://tails.net/install/v2/Tails/amd64/stable/latest.json` e escolhe a
    instalação `type=iso` (há também a imagem de USB, `img`).
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LibError(f"latest.json do Tails inválido: {e}")
    for installation in data.get("installations", []):
        for path in installation.get("installation-paths", []):
            if path.get("type") != "iso":
                continue
            for target in path.get("target-files", []):
                url, digest = target.get("url"), target.get("sha256")
                if isinstance(url, str) and url.startswith("https://") \
                        and isinstance(digest, str) and SHA256.fullmatch(digest):
                    return url, digest
    raise LibError("latest.json do Tails sem ISO com sha256")


def check_catalog_os(name):
    """Nome de sistema do catálogo: minúsculas, dígitos, `+._-` (ex.: tails, archlinux)."""
    if not isinstance(name, str) or not CATALOG_OS.fullmatch(name):
        raise LibError(f"sistema fora do formato do catálogo: {name!r}")
    return name


def check_catalog_value(value, what):
    """Release ou edição do catálogo: texto curto, sem espaço nem opção de shell."""
    if not isinstance(value, str) or not CATALOG_VALUE.fullmatch(value):
        raise LibError(f"{what} fora do formato do catálogo: {value!r}")
    return value


def check_snapshot_tag(tag):
    """Tag de snapshot qcow2: fecha em minúsculas, dígitos, `.` `_` `-` (até 32)."""
    if not isinstance(tag, str) or not SNAP_TAG.fullmatch(tag):
        raise LibError(f"tag de snapshot inválida (a-z, 0-9, . _ -; até 32): {tag!r}")
    return tag


# Lista fechada de comandos QMP: nome -> argumentos aceitos (só estes). A ordem não importa;
# comando ou argumento fora daqui vira LibError, então nunca vira comando arbitrário no QEMU.
# input-send-event e send-key não entram por `qmp_request`: a mensagem vem de pointer_message,
# key_message ou type_messages, com eventos/qcodes montados a partir das listas fechadas.
QMP_COMMANDS = {
    "system_powerdown": (),
    "quit": (),
    "screendump": ("filename",),
    "input-send-event": ("events",),
    "send-key": ("keys", "hold-time"),
}
STRUCTURED_QMP = frozenset(("input-send-event", "send-key"))


def check_screenshot_path(path):
    """Arquivo do screendump: absoluto, sem '..' e com extensão .ppm (o QEMU grava PPM)."""
    check_path(path, "o arquivo do screenshot")
    if "/../" in f"/{path}/" or path.endswith("/.."):
        raise LibError("'..' no caminho do screenshot: recuso")
    if not path.endswith(".ppm"):
        raise LibError(f"o screendump grava .ppm; converta depois (recebi {path!r})")


def parse_output(text):
    """`--output WxH` em pixel do guest (ex.: 1920x1080); devolve (largura, altura)."""
    if not isinstance(text, str) or not OUTPUT.match(text):
        raise LibError(f"--output no formato <largura>x<altura> (ex.: {DEFAULT_OUTPUT}): {text!r}")
    width, height = (int(v) for v in text.split("x"))
    if width > OUTPUT_MAX or height > OUTPUT_MAX:
        raise LibError(f"--output grande demais (máximo {OUTPUT_MAX} por lado): {text!r}")
    return width, height


def pointer_axis(value, size, label):
    """Pixel (0..size-1) -> eixo absoluto do QMP (0..32767), arredondado."""
    if isinstance(value, bool):
        raise LibError(f"coordenada {label} precisa ser inteiro em pixel: {value!r}")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and COORD.match(value):
        number = int(value)
    else:
        raise LibError(f"coordenada {label} precisa ser inteiro em pixel: {value!r}")
    if not 0 <= number < size:
        raise LibError(f"coordenada {label} fora do output (0 a {size - 1}): {number}")
    return (number * POINTER_MAX + (size - 1) // 2) // (size - 1)


def pointer_message(action, x, y, output=DEFAULT_OUTPUT, button="left"):
    """Mensagem QMP `input-send-event` que posiciona o ponteiro absoluto (usb-tablet).

    x e y são pixel do output do guest (não do desktop do host); `output` é `WxH`.
    A posição vai em uma mensagem só, com os dois eixos. O clique completo usa
    `pointer_plan`, que manda o botão em mensagens separadas, com `CLICK_HOLD_MS`
    entre down e up (duração zero não chega ao Waybar/rofi do guest).
    """
    if action not in ("move", "click"):
        raise LibError(f"ação de ponteiro desconhecida (move ou click): {action!r}")
    if action == "click" and button not in BUTTONS:
        raise LibError(f"botão inválido (left, right ou middle): {button!r}")
    width, height = parse_output(output)
    events = [
        {"type": "abs", "data": {"axis": "x", "value": pointer_axis(x, width, "x")}},
        {"type": "abs", "data": {"axis": "y", "value": pointer_axis(y, height, "y")}},
    ]
    return {"execute": "input-send-event", "arguments": {"events": events}}


def button_message(button, down):
    """Mensagem QMP `input-send-event` de um botão do ponteiro: down ou up."""
    if button not in BUTTONS:
        raise LibError(f"botão inválido (left, right ou middle): {button!r}")
    if not isinstance(down, bool):
        raise LibError(f"estado do botão precisa ser booleano: {down!r}")
    return {
        "execute": "input-send-event",
        "arguments": {"events": [
            {"type": "btn", "data": {"down": down, "button": button}},
        ]},
    }


def pointer_plan(action, x, y, output=DEFAULT_OUTPUT, button="left"):
    """Mensagens do ponteiro e as pausas antes de cada uma, em segundos.

    `move`: uma mensagem (posição). `click`: três (posição, down, up), com
    `CLICK_HOLD_MS` antes do up. Devolve `(messages, pauses)`, em que `pauses`
    mapeia o índice da mensagem para a espera antes dela.
    """
    move = pointer_message(action, x, y, output, button)
    if action == "move":
        return [move], {}
    return [move, button_message(button, True), button_message(button, False)], {
        2: CLICK_HOLD_MS,
    }


def parse_key_combo(combo):
    """`ctrl+shift+t` -> qcodes ['ctrl','shift','t']; nome e ordem são fechados.

    Modificadores (ctrl, shift, alt, super) só no começo, sem repetir; exatamente uma tecla final.
    """
    if not isinstance(combo, str) or not combo:
        raise LibError("tecla vazia: use um nome como enter, ctrl+c, f5")
    parts = combo.lower().split("+")
    if "" in parts:
        raise LibError(f"tecla com '+' sobrando: {combo!r} (ex.: ctrl+c)")
    if len(parts) > len(MODIFIERS) + 1:
        raise LibError(f"tecla demais em {combo!r} (no máximo {len(MODIFIERS)} modificadores e uma tecla)")
    unknown = [p for p in parts if p not in KEYCODES]
    if unknown:
        raise LibError(f"tecla fora da lista: {unknown[0]!r} (veja o README do redemoinho vm)")
    tail = parts[-1]
    if tail in MODIFIERS:
        raise LibError(f"{tail!r} só vale como modificador (ex.: {tail}+c)")
    mods = parts[:-1]
    if len(mods) != len(set(mods)):
        raise LibError(f"modificador repetido em {combo!r}")
    if any(p not in MODIFIERS for p in mods):
        raise LibError(f"tecla no meio do combo: {combo!r} (modificadores no começo, uma tecla no fim)")
    return [KEYCODES[p] for p in parts]


def _send_key_message(qcodes, hold_ms):
    """Mensagem QMP `send-key` para os qcodes dados; qualquer qcode fora do mapa é recusado."""
    if not qcodes or any(q not in QCODES for q in qcodes):
        raise LibError(f"qcode fora do mapa fechado: {qcodes!r}")
    return {
        "execute": "send-key",
        "arguments": {
            "keys": [{"type": "qcode", "data": q} for q in qcodes],
            "hold-time": hold_ms,
        },
    }


def key_message(combo):
    """Mensagem QMP `send-key`: uma tecla (ou combo de modificadores + tecla final)."""
    return _send_key_message(parse_key_combo(combo), KEY_HOLD_MS)


def type_messages(text, layout="us"):
    """Mensagens QMP `send-key` para texto ASCII imprimível (sem acento), no layout do guest.

    `layout` é a tabela de teclado do guest: `us` (padrão, comportamento histórico) ou `br`
    (ABNT2). Um caractere pode virar mais de uma mensagem quando usa tecla morta (no br,
    `^`, `` ` `` e `~` fecham com espaço).
    A mensagem de erro nunca repete o caractere: o texto pode vir de `type --stdin`
    (senha do cofre) e não deve aparecer em log nem na tela.
    """
    table = LAYOUTS.get(layout) if isinstance(layout, str) else None
    if table is None:
        raise LibError(f"layout desconhecido (us ou br): {layout!r}")
    if not isinstance(text, str) or not text:
        raise LibError('texto vazio: use redemoinho vm type "texto"')
    messages = []
    for position, ch in enumerate(text, 1):
        groups = table.get(ch)
        if groups is None:
            raise LibError(
                f"caractere fora do ASCII imprimível (sem acento), posição {position}"
            )
        messages.extend(_send_key_message(group, TYPE_HOLD_MS) for group in groups)
    return messages


def qemu_args(iso, sock, disk=None, mem=DEFAULT_MEM_MB, cpus=DEFAULT_CPUS, qmp=None,
              headless=False, shared=None, mounts=None, stat=True, ephemeral=False):
    """argv do QEMU: KVM, ISO só leitura como CD e/ou disco virtio, uma placa user (slirp) e SPICE em socket.

    Boot: com ISO e disco, CD primeiro (instalação); só ISO, CD; só disco, disco.
    qmp: socket unix do QMP (desligamento e screendump pelo `redemoinho vm`); sem ele, sem -qmp.
    headless: `-display none`, sem janela local; o servidor SPICE continua no socket (screendump
    e `redemoinho vm view` seguem funcionando). Com janela, a GPU é `virtio-vga-gl` e o SPICE liga
    `gl=on`; headless usa `virtio-vga` sem GL, porque o screendump do QMP exige o caminho de
    software.
    shared: pasta 9p da VM (`<vmdir>/shared`, tag hostshare); sem ela, o guest não vê o host.
    mounts: pastas extras do host (`HOST[:TAG[:ro]]`), cada uma com a própria tag 9p e
    `security_model=none` (funciona em sshfs, onde `mapped-xattr` não existe); sem elas,
    só a shared. `stat=False` pula o `isdir` local (o helper roda como root; o `setpriv`
    dele confere o diretório como o usuário que chamou). O canal do `qemu-guest-agent`
    (QGA) usa `<pasta do socket SPICE>/qga.sock`, derivado daqui.
    ephemeral: `-snapshot` do QEMU; o disco é aberto como rascunho e as mudanças somem no fim.
    """
    if not iso and not disk:
        raise LibError("precisa de ISO, de disco ou dos dois")
    if iso:
        check_path(iso, "o ISO")
    if disk:
        check_path(disk, "o disco")
    if shared is not None:
        check_shared(shared)
    extra_mounts = mount_specs(mounts, stat)
    check_sock(sock, "o socket SPICE")
    qga = os.path.join(os.path.dirname(sock), "qga.sock")
    check_sock(qga, "o socket do qemu-guest-agent")
    if qmp is not None:
        check_sock(qmp, "o socket QMP")
    check_mem(mem)
    check_cpus(cpus)
    order = ("d" if iso else "") + ("c" if disk else "")
    vga = "virtio-vga" if headless else "virtio-vga-gl"
    spice = f"unix=on,addr={sock},disable-ticketing=on"
    if not headless:
        spice += ",gl=on"
    argv = [
        QEMU_BIN,
        "-name", "redemoinho-vm",
        "-enable-kvm", "-cpu", "host",
        "-machine", "q35",
        "-smp", str(cpus),
        "-m", str(mem),
    ]
    if ephemeral:
        argv += ["-snapshot"]
    if iso:
        argv += ["-drive", f"file={iso},media=cdrom,readonly=on,format=raw"]
    if disk:
        argv += ["-drive", f"file={disk},if=virtio,format=qcow2"]
    if shared is not None:
        argv += ["-virtfs",
                 f"local,path={shared},mount_tag=hostshare,security_model=mapped-xattr"]
    for host, tag, ro in extra_mounts:
        opts = f"local,path={host},mount_tag={tag},security_model=none"
        if ro:
            opts += ",readonly=on"
        argv += ["-virtfs", opts]
    argv += [
        "-boot", f"order={order}",
        "-netdev", "user,id=vpnnet",
        "-device", "virtio-net-pci,netdev=vpnnet",
        "-device", vga,
    ]
    if headless:
        argv += ["-display", "none"]
    argv += [
        "-device", "virtio-serial-pci",
        "-chardev", "spicevmc,id=vdagent,name=vdagent",
        "-device", "virtserialport,chardev=vdagent,name=com.redhat.spice.0",
        "-chardev", f"socket,id=qga,path={qga},server=on,wait=off",
        "-device", "virtserialport,chardev=qga,name=org.qemu.guest_agent.0",
        "-spice", spice,
        "-device", "qemu-xhci,id=xhci",
        "-device", "usb-tablet,bus=xhci.0",
        "-no-reboot",
    ]
    if qmp is not None:
        argv += ["-qmp", f"unix:{qmp},server=on,wait=off"]
    return argv


def qmp_message(execute, filename=None):
    """Mensagem (dict) de um comando simples da lista fechada: desligar, quit ou screendump.

    `filename` só vale para screendump; em qualquer outro comando ele é recusado, e screendump
    sem ele também. input-send-event/send-key não passam por aqui (têm montagem própria).
    """
    accepted = QMP_COMMANDS.get(execute)
    if accepted is None:
        raise LibError(f"comando QMP fora da lista: {execute!r}")
    if execute in STRUCTURED_QMP:
        raise LibError(f"{execute} não aceita linha solta: use pointer/key/type")
    if "filename" in accepted:
        check_screenshot_path(filename)
        message = {"execute": execute, "arguments": {"filename": filename}}
    elif filename is not None:
        raise LibError(f"{execute} não aceita argumentos")
    else:
        message = {"execute": execute}
    return message


def qmp_request(execute, filename=None):
    """Linha JSON do QMP para um comando simples da lista fechada."""
    return json.dumps(qmp_message(execute, filename)) + "\n"


def qmp_send(sock_path, messages, timeout=10, pauses=None):
    """Uma sessão QMP: manda as mensagens (dicts) em ordem e devolve as respostas.

    `pauses` mapeia o índice da mensagem para os segundos de espera antes dela; o
    `click` usa isso para segurar o botão entre down e up. Usado por `pointer`,
    `type` (uma mensagem `send-key` por caractere na mesma conexão).
    Erro de conexão ou de comando vira LibError: a VM pode já ter saído.
    """
    check_sock(sock_path, "o socket QMP")
    if not messages:
        raise LibError("nada para mandar ao QMP")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(sock_path)
            f = s.makefile("rwb")
            if not f.readline().startswith(b'{"QMP"'):
                raise LibError("socket QMP não respondeu como QMP")
            f.write(b'{"execute": "qmp_capabilities"}\n')
            f.flush()
            _qmp_reply(f)
            replies = []
            for index, message in enumerate(messages):
                delay = pauses.get(index) if pauses else None
                if delay:
                    time.sleep(delay)
                f.write((json.dumps(message) + "\n").encode())
                f.flush()
                reply = _qmp_reply(f)
                if "error" in reply:
                    raise LibError(
                        f"QMP recusou {message['execute']}: "
                        f"{reply['error'].get('desc', reply['error'])}"
                    )
                replies.append(reply)
    except OSError as e:
        raise LibError(f"sem resposta do socket QMP ({e})")
    return replies


def qmp_run(sock_path, execute, filename=None, timeout=10):
    """Handshake do QMP no socket, manda um comando simples e devolve a resposta."""
    return qmp_send(sock_path, [qmp_message(execute, filename)], timeout)[0]


def _qmp_reply(f):
    """Lê linhas até uma resposta ("return" ou "error"); eventos assíncronos são ignorados."""
    while True:
        raw = f.readline()
        if not raw:
            raise LibError("socket QMP fechou antes da resposta")
        msg = json.loads(raw)
        if "return" in msg or "error" in msg:
            return msg


def main(argv):
    ap = argparse.ArgumentParser(prog="redemoinho_vm_lib.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick-server")
    p.add_argument("--country", required=True)
    p = sub.add_parser("hw")
    p.add_argument("--ram")
    p.add_argument("--cpus")
    p = sub.add_parser("qemu-args")
    p.add_argument("--sock", required=True)
    p.add_argument("--qmp")
    p.add_argument("--iso")
    p.add_argument("--disk")
    p.add_argument("--shared")
    p.add_argument("--mount", dest="mounts", action="append", default=[])
    p.add_argument("--no-stat", dest="no_stat", action="store_true")
    p.add_argument("--mem", type=int, default=DEFAULT_MEM_MB)
    p.add_argument("--cpus", type=int, default=DEFAULT_CPUS)
    p.add_argument("--headless", action="store_true")
    p.add_argument("--ephemeral", action="store_true")
    sub.add_parser("catalog-os")
    sub.add_parser("catalog-details")
    sub.add_parser("catalog-urls")
    sub.add_parser("tails-iso")
    p = sub.add_parser("snapshot-tag")
    p.add_argument("--tag", required=True)
    p = sub.add_parser("catalog-check-os")
    p.add_argument("--os", required=True)
    p = sub.add_parser("catalog-check-value")
    p.add_argument("--value", required=True)
    p.add_argument("--what", default="valor")
    p = sub.add_parser("config-json")
    p.add_argument("--name", required=True)
    p.add_argument("--disk", required=True)
    p.add_argument("--mem", type=int, default=DEFAULT_MEM_MB)
    p.add_argument("--cpus", type=int, default=DEFAULT_CPUS)
    p.add_argument("--mount", dest="mounts", action="append", default=[])
    p = sub.add_parser("qmp")
    p.add_argument("--sock", required=True)
    p.add_argument("--cmd", dest="qmp_cmd", required=True, choices=tuple(QMP_COMMANDS))
    p.add_argument("--filename")
    p = sub.add_parser("pointer")
    p.add_argument("--sock", required=True)
    p.add_argument("--action", required=True)
    p.add_argument("--x", required=True)
    p.add_argument("--y", required=True)
    p.add_argument("--output", default=DEFAULT_OUTPUT)
    p.add_argument("--button", default="left")
    p = sub.add_parser("key")
    p.add_argument("--sock", required=True)
    p.add_argument("--key", dest="key_name", required=True)
    p = sub.add_parser("type")
    p.add_argument("--sock", required=True)
    p.add_argument("--layout", choices=tuple(LAYOUTS), default="us")
    p.add_argument("--text")
    p.add_argument("--stdin", action="store_true")
    sub.add_parser("config-vm")
    sub.add_parser("config-mounts")
    p = sub.add_parser("base-json")
    p.add_argument("--dir", required=True)
    sub.add_parser("base-dir")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "pick-server":
            endpoint, pubkey = pick_server(json.load(sys.stdin), args.country)
            print(endpoint)
            print(pubkey)
        elif args.cmd == "hw":
            mem, ncpus = hw(args.ram, args.cpus)
            print(mem)
            print(ncpus)
        elif args.cmd == "qemu-args":
            argv_qemu = qemu_args(args.iso, args.sock, args.disk, args.mem, args.cpus, args.qmp,
                                  args.headless, args.shared, args.mounts, not args.no_stat,
                                  args.ephemeral)
            sys.stdout.write("\0".join(argv_qemu) + "\0")
        elif args.cmd == "catalog-os":
            for os_name, display, homepage in catalog_os(sys.stdin.read()):
                print(f"{os_name}\t{display}\t{homepage}")
        elif args.cmd == "catalog-details":
            for key, values in catalog_details(sys.stdin.read()).items():
                if values:
                    print(f"{key}={' '.join(values)}")
        elif args.cmd == "catalog-urls":
            for url in catalog_urls(sys.stdin.read()):
                print(url)
        elif args.cmd == "tails-iso":
            url, digest = tails_iso(sys.stdin.read())
            print(url)
            print(digest)
        elif args.cmd == "snapshot-tag":
            print(check_snapshot_tag(args.tag))
        elif args.cmd == "catalog-check-os":
            print(check_catalog_os(args.os))
        elif args.cmd == "catalog-check-value":
            print(check_catalog_value(args.value, args.what))
        elif args.cmd == "qmp":
            qmp_run(args.sock, args.qmp_cmd, args.filename)
        elif args.cmd == "pointer":
            messages, pauses = pointer_plan(args.action, args.x, args.y,
                                            args.output, args.button)
            qmp_send(args.sock, messages, pauses=pauses)
        elif args.cmd == "key":
            qmp_send(args.sock, [key_message(args.key_name)])
        elif args.cmd == "type":
            if args.stdin:
                if args.text is not None:
                    raise LibError("type aceita --text ou --stdin, não os dois")
                text = sys.stdin.read()
                if text.endswith("\n"):
                    text = text[:-1]
                if text.endswith("\r"):
                    text = text[:-1]
            else:
                if args.text is None:
                    raise LibError("type precisa de --text ou --stdin")
                text = args.text
            qmp_send(args.sock, type_messages(text, args.layout))
        elif args.cmd == "config-json":
            sys.stdout.write(config_json(args.name, args.disk, args.mem, args.cpus, args.mounts))
        elif args.cmd == "config-vm":
            for value in config_vm(sys.stdin.read()):
                print(value)
        elif args.cmd == "config-mounts":
            for host, tag, ro in config_mounts(sys.stdin.read()):
                print(format_mount(host, tag, ro))
        elif args.cmd == "base-json":
            sys.stdout.write(base_json(args.dir))
        elif args.cmd == "base-dir":
            print(base_dir(sys.stdin.read()))
    except (LibError, KeyError, ValueError) as e:
        print(f"redemoinho_vm_lib: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
