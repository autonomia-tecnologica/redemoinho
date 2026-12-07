# Beszel no NAS (métricas e alerta de limite)

Stack: `compose.yaml` (hub, agente e proxy do NAS). Imagens
`henrygd/beszel:0.21.2` e `henrygd/beszel-agent:0.21.2` (tag exata; a mais nova) e
`tecnativa/docker-socket-proxy:v0.5.0` (tag exata).

- Acesso: `https://metrics.<dominio>`, só admin pela tailnet (gate `admin-ips.caddy`) e Authelia (Caddy do
  NAS; `ansible/files/desktop/services.yaml`, host `metrics`). Sem sessão, o Authelia responde 302 na rota `/`; a tela de
  administração `/_/` vai direto ao hub, ainda sob o gate (seção "Tela de administração").
- Hub em `127.0.0.1:8090` do NAS; agente em `127.0.0.1:45876` (`LISTEN`). Uid `952:944`, dados em
  `~/Apps/beszel`.
- Proxy `docker-socket-proxy` em `127.0.0.1:2375`: só `CONTAINERS` e `INFO`, `POST=0` (sem escrita). O
  agente lê containers por ele (`DOCKER_HOST`); o agente não monta o socket.
- Login: o Authelia manda `Remote-Email` (`TRUSTED_AUTH_HEADER`), aceito só de `127.0.0.1`
  (`TRUSTED_PROXY_IPS`). `DISABLE_PASSWORD_AUTH=true`: ninguém entra com senha de usuário.
