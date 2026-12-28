# Beszel no NAS (métricas e alerta de limite)

Stack: `services/local-server/beszel/compose.yaml` (hub, agente e proxy do NAS). Imagens
`henrygd/beszel:0.21.2` e `henrygd/beszel-agent:0.21.2` (tag exata; a mais nova) e
`tecnativa/docker-socket-proxy:v0.5.0` (tag exata).

- Acesso: só o loopback do NAS. `exposure: internal` desde o 401: sem rota no Caddy e sem Authelia.
  A tela do hub é acessada por túnel SSH/tailnet quando preciso; não há URL pública.
- Hub em `127.0.0.1:8090` do NAS; agente em `127.0.0.1:45876` (`LISTEN`). Uid `952:944`, dados em
  `~/Apps/beszel`.
- Proxy `docker-socket-proxy` em `127.0.0.1:2375`: só `CONTAINERS` e `INFO`, `POST=0` (sem escrita). O
  agente lê containers por ele (`DOCKER_HOST`); o agente não monta o socket.
- Login: sem `Remote-Email`/Authelia (o header confiável saiu no 401); o `DISABLE_PASSWORD_AUTH` fica
  `false` e o superusuário entra com a senha de `~admin/.config/beszel/superuser.pass`. O caminho de
  leitura do Redemoinho no loopback (token próprio) é a pendência do 398/400.

## Superusuário (no NAS, fora do repo; nunca impresso)

Diretório `~admin/.config/beszel/` (0700) com `superuser.pass` (0600), senha gerada por `openssl rand`. Serve para a
tela de administração do hub (`/_/`, no loopback) e para a API de
administração. Criar o arquivo antes do `up`:

    umask 077
    install -d -m 0700 ~/.config/beszel
    openssl rand -hex 24 > ~/.config/beszel/superuser.pass

Criar o superusuário no hub (depois do `up` do hub, com a senha lida de arquivo; a saída não mostra a senha). O
e-mail do superusuário é `<email>` (é só identificador; autentica no hub com a senha do arquivo):

    docker exec beszel /beszel superuser upsert <email> "$(cat ~/.config/beszel/superuser.pass)"

## Tela de administração (`/_/`)

A tela do hub (`http://127.0.0.1:8090/_/`) usa a sessão do superusuário, com a senha de
`~/.config/beszel/superuser.pass`. Desde o 401 não há Caddy nem Authelia na frente: o hub escuta só
no loopback, então a tela é acessada por túnel SSH/tailnet. Não existe mais `bypass_paths` nem
`header_up` do Beszel no catálogo.

Checar no NAS:

    curl -sI http://127.0.0.1:8090/_/ | head -1
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/api/health  # 200

Fora do loopback, `metrics.<dominio>` responde 404 no Caddy do NAS.

## Usuário e token do ntfy (alerta de limite)

Usuário `beszel`, só escrita em `alerts` (ver `docs/services/ntfy.md`, seção Beszel). Token em
`~admin/.config/ntfy/beszel.token` (0600). A notificação do hub usa o formato
`ntfy://:TOKEN@127.0.0.1:8093/alerts?scheme=http`. O ntfy do loopback responde HTTP puro (`/v1/health`), então
`scheme=http` é o certo. O teste de notificação do hub (`/api/beszel/test-notification`) devolveu `err: false`.

## Subir (no NAS)

Passo 1, dono dos dados (root, `~/Apps` é `root:media` sem escrita de grupo):

    sudo install -d -o 952 -g 944 -m 0750 ~/Apps/beszel

Passo 2, o hub:

    docker compose -f /srv/redemoinho/services/local-server/beszel/compose.yaml config -q
    docker compose -f /srv/redemoinho/services/local-server/beszel/compose.yaml up -d beszel
    docker ps --filter name=beszel

Passo 3, a chave: o hub grava o par de chaves em `~/Apps/beszel/id_ed25519` (só a privada, 0600, dono
952; não existe `id_ed25519.pub`). A linha pública sai com `ssh-keygen -y` (sem imprimir, só para o `.env`):

    printf 'BESZEL_KEY=%s\n' "$(sudo ssh-keygen -y -f ~/Apps/beszel/id_ed25519)" > ~/.config/beszel/.env
    chmod 600 ~/.config/beszel/.env

Passo 4, o agente (com a chave):

    docker compose -f /srv/redemoinho/services/local-server/beszel/compose.yaml --env-file ~/.config/beszel/.env config -q
    docker compose -f /srv/redemoinho/services/local-server/beszel/compose.yaml --env-file ~/.config/beszel/.env up -d beszel-agent

