#!/usr/bin/env python3
"""Normaliza o cofre Bitwarden: funde duplicatas, apaga contas mortas, arruma
nome, url e CPF.

Padrões:

  name  = nome do serviço     (só renomeia o que hoje é hostname)
  url   = só o domínio        (o domínio registrável; de quebra apaga os tokens
                               de reset que estão embutidos nas URLs)
  CPF   = 000.000.000-00      (com ponto e traço; só o CPF declarado em `cpf_digits`)

**Seco por padrão.** Sem `--apply` ele só imprime o plano; com `--apply` ele
escreve. Senha nunca é impressa nem gravada: os itens passam por dentro, em
memória, e o relatório sai só com nome, usuário e URL (que não são segredo).

    bw unlock                              # você, no terminal
    export BW_SESSION="..."                # o valor que o unlock imprime
    python3 bw_normalize.py               # o plano, item a item
    python3 bw_normalize.py --apply       # executa

As decisões (quem funde, quem sai, o CPF) e os nomes dos serviços **não moram no
código**: vêm de `rules.json` e `names.tsv` (veja o README e os `*.example.*`).

A ordem importa: funde primeiro (casando pelos nomes de hoje), depois apaga,
depois normaliza. Os itens apagados vão para a **lixeira do Bitwarden**, e não
para o limbo: dá para restaurar pela interface.
"""

from __future__ import annotations

import argparse
import base64
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse

# ---------------------------------------------------------------- as decisões
# Tudo isto vem de `rules.json` (dado pessoal: fora do repo). Os valores abaixo são o
# "vazio" que `carrega_regras` preenche; sem regras, o script só normaliza nome e URL.

# (nome que fica, usuário que fica, nome que sai, usuário que sai)
FUNDIR: list[tuple[str, str, str, str]] = []

# usuários cujas contas inteiras saem
APAGAR: list[str] = []

# se o item não tiver identificador nenhum além do nome no campo usuário, só sai com
# --sim-apagar-condicional
APAGAR_CONDICIONAL: list[str] = []

# ------------------------------------------------------------- normalização

# o CPF declarado em `cpf_digits`: é o único que vira forma canônica
CPF_DIGITOS = ""
CPF_CANONICO = ""

# O que uma rodada anterior formatou sem ser CPF. Volta ao que era: {formatado: original}
REVERTER: dict[str, str] = {}

# sufixos de dois níveis: o registrável é a etiqueta + esses dois
DOIS_NIVEIS = {
    "com.br", "net.br", "org.br", "gov.br", "edu.br", "art.br", "blog.br",
    "eco.br", "emp.br", "esp.br", "etc.br", "far.br", "ind.br", "inf.br",
    "mil.br", "odo.br", "psi.br", "rec.br", "srv.br", "tur.br", "tv.br",
    "wis.br", "com.au", "net.au", "org.au", "co.uk", "org.uk", "ac.uk",
    "gov.uk", "com.mx", "com.ar", "com.co", "co.nz", "com.pt",
}

# o nome de cada serviço vem do `names.tsv` (padrão em ~/.config/bitwarden-helper/)
CONFIG_DIR = os.environ.get("BW_HELPER_CONFIG") or os.path.join(
    os.path.expanduser("~"), ".config", "bitwarden-helper"
)
ARQUIVO_NOMES = os.path.join(CONFIG_DIR, "names.tsv")
ARQUIVO_REGRAS = os.path.join(CONFIG_DIR, "rules.json")

# domínios que apareceram sem nome curado
FALTANDO: set[str] = set()


def carrega_nomes(caminho: str | None = None) -> dict[str, str]:
    caminho = caminho or ARQUIVO_NOMES
    nomes: dict[str, str] = {}
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            for linha in arquivo:
                if not linha.strip() or linha.lstrip().startswith("#"):
                    continue
                partes = linha.rstrip("\n").split("\t")
                if len(partes) >= 2 and partes[1].strip():
                    nomes[partes[0].strip()] = partes[1].strip()
    except FileNotFoundError:
        print(f"aviso: {caminho} não existe; os nomes saem automáticos.", file=sys.stderr)
    return nomes


NOMES: dict[str, str] = {}


