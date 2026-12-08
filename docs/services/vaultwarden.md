# Vaultwarden do NAS (cofre de senhas)

Vaultwarden (servidor compatível com o Bitwarden) no NAS, em container próprio (`compose.yaml`
desta pasta). Sem Dockerfile: a imagem oficial, com tag fixa.

- Imagem: `vaultwarden/server:1.37.5` (a estável mais nova). Versão nova: troque a tag no `compose.yaml`
  e suba de novo; antes, leia as notas de versão (mudança de banco ou de variável).
- Dados: `$APPS_ROOT/vaultwarden` (`/CAMINHO/DO/DISCO-DE-MIDIA/Apps/vaultwarden`, bind de `/mnt/Protected/Apps/vaultwarden`,
  no LV cifrado; SQLite, dono `948:944`, grupo `media`).
- Acesso: `https://vault.<dominio>`, só de admin pela tailnet (gate de IP `admin-ips.caddy`, como os serviços com gate).
  Sem forward_auth: os apps do Bitwarden não passam pelo Authelia. Fora do gate, o Caddy responde 404.
- Login: o do próprio Vaultwarden, senha mestra e TOTP nativo. Sem `ADMIN_TOKEN`: o painel `/admin` fica desligado
  (a página só diz "disabled, please configure the 'ADMIN_TOKEN'") e nenhum segredo do stack existe em disco. Nada de `.env` com segredo aqui.
- Escuta só em `127.0.0.1:8222` do NAS (porta `8080` dentro do container, por causa do uid 948 sem `NET_BIND_SERVICE`).
  O Caddy do NAS faz o proxy; a entrada é `vault` em `ansible/files/desktop/services.yaml`.
- Backup: `services/backup/bin/backup-vaultwarden.sh`, na unit `nas-backup` (diário, 03:30), com dump consistente do banco
  e o HD inteiro vai ao B2 depois. Restauração: `docs/services/backup.md`, seção Restaurar.

## Subir / atualizar (no NAS)

```sh
docker compose -f /srv/redemoinho/services/vaultwarden/compose.yaml up -d
docker compose -f /srv/redemoinho/services/vaultwarden/compose.yaml config -q
docker logs --tail 50 vaultwarden-vaultwarden-1
```

## Criar a conta e fechar o cadastro

1. Com `SIGNUPS_ALLOWED: "true"` (estado inicial), abra `https://vault.<dominio>` de um aparelho na tailnet
   admin e crie a conta pelo cofre web. Sem SMTP, não há confirmação por e-mail.
2. Ative o TOTP no cofre web (Configurações, Verificação em duas etapas).
3. Feche o cadastro: em `compose.yaml`, `SIGNUPS_ALLOWED: "false"`; depois `docker compose ... up -d` (recria o container)
   e confira que `https://vault.<dominio>` não aceita novo cadastro. Esta mudança sobe ao repo (commit e push no
   repo público, com `python3 ansible/scripts/nas/deploy.py --apply` antes do `up -d`: o NAS roda o clone `/srv/redemoinho`; ver
   `docs/ansible/files/nas.md`).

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
(os valores reais ficam em `instance/redemoinho.conf`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/vaultwarden/.env
    echo 'DOMAIN=<domínio público (sem `https://`)>' >> ~/.config/vaultwarden/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/vaultwarden/.env -f /srv/redemoinho/services/vaultwarden/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
