"""Catalog readers of the quickget script and of the Tails `latest.json`.

Only reading: names, releases, editions and URLs come from the external quickget (fixed release) and
the Tails API; download and checksum stay with quickget, or with the Tails override.
"""
import json
import re

from redemoinho_vm_common import LibError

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