def carrega_regras(caminho: str | None = None) -> None:
    """Lê `rules.json` e preenche as decisões. Sem o arquivo, ficam vazias (e avisa)."""
    global CPF_DIGITOS, CPF_CANONICO
    caminho = caminho or ARQUIVO_REGRAS
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            regras = json.load(arquivo)
    except FileNotFoundError:
        print(f"aviso: {caminho} não existe; sem fundir, apagar nem CPF.", file=sys.stderr)
        return
    FUNDIR[:] = [
        (r["keep_name"], r["keep_user"], r["drop_name"], r["drop_user"])
        for r in regras.get("merge", [])
    ]
    APAGAR[:] = regras.get("delete_users", [])
    APAGAR_CONDICIONAL[:] = regras.get("delete_users_conditional", [])
    REVERTER.clear()
    REVERTER.update(regras.get("revert", {}))
    CPF_DIGITOS = re.sub(r"\D", "", regras.get("cpf_digits", ""))
    CPF_CANONICO = (
        f"{CPF_DIGITOS[:3]}.{CPF_DIGITOS[3:6]}.{CPF_DIGITOS[6:9]}-{CPF_DIGITOS[9:]}"
        if len(CPF_DIGITOS) == 11
        else ""
    )


# prefixos que não são o nome do serviço, quando o nome do item é um hostname
GENERICOS = {
    "www", "login", "auth", "app", "apps", "accounts", "account", "signin",
    "id", "sso", "my", "myaccount", "secure", "loja", "painel", "site", "web",
    "carrinho", "vendasonline", "profile", "openid", "eu", "na", "pt", "us",
    "clients", "dashboard", "forum", "cursos", "portaldoservicos", "portal",
    "minha-conta", "acessoonline", "checkout", "welcome", "api", "cloud",
    "lab", "store", "conta", "cliente", "api.",
}


def host_de(uri: str) -> str:
    """O host de uma URL, sem esquema, sem porta, sem caminho."""
    if "://" not in uri:
        uri = "//" + uri
    alvo = urllib.parse.urlparse(uri)
    host = (alvo.netloc or alvo.path).split("@")[-1].split(":")[0].strip().lower()
    return host.rstrip(".")


def dominio_registravel(host: str) -> str:
    """appleid.apple.com -> apple.com ; www.decathlon.com.br -> decathlon.com.br"""
    partes = [p for p in host.split(".") if p]
    if len(partes) <= 2:
        return ".".join(partes)
    if ".".join(partes[-2:]) in DOIS_NIVEIS:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])


def nome_do_servico(dominio: str) -> str:
    """O nome de gente para um domínio registrável. Curado no `names.tsv`."""
    if dominio in NOMES:
        return NOMES[dominio]
    FALTANDO.add(dominio)
    etiqueta = dominio.split(".")[0]
    return etiqueta[:1].upper() + etiqueta[1:]


def parece_hostname(nome: str) -> bool:
    return "." in nome and " " not in nome.strip()


def nome_normalizado(nome: str) -> str:
    """O nome que o item tem DEPOIS da normalização.

    Se o nome de hoje **já é um nome curado**, ele fica: marca com ponto
    (`Outlook.com`, `Ingresso.com`) parece hostname mas não é, e sem esta guarda
    o script se renomearia para sempre, rodada após rodada.
    """
    limpo = nome.strip()
    if limpo in NOMES.values():
        return limpo
    if parece_hostname(limpo):
        host = host_de(limpo)
        if host:
            return nome_do_servico(dominio_registravel(host))
    return limpo


def cpf_canonico(usuario: str) -> str:
    """Só o CPF declarado em `cpf_digits` vira `000.000.000-00`. Todo o resto passa igual.

    **Onze dígitos não bastam para dizer que é CPF**: celular brasileiro também
    tem onze (DDD de 2 + 9). Foi assim que a primeira rodada formatou telefone
    como CPF: `(11) 91234-5678` virou o CPF canônico.
    """
    if CPF_DIGITOS and re.sub(r"\D", "", usuario) == CPF_DIGITOS:
        return CPF_CANONICO
    return usuario


# ------------------------------------------------------------------ o cofre


def bw(*args: str, entrada: str | None = None) -> str:
    """Roda o `bw`. O que for segredo vai pela entrada padrão, nunca no argv.

    Argumento de linha de comando é público na máquina: qualquer `ps` lê. E o
    payload de um item carrega a senha dele.
    """
    try:
        saida = subprocess.run(
            ["bw", *args], input=entrada, capture_output=True, text=True, timeout=120
        )
    except FileNotFoundError:
        sys.exit("o `bw` não está no PATH.")
    if saida.returncode != 0:
        sys.exit(f"`bw {' '.join(args)}` falhou: {saida.stderr.strip()[:300]}")
    return saida.stdout


