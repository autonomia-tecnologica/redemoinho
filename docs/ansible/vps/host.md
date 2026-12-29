# host (VPS)

A VPS `<IP-publico-VPS>` é só gateway VPN (arch-328): Caddy (`vpn.` e o repasse do `auth.`), Headscale, o
agente do Beszel (com o proxy de socket), nftables e fail2ban. O SSO (Authelia e o Redis da sessão) e a página
`apps.` moram no NAS (`services/local-server/authelia`, `services/local-server/apps`; ver [`../nas.md`](../nas.md), seção SSO).
Se o NAS cai, os serviços da casa caem com ele; o SSO na VPS não teria o que proteger. O `auth.` continua
público porque o Headscale registra um aparelho novo por OIDC antes de ele estar na tailnet: o Caddy da VPS
só repassa, pela tailnet, ao Authelia do NAS. Nenhuma porta do NAS fica aberta para a internet e nenhum dado
de login mora na VPS (sec-208).

## Mapa

| Caminho | O que é |
|---|---|
| `compose.yaml` (em `services/border-server/edge/`) | A definição do stack: Caddy (imagem local `infra/caddy:2.11.9-dns01`), Headscale `0.29.7`, o agente do Beszel `henrygd/beszel-agent:0.21.2` (`<IP-tailnet>:45876`) e o proxy de socket dele. Rede do host. Os caminhos abaixo são a config da máquina que ele monta por `MACHINE_CONFIG`. |
| `caddy/Dockerfile` | `caddy:2.11.9-builder` + `xcaddy build v2.11.9 --with github.com/caddy-dns/$DNS_PROVIDER@$DNS_MODULE_VERSION` (valores da instância, [`caddy.md`](../../services/caddy.md)). |
| `caddy/Caddyfile` | `vpn.` (Headscale) e `auth.`, que é só `reverse_proxy {$LOCAL_SERVER_TAILNET_IP}:9092` (o Authelia do NAS pela tailnet) mais a ponte `form_post` -> 303 do app Alertas. Sem curinga e sem app: a VPS não serve `apps.`. |
| `caddy/tls/{dns01,static}.caddy` | Ponto de troca do TLS: o role `border_server_host` copia um deles para `$VPN_ROOT/caddy/tls.caddy` conforme `border_server_host_caddy_tls`. `dns01` (padrão) é o `acme_dns {$DNS_PROVIDER}`; `static` (só o redemoinho lab; o role exige domínio `.test`) é `tls` com o certificado de arquivo em `$VPN_ROOT/caddy/tls/`. |
| `headscale/config.yaml` | Headscale em `127.0.0.1:8080`, OIDC (emissor `https://auth.<dominio>`, o Authelia do NAS pelo repasse), DERP embutido, `base_domain` `ts.<dominio>`. `only_start_if_oidc_is_available: false`: no boot da VPS o emissor ainda não responde (ele é alcançado pela tailnet que o próprio Headscale coordena) e o Headscale sobe no registro por CLI até a guarda religar o OIDC. |
| `headscale/policy.hujson` | Policy completa. **Gerada** por `tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py`; não editar à mão. |
| `bin/headscale-oidc.sh` | Guarda do OIDC do Headscale (`headscale-oidc.timer`, 1 min, unit do role `border_server_host`): se o `/oidc/callback` é 404 (OIDC desligado) e o discovery do `auth.` responde 200 pelo Caddy local, reinicia o Headscale uma vez. O túnel WireGuard não depende do servidor de controle. |
| `bin/guest-add.sh` | Cria um visitante, rodado no desktop: usuário no Authelia (dentro do sops) e `people:` em `../people.yaml`; senha aleatória mostrada uma vez. |
| `bin/guest-revoke.sh` | Tira um visitante, rodado no desktop: repo (`../people.yaml` e o `users.yml` do cofre) e, por SSH, apaga os nós (corte imediato). O login sai do Authelia no `redemoinho deploy nas` seguinte. |
| `bin/watch-nas.sh` | Vigia do NAS: checa o nó `tag:homenas` e o ping ao NAS a cada 2 min e avisa no ntfy.sh. Unit `watch-nas.{service,timer}` em `cloud-init/units/`. |
| `sudoers.d/watch-nas` | As duas únicas linhas que o usuário `watch-nas` roda como root (headscale nodes list, tailscale ping). Vai para `/etc/sudoers.d/90-watch-nas`. |