Passo 5, o sistema `nas` no hub: `name=nas`, `host=127.0.0.1`, `port=45876`, `users` = o registro
`<usuario>@<dominio>` (campo obrigatório). Feito pela API do superusuário (equivalente à tela "adicionar
sistema"). O hub conecta por SSH no agente, e o NAS aparece com CPU, RAM, disco, temperatura e containers.

Aviso `WARN Data directory not found` no log do agente: ele procura um diretório de dados (`DATA_DIR`, padrão
`/var/lib/beszel-agent`) que nenhuma função usada aqui precisa; o compose não o monta. Não afeta as métricas,
o SSH nem os containers. Deixado de propósito.

## Alerta de limite (no hub)

Notificação (em `user_settings` do usuário `<usuario>@<dominio>`, campo `webhooks`): a URL ntfy acima.
Alertas do sistema `nas` (coleção `alerts`, usuário `<usuario>@<dominio>`): disco 85%, temperatura 80 °C,
CPU 90% por 10 min, RAM 90%, status (nó fora do ar) por 5 min.

Teste (aceite): baixar o limite de disco para 1% por um instante; a mensagem tem de cair no tópico `alerts`;
voltar o limite para 85%. Resultado: o disco a 1% disparou o alerta (`triggered=true`) e o limite voltou a 85%.

## Checagem

    # no NAS, loopback
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/api/health
    # fora do loopback não há rota: metrics.<dominio> responde 404 no Caddy do NAS

## Riscos anotados

- O socket do Docker fica só no `docker-socket-proxy`, montado `:ro`, com `POST=0` e só `containers`/`info`. O
  proxy ainda lê o socket, que dá acesso amplo ao daemon; a redução é o agente não ter socket nem grupo docker,
  e a escrita bloqueada. Aceito pela sessão; o agente roda sem root.
- Sem header confiável e sem Caddy, o hub não aceita `Remote-Email`; o login é só a senha do superusuário.
  Manter o hub em `127.0.0.1`.

## Redemoinho

A API do Redemoinho na VPS lê o estado dos sistemas no hub para a aba de monitoramento
e o histórico de alertas no ntfy. Ela é o único cliente: o aplicativo Redemoinho não fala com
o hub nem com o ntfy. Com o hub e o ntfy internos (401), o caminho estreito até o
loopback do NAS é a pendência do 398/400; o contrato está em
`docs/ansible/files/border-server/host/api.md`.

- O hub continua só em `127.0.0.1:8090`. A VPS (`tag:proxy`) não tem rota para
  `tag:homenas`; o caminho de leitura estreito (grant, bind na tailnet ou túnel) é
  decisão do deploy, com o token em `REDEMOINHO_API_BESZEL_TOKEN` no `upstream.env` da VPS.
- O token é de leitura, criado para este consumidor no hub, e não vai para o repo nem
  para o chat. Enquanto o caminho não existir, a API responde `nas: down` com o
  histórico que já tiver, sem derrubar o serviço.
- A API não fala com o NAS direto por SSH nem abre porta de serviço: usa o que o hub
  expõe (`/api/collections/systems/records`).

## Pendências

- O catálogo (`services.yaml`) e a policy da VPS chegam ao NAS e à VPS só pelo push e pelo deploy da VPS.

## Agentes do desktop e da VPS

- desktop: `services/trusted-device/beszel/compose.yaml`, agente em `<IP-tailnet>:45876`. Cadastrado no hub como sistema
  `desktop` (`host` <IP-tailnet>, porta 45876, `users` = `<usuario>@<dominio>`), com os mesmos alertas do `nas`
  (CPU 90% por 10 min, RAM 90%, disco 85%, temperatura 80 °C, status por 5 min).
- VPS: `services/border-server/edge/compose.yaml` (serviço `beszel-agent`), agente em `<IP-tailnet>:45876`, uid 65534, sem grupo
  docker; os containers vêm do `docker-socket-proxy` (`DOCKER_HOST=tcp://127.0.0.1:2375`, `:ro`, `POST=0`). A chave vai para `/etc/infra/secrets/beszel/agent.env` pelo role `border_server_host`, a partir de
  `~/.config/beszel/.env` do desktop. Grants da policy (`tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py`): só `tag:homenas`
  alcança `tcp:45876` em `tag:homedesktop` e `tag:proxy`. Guest e os demais nós não alcançam essa porta.
- Pendente depois do deploy da VPS (`redemoinho deploy vps --tags stacks`): (1) confirmar o agente no ar
  (`docker ps`, na VPS) e a policy valendo; (2) cadastrar o sistema `vps` no hub (`host` <IP-tailnet>, porta 45876,
  `users` = `<usuario>@<dominio>`), só depois do agente subir, senão o alerta de status dispara.

## Variáveis no NAS

 Beszel: hub de métricas do NAS, em `http://127.0.0.1:8090` (interno).

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/redemoinho.yaml`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/beszel/.env
    echo 'DOMAIN=<domínio público (sem `https://`)>' >> ~/.config/beszel/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/beszel/.env -f /srv/redemoinho/services/local-server/beszel/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