def como_lista(bruto: str, origem: str) -> list[dict]:
    """Converte o JSON do Bitwarden em lista, ou para com uma frase que se entende."""
    try:
        itens = json.loads(bruto)
    except json.JSONDecodeError:
        dica = ""
        if "locked" in bruto.lower() or "travado" in bruto.lower():
            dica = " O cofre está travado: rode `bw unlock` e exporte o BW_SESSION."
        sys.exit(f"{origem} não trouxe o JSON do Bitwarden.{dica}")
    if not isinstance(itens, list):
        sys.exit(f"{origem} não trouxe a lista do Bitwarden.")
    return itens


def le_itens() -> list[dict]:
    """Os itens do cofre, de onde vier.

    Se a entrada padrão trouxer o JSON do `bw list items`, usa o que veio,
    assim `bw list items | python3 bw_normalize.py` funciona. Se não, chama o
    `bw` ele mesmo (é o que o `--apply` precisa, porque relê depois de escrever).
    """
    if not sys.stdin.isatty():
        bruto = sys.stdin.read().strip()
        if bruto:
            itens = como_lista(bruto, "a entrada padrão")
            return [i for i in itens if i.get("type") == 1]  # 1 = login
    return [
        i
        for i in como_lista(
            bw("list", "items"),
            "a saída do `bw list items` (o cofre está travado?)",
        )
        if i.get("type") == 1
    ]


def usuario_de(item: dict) -> str:
    return ((item.get("login") or {}).get("username") or "").strip()


def uris_de(item: dict) -> list[dict]:
    return (item.get("login") or {}).get("uris") or []


def acha(itens: list[dict], nome: str, usuario: str) -> dict:
    """Casa por nome e usuário. Exige que seja único; erro se houver ambiguidade."""
    casam = [
        i
        for i in itens
        if i.get("name", "").strip() == nome
        and usuario_de(i).casefold() == usuario.casefold()
    ]
    if len(casam) > 1:
        sys.exit(
            f"achei {len(casam)} itens para «{nome}» <{usuario}>: ambíguo. "
            "Nada foi tocado."
        )
    return casam[0] if casam else None


def escreve(item: dict) -> None:
    """bw edit item <id>, com o item (base64) pela entrada padrão.

    O payload **não** vai no argumento: ele carrega a senha do item, e argv é
    visível no `ps`. Foi assim que uma senha vazou em 2026-09-28.
    """
    carga = base64.b64encode(json.dumps(item).encode()).decode()
    bw("edit", "item", item["id"], entrada=carga)


# ------------------------------------------------------------------ o plano


def plano_funcao(itens: list[dict], aplicar: bool) -> None:
    print("\n## Fundir (o que sai, e o que o que fica herda)")
    for fica_nome, fica_usuario, sai_nome, sai_usuario in FUNDIR:
        fica = acha(itens, fica_nome, fica_usuario)
        sai = acha(itens, sai_nome, sai_usuario)

        # fusão já feita numa rodada anterior: o que saía não existe mais
        if sai is None:
            print(f"\n- «{sai_nome}» <{sai_usuario}>: já não existe, fusão já feita")
            continue
        if fica is None:
            # caso `fotop.com.br` -> «Fotop»: o que ficou foi renomeado para o
            # nome da vítima, então o item que sobrou É ele
            if sai.get("name", "").strip() == nome_normalizado(fica_nome):
                print(
                    f"\n- «{sai_nome}» <{sai_usuario}>: é o que ficou de "
                    f"«{fica_nome}», só renomeado, fusão já feita"
                )
                continue
            sys.exit(
                f"«{fica_nome}» <{fica_usuario}> não existe, mas «{sai_nome}» "
                "existe. Estado inesperado: nada foi tocado."
            )

        fica_uris = {
            host_de(u.get("uri", "")) for u in uris_de(fica) if host_de(u.get("uri", ""))
        }
        herda = [
            u.get("uri")
            for u in uris_de(sai)
            if host_de(u.get("uri", "")) and host_de(u["uri"]) not in fica_uris
        ]
        extras = []
        login_fica, login_sai = fica.get("login") or {}, sai.get("login") or {}
        if login_sai.get("totp") and not login_fica.get("totp"):
            extras.append("TOTP")
        if (sai.get("notes") or "").strip() and not (fica.get("notes") or "").strip():
            extras.append("notas")
        if sai.get("fields") and not fica.get("fields"):
            extras.append("campos extras")

        print(f"\n- fica  «{fica['name']}» <{usuario_de(fica)}>")
        print(f"  sai   «{sai['name']}» <{usuario_de(sai)}>")
        if herda:
            print(f"  herda as URLs: {', '.join(herda)}")
        if extras:
            print(f"  herda: {', '.join(extras)}")

        if aplicar:
            if herda:
                login_fica.setdefault("uris", [])
                for uri in uris_de(sai):
                    host = host_de(uri.get("uri", ""))
                    if host and host not in fica_uris:
                        login_fica["uris"].append(uri)
            if login_sai.get("totp") and not login_fica.get("totp"):
                login_fica["totp"] = login_sai["totp"]
            if (sai.get("notes") or "").strip() and not (fica.get("notes") or "").strip():
                fica["notes"] = sai["notes"]
            if sai.get("fields") and not fica.get("fields"):
                fica["fields"] = sai["fields"]
            if herda or extras:
                fica["login"] = login_fica
                escreve(fica)
            bw("delete", "item", sai["id"])
            print("  feito.")


