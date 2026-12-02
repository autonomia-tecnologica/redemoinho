# Uptime Kuma no NAS (painel "está de pé")

, fatia da central de monitoramento (), com SMART do . Desde 29/11/2026. Stack: `compose.yaml`; `bin/push.sh`
(heartbeat a um monitor Push); `bin/vigia.sh` (containers unhealthy, HD de backup e SMART dos discos, por push); `systemd/` (timer
do vigia). Imagem `louislam/uptime-kuma:2.5.12` (estável 2.x mais nova em 29/11/2026; a 3.0 ainda é beta).

- Acesso: `https://status.<dominio>`, só admin pela tailnet (gate `admin-ips.caddy`) e Authelia (Caddy do NAS;
  `hosts/desktop/services.yaml`, host `status`). Sem sessão, o Authelia responde 302.
- Escuta só em `127.0.0.1:3001` do NAS (`network_mode: host`, `UPTIME_KUMA_HOST`). Uid `951:944`, dados em
  `~/Apps/uptime-kuma`.
- Sem backup dos dados: o estado do Kuma é histórico de checagem; os monitores se recriam pela lista abaixo.

## Subir (no NAS)

Os dados são de root (o pai `~/Apps` é `root:media`, sem escrita de grupo): criar a pasta é um passo de
administrador, uma vez, antes do `up`:

    sudo install -d -o 951 -g 944 -m 0750 ~/Apps/uptime-kuma

Depois:

    docker compose -f /srv/redemoinho/services/uptime-kuma/compose.yaml config -q
    docker compose -f /srv/redemoinho/services/uptime-kuma/compose.yaml up -d
    docker ps --filter name=uptime-kuma

## Login

O Authelia fica na frente. Decidido (sessão, 29/11/2026): o login próprio do Kuma fica desligado (`disableAuth`, que o 2.5.12
deixa). A conta `admin` existe por exigência do primeiro acesso; a senha fica em `~nas/.config/uptime-kuma/admin.pass`
(0600, nunca impressa) e só serve para mudar configuração (o Kuma pede a senha atual). Acesso ao painel: só pelo
Authelia (admin pela tailnet).

## Tokens (no NAS, fora do repo; nunca impressos)

Diretório `~nas/.config/uptime-kuma/` (0700). Um arquivo por monitor Push, `push-<nome>.token` (0600), com o token da
URL de push que o Kuma mostra. O `bin/push.sh` lê `push-<nome>.token`. O SMART usa um monitor por disco físico
(`smart-<disco>`, com os nomes do `lsblk -dn -o NAME,TYPE`: `sda`, `nvme0n1`...), logo um `push-smart-<disco>.token`
para cada disco.

Usuário do ntfy para a notificação (feito em 29/11/2026): só escrita em `alerts`, token em `~nas/.config/uptime-kuma/ntfy.token`
(0600). Mesmo passo do `alerts-heartbeat` (`docs/services/ntfy/README.md`):

    C="docker compose -f /srv/redemoinho/services/ntfy/compose.yaml run --rm -T"
    export NTFY_PASSWORD="$(openssl rand -hex 24)"
    $C -e NTFY_PASSWORD ntfy user add uptime-kuma
    unset NTFY_PASSWORD
    $C ntfy access uptime-kuma alerts wo
    umask 077
    $C ntfy token add --label uptime-kuma uptime-kuma </dev/null | grep -o 'tk_[A-Za-z0-9]*' | head -1 > ~/.config/uptime-kuma/ntfy.token

No Kuma, a notificação é do tipo ntfy: servidor `http://127.0.0.1:8093`, tópico `alerts`, autenticação por token
(colar o conteúdo de `ntfy.token` sem imprimir: `tr -d '\n' < ~/.config/uptime-kuma/ntfy.token`).

## Monitores (lista para recriar)

Estado em 29/11/2026, todos verdes (`/metrics` do Kuma, `monitor_status` = 1). Notificação padrão: `ntfy alerts`
(id 1, isDefault), token write-only do usuário `uptime-kuma`.

