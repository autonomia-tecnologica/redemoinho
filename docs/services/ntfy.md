# ntfy no NAS (serviço de push da casa)

ntfy (push por HTTP) no NAS, em container próprio. Stack desta pasta:
`compose.yaml` e `server.yml`, imagem oficial com tag fixa, sem Dockerfile.

- Imagem: `binwiederhier/ntfy:v2.38.3` (estável mais nova). Versão nova: troque a tag, leia as notas
  de versão e suba de novo.
- Dados: `~/Apps/ntfy` (`auth.db`, `cache.db`; dono `949:944`). Cache de 24 h (`cache-duration`). Sem backup
  do `auth.db`: as contas e tokens se refazem em minutos pela seção abaixo.
- Escuta: `127.0.0.1:8093` do NAS (porta `8080` dentro do container, uid 949 não bind em 80).
- Acesso: só o loopback do NAS. `exposure: internal` desde o 401: sem rota no Caddy e sem Authelia.
  O Redemoinho e os publicadores locais falam com `127.0.0.1:8093`; não há URL pública.
- Sem Firebase, sem `upstream-base-url`, sem anexos, sem cadastro (`enable-signup: false`), `enable-login: false`,
  `auth-default-access: deny-all`. Nada sai da casa.

## Acesso interno (sem Caddy, sem conta humana)

- Não existe conta humana no ntfy. Cada consumidor tem usuário e token próprios, com só a permissão de que
  precisa; tudo fala com `127.0.0.1:8093`, sem passar por Caddy. O antigo usuário `caddy` e o
  `NTFY_AUTHZ` saíram no 401.
- Publicador local do NAS (ex.: o teste `alerts-test`): usuário próprio, só escrita em `alerts*`; token
  guardado em `~admin/.config/ntfy/alerts-test.token` (0600, diretório 0700).
- O Redemoinho não fala direto com o ntfy: a aba Alertas consome a API do Redemoinho, que lê deste ntfy com token de
  leitura. O caminho estreito do Redemoinho até o loopback do NAS é a pendência do 398/400.

## Subir / atualizar (no NAS)

```sh
docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml config -q
docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml up -d
docker logs --tail 20 ntfy-ntfy-1
```

Depois de mudar `server.yml`, `up -d` recria o container (o arquivo é montado somente leitura).

## Contas e tokens (no NAS)

O comando roda no container, com as mesmas montagens (`run --rm -T`). A senha de conta interna vai por variável
de ambiente, gerada na hora e nunca impressa.

```sh
C="docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml run --rm -T"
export NTFY_PASSWORD="$(openssl rand -hex 24)"
$C -e NTFY_PASSWORD ntfy user add <nome>
unset NTFY_PASSWORD
$C ntfy access <nome> 'alerts*' ro      # ou wo, só o que o consumidor precisa
umask 077
$C ntfy token add --label <nome> <nome> </dev/null | grep -o 'tk_[A-Za-z0-9]*' | head -1 > ~/.config/ntfy/<nome>.token
```

Publicador de teste (só escrita): mesmo passo com `alerts-test` e `ntfy access alerts-test 'alerts*' wo`; o token
vai para `~admin/.config/ntfy/alerts-test.token` (`umask 077`). `ntfy access` lista as permissões.

Revogar: `$C ntfy user del <nome>` (apaga o usuário e os tokens dele). Não há mais linha `NTFY_AUTHZ`
nem Caddy para recriar.

## Checagem

    # no NAS, loopback (sem token: 403; com token de teste publica: 200; token do desktop lê: a mensagem)
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8093/alerts/json?poll=1
    # fora do loopback do NAS não há rota: o Caddy do NAS responde 404 para ntfy.<dominio>

## Heartbeat

Sinal de que o próprio ntfy aceita publicação: `services/local-server/ntfy/bin/heartbeat.sh` publica em `alerts-heartbeat`
pelo loopback do NAS, de 5 em 5 min (`ntfy-heartbeat.timer`, unit `ntfy-heartbeat.service`, usuário `admin`; a unit
chama `/usr/bin/bash <script>`, regra do NAS). O heartbeat das máquinas não passa por aqui: é dos agentes, na seção
"Agentes e vigia central". Se a API do Redemoinho não consegue ler o ntfy por mais de 5 min, `GET /api/alerts` responde
`bus: stale` e o daemon do desktop avisa "fonte indisponível", nunca máquina fora do ar.