Os dados ficam em três lugares, cada um com dono (um sentido só):

- `../../desktop/services.yaml` (dono: `ansible/files/trusted-device/`): serviços da casa (host, porta, login, exposure, label),
  inclusive a página `apps` (nó NAS) e o `authelia.upstream` (o IP do NAS na tailnet, porta 9092).
  Só é LIDO aqui.
- `../people.yaml` (dono: esta pasta): pessoas, grupos e tags (`tag:homedesktop` -> `admins`).
- `../vps.yaml` (dono: esta pasta): IP da VPS na tailnet e os APKs da suíte (`suite_apps`).

O gerador daqui é `../../../../../tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py`. Ele gera a policy, os grants,
o `config.yaml` e o `extra-records.json` do Headscale (deploy da VPS) e o `apps.json` (deploy do NAS, que usa só
essa saída). O Caddyfile de cada nó é gerado por `tools/desktop/redemoinho-cli/deploy/desktop/render.py`.

## Domínio

- Padrão `<dominio>`. Em `services/border-server/edge/compose.yaml`, `VPN_DOMAIN` entra no Caddy e no Headscale
  (`HEADSCALE_*`).
- DNS (à mão, no provedor; sem proxy): `vpn.` e `auth.` com A para o IP público `<IP-publico-VPS>`;
  **um** registro `*.<dominio>` A para `<IP-tailnet>` (o NAS na tailnet, Caddy do NAS). O A antigo de
  `apps.<dominio>` para a VPS na tailnet ficou obsoleto (a página mora no NAS e o curinga já a cobre): sai do
  provedor. O `extra-records.json` traz um A por host, na tailnet, todos para o nó dono.

## Rotas

| Host | Serviço | Exposição | Login |
|---|---|---|---|
| `vpn` | Headscale, só `/ts2021 /key /machine/* /register/* /oidc/* /derp* /bootstrap-dns /health /apple* /windows* /generate_204`; o resto é 404 | público | OIDC do Headscale |
| `auth` | repasse ao Authelia do NAS (`{$LOCAL_SERVER_TAILNET_IP}:9092`, pela tailnet; `dial_timeout 5s`) | público | o próprio portal |

Os serviços da casa (inclusive `apps.`) são atendidos pelo Caddy do nó dono (NAS), com `forward_auth` no
Authelia do NAS (`<IP-tailnet-NAS>:9092`, local). O desktop, se voltar a servir rota, alcança o 9092 do NAS
pela policy (grant só quando o render vê rota no desktop).

Gate de IP: só o de admin, `admin-ips.caddy` (nós de `group:admins`), gerado por
`tools/desktop/redemoinho-cli/deploy/desktop/gates.py`. Serviço guest não tem gate de IP: a porta é a tailnet e a ACL
decide (`group:guest` e `group:admins`).

## Grupos e policy

`render_border_server.py` gera `policy.hujson` (JSON estrito, para o `jq`) a partir de `people.yaml` e do catálogo do desktop:

- `group:admins` (`<usuario>@`): `*` para `*`. Tudo.
- `group:guest`: `tcp:443` para `tag:homenas` (NAS), `tcp:443` para `tag:proxy` (VPS) e `tcp:443` para
  `tag:homedesktop` só se o desktop servir rota.
- `tag:proxy` para `tag:homenas`: só `tcp:9092` (a porta do Authelia, do `authelia.upstream`): o repasse do
  `auth.`. É a única coisa que a VPS alcança na casa (sec-208).
- `tag:homedesktop` para `tag:proxy`: `tcp:443` e `tcp:22` (SSH do deploy, que roda no desktop).
- `tag:homenas` para `tag:proxy`: `tcp:443` e `tcp:22` (SSH do backup da VPS e do deploy do NAS, que lê o digest do
  Headscale). Só a VPS: o NAS não alcança a 22 de mais ninguém.
