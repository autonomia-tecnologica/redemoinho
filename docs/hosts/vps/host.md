# host (VPS)

Stack que roda na VPS `<IP-publico-VPS>`: Caddy, Authelia, Headscale, o app de aplicações e o Redis da
sessão do Authelia.
 da rede pessoal. Desde a 6.ª rodada o Caddy da VPS
atende só `vpn.`, `auth.` e `apps.`; os serviços são atendidos pelo Caddy do nó dono do host: `streaming`,
`series-manager`, `movie-manager`, `indexer`, `subtitles` e `torrent-client` pelo Caddy do NAS, e `books`,
`photos` e os demais pelo Caddy do NAS; o Caddy do desktop atende só `opencode.` (`hosts/desktop/`). O deploy
(cloud-init, nftables, fail2ban, segredos por pipe) é.

## Mapa

| Caminho | O que é |
|---|---|
| `compose.yaml` | Caddy (imagem local `infra/caddy:2.11.9-cf0.2.4`), Authelia `4.39.28`, Headscale `0.29.7`, app `apps`, o agente do Beszel `henrygd/beszel-agent:0.21.2` (`<IP-tailnet>:45876`) e o Redis da sessão `redis:8.12.0-alpine` (`127.0.0.1:6379`). Rede do host. |
| `caddy/Dockerfile` | `caddy:2.11.9-builder` + `xcaddy build v2.11.9 --with github.com/caddy-dns/cloudflare@v0.2.4`. |
| `caddy/Caddyfile` | `vpn.`, `auth.` e `import internal.caddy` (que traz só `apps.`). Sem curinga: o `*.<dominio>` é do desktop. |
| `authelia/configuration.yml` | Portal (`9091`), OIDC do Headscale, 2FA das rotas admin; `radicale.` (Radicale) em `one_factor` só para admins, com Basic aceito no forward-auth (DAVx⁵). A sessão vive no Redis local. Escuta em `0.0.0.0:9091` (o compose sobrepõe `server.address`); a internet fica fechada pelo nftables. Alcançável por `127.0.0.1` (`auth.`) e pela tailnet em `<IP-tailnet>:9091` (forward_auth do desktop). |
| `redis/redis.conf` | Redis da sessão: só `127.0.0.1:6379`, AOF com `appendfsync everysec` em `$VPN_ROOT/redis`, `noeviction`, `maxmemory 64mb`. A senha vem do `include /run/secrets/redis_requirepass.conf` (sem valor no repo). |
| `headscale/config.yaml` | Headscale em `127.0.0.1:8080`, OIDC, DERP embutido, `base_domain` `ts.<dominio>`. |
| `headscale/policy.hujson` | Policy completa. **Gerada** por `scripts/render.py`; não editar à mão. |
| `apps/` | App Python (stdlib) de aplicações, `Dockerfile` e testes. O dado é só `/api/apps` (lista filtrada pelo IP, em JSON); o front em `static/` (HTML, JS, CSS, `sw.js`, manifest, ícones) é estático, igual para todos, e é o mesmo do painel Android (`apps/painel`, aba Apps numa WebView). PWA instalável. |
| `bin/node-map.sh` | Gera `node-map.json` (IP da tailnet -> user; nó com tag do catálogo `tags:` -> a tag) para o app. |
| `bin/guest-add.sh` | Cria um visitante, rodado no desktop: usuário no Authelia (dentro do sops) e `people:` em `../people.yaml`; senha aleatória mostrada uma vez. |
| `bin/guest-revoke.sh` | Tira um visitante, rodado no desktop: repo (`../people.yaml`) e, por SSH, apaga os nós, troca o `users.yml` e reinicia o Authelia. |
| `bin/watch-nas.sh` | Vigia do NAS: checa o nó `tag:homenas` e o ping ao NAS a cada 2 min e avisa no ntfy.sh. Unit `watch-nas.{service,timer}` em `cloud-init/units/`. |
| `sudoers.d/watch-nas` | As duas únicas linhas que o usuário `watch-nas` roda como root (headscale nodes list, tailscale ping). Vai para `/etc/sudoers.d/90-watch-nas`. |

