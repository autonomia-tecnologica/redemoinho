#!/usr/bin/env python3
"""Termina (ou refaz) a limpeza do Gmail pesado e antigo — determinístico, por IMAP.

O que faz: acha as conversas que casam com uma busca do Gmail (padrão
`before:2020 larger:1M`) e as move pra **Lixeira**. Nada é apagado de vez: a
Lixeira dá 30 dias de rede antes do Gmail sumir com o conteúdo, e o backup
completo (Google Takeout) já está no Glacier cifrado.

Por que não pelo conector MCP: as ferramentas dele são uma-thread-por-chamada
(`trash_thread`, `label_thread`, …). Fazer centenas de chamadas obriga o LLM a
estar no meio de cada uma, enchendo o contexto — foi o que estourou a sessão de
2026-10-05. Aqui é um processo só, sem modelo nenhum no laço: o IMAP faz
`SEARCH` uma vez e `COPY` em lote pra `[Gmail]/Trash`.

Onde mora a senha: **selada no cofre legado**, não num arquivo em claro. A App
Password do Gmail é uma linha da tabela `secret` de escopo `gmail`, selada com
a Chave Principal (`at.core.secrets`), a mesma porta que a credencial do Jev
usa. A Chave Principal vem do ambiente (`AT_MAIN_KEY`) ou de
`~/.config/at/AT_MAIN_KEY` — a grade 2 de §4, fora de qualquer pasta de
trabalho. Este script lê a senha abrindo o cofre, e **nunca** a imprime.

Pré-requisito (uma vez só):
  1. Conta Google com verificação em duas etapas ligada, e IMAP habilitado
     (Gmail → Configurações → Encaminhamento e POP/IMAP → Habilitar IMAP).
  2. App Password em https://myaccount.google.com/apppasswords (16 letras).
  3. Selar a senha aqui, digitando-a escondida (nunca em histórico nem em log):
       python3 tools/gmail-clean-old/gmail-clean-old.py --configure

Semântica de "conversa" vs "mensagem": por padrão o script trasha a CONVERSA
inteira (todas as mensagens de cada thread que casou com a busca) — é o que a
tarefa original fez (`trash_thread` move a thread toda). Use `--messages` para
trashar só as mensagens que casaram, se preferir não arrastar irmãs recentes de
uma thread mista.

Uso:
  python3 tools/gmail-clean-old/gmail-clean-old.py --configure          # digita e sela
  python3 tools/gmail-clean-old/gmail-clean-old.py                      # dry-run, conta
  python3 tools/gmail-clean-old/gmail-clean-old.py --go                 # move pra Lixeira
  python3 tools/gmail-clean-old/gmail-clean-old.py --go --messages      # só as mensagens
  python3 tools/gmail-clean-old/gmail-clean-old.py --query 'before:2022 larger:5M'
  python3 tools/gmail-clean-old/gmail-clean-old.py --user fulano@example.org
"""

from __future__ import annotations

import argparse
import getpass
import imaplib
import os
import re
import ssl
import sys
import time
from datetime import datetime
from pathlib import Path

HOST = "imap.gmail.com"
DEFAULT_USER = "fulano@example.org"
DEFAULT_QUERY = "before:2020 larger:1M -in:trash"
SERVICE = "gmail"  # o escopo do cofre desta credencial
CHUNK = 200  # UIDs por comando COPY/STORE — mantém a linha IMAP curta

MAIN_KEY_ENV = "AT_MAIN_KEY"
MAIN_KEY_FILE = (".config", "at", "AT_MAIN_KEY")


# --------------------------------------------------------------------------
# O cofre legado — a mesma porta que `at.core.assist` usa pra credencial do Jev.
# --------------------------------------------------------------------------

def repo_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def _enter_engine():
    """Roda o FONTE do motor legado copiado em `App/at`, como o CLI da pasta."""
    repo = repo_dir()
    if str(repo / "App") not in sys.path:
        sys.path.insert(0, str(repo / "App"))
    from at.core import permissions, secrets, tables  # noqa: E402
    from at.data import store  # noqa: E402
    from at.encryption import vault  # noqa: E402

    return permissions, secrets, tables, store, vault


def main_key() -> str | None:
    """A Chave Principal — do ambiente, ou de `~/.config/at/AT_MAIN_KEY`."""
    from_env = os.environ.get(MAIN_KEY_ENV)
    if from_env:
        return from_env.strip()
    path = Path(os.path.expanduser("~")).joinpath(*MAIN_KEY_FILE)
    try:
        return path.read_text().strip() or None
    except OSError:
        return None


def _row(store, permissions, secrets):
    for row in store.load(permissions.SECRET):
        if row.get(secrets.SCOPE) == SERVICE:
            return row
    return None


