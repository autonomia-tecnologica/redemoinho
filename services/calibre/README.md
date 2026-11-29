# Calibre Content Server

Roda **no NAS**, em container próprio, desde 27/11/2026 (`compose.yaml` e `Dockerfile` desta pasta).
Não há imagem oficial só do servidor: o `Dockerfile` monta `infra/calibre:9.14.0` com o binário
oficial do Calibre, na mesma versão que gravou o banco da biblioteca.

- Biblioteca: `/home/fulano/Livros` (mesmo caminho do desktop). Config e usuários: `/home/fulano/Apps/calibre`
  (vieram de `/var/lib/calibre-server` do desktop). Uid 938 (`calibre` do desktop), grupo `media` (944).
- Escuta só em `127.0.0.1:8080` do NAS; o Caddy do NAS atende `calibre.<dominio>` pela tailnet.
- Login: pelo Authelia da VPS (`forward_auth`, `login: authelia`, `exposure: amigos` no `services.yaml`),
  regra `one_factor` para `group:admins` e `group:amigos` (`hosts/vps/host/authelia/configuration.yml`).
  Sem `--enable-auth` no Calibre: um login só. Sem gate de IP; a ACL da tailnet decide quem chega.
  Clientes que não passam pelo navegador (app de celular do Calibre) não entram por esta rota.
- Backup: cópia de `Livros` em `Media/Livros` no HD de backup (27/11/2026).

## Subir / atualizar (no NAS)

```sh
docker compose -f /srv/redemoinho/services/calibre/compose.yaml up -d --build
```

Versão nova: troque `CALIBRE_VERSION` no `Dockerfile` e a tag `image` no `compose.yaml`.