- `tag:homedesktop` para `tag:homenas`: `tcp:443`, `tcp:22`, `tcp:22000` (Syncthing) e, se o desktop servir rota,
  a porta do Authelia.
- `tagOwners`: `tag:proxy`, `tag:homedesktop` e `tag:homenas` só `group:admins`.
- `tests`: `joao@` aceita os 443 e nega SSH, `tag:homenas:9092` (o Authelia direto), o `tag:proxy:9091` antigo e
  cada porta crua de cada nó; `tag:proxy` aceita só `tag:homenas:9092` e nega o resto do NAS e do desktop;
  `tag:homedesktop` e `tag:homenas` negam o `tag:proxy:9091` antigo.

O bloco `tests` roda no `policy set` e no boot. Os usuários `<usuario>` e `joao` precisam existir no
Headscale e as tags precisam ter nós, senão o teste falha (ver "Validação").

## Agente do Beszel

- `beszel-agent` no `services/border-server/edge/compose.yaml`: `network_mode: host`, `LISTEN: <IP-tailnet>:45876` (o IP da tailnet da VPS,
  `border_server_tailnet_ip` em `../vps.yaml`), `user: 65534:65534` (sem root), socket pelo proxy de leitura, `mem_limit: 128m`,
  `no-new-privileges`.
- Chave: `BESZEL_KEY` (a linha pública do hub) vai para `/etc/infra/secrets/beszel/agent.env` (0400, root), que é o
  `env_file` do agente. O role `border_server_host` grava esse arquivo por pipe, a partir de `~/.config/beszel/.env` do desktop
  (`border_server_host_beszel_env_file`); não entra no cofre sops. Sem esse arquivo o deploy para antes.
- A policy só deixa `tag:homenas` alcançar `45876`.
- Ver `tests/tools/desktop/redemoinho-cli/deploy/vps/test_beszel_agent.py` e `docs/services/beszel.md` (seção dos agentes).

## Segredos (só nomes; valores fora do repo)

Segredos em `SECRETS_ROOT` (padrão `/etc/infra/secrets`, dono root, 0700); dados em `VPN_ROOT`
(padrão `/srv/vpn`, 0711). Nenhum valor no repo. Gravados pelo role `secrets` por pipe, ou gerados na VPS pelo
role `border_server_host` (ou pelo `cloud-init/bootstrap.sh gen`, no primeiro boot):

- `caddy/`: `dns01_token` (DNS-01, do cofre).
- `headscale/`: `headscale_oidc_client_secret` (valor em claro, gerado na VPS só se faltar; o Headscale o lê) e
  `headscale_oidc_client_secret_digest` (pbkdf2-sha512 no formato do Authelia, derivado só se faltar ou não conferir,
  `ansible/files/shared/bin/authelia_digest.py`).
- `beszel/`: `agent.env` (uma linha `KEY=<linha pública do hub>`).

### Fluxo do segredo do Headscale (a exceção do sec-208)

O Headscale mora na VPS e precisa do segredo em claro; o Authelia mora no NAS e precisa só do digest. O fluxo
mais simples e seguro é o segredo nascer e ficar na VPS:

1. `redemoinho deploy vps` (role `border_server_host`, tag `border_server_derived`): gera `headscale/headscale_oidc_client_secret` se
   faltar e deriva o digest ao lado. O valor nunca vai em argv, ambiente ou saída.
2. `redemoinho deploy nas` (role `local_server`, tasks/sso.yml): lê da VPS **só** o digest (slurp pela conexão do próprio
   deploy, com `become`), confere o formato `$pbkdf2-sha512$...` e o grava em `~/.config/authelia/secrets/` (dono
   954, 0400). O digest não serve para logar. Sem a VPS e com o digest já no NAS, segue com ele e avisa; sem o
   digest nos dois, só o stack `authelia` falha, dizendo o que rodar.
3. Trocar o segredo: apagar o arquivo na VPS e rodar `redemoinho deploy vps` e depois `redemoinho deploy nas`
   (entre os dois o login novo no Headscale falha; quem já está na tailnet segue).

Os outros clientes OIDC (Vaultwarden, Radarr, Immich) nascem no NAS (`local_server_oidc_clients`); a VPS não tem nenhum
segredo deles.

## Sudo do admin