A queda do próprio NAS (onde moram a central e este ntfy) é avisada por fora (ntfy.sh) pelo `watch-nas` da VPS
(`ansible/files/border-server/host/bin/watch-nas.sh`): ele usa o heartbeat do nó `tag:homenas` no Headscale (`lastSeen`, o
`tailscaled` do NAS reportando ao coordenador), sem SSH, com o mesmo limiar de 15 min. A central não vigia a si
mesma: o vigia dela mora fora dela. Headscale sem leitura vira `unknown` e não gera aviso; a queda da VPS é do
`watch-vps` do NAS.

Usuário e token (no NAS; o token nunca é impresso; a saída é a permissão e o arquivo):

```sh
C="docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml run --rm -T"
export NTFY_PASSWORD="$(openssl rand -hex 24)"
$C -e NTFY_PASSWORD ntfy user add alerts-heartbeat
unset NTFY_PASSWORD
$C ntfy access alerts-heartbeat alerts-heartbeat wo
umask 077
$C ntfy token add --label alerts-heartbeat alerts-heartbeat </dev/null | grep -o 'tk_[A-Za-z0-9]*' | head -1 > ~/.config/ntfy/heartbeat.token
chmod 600 ~/.config/ntfy/heartbeat.token
```

O token fica em `~admin/.config/ntfy/heartbeat.token` (0600, fora do repo). Só escreve
em `alerts-heartbeat`: ler com ele dá 403. Quem lê `alerts-heartbeat` é só quem tem leitura em `alerts*` (hoje, o usuário `redemoinho`).

Checagem (no NAS): `bash /srv/redemoinho/services/local-server/ntfy/bin/heartbeat.sh; echo $?` (0) e `systemctl list-timers ntfy-heartbeat.timer`.
Parar para testar o vigia: `sudo systemctl stop ntfy-heartbeat.timer` (religar com `start`).
Revogar: `$C ntfy user del alerts-heartbeat` e apagar o arquivo do token.

## Agentes e vigia central

Decisão `sec-094`: monitoramento nunca depende de SSH. Cada máquina (desktop, NAS e VPS) roda o agente
`apps/redemoinho/agent/agent.py` (timer de 5 min) que publica heartbeat na API do Redemoinho (`POST /api/heartbeat`, mTLS,
certificado CN `redemoinho-agent-<máquina>`). A API vigia as máquinas listadas em `REDEMOINHO_API_AGENTS` e publica no tópico
`alerts` deste ntfy, com token **só de escrita**:

- sem heartbeat há mais de 15 min: título "Agente <máquina> sem sinal", prioridade alta (severidade `critical`);
- na volta: "Agente <máquina> voltou", prioridade padrão (severidade `info`).

Um aviso por transição; envio que falha fica pendente e é refeito no ciclo seguinte; restart da API não repete nem
inventa aviso (a contagem recomeça do start e a volta exige heartbeat de verdade). A mensagem volta pelo ingest da
própria API ao histórico, que o celular e o daemon do desktop leem.

Usuário de publicação da API (no NAS; o token nunca é impresso):

```sh
C="docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml run --rm -T"
export NTFY_PASSWORD="$(openssl rand -hex 24)"
$C -e NTFY_PASSWORD ntfy user add redemoinho-vigia
unset NTFY_PASSWORD
$C ntfy access redemoinho-vigia alerts wo
umask 077
$C ntfy token add --label redemoinho-vigia redemoinho-vigia </dev/null | grep -o 'tk_[A-Za-z0-9]*' | head -1 > ~/.config/ntfy/redemoinho-vigia.token
chmod 600 ~/.config/ntfy/redemoinho-vigia.token
```

O token entra no `upstream.env` da API como `REDEMOINHO_API_NTFY_PUBLISH_TOKEN`, ao lado de
`REDEMOINHO_API_AGENTS=desktop,nas,vps` (liste só máquina cujo agente já está no ar, senão o aviso dispara). Ler com ele
dá 403. Revogar: `$C ntfy user del redemoinho-vigia` e apagar o arquivo.

Certificado de cada agente (no desktop, com a CA do Redemoinho; a chave nasce aqui e vai para a máquina fora do chat):

```sh
umask 077; d=instance/api/agents/nas; mkdir -p "$d"
openssl ecparam -name prime256v1 -genkey -noout -out "$d/agent.key"
openssl req -new -key "$d/agent.key" -subj "/CN=redemoinho-agent-nas" -out "$d/agent.csr"
python3 apps/redemoinho/backend/admin.py sign "$d/agent.csr" --out "$d/agent.pem"
```