- Usuário do Beszel: `<usuario>@<dominio>`, o usuário `<usuario>` do Authelia (e-mail fixo, ver
  `redemoinho-media/services/immich/README.md`). É um identificador de login, não um endereço que recebe e-mail.
  O hub NÃO cria o usuário sozinho pelo cabeçalho: sem registro em `users`, o `Remote-Email` não autentica
  (testado: 401). O registro foi criado pela API do superusuário (`POST /api/collections/users/records`, com
  senha aleatória descartada, já que o login é só pelo cabeçalho). Criar de novo se o registro sumir.
  Papel `admin` (campo `role`): sem ele o hub recusa enviar alerta para endereço interno ("Only admins can send to
  internal destinations", no log interno `/api/logs`, não no `docker logs`), e o ntfy do loopback é interno.
  Achado: o `webhooks` do `user_settings` também sumiu uma vez (registro regravado só com
  `chartTime` e `emails`); se os alertas pararem, confira os dois.

## Superusuário (no NAS, fora do repo; nunca impresso)

Diretório `~nas/.config/beszel/` (0700) com `superuser.pass` (0600), senha gerada por `openssl rand`. Serve para a
tela de administração do hub (`/_/`, no loopback ou pelo host com o bypass) e para a API de
administração. Criar o arquivo antes do `up`:

    umask 077
    install -d -m 0700 ~/.config/beszel
    openssl rand -hex 24 > ~/.config/beszel/superuser.pass

Criar o superusuário no hub (depois do `up` do hub, com a senha lida de arquivo; a saída não mostra a senha). O
e-mail do superusuário é `<email>` (é só identificador; autentica no hub com a senha do arquivo):

    docker exec beszel /beszel superuser upsert <email> "$(cat ~/.config/beszel/superuser.pass)"

## Tela de administração (`/_/`)

A tela do hub (`https://metrics.<dominio>/_/`) usa a sessão de superusuário. Atrás do
`forward_auth`, o `Remote-Email` do Authelia virava login de usuário e derrubava a sessão do
superusuário: `/_/` respondia 200 no loopback do NAS e quebrava pelo host.

O catálogo (`ansible/files/desktop/services.yaml`, entrada `metrics`) tem `bypass_paths: ["/_/*"]`: o Caddy
do NAS serve `/_/*` direto no hub, sem `forward_auth` e sem o `Remote-Email`, e mantém o gate de IP
admin (`admin-ips.caddy`) no mesmo handle. A rota normal (`/`) continua com o Authelia e o gate.
`/_/` não fica aberto: fora do IP admin, o gate responde 404. Na tela, o login é o do superusuário
(`<email>` com a senha de `~/.config/beszel/superuser.pass`).

Aplicar no NAS (o repo chega pelo Syncthing; o timer do `caddy-sync` regera o `desktop-nas.caddy` a
cada 2 min, este comando faz a rodada na hora):

    bash /srv/redemoinho/ansible/scripts/desktop/bin/caddy-sync.sh --node nas

Checar (o `curl` com IP admin e sem sessão do Authelia tem de dar 200 no `/_/`; sem IP admin, 404;
a rota `/` continua em 302 do Authelia):

    curl -sI https://metrics.<dominio>/_/ | head -1                    # HTTP/2 200
    curl -sI https://metrics.<dominio>/ | grep -i '^location'          # 302 do Authelia
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/api/health  # 200 (no NAS)

Log do Caddy no NAS (`tail -f /home/exemplo/.local/state/caddy/access.log`): a linha do `GET /_/` sai
com `"status":200` e sem `Location`; a de `GET /` sai `302` com `Location` do Authelia.

Se o `/_/` abrir mas a tela travar nas chamadas `/api/...`, o bypass de `/_/*` não basta: essas
chamadas seguem pelo `forward_auth` e o `Remote-Email` continua entrando. Nesse caso a alternativa
do item é a porta separada só na tailnet (o hub continua em `127.0.0.1:8090`; a tela sai numa porta
própria com bind no IP da tailnet do NAS, fora do Caddy), e o registro aqui passa a ser "só API".

## Usuário e token do ntfy (alerta de limite)

Usuário `beszel`, só escrita em `alerts` (ver `docs/services/ntfy.md`, seção Beszel). Token em
`~nas/.config/ntfy/beszel.token` (0600). A notificação do hub usa o formato
`ntfy://:TOKEN@127.0.0.1:8093/alerts?scheme=http`. O ntfy do loopback responde HTTP puro (`/v1/health`), então
`scheme=http` é o certo. O teste de notificação do hub (`/api/beszel/test-notification`) devolveu `err: false`.

## Subir (no NAS)

Passo 1, dono dos dados (root, `~/Apps` é `root:media` sem escrita de grupo):

    sudo install -d -o 952 -g 944 -m 0750 ~/Apps/beszel

Passo 2, o hub:

    docker compose -f /srv/redemoinho/services/beszel/compose.yaml config -q
    docker compose -f /srv/redemoinho/services/beszel/compose.yaml up -d beszel
    docker ps --filter name=beszel

Passo 3, a chave: o hub grava o par de chaves em `~/Apps/beszel/id_ed25519` (só a privada, 0600, dono
952; não existe `id_ed25519.pub`). A linha pública sai com `ssh-keygen -y` (sem imprimir, só para o `.env`):

    printf 'BESZEL_KEY=%s\n' "$(sudo ssh-keygen -y -f ~/Apps/beszel/id_ed25519)" > ~/.config/beszel/.env
    chmod 600 ~/.config/beszel/.env

Passo 4, o agente (com a chave):

    docker compose -f /srv/redemoinho/services/beszel/compose.yaml --env-file ~/.config/beszel/.env config -q
    docker compose -f /srv/redemoinho/services/beszel/compose.yaml --env-file ~/.config/beszel/.env up -d beszel-agent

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
    # pela URL: sem sessão do Authelia, redireciona; fora do gate de IP admin: 404
    curl -s -o /dev/null -w '%{http_code}\n' https://metrics.<dominio>/

## Riscos anotados

- O socket do Docker fica só no `docker-socket-proxy`, montado `:ro`, com `POST=0` e só `containers`/`info`. O
  proxy ainda lê o socket, que dá acesso amplo ao daemon; a redução é o agente não ter socket nem grupo docker,
  e a escrita bloqueada. Aceito pela sessão; o agente roda sem root.
- O hub confia no `Remote-Email` vindo só do loopback. Se o Caddy deixar de ser a única porta de entrada, isso vira
  bypass de login: manter o hub em `127.0.0.1`.

## Painel

A API do painel na VPS lê o estado dos sistemas no hub para a aba de monitoramento
e o histórico de alertas no ntfy. Ela é o único cliente: o app do painel não fala com
o hub nem com o ntfy. O contrato está em `docs/ansible/files/vps/host/panel.md`.

- O hub continua só em `127.0.0.1:8090`. A VPS (`tag:proxy`) não tem rota para
  `tag:homenas`; o caminho de leitura estreito (grant, bind na tailnet ou túnel) é
  decisão do deploy, com o token em `PAINEL_BESZEL_TOKEN` no `upstream.env` da VPS.
- O token é de leitura, criado para este consumidor no hub, e não vai para o repo nem
  para o chat. Enquanto o caminho não existir, a API responde `nas: down` com o
  histórico que já tiver, sem derrubar o serviço.
- A API não fala com o NAS direto por SSH nem abre porta de serviço: usa o que o hub
  expõe (`/api/collections/systems/records`).

## Pendências

- O catálogo (`services.yaml`) e a policy da VPS chegam ao NAS e à VPS só pelo push e pelo deploy da VPS.

## Agentes do desktop e da VPS

- desktop: `ansible/files/desktop/beszel/compose.yaml`, agente em `<IP-tailnet>:45876`. Cadastrado no hub como sistema
  `desktop` (`host` <IP-tailnet>, porta 45876, `users` = `<usuario>@<dominio>`), com os mesmos alertas do `nas`
  (CPU 90% por 10 min, RAM 90%, disco 85%, temperatura 80 °C, status por 5 min).
- VPS: `ansible/files/vps/host/compose.yaml` (serviço `beszel-agent`), agente em `<IP-tailnet>:45876`, uid 65534, sem grupo
  docker; os containers vêm do `docker-socket-proxy` (`DOCKER_HOST=tcp://127.0.0.1:2375`, `:ro`, `POST=0`). A chave vai para `/etc/infra/secrets/beszel/agent.env` pelo `deploy.sh`, a partir de
  `~/.config/beszel/.env` do desktop. Grants da policy (`ansible/scripts/vps/render.py`): só `tag:homenas`
  alcança `tcp:45876` em `tag:homedesktop` e `tag:proxy`. Guest e os demais nós não alcançam essa porta.
- Pendente depois do deploy da VPS (`ansible/scripts/vps/deploy.sh --com-testes`): (1) confirmar o agente no ar
  (`docker ps`, na VPS) e a policy valendo; (2) cadastrar o sistema `vps` no hub (`host` <IP-tailnet>, porta 45876,
  `users` = `<usuario>@<dominio>`), só depois do agente subir, senão o alerta de status dispara.

## Variáveis no NAS

 Beszel: hub de métricas do NAS, em `https://metrics.<dominio>`.

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/redemoinho.conf`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/beszel/.env
    echo 'DOMAIN=<domínio público (sem `https://`)>' >> ~/.config/beszel/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/beszel/.env -f /srv/redemoinho/services/beszel/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