Os dados ficam em três lugares, cada um com dono (um sentido só):

- `../../desktop/services.yaml` (dono: `hosts/desktop/`): serviços do desktop (host, porta, login, exposure, label).
  Só é LIDO aqui. Para mudar um serviço, mude esse arquivo e rode o render do desktop e o daqui.
- `../people.yaml` (dono: esta pasta): pessoas, grupos e tags (`tag:homedesktop` -> `admins`).
- `../vps.yaml` (dono: esta pasta): IP da VPS na tailnet e os apps que rodam nela (`apps`).

O gerador daqui é `../scripts/render.py`. Ele gera a policy, os grants, o `extra-records.json`, o `apps.json`
e o `internal.caddy` (só `apps.`). O `desktop.caddy` é gerado por `hosts/desktop/scripts/render.py`.

## Domínio

- Padrão `<dominio>`. Em `compose.yaml`, `VPN_DOMAIN` (default esse valor) entra no
  Caddy, no Authelia (template) e no Headscale (`HEADSCALE_*`). Os arquivos `config.yaml` e
  `policy.hujson` trazem o valor padrão.
- Para trocar o domínio: `domain` em `../../desktop/services.yaml`, `render.py --domain` e `VPN_DOMAIN`.
  A policy e o `config.yaml` do Headscale precisam ser regerados ou editados também.
- DNS (à mão, Cloudflare; sem proxy): `vpn.` e `auth.` com A para o IP público `<IP-publico-VPS>`;
  **um** registro `*.<dominio>` A para `<IP-tailnet>` (o NAS na tailnet, Caddy do NAS); o `opencode` A para
  `<IP-tailnet>` (desktop); os A antigos de serviços que saíram do desktop (`books`, `photos`,
  `at`) saem da Cloudflare; e `apps.<dominio>` A para `<IP-tailnet>` (a VPS na
  tailnet). O `extra-records.json` traz um A por host, na tailnet.

## Rotas

Hosts (de `desktop/services.yaml` e `vps.yaml`; sem path). Cada serviço é atendido pelo Caddy do nó
dele (`node` do `services.yaml`): desktop (`desktop.caddy`, `<IP-tailnet>`) ou NAS (`desktop-nas.caddy`,
`<IP-tailnet>`). Só `apps` é atendido pela VPS:

| Host | Serviço (nó: desktop, NAS ou VPS) | Exposição | Login |
|---|---|---|---|
| `streaming` | Streaming `8096` (NAS) | guest (tailnet, sem gate de IP) | Authelia `one_factor` (admins e guest); o admin usa o SSO do plugin Remote Auth (`<usuario>`), o guest cai no `visitante`; a LAN `8096` segue no login normal |
| `books` | Books `8080` | guest | app |
| `photos` | Photos `2283` | admin, `admin-ips.caddy` | OIDC do Authelia (client `photos`, 2FA por `admins_2fa`); sem forward_auth |
| `series-manager` `movie-manager` `indexer` `subtitles` | Series-manager `8989`, Movie-manager `7878`, Indexer `9696`, Subtitles `6767` (NAS) | admin | Authelia + 2FA |
| `torrent-client` | Torrent-client `9091` (NAS: Caddy do NAS, `hosts/desktop/`, nó `nas`) | admin | Authelia + 2FA |
| `apps` | app de aplicações, um launcher (VPS, `127.0.0.1:8700`) | tailnet | sem login próprio: mostra só os apps liberados para o user do IP de origem |
| `vpn` | Headscale, só `/ts2021 /key /machine/* /register/* /oidc/* /derp* /bootstrap-dns /health /apple* /windows* /generate_204`; o resto é 404 | público | OIDC do Headscale |
| `auth` | portal do Authelia | público | nenhum |