No NAS e na VPS, `agent.pem`, `agent.key` e `url` (`https://api.<dominio>`) ficam em `/etc/redemoinho-agent/`
(root, 0600); a unit os lê por `LoadCredential=` com usuário dinâmico. No desktop ficam em
`~/.config/redemoinho-agent/` (0600). O daemon do desktop usa outro certificado, de aparelho (CN `desktop-alertas`,
mesmo comando com outro CN), em `~/.config/alerts-daemon/`. Revogar: `admin.py revoke SERIE` e reaplicar o
`revoked.txt` na API.

O antigo usuário `desktop` (leitura de `alerts*`, usado por `ssh nas`) saiu de uso: depois de o daemon novo estar
no ar, `$C ntfy user del desktop` e apague `~admin/.config/ntfy/desktop.token`.

## Redemoinho

A API do Redemoinho na VPS lê `alerts*` para montar o histórico próprio (o cache do ntfy é
de 24 h; o SQLite da API não). Usuário só leitura, separado do `desktop`:

```sh
C="docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml run --rm -T"
export NTFY_PASSWORD="$(openssl rand -hex 24)"
$C -e NTFY_PASSWORD ntfy user add redemoinho
unset NTFY_PASSWORD
$C ntfy access redemoinho 'alerts*' ro
$C ntfy token add --label redemoinho redemoinho </dev/null | grep -o 'tk_[A-Za-z0-9]*' | head -1 > ~/.config/ntfy/redemoinho.token
chmod 600 ~/.config/ntfy/redemoinho.token
```

O token sai do NAS para o `upstream.env` da VPS (`REDEMOINHO_API_NTFY_TOKEN`), fora do repo.
Hoje o ntfy escuta só em `127.0.0.1:8093` e a policy não dá à VPS rota para
`tag:homenas`; o caminho de leitura estreito é decisão do deploy (ver
`docs/ansible/files/border-server/host/api.md`). Revogar: `$C ntfy user del redemoinho` e apagar o
arquivo do token.

## Pendências (fora do que já está feito)

- O ntfy é interno desde o 401: não há mais regra de Authelia nem porta `tag:homenas:8093` na policy.
- NAS: o `caddy-sync.service` do usuário `admin` falha com `203/EXEC` porque a cópia de
  `/srv/redemoinho/ansible/files/trusted-device/bin/caddy-sync.sh` no NAS está sem o bit de execução (644; no repo é 755). Hoje o Caddy
  do NAS foi aplicado à mão: `bash /srv/redemoinho/ansible/files/trusted-device/bin/caddy-sync.sh --node nas`. Corrigir o modo é decisão
  do <usuario> (Syncthing).

## Uptime Kuma

Usuário `uptime-kuma`, só escrita em `alerts` (`ntfy access uptime-kuma alerts wo`). O token vai para o Kuma
(notificação ntfy, autenticação por token) e fica em `~admin/.config/uptime-kuma/ntfy.token` (0600). Passo a passo,
revogar e o uso no Kuma: `docs/services/uptime-kuma.md`. Criado; nenhum outro serviço usa esse token.

## Beszel

Usuário `beszel`, só escrita em `alerts` (`ntfy access beszel alerts wo`): publica o alerta de limite do hub
(`docs/services/beszel.md`). Token em `~admin/.config/ntfy/beszel.token` (0600); o hub o lê de lá e nunca o imprime.
Criado; nenhum outro serviço usa esse token.

    C="docker compose -f /srv/redemoinho/services/local-server/ntfy/compose.yaml run --rm -T"
    export NTFY_PASSWORD="$(openssl rand -hex 24)"
    $C -e NTFY_PASSWORD ntfy user add beszel
    unset NTFY_PASSWORD
    $C ntfy access beszel alerts wo
    umask 077
    $C ntfy token add --label beszel beszel </dev/null | grep -o 'tk_[A-Za-z0-9]*' | head -1 > ~/.config/ntfy/beszel.token
    chmod 600 ~/.config/ntfy/beszel.token

Revogar: `$C ntfy user del beszel` e apagar o arquivo do token.

## Variáveis no NAS

 ntfy: push da casa; a URL pública vem de `DOMAIN` (NTFY_BASE_URL no compose).

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/redemoinho.yaml`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/ntfy/.env
    echo 'DOMAIN=<domínio público (sem `https://`)>' >> ~/.config/ntfy/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/ntfy/.env -f /srv/redemoinho/services/local-server/ntfy/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