| id | monitor | tipo | alvo | intervalo | avisa quando |
|---|---|---|---|---|---|
| 1 | `nas-backup` | Push (`push-nas-backup.token`) | última linha de `nas-backup.service` | 26 h | sem push em 26 h (backup diário ou B2 parado) |
| 2 | `containers` | Push (`push-containers.token`) | `bin/vigia.sh` | 10 min | algum container do NAS unhealthy |
| 3 | `hd` | Push (`push-hd.token`) | `bin/vigia.sh` | 10 min | HD de backup desmontado |
| 4 | `ntfy` | HTTP | `http://127.0.0.1:8093/v1/health` | 60 s | o ntfy não responde (: filho do grupo `NAS`, sem notificação própria) |
| 5 | `vps` | HTTP + aviso de validade | `https://vpn.<dominio>/health` | 300 s | Headscale/VPS fora, ou certificado com menos de 14 dias |
| 6 | `ntfy-tls` | HTTP + aviso de validade | `https://ntfy.<dominio>/` (aceita 2xx, 3xx e 401) | 300 s | host do NAS fora, ou certificado com menos de 14 dias (: filho do grupo `NAS`, sem notificação própria) |
| nenhum | `smart-<disco>` (um por disco físico, ex. `smart-sda`) | Push (`push-smart-<disco>.token`) | `bin/vigia.sh` | 10 min | SMART do disco não PASSED, ou `sudo -n smartctl -H` falhou |

Certificados: o aviso é do próprio monitor HTTPS do Kuma (`tlsExpiryNotifyDays` = [14]). Decidido (sessão, 29/11/2026):
sem monitor de nó da tailnet no Kuma e sem mexer na ACL agora. O NAS não alcança o desktop (`<IP-tailnet>`) pela ACL
atual (`tag:homenas` só fala com `tag:proxy:22`); o "nó fora" do desktop vem do Beszel (). A VPS fica pelo `/health`.

## Vigia do NAS (containers, HD e SMART)

`bin/vigia.sh` roda a cada 5 min (`uptime-kuma-vigia.timer`, usuário `nas`) e empurra:

- `containers`: algum container do NAS está unhealthy;
- `hd`: `/mnt/Backup/Media` está montado;
- `smart-<disco>`: um item por disco físico (`lsblk -dn -o NAME,TYPE`), com `sudo -n /usr/sbin/smartctl -H
  /dev/<disco>`. PASSED sobe; FAILED ou erro de sudo/smartctl desce com o motivo, sem parar os outros itens. A
  regra estreita de `hosts/nas/etc/sudoers.d/nas` () libera só o `smartctl -H`; sem `smartmontools` no NAS o
  item cai com “sem saída”/erro.

Só instalar depois que os monitores Push existirem e os tokens estiverem no lugar (antes disso o push falha e a unit
marca erro). Para o SMART, criar no painel um monitor Push `smart-<disco>` para cada disco e gravar o token em
`~/.config/uptime-kuma/push-smart-<disco>.token` (0600):

    systemctl --user link /srv/redemoinho/services/uptime-kuma/systemd/uptime-kuma-vigia.service
    systemctl --user link /srv/redemoinho/services/uptime-kuma/systemd/uptime-kuma-vigia.timer
    systemctl --user daemon-reload
    systemctl --user enable --now uptime-kuma-vigia.timer

Testar à mão (sem o timer):

    bash /srv/redemoinho/services/uptime-kuma/bin/vigia.sh; echo $?        # 0
    sudo -n /usr/sbin/smartctl -H /dev/sda | tail -n 2                     # PASSED, sem pedir senha
    bash /srv/redemoinho/services/uptime-kuma/bin/push.sh smart-sda up "teste"   # 0, depois de criar o monitor

O teste do script roda sem root/NAS/rede: `bash services/uptime-kuma/tests/test_vigia_smart.sh`.

## Alerta único de máquina ()

Com o NAS fora, o aviso de máquina é um só: o `watch-nas` da VPS (`hosts/vps/host/bin/watch-nas.sh`) espera
15 min sem heartbeat (`lastSeen` do nó `tag:homenas`) e publica "NAS fora do ar"; o app usa o mesmo limiar no
heartbeat de 5 min. Nó offline e ping são diagnóstico, não um segundo aviso.

O Kuma continua medindo cada serviço, mas não é a fonte desse aviso: ele roda no NAS e cai junto. Para a volta
não virar uma notificação por monitor stale:

- No painel, crie um grupo de monitores `NAS` e ponha todos os monitores do NAS como filhos (`nas-backup`,
  `containers`, `hd`, `ntfy`, `ntfy-tls`, `smart-*`).