Upstream dos serviços: `127.0.0.1:<porta>` do próprio desktop (o Caddy é do desktop). O
`forward_auth` das rotas `login: authelia` vai para `<IP-tailnet>:9091` (Authelia da VPS, na tailnet;
o grant `tag:homedesktop` -> `tag:proxy:9091` libera). Não há mais transporte por `tailscale serve`: o
Caddy do desktop escuta no IP da tailnet do próprio desktop.

Gate de IP: só o de admin, `admin-ips.caddy` (nós de `group:admins`), com uma linha `remote_ip ...`. Ele é
gerado no desktop por `hosts/desktop/scripts/gates.py`, não aqui. Sem nó no grupo, a linha vira `192.0.2.1`
(fecha por padrão). Streaming e Books não têm gate de IP: a porta é a tailnet e a ACL
decide (`group:guest` e `group:admins`). Não há mais grupo `files` nem `files-ips.caddy`.

Tags e grupos: `people.yaml` tem `tags:` (hoje `tag:homedesktop` e `tag:homenas` -> `admins`). O desktop
(`tag:homedesktop`) e o NAS (`tag:homenas`) são da estação e do <usuario> e não pertencem a um user; entram em
`admins` pela tag, tanto no `node-map.json`
(o app o trata como `tag:homedesktop`, então lê os grupos dessa tag) quanto no gate de admin do desktop
(que lê a mesma tabela de `people.yaml`).

App de aplicações: launcher, sem login próprio. Quem chega é identificado pelo IP de origem (tailnet),
o IP vira user (ou tag) e o user vira grupos; a página lista só os apps desses grupos. Campo de busca:
Enter abre o item destacado ou, sem destaque, o primeiro visível. Cada app mostra `label` e
`description` do catálogo, e cai no `name` quando faltam.

## Grupos e policy

`render.py` gera `policy.hujson` (JSON estrito, para o `jq`) a partir de `people.yaml` e do catálogo do desktop:

- `group:admins` (`<usuario>@`): `*` para `*`. Tudo.
- `group:guest`: `tcp:443` para `tag:homedesktop` (serviços do desktop), `tcp:443` para `tag:homenas` (NAS) e `tcp:443` para `tag:proxy` (só `apps`).
- `tag:homedesktop` para `tag:proxy`: `tcp:443`, `tcp:9091` (Authelia, forward_auth do desktop) e `tcp:22` (SSH do deploy, que roda no desktop). Não há grant
  `tag:proxy` para `tag:homedesktop`: a VPS não alcança as portas do desktop.
- `tag:homenas` para `tag:proxy`: `tcp:443`, `tcp:9091` (Authelia, forward_auth do NAS) e `tcp:22` (SSH do backup da VPS, que roda no NAS). Só a VPS: o NAS não alcança a 22 de mais ninguém.
- `tag:homedesktop` para `tag:homenas`: `tcp:443` (o desktop abre os apps do NAS) e `tcp:22`.
- `tagOwners`: `tag:proxy`, `tag:homedesktop` e `tag:homenas` só `group:admins`.
- `tests`: `<usuario>@` aceita; `carla@` aceita `tag:proxy:443`, `tag:homedesktop:443` e `tag:homenas:443`, e nega `tag:proxy:22`,
  `tag:proxy:80`, `tag:proxy:9091`, `tag:homedesktop:22`, `tag:homedesktop:80`, `tag:homenas:22`, `tag:homenas:80` e cada porta crua de cada nó, na tag do nó (`node_tags` de `people.yaml`:
  `tag:homedesktop` para o desktop, `tag:homenas` para o NAS);
  `tag:proxy` não aceita nada e nega `tag:homedesktop:22` e `tag:homedesktop:443`; `tag:homedesktop` aceita
  `tag:proxy:443`, `tag:proxy:9091`, `tag:proxy:22`, `tag:homenas:443` e `tag:homenas:22`; `tag:homenas` aceita
  `tag:proxy:443`, `tag:proxy:9091` e `tag:proxy:22`, e nega `tag:homedesktop:22` e `tag:homedesktop:443`.

