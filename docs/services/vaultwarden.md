# Vaultwarden do NAS (cofre de senhas)

Vaultwarden (servidor compatível com o Bitwarden) no NAS, em container próprio (`compose.yaml`
desta pasta). Sem Dockerfile: a imagem oficial, com tag fixa.

- Imagem: `vaultwarden/server:1.37.5` (a estável mais nova). Versão nova: troque a tag no `compose.yaml`
  e suba de novo; antes, leia as notas de versão (mudança de banco ou de variável).
- Dados: `$APPS_ROOT/vaultwarden` (`/CAMINHO/DO/DISCO-DE-MIDIA/Apps/vaultwarden`, bind de `/mnt/Protected/Apps/vaultwarden`,
  no LV cifrado; SQLite, dono `948:944`, grupo `media`).
- Acesso: `https://vault.<dominio>`, só de admin pela tailnet (gate de IP `admin-ips.caddy`, como os serviços com gate).
  Sem forward_auth: os apps do Bitwarden não passam pelo Authelia. Fora do gate, o Caddy responde 404.
- Login: SSO pelo OIDC do Authelia (sec-206, item 1; seção SSO abaixo), com o login próprio (e-mail e senha mestra)
  como reserva (`SSO_ONLY: "false"`), porque o cofre guarda a senha do Authelia. A senha mestra continua decifrando o
  cofre e o TOTP nativo continua. Sem `ADMIN_TOKEN`: o painel `/admin` fica desligado (a página só diz "disabled,
  please configure the 'ADMIN_TOKEN'"). O único segredo do stack é o do client OIDC, no `.env` gerado pelo deploy.
- Escuta só em `127.0.0.1:8222` do NAS (porta `8080` dentro do container, por causa do uid 948 sem `NET_BIND_SERVICE`).
  O Caddy do NAS faz o proxy; a entrada é `vault` em `ansible/files/trusted-device/services.yaml`.
- Backup: `services/local-server/backup/bin/backup-vaultwarden.sh`, na unit `nas-backup` (diário, 03:30), com dump consistente do banco
  e o HD inteiro vai ao B2 depois. Restauração: `docs/services/backup.md`, seção Restaurar.

## Subir / atualizar (no NAS)

```sh
docker compose -f /srv/redemoinho/services/local-server/vaultwarden/compose.yaml up -d
docker compose -f /srv/redemoinho/services/local-server/vaultwarden/compose.yaml config -q
docker logs --tail 50 vaultwarden-vaultwarden-1
```

## Criar a conta e fechar o cadastro

1. Com `SIGNUPS_ALLOWED: "true"` (estado inicial), abra `https://vault.<dominio>` de um aparelho na tailnet
   admin e crie a conta pelo cofre web. Sem SMTP, não há confirmação por e-mail.
2. Ative o TOTP no cofre web (Configurações, Verificação em duas etapas).
3. Feche o cadastro: em `compose.yaml`, `SIGNUPS_ALLOWED: "false"`; depois `docker compose ... up -d` (recria o container)
   e confira que `https://vault.<dominio>` não aceita novo cadastro. Esta mudança sobe ao repo (commit e push no
   repo público, com `redemoinho deploy nas` antes do `up -d`: o NAS roda o clone `/srv/redemoinho`; ver
   `docs/ansible/files/local-server.md`).

## SSO (OIDC do Authelia)

Vaultwarden 1.37.5, nomes conferidos no `.env.template` e em `src/config.rs` da tag `1.37.5` e na wiki
[Enabling SSO support using OpenId Connect](https://github.com/dani-garcia/vaultwarden/wiki/Enabling-SSO-support-using-OpenId-Connect).

- Authelia: client `vaultwarden` em `services/local-server/authelia/configuration.yml`, política `admins_1fa` (só
  `group:admins`, um fator; o catálogo tem `exposure: admin`, `login: oidc`), PKCE S256, `client_secret_basic`,
  escopos `openid profile email`, volta única `https://vault.<dominio>/identity/connect/oidc-signin`.
- Vaultwarden (`compose.yaml`): `SSO_ENABLED` `true`, `SSO_ONLY` `false`, `SSO_AUTHORITY` `https://auth.<dominio>`,
  `SSO_CLIENT_ID` `vaultwarden`, `SSO_CLIENT_SECRET` do `.env`, `SSO_SCOPES` `email profile` (o `openid` é implícito),
  `SSO_PKCE` `true`, `SSO_AUTH_ONLY_NOT_SESSION` `true` (o SSO só autentica; a sessão é a do Vaultwarden, sem
  `offline_access` no Authelia), `SSO_SIGNUPS_ALLOWED` `false`, `SSO_SIGNUPS_MATCH_EMAIL` `true`.
- Primeiro login SSO: a conta que já existe é ligada pelo **e-mail** (o Vaultwarden guarda `iss/sub` depois). O
  e-mail da conta no Vaultwarden tem de ser igual ao do usuário no Authelia; senão o login SSO falha e a senha
  continua valendo. O SSO não cria conta nova.
- Depois do SSO, o Vaultwarden pede o TOTP dele (o código chama a checagem de dois fatores no login SSO) e a
  senha mestra para abrir o cofre.

### Segredo do client

Segredo efêmero, sem cofre e sem passo manual, nascido no NAS (sec-208). O `redemoinho deploy nas` o gera uma vez,
só se faltar, em `~/.config/oidc-clients/vaultwarden` (role `local_server`, `local_server_oidc_clients`), põe `SSO_CLIENT_SECRET`
no `.env` do stack e deriva o digest pbkdf2 `vaultwarden_oidc_client_secret_digest` em
`~/.config/authelia/secrets/` (o Authelia do NAS lê só o digest). O valor nunca passa pela VPS.

Perder ou trocar o segredo: apagar o arquivo e rodar `redemoinho deploy nas`; o mesmo deploy refaz o digest e
reinicia o Authelia e o Vaultwarden, então não há janela entre dois deploys. Se o Authelia não subir, o login
próprio (e-mail e senha mestra) continua valendo.

### Apps e extensão

O que o código do servidor 1.37.5 mostra (`src/sso.rs`, `src/api/identity.rs`): o Vaultwarden aceita o SSO dos
clientes `web`/`browser` (volta em `<DOMAIN>/sso-connector.html`), `desktop` (localhost 8065-8070 ou
`bitwarden://sso-callback`), `mobile` (`bitwarden://sso-callback`) e `cli` (localhost). O identificador de SSO
que os apps do Bitwarden pedem (`domain_hint`) é ignorado pelo servidor. Não verificado: o comportamento dos apps
de celular e da extensão do Bitwarden contra este servidor (a wiki do Vaultwarden não fala deles; só cita
problemas de redirecionamento no desktop com Chrome e Firefox). Se o SSO não funcionar num app, o login por
e-mail e senha mestra continua.

### Voltar

- Desligar o SSO: `SSO_ENABLED: "false"` no `compose.yaml` e `redemoinho deploy nas`. O login próprio nunca saiu.
- Tirar o client: apagar o bloco `vaultwarden` de `configuration.yml` e a entrada `vaultwarden` de
  `local_server_oidc_clients_core` (role `local_server`), e `redemoinho deploy nas`; `login: app` no catálogo.
- Desfazer o vínculo de uma conta: a wiki manda apagar a linha em `sso_users` (com o container parado).

## Restaurar

Ver `docs/services/backup.md`, seção Restaurar (tar do dia em `/mnt/Backup/Vaultwarden/`). Resumo: parar o container,
extrair o tar sobre `~/Apps/vaultwarden` (com o diretório antigo guardado de lado), `chown -R 948:944`, subir.

## Checagem

    curl -s -o /dev/null -w '%{http_code}\n' https://vault.<dominio>/   # de fora do gate: 404; de admin: 200
    curl -s https://vault.<dominio>/admin | grep -c disabled   # 1: painel desligado (sem ADMIN_TOKEN)

## Variáveis no NAS

 Vaultwarden: cofre, só admin pela tailnet, em `https://vault.<dominio>`.

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/redemoinho.yaml`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/vaultwarden/.env
    echo 'DOMAIN=<domínio público (sem `https://`)>' >> ~/.config/vaultwarden/.env

O `SSO_CLIENT_SECRET` não se acrescenta à mão: o `redemoinho deploy nas` gera o `.env` com ele (seção SSO).

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/vaultwarden/.env -f /srv/redemoinho/services/local-server/vaultwarden/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