def plano_apagar(itens: list[dict], aplicar: bool, condicional: bool) -> None:
    print("\n## Apagar contas inteiras")
    alvos = []
    for usuario in APAGAR:
        casam = [i for i in itens if usuario_de(i).casefold() == usuario.casefold()]
        print(f"\n- {usuario}: {len(casam)} conta(s)")
        for item in casam:
            print(f"    «{item['name']}»")
        alvos += casam

    print("\n## Apagar: o caso condicional (conferir o identificador)")
    for usuario in APAGAR_CONDICIONAL:
        casam = [i for i in itens if usuario_de(i).casefold() == usuario.casefold()]
        for item in casam:
            login = item.get("login") or {}
            carga = []
            if login.get("totp"):
                carga.append("TOTP")
            if (item.get("notes") or "").strip():
                carga.append("notas")
            if item.get("fields"):
                carga.append(f"{len(item['fields'])} campo(s) extra(s)")
            uris = [u.get("uri") for u in uris_de(item) if u.get("uri")]
            convite = any(
                "invitation" in (u or "") or "/signup" in (u or "") or "token" in (u or "")
                for u in uris
            )
            print(f"\n- «{item['name']}» <{usuario_de(item)}>")
            print(f"    carga além de nome/usuário/senha: {', '.join(carga) or 'nenhuma'}")
            print(f"    URL parece convite/aceite: {'sim' if convite else 'não'}")
            if condicional:
                print("    -> apagar (item condicional das regras)")
                alvos.append(item)
            elif not carga:
                print("    -> sem identificador nenhum: candidato a sair")

    for item in alvos:
        if aplicar:
            bw("delete", "item", item["id"])
    if aplicar:
        print(f"\n{len(alvos)} conta(s) apagada(s) (lixeira do Bitwarden).")


def plano_normalizar(itens: list[dict], aplicar: bool) -> None:
    print("\n## Normalizar (nome, url e CPF)")
    renomear, urlar, cpf, outros = [], [], [], []

    for item in itens:
        nome = (item.get("name") or "").strip()
        login = item.get("login") or {}
        usuario = usuario_de(item)

        novo_nome = nome_normalizado(nome)

        novas_uris = []
        for uri in uris_de(item):
            bruto = uri.get("uri") or ""
            host = host_de(bruto)
            nova = dominio_registravel(host) if host else bruto
            if nova not in novas_uris:
                novas_uris.append(nova)

        # o que a rodada anterior formatou sem ser CPF volta ao que era
        novo_usuario = REVERTER.get(usuario, cpf_canonico(usuario))

        # onze dígitos que não são o CPF declarado: não se toca, mas se avisa
        if CPF_DIGITOS and re.fullmatch(r"\d{11}", usuario) and usuario != CPF_DIGITOS:
            outros.append((item, usuario))

        if novo_nome != nome:
            renomear.append((item, nome, novo_nome))
        if novas_uris != [u.get("uri") for u in uris_de(item)]:
            urlar.append((item, [u.get("uri") for u in uris_de(item)], novas_uris))
        if novo_usuario != usuario:
            cpf.append((item, usuario, novo_usuario))

    print(f"\n### nome: {len(renomear)} troca(s)")
    for _, antes, depois in renomear:
        print(f"    «{antes}»  ->  «{depois}»")

    print(f"\n### url: {len(urlar)} item(ns) com URL a enxugar")
    for _, antes, depois in urlar[:40]:
        print(f"    {' · '.join(antes)[:90]}")
        print(f"      -> {' · '.join(depois)}")
    if len(urlar) > 40:
        print(f"    … e mais {len(urlar) - 40}")

    print(f"\n### usuário: {len(cpf)} item(ns) (CPF canônico, e a volta do que não era)")
    for item, antes, depois in cpf:
        marca = " (VOLTA: não é CPF)" if antes in REVERTER else ""
        print(f"    «{item['name']}»  <{antes}>  ->  <{depois}>{marca}")

    if outros:
        print(
            f"\n### onze dígitos que não são o CPF declarado: {len(outros)} item(ns): NÃO tocados"
        )
        print("    (é CPF de outra pessoa? telefone? número de conta? Confira)")
        for item, usuario in outros:
            print(f"    «{item['name']}»  <{usuario}>")

    if FALTANDO:
        print(f"\n### domínio sem nome curado no `names.tsv` ({len(FALTANDO)})")
        print("    Caiu no automático: acrescente a linha certa no arquivo.")
        for dominio in sorted(FALTANDO):
            etiqueta = dominio.split(".")[0]
            print(f"    {dominio}  ->  «{etiqueta[:1].upper() + etiqueta[1:]}»")

    if aplicar:
        tocados = {id(i): i for i, *_ in renomear + urlar + cpf}
        total = len(tocados)
        for n, item in enumerate(tocados.values(), 1):
            nome = (item.get("name") or "").strip()
            item["name"] = nome_normalizado(nome)
            login = item.get("login") or {}
            item["login"] = login
            login["username"] = cpf_canonico(usuario_de(item))
            enxutas, vistos = [], set()
            for uri in login.get("uris") or []:
                bruto = uri.get("uri") or ""
                host = host_de(bruto)
                nova = dominio_registravel(host) if host else bruto
                if nova in vistos:
                    continue
                vistos.add(nova)
                uri["uri"] = nova
                enxutas.append(uri)
            if login.get("uris"):
                login["uris"] = enxutas
            escreve(item)
            if n % 25 == 0 or n == total:
                print(f"    … {n}/{total} reescritos", flush=True)
        print(f"\n{total} item(ns) reescrito(s).")


