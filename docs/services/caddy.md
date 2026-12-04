# caddy (NAS, entrada única da rede)

Pela decisão do arquiteto (`ARCH.md`, última linha de "Decisões do arquiteto"), o ponto único de entrada
da rede é o Caddy do NAS; a alternativa, quando o NAS não atende, cai na VPS; o desktop não roda Caddy.
Este doc descreve o container do Caddy de cada nó que ainda o roda. Escuta só no IP da tailnet do próprio
nó, porque usa `network_mode: host` e o Caddyfile do nó faz `bind` nesse IP: NAS `<IP-tailnet>`
(`desktop-nas.caddy`); o `desktop.caddy` é legado do desktop (abaixo). Quem decide o nó de cada
host é o `node` do `hosts/desktop/services.yaml`.

- NAS: o nó dono. Atende os serviços da casa (lista abaixo).
- desktop (legado, em saída): ainda atende `opencode.` (servidor web do OpenCode), com o Basic do próprio
  servidor injetado de `internal-auth.env`. O dono novo dessa rota é pergunta aberta (item 393); nada foi
  desligado.
- NAS atende `streaming.`, `series-manager.`, `movie-manager.`, `indexer.`, `subtitles.`, `torrent-client.`, `books.`, `radicale.` e os demais do NAS.
- `*.<dominio>` aponta para o NAS (`<IP-tailnet>`). Exceção: `opencode` A `<IP-tailnet>` (desktop, item
  264), sem proxy.
- `vpn.`, `auth.` e `apps.` são da VPS.

Esta pasta guarda só a imagem e o compose. A config não mora aqui:

- `~/.config/caddy/site/` (montada em `/etc/caddy`): `desktop.caddy` e `admin-ips.caddy` (o único gate de
  IP; `files-ips.caddy` saiu). Gerados por `hosts/desktop/bin/caddy-sync.sh` a partir de
  `hosts/desktop/services.yaml` (render) e do `tailscale status` + grupos de `people.yaml` (gates).
  Não editar à mão.
- `~/.config/caddy/.env` (0600): `CLOUDFLARE_API_TOKEN`, o token DNS-01 do curinga. Gravado por
  `hosts/desktop/bin/caddy-env.sh` a partir do cofre sops. Nunca no repo, nunca em argv.
- `~/.config/caddy/internal-auth.env` (0600, opcional): senhas internas que o Caddy injeta no serviço. No
  desktop, `OPENCODE_AUTHZ` (Basic do servidor do OpenCode), gravado por
  `hosts/desktop/bin/opencode-auth.sh`. No NAS, as do Syncthing e do ntfy.
- `~/.local/share/caddy` → `/data` (certificados).
- `~/.local/state/caddy` → `/var/log/caddy` (`access.log`, rotação pelo próprio Caddy). Leitura sem root:
  o compose roda o processo como `user: "0:1000"` (uid 0, grupo 1000) e o `output file` do `render.py`
  tem `mode 0640`; o arquivo sai `root:1000 0640`, e o usuário `nas` (gid 1000 no NAS) lê. A rotação herda
  o modo (testado: os `.gz` saem `0640 root:1000`). Arquivos antigos foram ajustados uma vez com
  `chown root:1000` e `chmod 0640`. Teste: `ssh nas 'tail -1 /home/nas/.local/state/caddy/access.log'`.
  Mudar `user:` exige recriar o container (não basta o `caddy reload`).
- `$CADDY_CONFIG` (padrão `desktop.caddy`): o Caddyfile do nó dentro de `/etc/caddy`. No NAS, `desktop-nas.caddy`.

## Imagem

`Dockerfile` (cópia de `hosts/vps/host/caddy/Dockerfile`, que continua na VPS): Caddy 2.11.9
com `caddy-dns/cloudflare v0.2.4`. Tag: `infra/caddy:2.11.9-cf0.2.4` (fixa, sem `latest`).

    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml build

## Operação

Primeiro uso, subida e a ordem completa estão em `docs/hosts/desktop.md` (seção).
Resumo do dia a dia:

    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml up -d      # sobe
    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml logs -f    # logs
    systemctl --user status caddy-sync.timer                           # gates a cada 2 min

A rodada `caddy-sync.sh` valida com a imagem antes de trocar qualquer arquivo e só recarrega o
Caddy (`caddy reload`, sem reiniciar o container) quando algum arquivo mudou.

## Checagem sem subir nada

    python3 -I ~/Repos/redemoinho/hosts/desktop/scripts/render.py --lint
    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml config -q
