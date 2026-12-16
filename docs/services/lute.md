# Lute do NAS (leitura de idiomas com revisão)

Roda **no NAS**, em container próprio (`compose.yaml`, `Dockerfile` e `config.yml` desta pasta).
App web local de leitura: você importa um texto, marca as palavras que não sabe, cada termo ganha
estado (desconhecido, parcial, conhecido) e há revisão espaçada própria por cima. Tem russo
pré-definido (dicionários OpenRussian, Wiktionary, gramota.ru), sem plugin nem analisador para o
espaço entre palavras. Não tem FSRS, lematização automática nem catálogo de textos; a escolha do
próximo texto é de fora (a ferramenta `learn`).

- Imagem: `infra/lute:3.10.3`, pacote `lute3==3.10.3` do PyPI (última estável).
  Versão nova: troque `LUTE_VERSION` no `Dockerfile` e a tag `image` no `compose.yaml`.
- Dados: `$APPS_ROOT/lute` (`/CAMINHO/DO/DISCO-DE-MIDIA/Apps/lute`, bind de `/mnt/Protected/Apps`,
  no LV cifrado), com `lute.db` (SQLite) e `backups/`. Dono `953:944` (grupo `media`).
- Escuta só em `127.0.0.1:5001` do NAS. O Caddy do NAS atende `lute.<dominio>` (`exposure: admin`,
  `login` ausente = authelia no catálogo: forward_auth + gate de IP admin).
- Login: a interface do Lute não tem login próprio; quem manda é o forward_auth do Authelia (o
  Lute não lê o `Remote-User`, e não precisa: a rota fica atrás do authelia no Caddy).
- Opt-in: o serviço está no catálogo declarado e desligado; só sobe se a instância listar `lute`
  em `SERVICES_ENABLED` (`instance/redemoinho.yaml`, `values.SERVICES_ENABLED`). O deploy filtra o
  stack do manifesto (`nas_services_disabled`) e o render do Caddy/Authelia/apps.json.
- Backup: `services/nas/backup/bin/backup-lute.sh` (unit `nas-backup`) faz o tar diário de
  `$APPS_ROOT/lute` para `/mnt/Backup/Lute` e entra no envio ao B2.

## Antes da primeira subida (no NAS, uma vez)

O container roda como `953:944` e não cria a própria pasta de dados; sem isto o Docker a cria como
root e o Lute não grava.

```sh
sudo install -d -m 0750 -o 953 -g 944 /CAMINHO/DO/DISCO-DE-MIDIA/Apps/lute \
  /CAMINHO/DO/DISCO-DE-MIDIA/Apps/lute/backups
```

## Subir / atualizar (no NAS)

```sh
docker compose -f /srv/redemoinho/services/nas/lute/compose.yaml up -d --build
```

## Checagem

    docker compose -f /srv/redemoinho/services/nas/lute/compose.yaml config -q
    curl -s -o /dev/null -w '%{http_code}\n' https://lute.<dominio>/   # sem credencial: 401 ou redirect

- Backup do NAS: o tar do Lute e o envio ao S3 são de `services/nas/backup/` (unit `nas-backup`). Lista e estado: `docs/services/backup.md`.

## Variáveis no NAS

O Lute usa `APPS_ROOT` (como o Radicale); o `.env` do host fica em `~/.config/lute/.env` e o
role `nas` gera `site.env` a partir de `instance/redemoinho.yaml`. Ver `env.example` ao lado.
