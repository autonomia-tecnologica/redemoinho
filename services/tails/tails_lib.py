#!/usr/bin/env python3
"""Funções puras do lançador `tails` (sem root, sem rede, sem segredo).

Subcomandos (usados pelos scripts bash e pelos testes):
  pick-server --country CC   lê o JSON de /v4/server/clusters/generic do Surfshark na entrada;
                             imprime endpoint (host:porta) e chave pública do peer, uma por linha.
  latest-iso                 lê o latest.json do Tails na entrada; imprime url, tamanho, sha256, versão.
  check-status FPR           lê a saída `gpg --status-fd 1 --verify` na entrada; sai com 0 só se a
                             assinatura é boa e foi feita pela chave primária FPR.
  qemu-args --iso I --sock S [--mem MB] [--cpus N]
                             imprime o argv do QEMU separado por NUL (lido com mapfile -d '').

Roda com `python3 -I`: não importa módulo do diretório de trabalho.
"""
import argparse
import json
import re
import sys

WG_PORT = 51820
B64_KEY = re.compile(r"^[A-Za-z0-9+/]{43}=$")
HOSTNAME = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")
CC = re.compile(r"^[A-Za-z]{2}$")


class LibError(Exception):
    pass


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


def latest_iso(meta):
    """Devolve (url, size, sha256, versão) do alvo ISO do canal estável."""
    for inst in meta.get("installations", []):
        for path in inst.get("installation-paths", []):
            if path.get("type") != "iso":
                continue
            files = path.get("target-files", [])
            if len(files) != 1:
                raise LibError("alvo ISO com mais de um arquivo")
            f = files[0]
            url = f["url"]
            if not url.startswith("https://download.tails.net/") or not url.endswith(".iso"):
                raise LibError(f"URL do ISO fora do esperado: {url}")
            sha = f["sha256"]
            if not re.fullmatch(r"[0-9a-f]{64}", sha):
                raise LibError("sha256 do ISO com formato inesperado")
            return url, int(f["size"]), sha, inst["version"]
    raise LibError("nenhum alvo ISO no latest.json")


def check_status(status_text, primary_fpr):
    """True só se gpg reportou GOODSIG e VALIDSIG cuja chave primária é primary_fpr."""
    good = False
    valid_primary = None
    for line in status_text.splitlines():
        if not line.startswith("[GNUPG:] "):
            continue
        parts = line.split()
        if parts[1] == "BADSIG":
            return False
        if parts[1] == "GOODSIG":
            good = True
        if parts[1] == "VALIDSIG":
            # Último campo do VALIDSIG é a fingerprint da chave primária (mesmo se assinou com subchave).
            valid_primary = parts[-1]
    return good and valid_primary == primary_fpr.upper()


QEMU_BIN = "qemu-system-x86_64"


def qemu_args(iso, sock, mem=4096, cpus=2):
    """argv do QEMU: KVM, ISO só leitura como CD, sem disco, uma placa user (slirp) e SPICE em socket."""
    if not iso.startswith("/") or not sock.startswith("/"):
        raise LibError("ISO e socket precisam de caminho absoluto")
    if not 1024 <= mem <= 65536 or not 1 <= cpus <= 16:
        raise LibError("memória ou CPUs fora da faixa")
    return [
        QEMU_BIN,
        "-name", "tails",
        "-enable-kvm", "-cpu", "host",
        "-machine", "q35",
        "-smp", str(cpus),
        "-m", str(mem),
        "-drive", f"file={iso},media=cdrom,readonly=on,format=raw",
        "-boot", "d",
        "-netdev", "user,id=tailsnet",
        "-device", "virtio-net-pci,netdev=tailsnet",
        "-device", "virtio-vga",
        "-device", "virtio-serial-pci",
        "-chardev", "spicevmc,id=vdagent,name=vdagent",
        "-device", "virtserialport,chardev=vdagent,name=com.redhat.spice.0",
        "-spice", f"unix=on,addr={sock},disable-ticketing=on",
        "-device", "qemu-xhci,id=xhci",
        "-device", "usb-tablet,bus=xhci.0",
        "-no-reboot",
    ]


def main(argv):
    ap = argparse.ArgumentParser(prog="tails_lib.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick-server")
    p.add_argument("--country", required=True)
    sub.add_parser("latest-iso")
    p = sub.add_parser("check-status")
    p.add_argument("fpr")
    p = sub.add_parser("qemu-args")
    p.add_argument("--iso", required=True)
    p.add_argument("--sock", required=True)
    p.add_argument("--mem", type=int, default=4096)
    p.add_argument("--cpus", type=int, default=2)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "pick-server":
            endpoint, pubkey = pick_server(json.load(sys.stdin), args.country)
            print(endpoint)
            print(pubkey)
        elif args.cmd == "latest-iso":
            url, size, sha, version = latest_iso(json.load(sys.stdin))
            print(url)
            print(size)
            print(sha)
            print(version)
        elif args.cmd == "check-status":
            return 0 if check_status(sys.stdin.read(), args.fpr) else 1
        elif args.cmd == "qemu-args":
            sys.stdout.write("\0".join(qemu_args(args.iso, args.sock, args.mem, args.cpus)) + "\0")
    except (LibError, KeyError, ValueError) as e:
        print(f"tails_lib: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