- O sudoers do `admin` é gerado pelo `cloud-init/bootstrap.sh` (`create-admin`, `sudoers-admin`), não por um
  arquivo em `host/`. Tudo pede a senha do admin; a única regra sem senha é `bootstrap.sh status`, por
  caminho absoluto, e fica depois da regra geral (o sudo usa a última que casa). `visudo -c` roda antes de trocar o arquivo.
- O deploy pede a senha do `become` uma vez, no terminal, pelo próprio Ansible; a ordem de aplicação e o
  comando de reaplicação do sudoers estão em [`deploy.md`](../deploy.md).
- Teste: `tests/tools/desktop/redemoinho-cli/deploy/vps/test_bootstrap_sudoers.py`.

## Migração do SSO para o NAS (arch-328) e limpeza

Ordem do deploy (tudo `redemoinho deploy`, sem passo manual):

1. `redemoinho deploy vps --tags border_server_derived`: grava o digest do Headscale no caminho novo (`headscale/`). Não muda
   mais nada na VPS.
2. `redemoinho deploy nas`: migra uma vez o banco do Authelia (snapshot pela API de backup do sqlite), as
   notificações e os segredos que o banco precisa (chave de storage, hmac e JWK do OIDC), gera o resto, sobe o
   Authelia, o Redis e a página `apps.`. O Caddy do NAS passa o `forward_auth` para o NAS no próximo `caddy-sync`.
3. `redemoinho deploy vps`: Caddyfile do repasse, Headscale só com o OIDC pelo repasse, a guarda do OIDC, a policy
   nova; remove os containers `authelia`, `redis` e `apps` (o dado fica no disco).
4. Depois de conferir o login: `redemoinho deploy vps --tags border_server_sso_purge`. Só roda pedida (tag `never`) e só com o
   `https://auth.<dominio>/api/health` respondendo 200 pelo repasse; apaga `/srv/vpn/{authelia,redis,apps}`, o
   `internal.caddy` e os segredos `authelia/`, `redis/`, `vaultwarden/` (e os de extensão que a instância listar).

Volta: até o passo 4 o dado antigo está intacto na VPS. Reverter os commits, `redemoinho deploy vps` (o compose
antigo sobe o Authelia de lá com o banco antigo) e `redemoinho deploy nas`.

## Pendências fora desta fatia

- **Serviços de mídia:** configuração de conta, bind e limites: ver `extras/media/docs/`.

## Validação (container local, sem rede pública, sem segredo real)

Feita com segredos de teste em `/tmp` fora do repo. Resultados:

- `MACHINE_CONFIG="$PWD/ansible/files/border-server/host" DNS_PROVIDER=exemplo DNS_MODULE_VERSION=v1.2.3 docker compose -f services/border-server/edge/compose.yaml config -q`: ok.
- Build `caddy/Dockerfile`: ok, `caddy list-modules` mostra `dns.providers.<provedor>`.
- (histórico, antes) `caddy validate` com `Caddyfile` + `internal.caddy` + os gates gerados
  pela VPS na época: `Valid configuration`.
- `authelia validate-config` (`X_AUTHELIA_CONFIG_FILTERS=template`, segredos de teste): ok.
- `headscale configtest`: falha sozinho com o bloco `oidc` porque o issuer
  `auth.<dominio>` não responde (o Authelia não está no ar). Sem o bloco `oidc`, passa.
- `headscale policy check --bypass-grpc-and-access-database-directly` (banco vazio): a sintaxe e
  os grupos passam; os testes falham por falta de usuários `<usuario>`/`joao` e de nós com tag. Isso
  é esperado antes do deploy e precisa ser refeito depois de registrar o `desktop` e a VPS.
- `pytest scripts/tests` e `pytest host/apps`: 90 testes verdes (incluindo os de node-map e admin-ips com tag) (filtro do app, render, policy
  versionada igual ao render, drift Authelia/Caddy/Headscale). (só o repo; nada implantado):

- `pytest tests/tools/desktop/redemoinho-cli/deploy/desktop`: 39 passando. `pytest tests/tools/desktop/redemoinho-cli/deploy/vps`: 99 passando.
  `pytest ansible/files/border-server/host/apps`: 21 passando.
