#!/usr/bin/env python3
"""Contas repetidas no cofre Bitwarden — sem mostrar senha nenhuma.

Lê o JSON do `bw list items` pela entrada padrão e agrupa por três critérios:

  1. senha repetida  — mesmo usuário + mesma senha é conta a mesclar; mesma
                       senha com usuário diferente é reúso (o mesmo achado,
                       outro problema);
  2. usuário repetido — o caso Apple/iCloud: dois itens, um usuário só (a
                        senha pode ou não bater — quando não bate, é pra olhar);
  3. nome repetido   — o mesmo serviço cadastrado duas vezes (ex.: `ngrok.com`
                       e `Ngrok`), quase sempre duplicata de cadastro.

A senha nunca é impressa nem gravada: vira um resumo irreversível em memória,
usado só pra comparar. O relatório sai com nome do item, usuário e URLs —
que não são segredo.

    bw unlock                        # você, no terminal (a senha mestra é sua)
    export BW_SESSION="..."          # o valor que o unlock imprime
    bw list items | python3 bw-duplicates.py

Nada é escrito em disco — e **não** redirecione o `bw list items` pra arquivo:
isso seria o cofre inteiro em claro, que é justamente o que este script evita.
"""

from __future__ import annotations

import collections
import hashlib
import json
import sys


def resumo(senha: str) -> str:
    """Resumo irreversível da senha: comparável, não legível, nunca gravado."""
    return hashlib.sha256(senha.encode("utf-8")).hexdigest()


def chave(texto: str) -> str:
    return texto.strip().casefold()


def carrega(itens: list[dict]) -> list[dict]:
    logins = []
    for item in itens:
        if item.get("type") != 1:  # 1 = login; nota/cartão/identidade não têm senha
            continue
        login = item.get("login") or {}
        senha = login.get("password") or ""
        logins.append(
            {
                "nome": (item.get("name") or "(sem nome)").strip(),
                "usuario": (login.get("username") or "").strip(),
                "urls": [
                    uri.get("uri")
                    for uri in (login.get("uris") or [])
                    if uri.get("uri")
                ],
                "senha": resumo(senha) if senha else "",
            }
        )
    return logins


def linha(item: dict) -> str:
    partes = [item["nome"]]
    if item["usuario"]:
        partes.append(f"<{item['usuario']}>")
    if item["urls"]:
        partes.append("·".join(item["urls"]))
    return "  ".join(partes)


def secao(titulo: str, nota: str = "") -> None:
    print(f"\n## {titulo}")
    if nota:
        print(f"_{nota}_")


def agrupa(logins: list[dict], por: str) -> dict:
    grupos: dict[str, list[dict]] = collections.defaultdict(list)
    for item in logins:
        valor = item[por] if por == "senha" else chave(item[por])
        if valor:
            grupos[valor].append(item)
    return {k: v for k, v in grupos.items() if len(v) > 1}


def main() -> int:
    bruto = sys.stdin.read()
    if not bruto.strip():
        print(
            "nada na entrada padrão — use: bw list items | python3 bw-duplicates.py",
            file=sys.stderr,
        )
        return 2
    try:
        itens = json.loads(bruto)
    except json.JSONDecodeError as erro:
        print(f"a entrada não é o JSON do `bw list items`: {erro}", file=sys.stderr)
        return 2

    logins = carrega(itens)
    com_senha = [i for i in logins if i["senha"]]

    print(
        f"{len(itens)} itens no cofre · {len(logins)} logins · "
        f"{len(logins) - len(com_senha)} sem senha guardada · "
        f"{len({i['senha'] for i in com_senha})} senhas distintas"
    )

    # 1. senha repetida
    por_senha = agrupa(logins, "senha")
    secao(
        f"Senhas repetidas ({len(por_senha)} grupos)",
        "mesmo usuário + mesma senha = conta a mesclar; usuários diferentes = reúso",
    )
    for grupo in sorted(por_senha.values(), key=len, reverse=True):
        usuarios = {chave(i["usuario"]) for i in grupo if i["usuario"]}
        marca = "mesmo usuário" if len(usuarios) == 1 and usuarios != {""} else "usuários diferentes"
        print(f"\n- {len(grupo)} itens — {marca}")
        for item in grupo:
            print(f"    {linha(item)}")
    if not por_senha:
        print("(nenhuma)")

    # 2. usuário repetido, em itens distintos
    por_usuario = agrupa(logins, "usuario")
    secao(
        f"Mesmo usuário em itens diferentes ({len(por_usuario)} usuários)",
        "senha igual é conta a mesclar; senha diferente é pra olhar item a item",
    )
    for usuario, grupo in sorted(
        por_usuario.items(), key=lambda kv: len(kv[1]), reverse=True
    ):
        senhas = {i["senha"] for i in grupo if i["senha"]}
        mesma = "mesma senha" if len(senhas) == 1 and senhas != {""} else "senhas diferentes"
        print(f"\n- {usuario} — {len(grupo)} itens, {mesma}")
        for item in grupo:
            print(f"    {linha(item)}")
    if not por_usuario:
        print("(nenhum)")

    # 3. órfãos — o que não tem senha, e o que não tem url
    sem_senha = [i for i in logins if not i["senha"]]
    sem_url = [i for i in logins if not i["urls"]]
    secao(
        f"Logins sem senha guardada ({len(sem_senha)})",
        "entrada quebrada: o cadeado existe e não abre",
    )
    for item in sem_senha:
        print(f"    {linha(item)}")
    if not sem_senha:
        print("(nenhum)")

    secao(
        f"Logins sem URL ({len(sem_url)})",
        "a normalização de url não tem em que pegar",
    )
    for item in sem_url:
        print(f"    {linha(item)}")
    if not sem_url:
        print("(nenhum)")

    # 4. nome repetido
    por_nome = agrupa(logins, "nome")
    secao(
        f"Nomes repetidos ({len(por_nome)} grupos)",
        "o mesmo serviço cadastrado mais de uma vez",
    )
    for grupo in sorted(por_nome.values(), key=len, reverse=True):
        print()
        for item in grupo:
            print(f"    {linha(item)}")
    if not por_nome:
        print("(nenhum)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