def configure() -> int:
    """Sela a App Password nesta pasta — cria a linha `secret` de escopo
    `gmail`, ou reescreve a dela. O valor entra pela entrada padrão, escondido,
    e não sai daqui em claro (§4)."""
    permissions, secrets, tables, store, vault = _enter_engine()
    key = main_key()
    if not key:
        print(f"ERRO: sem Chave Principal (nem ${MAIN_KEY_ENV} nem ~/.config/at/AT_MAIN_KEY).",
              file=sys.stderr)
        return 1
    if sys.stdin.isatty():
        value = getpass.getpass("App Password do Gmail (16 letras): ")
    else:
        value = sys.stdin.readline()
    value = re.sub(r"\s+", "", value)
    if not value:
        print("ERRO: valor vazio.", file=sys.stderr)
        return 1
    try:
        envelope = vault.seal(value, secrets.key_of(SERVICE, key))
    except secrets.SecretsError:
        print("ERRO: a Chave Principal foi recusada pelo cofre (frase curta ou escopo inválido).",
              file=sys.stderr)
        return 1
    row = _row(store, permissions, secrets)
    if row is None:
        tables.create("secret", {"name": SERVICE, "service": SERVICE, secrets.SEALED: envelope})
        print(f"selado: nova linha de escopo '{SERVICE}' na tabela secret.")
    else:
        tables.edit("secret", store.number_of(row), {secrets.SEALED: envelope})
        print(f"selado: linha de escopo '{SERVICE}' reescrita (rotação).")
    return 0


def read_password() -> str:
    """A App Password, aberta do cofre — ou sai dizendo como selar."""
    permissions, secrets, tables, store, vault = _enter_engine()
    key = main_key()
    if not key:
        sys.exit(f"ERRO: sem Chave Principal ($AT_MAIN_KEY / ~/.config/at/AT_MAIN_KEY).")
    row = _row(store, permissions, secrets)
    if row is None:
        sys.exit(f"ERRO: nenhuma credencial selada de escopo '{SERVICE}'. "
                 f"Rode: python3 {sys.argv[0]} --configure")
    value = secrets.open_value(row, key)
    if not value:
        sys.exit("ERRO: a Chave Principal não abriu a credencial do Gmail.")
    return re.sub(r"\s+", "", value)


# --------------------------------------------------------------------------
# IMAP
# --------------------------------------------------------------------------

def connect(user: str, password: str) -> imaplib.IMAP4_SSL:
    m = imaplib.IMAP4_SSL(HOST, 993, ssl_context=ssl.create_default_context())
    m.login(user, password)
    return m


def _parse_list_line(raw: bytes) -> tuple[set[str], str]:
    """(flags, nome_da_pasta) de uma linha do LIST do IMAP."""
    text = raw.decode("utf-8", "replace")
    mm = re.match(r'\((?P<flags>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<name>.+)$', text)
    if not mm:
        return set(), ""
    flags = {f.lower() for f in mm.group("flags").split()}
    name = mm.group("name").strip()
    if name.startswith('"') and name.endswith('"'):
        name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return flags, name


def find_folder(m: imaplib.IMAP4_SSL, attr: str) -> str | None:
    """A pasta pela flag de uso especial (\\All, \\Trash), seja qual for o idioma
    da conta — `[Gmail]/All Mail` em inglês é `[Gmail]/Todos os e-mails` em
    português; a flag não muda."""
    typ, data = m.list()
    if typ != "OK":
        return None
    for line in data or []:
        if isinstance(line, bytes):
            flags, name = _parse_list_line(line)
            if attr in flags:
                return name
    return None


def search_uids(m: imaplib.IMAP4_SSL, query: str) -> list[str]:
    """UIDs no mailbox aberto que casam com a busca crua do Gmail (X-GM-RAW)."""
    typ, data = m.uid("SEARCH", None, "X-GM-RAW", f'"{query}"')
    if typ != "OK":
        sys.exit(f"ERRO: busca falhou: {typ} {data!r}")
    joined = b" ".join(d for d in (data or []) if isinstance(d, bytes))
    return joined.decode().split() if joined.strip() else []


def thread_ids(m: imaplib.IMAP4_SSL, uids: list[str]) -> dict[str, str]:
    """UID -> thread id (X-GM-THRID), em lotes."""
    out: dict[str, str] = {}
    for i in range(0, len(uids), CHUNK):
        batch = ",".join(uids[i : i + CHUNK])
        typ, data = m.uid("FETCH", batch, "(X-GM-THRID)")
        if typ != "OK":
            continue
        for item in data or []:
            blob = item if isinstance(item, bytes) else b""
            mid = re.search(rb"UID (\d+)", blob)
            tid = re.search(rb"X-GM-THRID (\d+)", blob)
            if mid and tid:
                out[mid.group(1).decode()] = tid.group(1).decode()
    return out