- `python3 -I tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint`: ok (o lint de portas é do desktop).
- `caddy validate` com a imagem `infra/caddy:2.11.9-dns01`: `desktop.caddy` (com `admin-ips.caddy` de teste
  e token fictício de 40 caracteres) e `Caddyfile` + `internal.caddy` gerados
  (com o token de teste em `/run/secrets/dns01_token`): `Valid configuration` nos dois.
- `MACHINE_CONFIG="$PWD/ansible/files/border-server/host" DNS_PROVIDER=exemplo DNS_MODULE_VERSION=v1.2.3 docker compose -f services/border-server/edge/compose.yaml config -q`: ok.
- `tools/desktop/redemoinho-cli/deploy/vps/acl-probe.sh --dry-run`: 0 FALHA.
- Não rodado: `headscale policy check`, `authelia validate-config` e o resto que depende de
  VPS ou desktop real (e deploy).

## Decidido (pela sessão, por padrão)

- Serviços no Caddy do desktop (6.ª rodada): o tráfego de serviço não passa pela VPS (~200 ms
  por trecho). O desktop chama o Authelia por IP da tailnet (`<IP-tailnet>:9091`), não por MagicDNS.
- Serviço guest e `arquivos` sem Authelia e sem gate de IP (a ACL da tailnet e o login do próprio app,
  se houver). Só `at` e os serviços admin usam forward_auth. Serviço `oidc` (mídia) não usa forward_auth:
  o app de celular não passa por ele; o login é o OIDC do próprio app no Authelia, e o gate de IP admin
  continua na frente. Histórico: o `arquivos` saiu.
- Cabeçalho do IP de origem para o app: `X-VPN-Client-IP`, sobrescrito pelo Caddy (o cliente não
  forja).
- Imagem do app: `python:3.13.5-slim-bookworm` (tag exata), usuário não-root.
- `disable_check_updates: true` no Headscale (sem chamada de versão para fora).

## Gates e grupos (só o repo, nada implantado)

- A VPS não gera mais `admin-ips.caddy` nem `files-ips.caddy` (`bin/admin-ips.sh` saiu; o `infra-sync.service`
  só roda o `node-map.sh`). O gate de admin é do desktop (`gates.py`). O grupo `files` saiu de `people.yaml`,
  do render, da policy e do `guest-add.sh`. `guest` continua com `tcp:443` para `tag:homedesktop` e `tag:proxy`.
- Host `files` virou `arquivos` (`arquivos.<dominio>`, rótulo "Arquivos"). Serviço guest e Arquivos sem gate
  de IP. O `apps.json` mostra Arquivos (`https://arquivos.<dominio>`) para `admins` e `guest`.
- Validação:
  - `pytest` em `ansible/files/border-server` (scripts/tests e host/apps): 120 passando. Antes: 120.
  - `pytest` em `ansible/files/trusted-device`: 78 passando. Antes: 75.
  - `python3 -I tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint`: ok.
  - `caddy validate` com a imagem oficial `caddy:2.11.9` (sem a linha `acme_dns`, que só o plugin entende; a
    linha foi tirada só na cópia de teste): `desktop.caddy` (com `admin-ips.caddy` gerado por `gates.py` a partir de
    um `tailscale status` falso) e `Caddyfile` + `internal.caddy` da VPS: `Valid configuration` nos dois.
  - Varredura de segredos com `gitleaks` em `ansible/files/border-server`, `ansible/files/trusted-device` e `Infra/filebrowser`: 1 achado, a
    constante `SEGREDO-NAO-PODE-VAZAR-12345` de `scripts/tests/test_config_restart.py` (marcador de teste, não é
    segredo). Nenhum valor real.
- Não rodado: `headscale policy check`, `authelia validate-config`, `acl-probe.sh --ao-vivo`, `redemoinho deploy vps`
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
  units, `daemon-reload`) e liga o timer só se o tópico já existir. O role `border_server_sync` leva os arquivos para
  `/srv/infra/` (`host/bin/watch-nas.sh`, `host/sudoers.d/watch-nas`, `cloud-init/units/watch-nas.*`).
  Depois de um deploy novo, rode `sudo systemctl daemon-reload` se a unit mudou.
