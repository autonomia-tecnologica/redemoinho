#!/usr/bin/env python3
"""Thin CLI for the panel CA on the desktop.

The library is `pki.py`; this module only parses arguments, asks the passphrase
on the terminal and prints the result. The CA private key never leaves
`~/.config/painel` and never reaches the API: the desktop signs and posts the
certificate.

Usage:
    admin.py init
    admin.py sign device.csr [--days 180] [--out PATH] [--admin]
    admin.py approve NONCE --csr device.csr --url https://painel.<dominio>:8710
    admin.py server painel.<dominio> [--days 365] [--force]
    admin.py admin [--days 180] [--force]
    admin.py revoke SERIAL
    admin.py verify device.pem [--ca ca.pem]
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import hostcert  # noqa: E402
import pki  # noqa: E402


def ask_passphrase(confirm: bool) -> str:
    try:
        passphrase = getpass.getpass("Passphrase da CA: ")
        if confirm:
            again = getpass.getpass("Repita a passphrase: ")
    except EOFError as exc:
        raise pki.EnrollError("passphrase não informada no terminal") from exc
    if not passphrase:
        raise pki.EnrollError("passphrase vazia não é aceita")
    if confirm and passphrase != again:
        raise pki.EnrollError("as passphrases não conferem")
    return passphrase


def _print_certificate(path: Path, certificate) -> None:
    print(f"certificado emitido: {path}")
    print(f"  série:      {pki.serial_hex(certificate.serial_number)}")
    print(f"  aparelho:   {pki.common_name_of(certificate.subject)}")
    print(
        "  válido até: "
        f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
    )


def _api_url(args: argparse.Namespace) -> str:
    if args.url:
        return args.url
    if args.config:
        try:
            document = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except OSError as exc:
            raise pki.EnrollError(f"não consegui ler {args.config}: {exc.strerror}") from exc
        except ValueError as exc:
            raise pki.EnrollError(f"{args.config} não é JSON válido") from exc
        url = document.get("api_url") if isinstance(document, dict) else None
        if isinstance(url, str) and url.strip():
            return url.strip()
        raise pki.EnrollError(f"{args.config} não tem api_url")
    raise pki.EnrollError("informe --url ou --config com o api_url do painel")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="admin.py",
        description="CA local do painel: init, sign, approve, server, admin, revoke e verify.",
    )
    parser.add_argument("--ca-dir", type=Path, help="pasta da CA (padrão: ~/.config/painel)")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="cria a CA local cifrada por passphrase")
    init.add_argument("--common-name", default=pki.CA_COMMON_NAME, help="CN da CA")
    init.add_argument("--days", type=int, default=pki.CA_DAYS, help="validade da CA em dias")

    sign = commands.add_parser("sign", help="emite certificado de aparelho para um CSR")
    sign.add_argument("csr", type=Path, help="CSR PKCS#10 do aparelho")
    sign.add_argument("--days", type=int, default=pki.CERT_DAYS, help="validade em dias")
    sign.add_argument("--out", type=Path, help="caminho do certificado emitido")
    sign.add_argument("--admin", action="store_true", help="assina CSR com CN de admin")

    approve = commands.add_parser(
        "approve", help="assina o CSR e entrega o certificado pela API"
    )
    approve.add_argument("nonce", help="nonce de uso único mostrado pelo app")
    approve.add_argument("--csr", type=Path, required=True, help="CSR PKCS#10 do aparelho")
    approve.add_argument("--url", help="URL base da API do painel")
    approve.add_argument("--config", type=Path, help="JSON com api_url (config do app)")
    approve.add_argument("--days", type=int, default=pki.CERT_DAYS, help="validade em dias")
    approve.add_argument("--admin-cert", type=Path, help="certificado de admin")
    approve.add_argument("--admin-key", type=Path, help="chave do certificado de admin")
    approve.add_argument("--ca", type=Path, help="CA que assina o servidor da API")

    server = commands.add_parser(
        "server", help="gera chave, CSR e certificado do servidor (SAN e serverAuth)"
    )
    server.add_argument("hostname", help="nome do servidor, ex.: painel.<dominio>")
    server.add_argument("--days", type=int, default=pki.SERVER_DAYS, help="validade em dias")
    server.add_argument("--force", action="store_true", help="regenera se já existe")

    admin = commands.add_parser(
        "admin", help="gera chave, CSR e certificado de admin (CN painel-admin)"
    )
    admin.add_argument("--days", type=int, default=pki.ADMIN_DAYS, help="validade em dias")
    admin.add_argument("--force", action="store_true", help="regenera se já existe")

    revoke_cmd = commands.add_parser("revoke", help="revoga uma série emitida")
    revoke_cmd.add_argument("serial", help="série em hexadecimal, como emitida")

    verify = commands.add_parser("verify", help="confere cadeia, validade e revogação")
    verify.add_argument("certificate", type=Path, help="certificado do aparelho")
    verify.add_argument("--ca", type=Path, help="CA alternativa para conferir a cadeia")

    return parser


def run(args: argparse.Namespace) -> int:
    directory = args.ca_dir or pki.config_dir()

    if args.command == "init":
        certificate = pki.init_ca(
            directory,
            ask_passphrase(confirm=True),
            common_name=args.common_name,
            days=args.days,
        )
        print(f"CA criada em {directory}")
        print(f"  certificado: {directory / pki.CA_CERT}")
        print(f"  chave:       {directory / pki.CA_KEY} (cifrada, 0600)")
        print(
            "  válida até:  "
            f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
        )
        return 0

    if args.command == "sign":
        certificate, path = pki.sign_csr(
            directory,
            args.csr,
            ask_passphrase(confirm=False),
            days=args.days,
            out=args.out,
            admin=args.admin,
        )
        _print_certificate(path, certificate)
        return 0

    if args.command == "approve":
        certificate, path = pki.sign_csr(
            directory,
            args.csr,
            ask_passphrase(confirm=False),
            days=args.days,
        )
        document = pki.approve_enrollment(
            args.nonce,
            certificate.public_bytes(pki.serialization.Encoding.PEM).decode("ascii"),
            _api_url(args),
            args.admin_cert or (directory / "admin.pem"),
            args.admin_key or (directory / "admin.key"),
            args.ca or (directory / pki.CA_CERT),
        )
        _print_certificate(path, certificate)
        print(f"  API:        {document['state']}")
        return 0

    if args.command in ("server", "admin"):
        if args.command == "server":
            cert_file = directory / "server.pem"
            if cert_file.exists() and not args.force:
                certificate = pki.load_certificate(cert_file)
                print(f"certificado já existe: {cert_file} (use --force para regenerar)")
                return 0
            certificate, path = hostcert.ensure_host_certificate(
                directory,
                args.hostname,
                ask_passphrase(confirm=False),
                days=args.days,
                force=args.force,
            )
        else:
            cert_file = directory / "admin.pem"
            if cert_file.exists() and not args.force:
                certificate = pki.load_certificate(cert_file)
                print(f"certificado já existe: {cert_file} (use --force para regenerar)")
                return 0
            certificate, path = hostcert.ensure_admin_certificate(
                directory,
                ask_passphrase(confirm=False),
                days=args.days,
                force=args.force,
            )
        _print_certificate(path, certificate)
        return 0

    if args.command == "revoke":
        serial = pki.revoke(directory, args.serial)
        print(f"série {pki.serial_hex(serial)} revogada")
        return 0

    certificate = pki.verify_certificate(directory, args.certificate, ca_path=args.ca)
    print(f"OK: certificado válido para {pki.common_name_of(certificate.subject)}")
    print(f"  série:      {pki.serial_hex(certificate.serial_number)}")
    print(
        "  validade:   "
        f"{certificate.not_valid_before_utc.isoformat(timespec='seconds')} até "
        f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except pki.EnrollError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"erro: falha de arquivo: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrompido", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