O bloco `tests` roda no `policy set` e no boot. Os usuários `<usuario>` e `carla` precisam existir no
Headscale e as tags precisam ter nós, senão o teste falha (ver "Validação").

## Sessão (Redis)

O Authelia guardava a sessão em memória: qualquer `docker restart authelia` (o `up` faz um quando a
config muda) ou reboot da VPS deslogava todo mundo. Agora `session.redis` aponta para
`127.0.0.1:6379`:

- `redis` no `compose.yaml`: `network_mode: host`, mas o `redis/redis.conf` prende o socket em
  `127.0.0.1`, nem a internet (nftables) nem a tailnet (sem grant para 6379) alcançam. `mem_limit:
  128m`, `no-new-privileges`, sem root (a imagem roda o `redis-server` como usuário `redis`).
- Dado em `$VPN_ROOT/redis` (`/data`), com AOF (`appendonly yes`, `appendfsync everysec`, sem RDB):
  a sessão sobrevive ao restart do container e ao reboot. `maxmemory 64mb` com `noeviction`: o Redis
  recusa a escrita em vez de despejar um login.
- Senha: o `gen` cria `authelia/authelia_redis_password` (lido pelo template do Authelia) e deriva
  `redis/requirepass.conf` para o `include`. Nenhum valor no repo, em argv ou na saída.
- `up` do `bootstrap.sh`: recria o Redis antes do Authelia (`--force-recreate`, que aplica
  `redis.conf` e senha sem depender de o Compose notar o bind mount); o AOF preserva as sessões. O
  `config-restart.sh` reinicia o Authelia quando `authelia_redis_password` muda (o Redis lê a senha
  nova no force-recreate seguinte).
- **Backup**: `$VPN_ROOT/redis` não entra no tar da VPS. Sessão é descartável: numa restauração o
  `gen` regera a senha (os dois arquivos) e todo mundo loga de novo.
- Teste: `hosts/vps/scripts/tests/test_redis_session.py`.

## Agente do Beszel

- `beszel-agent` no `compose.yaml`: `network_mode: host`, `LISTEN: <IP-tailnet>:45876` (o IP da tailnet da VPS,
  `vps_tailnet_ip` em `../vps.yaml`), `user: 65534:65534` (sem root), `group_add: ["988"]` (o grupo docker desta
  VPS, só para ler o socket), socket `:ro`, `mem_limit: 128m`, `no-new-privileges`.
- Chave: `BESZEL_KEY` (a linha pública do hub) vai para `/etc/infra/secrets/beszel/agent.env` (0400, root), que é o
  `env_file` do agente. O `deploy.sh` grava esse arquivo por pipe, a partir de `~/.config/beszel/.env` do desktop
  (`BESZEL_ENV_FILE`); não entra no cofre sops, então a chave não muda o `secrets.enc.yaml`. Sem esse arquivo o deploy para antes.
- Quem sobe é o `bootstrap.sh up` (depois da stack), com `docker compose up -d beszel-agent`. A policy só deixa
  `tag:homenas` alcançar `45876` (grant em `../scripts/render.py`).
- Ver `hosts/vps/scripts/tests/test_beszel_agent.py` e `docs/services/beszel.md` (seção dos agentes).

## Segredos (só nomes; valores fora do repo)

Segredos em `SECRETS_ROOT` (padrão `/etc/infra/secrets`, dono root, 0700); dados em `VPN_ROOT`
(padrão `/srv/vpn`, 0711). Nenhum valor no repo. Gravados pelo `scripts/deploy.sh` por pipe, ou
gerados na VPS pelo `cloud-init/bootstrap.sh gen`. Os nomes abaixo são os arquivos que o compose monta:

- `caddy/`: `cloudflare_dns01_token` (DNS-01 da Cloudflare, do cofre; o certificado de `apps.`, cujo nome
  aponta para o IP da tailnet).
- `authelia/`: `authelia_session_secret`, `authelia_storage_key`,
  `authelia_reset_jwt_secret`, `authelia_oidc_hmac_secret`, `authelia_oidc_jwk.pem` (RSA gerada na
  VPS, PKCS#1 ou PKCS#8), `headscale_oidc_client_secret_digest` (pbkdf2 do valor abaixo) e
  `authelia_redis_password` (senha do Redis da sessão; gerada na VPS pelo `gen`).
- `redis/`: `requirepass.conf` (`requirepass <senha>`, derivado de `authelia/authelia_redis_password`
  pelo `gen`; 0444 para o `redis-server`, que roda sem root). É o `include` do `redis.conf`.
- `headscale/`: `headscale_oidc_client_secret` (valor em claro, gerado na VPS pelo `gen`, só se faltar;
  o Headscale o lê).
- `beszel/`: `agent.env` (uma linha `KEY=<linha pública do hub>`), gravado pelo `deploy.sh` a partir de
  `~/.config/beszel/.env` do desktop; o agente o lê como `env_file`.
- `photos/`: `oidc_client_secret` (valor em claro do client `photos`, gerado pelo `gen`, só se faltar).
  Só sai da VPS por pipe: o `redemoinho-media/services/photos/render-config.sh` (no desktop) lê e grava
  `~/.config/photos/photos.json`, fora do repo. O digest `photos_oidc_client_secret_digest` (em `authelia/`)
  é o que o Authelia lê.

O digest do cliente OIDC sai de `authelia crypto hash generate pbkdf2 --variant sha512`. O valor
em claro não pode ir em argv (Biblioteca/Tecnologia/README.md): gera o digest a partir do arquivo.

O Caddy da VPS monta um `resolv.conf` público próprio (`host/caddy/resolv.conf`, sobre
`/etc/resolv.conf` do contêiner). O `resolv.conf` do host não serve: o `systemd-resolved` da VPS manda
tudo para a tailnet, e o DNS da tailnet não responde SOA (NOTIMP), que é justamente o que o DNS-01
consulta para achar a zona de `apps.<dominio>`.

Authelia: `users.yml` fica em `$VPN_ROOT/authelia/users.yml` (fora do repo). Grupos usados:
`vpn` (entra na tailnet), `admins` (2FA nas rotas admin) e `guest` (visitante, um fator nas rotas
guest, como Books e Streaming). Exemplo (não é usuário real; hash `argon2id` com
`docker run --rm authelia/authelia:4.39.28 authelia crypto hash generate argon2`):

```yaml
# users:
#   <usuario>:
#     displayname: "<usuario>"
#     password: "$argon2id$..."   # hash, nunca a senha
#     email: <usuario>@example.test
#     groups: [vpn, admins]
```

Criar usuário novo: adicione o bloco com hash no `users.yml`; a senha vai ao visitante por fora.

## Sudo do admin

- O sudoers do `admin` é gerado pelo `cloud-init/bootstrap.sh` (`create-admin`, `sudoers-admin`), não por um
  arquivo em `host/`. Tudo pede a senha do admin; a única regra sem senha é `bootstrap.sh status`, por
  caminho absoluto, e fica depois da regra geral (o sudo usa a última que casa). `visudo -c` roda antes de trocar o arquivo.
- O deploy pede a senha uma vez e a usa por `sudo -S`; o passo a passo, a ordem de aplicação numa VPS que já
  tem o `NOPASSWD:ALL` antigo e o comando de reaplicação estão em [`scripts.md`](scripts.md), "Sudo do admin".
- Teste: `hosts/vps/scripts/tests/test_bootstrap_sudoers.py` (sudoers gerado) e `test_deploy_sudo.py` (o deploy não
  usa `sudo` fora do `-S`, a senha nunca vai em argv e vem antes dos dados no stdin).

## Pendências fora desta fatia

- **Streaming (NAS):** o usuário compartilhado `visitante` (10 Mbit/s por stream, 10% do upload) é configurado no próprio
  Streaming, não aqui.
- **Books:** `books-server` precisa de autenticação ou ficar só na tailnet (hoje sem login no
  app; o catálogo marca login `app`).
- **Photos:** publica só em `127.0.0.1:2283` (redemoinho-media/services/photos). Atendido pelo Caddy do desktop, direto (sem o salto pela VPS).
- **Atualização do `node-map.json`:** o `infra-sync.timer` roda o `node-map.sh` a cada minuto.
  O gate de admin (`admin-ips.caddy`) é do desktop (`caddy-sync.timer`).

## Validação (container local, sem rede pública, sem segredo real)

Feita com segredos de teste em `/tmp` fora do repo. Resultados:

- `docker compose -f compose.yaml config -q`: ok.
- Build `caddy/Dockerfile`: ok, `caddy list-modules` mostra `dns.providers.cloudflare`.
- (histórico, antes) `caddy validate` com `Caddyfile` + `internal.caddy` + os gates gerados
  pela VPS na época: `Valid configuration`.
- `authelia validate-config` (`X_AUTHELIA_CONFIG_FILTERS=template`, segredos de teste): ok.
- `headscale configtest`: falha sozinho com o bloco `oidc` porque o issuer
  `auth.<dominio>` não responde (o Authelia não está no ar). Sem o bloco `oidc`, passa.
- `headscale policy check --bypass-grpc-and-access-database-directly` (banco vazio): a sintaxe e
  os grupos passam; os testes falham por falta de usuários `<usuario>`/`carla` e de nós com tag. Isso
  é esperado antes do deploy e precisa ser refeito depois de registrar o `desktop` e a VPS.
- `pytest scripts/tests` e `pytest host/apps`: 90 testes verdes (incluindo os de node-map e admin-ips com tag) (filtro do app, render, policy
  versionada igual ao render, drift Authelia/Caddy/Headscale). (só o repo; nada implantado):

- `pytest hosts/desktop/scripts/tests`: 39 passando. `pytest hosts/vps/scripts/tests`: 99 passando.
  `pytest hosts/vps/host/apps`: 21 passando.
- `python3 -I hosts/desktop/scripts/render.py --lint`: ok (o lint de portas é do desktop).
- `caddy validate` com a imagem `infra/caddy:2.11.9-cf0.2.4`: `desktop.caddy` (com `admin-ips.caddy` de teste
  e token fictício de 40 caracteres) e `Caddyfile` + `internal.caddy` gerados
  (com o token de teste em `/run/secrets/cloudflare_dns01_token`): `Valid configuration` nos dois.
- `docker compose -f compose.yaml config -q`: ok.
- `scripts/acl-probe.sh --dry-run`: 0 FALHA.
- Não rodado: `headscale policy check`, `authelia validate-config` e o resto que depende de
  VPS ou desktop real (e deploy).

## Decidido (pela sessão, por padrão)

- Serviços no Caddy do desktop (6.ª rodada): o tráfego de serviço não passa pela VPS (~200 ms
  por trecho). O desktop chama o Authelia por IP da tailnet (`<IP-tailnet>:9091`), não por MagicDNS.
- `streaming`, `books` e `arquivos` sem Authelia e sem gate de IP (a ACL da tailnet e o login do próprio app,
  se houver). Só `at` e as
  *arr usam forward_auth. `photos` (login `oidc`) não usa forward_auth: o app de celular não passa por ele;
  o login é o OIDC do próprio Photos no Authelia, e o gate de IP admin continua na frente.
  Histórico: mudou o `streaming` (Authelia one_factor + SSO do plugin Remote Auth) e o
  `arquivos` saiu.
- Cabeçalho do IP de origem para o app: `X-VPN-Client-IP`, sobrescrito pelo Caddy (o cliente não
  forja).
- Imagem do app: `python:3.13.5-slim-bookworm` (tag exata), usuário não-root.
- `disable_check_updates: true` no Headscale (sem chamada de versão para fora).

## Gates e grupos (só o repo, nada implantado)

- A VPS não gera mais `admin-ips.caddy` nem `files-ips.caddy` (`bin/admin-ips.sh` saiu; o `infra-sync.service`
  só roda o `node-map.sh`). O gate de admin é do desktop (`gates.py`). O grupo `files` saiu de `people.yaml`,
  do render, da policy e do `guest-add.sh`. `guest` continua com `tcp:443` para `tag:homedesktop` e `tag:proxy`.
- Host `files` virou `arquivos` (`arquivos.<dominio>`, rótulo "Arquivos"). Streaming, Books e Arquivos sem gate
  de IP. O `apps.json` mostra Arquivos (`https://arquivos.<dominio>`) para `admins` e `guest`.
- Validação:
  - `pytest` em `hosts/vps` (scripts/tests e host/apps): 120 passando. Antes: 120.
  - `pytest` em `hosts/desktop`: 78 passando. Antes: 75.
  - `python3 -I hosts/desktop/scripts/render.py --lint`: ok.
  - `caddy validate` com a imagem oficial `caddy:2.11.9` (sem a linha `acme_dns`, que só o plugin entende; a
    linha foi tirada só na cópia de teste): `desktop.caddy` (com `admin-ips.caddy` gerado por `gates.py` a partir de
    um `tailscale status` falso) e `Caddyfile` + `internal.caddy` da VPS: `Valid configuration` nos dois.
  - Varredura de segredos com `gitleaks` em `hosts/vps`, `hosts/desktop` e `Infra/filebrowser`: 1 achado, a
    constante `SEGREDO-NAO-PODE-VAZAR-12345` de `scripts/tests/test_config_restart.py` (marcador de teste, não é
    segredo). Nenhum valor real.
- Não rodado: `headscale policy check`, `authelia validate-config`, `acl-probe.sh --ao-vivo`, `deploy.sh`
  (nenhum ssh, nenhum pkexec, nenhum deploy nesta fatia).
- Resíduo na VPS real (fora do repo): `/srv/vpn/caddy/admin-ips.caddy` e `files-ips.caddy` gerados antes desta
  fatia continuam lá. Nenhum Caddy da VPS os importa, então podem ser apagados à mão quando o deploy rodar.

## Vigia do NAS

- Roda na VPS a cada 2 min (`watch-nas.timer`, usuário `watch-nas`, sem privilégio, `StateDirectory=watch-nas`).
  Critério único: o heartbeat do nó `tag:homenas` no `headscale nodes list -o json` (`lastSeen`).
  Sem heartbeat por mais de 15 min (`SIGNAL_MAX=900`), um único "NAS fora do ar" (prioridade alta); na volta,
  "NAS voltou". O nó offline e o `tailscale ping -c 2` ao NAS (`<IP-tailnet>`) são diagnóstico do fallback: não
  geram aviso separado, e um blink menor que 15 min (queda de energia) não avisa. Sem `lastSeen` (Headscale
  antigo), o fallback usa nó online + ping, com o mesmo limiar de 15 min de falha seguida. Texto sem dado; o
  tópico do ntfy.sh não vai em argv nem é impresso.
- Tópico: `/etc/infra/secrets/alerts/public-topic`, root 0600, copiado à mão (`scp` e `sudo install`). A unit
  o recebe por `LoadCredential=`, então o usuário `watch-nas` não lê o arquivo em si. Sem o arquivo, o timer não liga.
  Cópia do `~/.config/alerts-app/public-topic` do desktop; o valor nunca vai ao repo nem ao chat.
- O comando com privilégio passa por sudo, e `sudoers.d/watch-nas` libera só as duas linhas exatas.
- `bootstrap.sh prepare` instala tudo isso (usuário, `install -d` da pasta de segredos, sudoers com `visudo -c`,
  units, `daemon-reload`) e liga o timer só se o tópico já existir. O `deploy.sh` leva os arquivos para
  `/srv/infra/` (`host/bin/watch-nas.sh`, `host/sudoers.d/watch-nas`, `cloud-init/units/watch-nas.*`).
  Depois de um deploy novo, rode `sudo systemctl daemon-reload` se a unit mudou.
- Estado: `/var/lib/watch-nas/state` (sem segredo). A chave `falhas` do desenho antigo é ignorada; se o estado
  era `fail` na hora do deploy, o primeiro run com heartbeat fresco manda um "NAS voltou" (migração única).
  Journal: `journalctl -u watch-nas.service`.
- Teste (local, sem VPS): `python3 -m unittest discover -s hosts/vps/scripts/tests -p 'test_watch.py'`
  (ou `pytest hosts/vps/scripts/tests/test_watch.py`).
- Teste real, a cargo do <usuario> (derruba o tailscaled do NAS por 15 min; o ssh por tailnet cai com a parada,
  por isso o start vai agendado no próprio systemd):

  `ssh nas 'sudo systemd-run --on-active=900 --unit=tailscaled-volta systemctl start tailscaled; sudo systemctl stop tailscaled'`

  Espera-se um único "NAS fora do ar" no A17 cerca de 15 min depois, e "NAS voltou" depois que o tailscaled
  voltar. Um blink menor que 15 min não avisa. O A17 depende do APK.

## Agente do Beszel na VPS (só o repo, nada implantado)

- `pytest hosts/vps/scripts/tests`: 139 passando (129 antes; +10 em `test_beszel_agent.py`).
- `python3 -I hosts/desktop/scripts/render.py --lint`: ok.
- `bash -n` em `deploy.sh` e `bootstrap.sh`: ok (`shellcheck` não está instalado na máquina).
- `docker compose -f compose.yaml config beszel-agent` com `SECRETS_ROOT` de teste (env file fictício): ok.
  Atenção: `config` sem `-q` imprime o `env_file` resolvido, ou seja, a chave. Com o arquivo real, use `config -q`.
- `deploy.sh --dry-run`: lista `BESZEL_KEY [presente]` e o passo `beszel (agent.env)`; nada enviado à VPS.

## Sessão do Authelia no Redis (só o repo, nada implantado)

- `pytest hosts/vps/scripts/tests`: 174 passando (148 antes; +25 em `test_redis_session.py` e +1
  caso em `test_config_restart.py`).
- `python3 -I hosts/desktop/scripts/render.py --lint`: ok.
- `bash -n` em `bootstrap.sh`, `config-restart.sh` e `deploy.sh`: ok (`shellcheck` não está instalado).
- `docker compose -f compose.yaml config -q` com `SECRETS_ROOT`/`VPN_ROOT` de teste: ok; `config` mostra o
  healthcheck com `$$(...)` (o Compose entrega `$(...)` ao shell do container, conferido num `compose run`
  descartável).
- `authelia validate-config` (imagem `4.39.28` local, `X_AUTHELIA_CONFIG_FILTERS=template`, segredos de
  teste): `Configuration parsed and loaded successfully without errors.`
- Derivação da senha conferida num diretório falso: `requirepass` do snippet == raw sem a quebra de linha,
  e um uid não-root lê o arquivo 0444. `deploy.sh --dry-run` lista `authelia_redis_password` e
  `redis/requirepass.conf`. Sem deploy na VPS.