- Estado: `/var/lib/watch-nas/state` (sem segredo). A chave `falhas` do desenho antigo é ignorada; se o estado
  era `fail` na hora do deploy, o primeiro run com heartbeat fresco manda um "NAS voltou" (migração única).
  Journal: `journalctl -u watch-nas.service`.
- Teste (local, sem VPS): `python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli/deploy/vps -p 'test_watch.py'`
  (ou `pytest tests/tools/desktop/redemoinho-cli/deploy/vps/test_watch.py`).
- Teste real, a cargo do <usuario> (derruba o tailscaled do NAS por 15 min; o ssh por tailnet cai com a parada,
  por isso o start vai agendado no próprio systemd):

  `ssh nas 'sudo systemd-run --on-active=900 --unit=tailscaled-volta systemctl start tailscaled; sudo systemctl stop tailscaled'`

  Espera-se um único "NAS fora do ar" no A17 cerca de 15 min depois, e "NAS voltou" depois que o tailscaled
  voltar. Um blink menor que 15 min não avisa. O A17 depende do APK.

## Agente do Beszel na VPS (só o repo, nada implantado)

- `pytest tests/tools/desktop/redemoinho-cli/deploy/vps`: 139 passando (129 antes; +10 em `test_beszel_agent.py`).
- `python3 -I tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint`: ok.
- `bash -n` em `bootstrap.sh`: ok (`shellcheck` não está instalado na máquina).
- `MACHINE_CONFIG="$PWD/ansible/files/border-server/host" DNS_PROVIDER=exemplo DNS_MODULE_VERSION=v1.2.3 docker compose -f services/border-server/edge/compose.yaml config beszel-agent` com `SECRETS_ROOT` de teste (env file fictício): ok.
  Atenção: `config` sem `-q` imprime o `env_file` resolvido, ou seja, a chave. Com o arquivo real, use `config -q`.
- `redemoinho deploy vps --check`: simula o role `border_server_host` (inclui o `agent.env` do Beszel); nada enviado à VPS.

## Sessão do Authelia no Redis (só o repo, nada implantado)

- `pytest tests/tools/desktop/redemoinho-cli/deploy/vps`: 174 passando (148 antes; +25 em `test_redis_session.py` e +1
  caso em `test_config_restart.py`).
- `python3 -I tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint`: ok.
- `bash -n` em `bootstrap.sh` e `config-restart.sh`: ok (`shellcheck` não está instalado).
- `MACHINE_CONFIG="$PWD/ansible/files/border-server/host" DNS_PROVIDER=exemplo DNS_MODULE_VERSION=v1.2.3 docker compose -f services/border-server/edge/compose.yaml config -q` com `SECRETS_ROOT`/`VPN_ROOT` de teste: ok; `config` mostra o
  healthcheck com `$$(...)` (o Compose entrega `$(...)` ao shell do container, conferido num `compose run`
  descartável).
- `authelia validate-config` (imagem `4.39.28` local, `X_AUTHELIA_CONFIG_FILTERS=template`, segredos de
  teste): `Configuration parsed and loaded successfully without errors.`
- Derivação da senha conferida num diretório falso: `requirepass` do snippet == raw sem a quebra de linha,
  e um uid não-root lê o arquivo 0444. `redemoinho deploy vps --check` simula a senha do Redis e o `redis/requirepass.conf`. Sem deploy na VPS.

## SSO saiu da VPS (arch-328, só o repo, nada implantado)

- Authelia, Redis da sessão e a página `apps.` foram para o NAS; o Caddy da VPS repassa o `auth.` ao NAS pela
  tailnet (grant `tag:proxy` -> `tag:homenas:9092`). O `node-map.sh`, o `infra-sync.{service,timer}` e o
  `internal.caddy` saíram: a página identifica a pessoa pelo `Remote-Groups` do `forward_auth`, não pelo IP.
- Headscale 0.29.7 conferido em container local: com `only_start_if_oidc_is_available: false` e o emissor fora,
  sobe em "CLI based authentication" e o `/oidc/callback` dá 404; com o emissor no ar, 400. A guarda usa essa
  diferença.
