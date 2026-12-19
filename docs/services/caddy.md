# caddy (NAS, entrada única da rede)

Pela decisão arquitetural registrada em `docs/decisions/data/*.jsonl`, o ponto único de entrada
da rede é o Caddy do NAS; a alternativa, quando o NAS não atende, cai na VPS; o desktop não roda Caddy.
Este doc descreve o container do Caddy do NAS. Ele escuta só no IP da tailnet do próprio nó, porque usa
`network_mode: host` e o Caddyfile do nó faz `bind` nesse IP (`desktop-nas.caddy`). Quem decide o nó de
cada host é o `node` do `ansible/files/desktop/services.yaml`.

- NAS: o nó dono. Atende os hosts do catálogo núcleo (`radicale.`, `vault.`, `languagetool.`,
  `adguard.`) e, com `--extra-catalog`, os hosts do extras (`calibre.`, `jellyfin.`...) e do
  catálogo da instância (`visualizer.`).
- `*.<dominio>` aponta para o NAS (`<IP-tailnet>`).
- `vpn.`, `auth.` e `apps.` são da VPS; `painel.` é do NAS e o Caddy do NAS termina o mTLS de
  aparelho antes de falar com a API em loopback.

Esta pasta guarda só a imagem e o compose. A config não mora aqui:

- `~/.config/caddy/site/` (montada em `/etc/caddy`): `desktop-nas.caddy` e `admin-ips.caddy` (o único
  gate de IP; `files-ips.caddy` saiu). Gerados por `ansible/files/desktop/bin/caddy-sync.sh` a partir de
  `ansible/files/desktop/services.yaml` (render) e do `tailscale status` + grupos de `people.yaml` (gates).
  Não editar à mão.
- `~/.config/caddy/.env` (0600): `CLOUDFLARE_API_TOKEN`, o token DNS-01 do curinga. Gravado por
  `ansible/files/desktop/bin/caddy-env.sh` a partir do cofre sops. Nunca no repo, nunca em argv.
- `~/.config/caddy/internal-auth.env` (0600, opcional): senhas internas que o Caddy injeta no serviço,
  como um token de serviço interno. O ntfy e o Syncthing saíram do Caddy no 401.
- `~/.local/share/caddy` → `/data` (certificados).
- `~/.local/state/caddy` → `/var/log/caddy` (`access.log`, rotação pelo próprio Caddy). Leitura sem root:
  o compose roda o processo como `user: "0:1000"` (uid 0, grupo 1000) e o `output file` do `render.py`
  tem `mode 0640`; o arquivo sai `root:1000 0640`, e o usuário `admin` (gid 1000 no NAS) lê. A rotação herda
  o modo (testado: os `.gz` saem `0640 root:1000`). Arquivos antigos foram ajustados uma vez com
  `chown root:1000` e `chmod 0640`. Teste: `ssh nas 'tail -1 /home/admin/.local/state/caddy/access.log'`.
  Mudar `user:` exige recriar o container (não basta o `caddy reload`).
- `$CADDY_CONFIG` (padrão `desktop-nas.caddy`): o Caddyfile do nó dentro de `/etc/caddy`.
- Ponto de troca do TLS (`arch-301`): `nas_caddy_tls` do role `nas`. `dns01` (padrão, produção) não
  escreve nada a mais no `/etc/redemoinho/caddy.env` e o Caddyfile emite o curinga por DNS-01. `static`
  existe só para o `redemoinho lab`: vira `CADDY_TLS=static`, o `render.py` tira o `acme_dns` e cada site
  serve `/etc/caddy/tls-server.crt` e `tls-server.key`, certificado da CA interna do lab
  ([`redemoinho-lab`](../tools/redemoinho-lab.md)).

## Imagem

`Dockerfile` (cópia de `ansible/files/vps/host/caddy/Dockerfile`, que continua na VPS): Caddy 2.11.9
com `caddy-dns/cloudflare v0.2.4`. Tag: `infra/caddy:2.11.9-cf0.2.4` (fixa, sem `latest`).

    docker compose -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml build

## Operação

Primeiro uso, subida e a ordem completa estão em `docs/ansible/files/nas.md`.
Resumo do dia a dia:

    docker compose -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml up -d      # sobe
    docker compose -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml logs -f    # logs
    systemctl --user status caddy-sync.timer                           # gates a cada 2 min

A rodada `caddy-sync.sh` valida com a imagem antes de trocar qualquer arquivo e só recarrega o
Caddy (`caddy reload`, sem reiniciar o container) quando algum arquivo mudou.

## Checagem sem subir nada

    python3 -I ~/Repos/redemoinho/tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint
    docker compose -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml config -q