def expand_threads(m: imaplib.IMAP4_SSL, tids: set[str], log) -> list[str]:
    """Todos os UIDs (no mailbox aberto) de cada thread dada."""
    seen: set[str] = set()
    for n, tid in enumerate(sorted(tids), 1):
        typ, data = m.uid("SEARCH", None, "X-GM-THRID", tid)
        if typ == "OK" and data and data[0]:
            seen.update(data[0].decode().split())
        if n % 100 == 0:
            log(f"    ...{n}/{len(tids)} threads expandidas")
    return sorted(seen, key=int)


def trash(m: imaplib.IMAP4_SSL, uids: list[str], dest: str, log) -> int:
    """Move UIDs pra `dest` (Lixeira), em lotes. O COPY é o que move — no Gmail
    pasta é rótulo, então copiar pra Lixeira poe o rótulo TRASH e tira a
    mensagem do All Mail. O STORE+EXPUNGE no All Mail é reforço best-effort."""
    moved = 0
    quoted = f'"{dest}"'
    for i in range(0, len(uids), CHUNK):
        batch = ",".join(uids[i : i + CHUNK])
        typ, data = m.uid("COPY", batch, quoted)
        if typ != "OK":
            log(f"  COPY falhou p/ lote {i // CHUNK}: {typ} {data!r}")
            continue
        moved += len(uids[i : i + CHUNK])
        try:  # o COPY já bastou; isto é só reforço, e pode não achar mais os UIDs
            m.uid("STORE", batch, "+FLAGS.SILENT", r"(\Deleted)")
            typ2, _ = m.uid("EXPUNGE", batch)  # UID EXPUNGE (UIDPLUS)
            if typ2 != "OK":
                m.expunge()
        except imaplib.IMAP4.error:
            pass
        log(f"  lote {i // CHUNK}: {len(uids[i : i + CHUNK])} movidos")
    return moved


def main() -> int:
    ap = argparse.ArgumentParser(description="Move mail antigo/pesado do Gmail pra Lixeira.")
    ap.add_argument("--user", default=DEFAULT_USER)
    ap.add_argument("--query", default=DEFAULT_QUERY)
    ap.add_argument("--messages", action="store_true",
                    help="trasha só as mensagens que casaram (padrão: a thread toda)")
    ap.add_argument("--limit", type=int, default=0, help="máx. de UIDs a mover (teste)")
    ap.add_argument("--configure", action="store_true",
                    help="sela a App Password no cofre desta pasta e sai")
    ap.add_argument("--go", action="store_true", help="executa (sem isso, só conta)")
    args = ap.parse_args()

    if args.configure:
        return configure()

    log_path = repo_dir() / "Backup" / f"gmail-limpeza-{datetime.now():%Y%m%d-%H%M%S}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logf = log_path.open("a")
    started = time.time()

    def log(msg: str) -> None:
        line = f"[{datetime.now():%H:%M:%S}] {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    log(f"conta={args.user}  busca='{args.query}'  modo={'mensagens' if args.messages else 'threads'}"
        f"  {'GO' if args.go else 'DRY-RUN'}  log={log_path}")
    m = connect(args.user, read_password())
    log("IMAP: conectado")

    try:
        all_mail = find_folder(m, r"\all") or "[Gmail]/All Mail"
        trash_box = find_folder(m, r"\trash") or "[Gmail]/Trash"
        log(f"pastas: All Mail='{all_mail}'  Lixeira='{trash_box}'")

        typ, sel = m.select(f'"{all_mail}"', readonly=not args.go)
        if typ != "OK":
            log(f"ERRO: não abri '{all_mail}'")
            return 1
        log(f"selecionado '{all_mail}' ({sel[0].decode() if sel and sel[0] else '?'} msgs)")

        uids = search_uids(m, args.query)
        log(f"casam com a busca: {len(uids)} mensagens")

        if args.messages:
            target = uids
        else:
            tids = set(thread_ids(m, uids).values())
            log(f"threads distintas: {len(tids)} — expandindo p/ todas as mensagens")
            target = expand_threads(m, tids, log)
            log(f"mensagens no total (threads inteiras): {len(target)}")

        if args.limit:
            target = target[: args.limit]
            log(f"--limit: cortando em {len(target)}")

        if not target:
            log("nada a fazer.")
            return 0

        if not args.go:
            log(f"DRY-RUN: moveria {len(target)} mensagens p/ '{trash_box}'. "
                "Rode com --go para executar.")
            return 0

        moved = trash(m, target, trash_box, log)
        log(f"movidas p/ Lixeira: {moved}")

        m2 = connect(args.user, read_password())
        m2.select(f'"{all_mail}"', readonly=True)
        left = search_uids(m2, args.query)
        log(f"sobrou casando com a busca: {len(left)} (antes: {len(uids)})")
        m2.logout()
        log(f"PRONTO em {time.time() - started:.0f}s. Lixeira tem 30 dias de rede.")
        return 0
    finally:
        try:
            m.logout()
        except Exception:
            pass
        logf.close()


if __name__ == "__main__":
    raise SystemExit(main())