- Deixe a notificação (`ntfy alerts`) no grupo e desligue a dos filhos. Assim o `ntfy` (4, "não responde") e o
  `ntfy-tls` (6, host fora) viram o mesmo evento do grupo, e não um aviso separado.
- O estado fica no volume `~/Apps/uptime-kuma`, fora do repo: este passo é de painel, só no NAS.

## Backup

A última linha de `services/backup/systemd/nas-backup.service` empurra `nas-backup` (só se tudo antes passou; o `-`
faz a falha do push não quebrar o backup). A unit é de root: a cópia instalada no NAS precisa ser refeita por
administrador (linha de `nas-backup.service` em `docs/hosts/nas/README.md`, com `daemon-reload`).

## Checagem

    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3001/           # no NAS: 200
    curl -s -o /dev/null -w '%{http_code}\n' https://status.<dominio>/ # sem sessão: 302 para o Authelia
    bash /srv/redemoinho/services/uptime-kuma/bin/push.sh nas-backup up "teste"       # 0 (depois de criar o monitor)

## Estado

- Repo (29/11/2026): `compose.yaml`, scripts, units, catálogo (`services.yaml`, host `status`), testes do `render.py` e do
  vps, este README. Política da VPS regenerada (`hosts/vps/host/headscale/policy.hujson`): acrescenta
  `tag:homenas:3001` em duas listas de negação (`carla@` e `tag:proxy`). Sem deploy na VPS: a porta 3001 só escuta no
  loopback do NAS, então a mudança não alcança nada na tailnet hoje; o deploy da policy fica para a próxima vez que a
  VPS for implantada.
- NAS (29/11/2026, sem `sudo` pelo Claude): pasta `~/Apps/uptime-kuma` (951:media, 2750) e `nas-backup.service`
  reinstalada pelo <usuario>/sessão principal; `daemon-reload` ok. Container `uptime-kuma-uptime-kuma-1` no ar, versão 2.5.12,
  `Custom hostname: 127.0.0.1` (confirma `UPTIME_KUMA_HOST`).
- Login (decidido, pelo padrão da sessão): `disableAuth` = True no Kuma (confirmado no `getSettings`), atrás do Authelia.
  Conta `admin` criada no primeiro acesso; senha em `~nas/.config/uptime-kuma/admin.pass` (0600, nunca impressa), só
  para mudar configuração.
- Tokens no NAS (0600, em `~nas/.config/uptime-kuma/`): `ntfy.token`, `push-nas-backup.token`, `push-containers.token`,
  `push-hd.token` e um `push-smart-<disco>.token` por disco físico.
- Aceite (29/11/2026):
  - loopback `http://127.0.0.1:3001/` = 302 (redirect de setup/entry page), `/dashboard` = 200;
  - `https://status.<dominio>/` pela tailnet, sem sessão = 302 para `auth.<dominio>` (Authelia);
  - monitores 1 a 6 verdes; certificados `vps` 77 dias e `ntfy-tls` 87 dias;
  - push manual `push.sh nas-backup up "teste manual (aceite )"` = rc 0;
  - vigia: `vigia.sh` rc 0; timer `uptime-kuma-vigia.timer` linkado e habilitado (a cada 5 min);
  - alerta de teste: monitor de teste "teste-alerta (apagar)" (push, 60 s, sem push) caiu; a mensagem chegou ao tópico
    `alerts` com o título `teste-alerta (apagar) Down [Uptime-Kuma]`; o monitor de teste foi apagado (`successDeleted`).
- Espelho: `bash hosts/nas/test-espelho.sh` = iguais 64, diferentes 0, erros 0.
- Em aberto: o refresh do token do A17 na VPS (depois das 20:20 UTC) e a contagem das consultas do A17 ao ntfy no log do
  Caddy do NAS (agora legível pelo `nas`); não é do Kuma e fica na .
- Decidido: nós da tailnet fora do Kuma (ver Monitores); login do Kuma desligado, conta de admin guardada no NAS.

## Variáveis no NAS ()

 Uptime Kuma: status e vigias; dados em `$APPS_ROOT/uptime-kuma`.

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/services/uptime-kuma/site.env`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/uptime-kuma/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/uptime-kuma/.env -f /srv/redemoinho/services/uptime-kuma/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