def plano_dominios(itens: list[dict]) -> None:
    """O aviso: mais de uma conta no mesmo domínio.

    A url passa a guardar só o domínio registrável, então dois itens que hoje
    moram em subdomínios diferentes (`login.x.com` e `www.x.com`) passam a
    apontar para o mesmo lugar. Quando são contas diferentes, isso importa.
    """
    print("\n## Mesmo domínio, contas diferentes")
    grupos: dict[str, list[dict]] = collections.defaultdict(list)
    for item in itens:
        dominios = {
            dominio_registravel(host)
            for host in (host_de(u.get("uri", "")) for u in uris_de(item))
            if host
        }
        for dominio in dominios:
            grupos[dominio].append(item)

    achou = False
    for dominio, membros in sorted(grupos.items()):
        if len(membros) < 2:
            continue
        achou = True
        hosts = sorted(
            {
                host
                for m in membros
                for host in (host_de(u.get("uri", "")) for u in uris_de(m))
                if host
            }
        )
        usuarios = {usuario_de(m).casefold() for m in membros}
        senhas = {
            hashlib.sha256(
                (((m.get("login") or {}).get("password")) or "").encode()
            ).hexdigest()
            for m in membros
        }
        print(
            f"\n- {dominio}: {len(membros)} itens, "
            f"{len(usuarios)} usuário(s), {len(senhas)} senha(s) distinta(s)"
        )
        for m in membros:
            print(f"    «{m['name']}»  <{usuario_de(m)}>")
        if len(hosts) > 1:
            print(f"    subdomínios: {', '.join(hosts)}")
        if len(usuarios) > 1:
            print("    >> contas DIFERENTES no mesmo domínio")
    if not achou:
        print("(nenhum)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="escreve no cofre (padrão: seco)")
    ap.add_argument(
        "--sim-apagar-condicional",
        action="store_true",
        help="inclui os `delete_users_conditional`, se o item não tiver identificador",
    )
    ap.add_argument("--rules", help=f"rules.json (padrão: {ARQUIVO_REGRAS})")
    ap.add_argument("--names", help=f"names.tsv (padrão: {ARQUIVO_NOMES})")
    args = ap.parse_args()
    carrega_regras(args.rules)
    NOMES.update(carrega_nomes(args.names))

    itens = le_itens()
    print(f"{len(itens)} logins no cofre.")
    if not args.apply:
        print("MODO SECO: nada será escrito. Use --apply para executar.\n")

    plano_funcao(itens, args.apply)

    # depois de fundir, os itens que saíram não existem mais: recarrega
    if args.apply:
        itens = le_itens()

    plano_apagar(itens, args.apply, args.sim_apagar_condicional)

    if args.apply:
        itens = le_itens()
    plano_normalizar(itens, args.apply)

    plano_dominios(itens)

    return 0


if __name__ == "__main__":
    sys.exit(main())
