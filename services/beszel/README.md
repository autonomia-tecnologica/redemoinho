# Beszel no NAS (métricas e alerta de limite)

 (fatia do ), desde 29/11/2026. Stack: `compose.yaml` (hub + agente do NAS). Imagens
`henrygd/beszel:0.21.2` e `henrygd/beszel-agent:0.21.2` (tag exata; a mais nova em 29/11/2026).

- Acesso: `https://metrics.example.org`, só admin pela tailnet (gate `admin-ips.caddy`) e Authelia (Caddy do
  NAS; `hosts/desktop/services.yaml`, host `metrics`). Sem sessão, o Authelia responde 302.
- Hub em `127.0.0.1:8090` do NAS; agente em `127.0.0.1:45876` (`LISTEN`). Uid `952:944`, dados em
  `/home/fulano/Apps/beszel`.
- Login: o Authelia manda `Remote-Email` (`TRUSTED_AUTH_HEADER`), aceito só de `127.0.0.1`
  (`TRUSTED_PROXY_IPS`). `DISABLE_PASSWORD_AUTH=true`: ninguém entra com senha de usuário.
- Usuário do Beszel = o e-mail do Fulano Exemplo, lido do `Remote-Email` na primeira entrada; o e-mail não entra no repo.
  Se o hub não criar o usuário sozinho com o cabeçalho, criar à mão pela tela de administração (ver "Pendências").

## Superusuário (no NAS, fora do repo; nunca impresso)

Diretório `~nas/.config/beszel/` (0700) com `superuser.pass` (0600), senha gerada por `openssl rand`. Serve para a
tela de administração do hub (`/_/` no loopback) e para o CLI. Criar o arquivo antes do `up`:

    umask 077
    install -d -m 0700 ~/.config/beszel
    openssl rand -hex 24 > ~/.config/beszel/superuser.pass

Criar o superusuário no hub (depois do `up` do hub, com a senha lida de arquivo; a saída não mostra a senha):

    docker exec beszel /beszel superuser upsert fulano@example.org "$(cat ~/.config/beszel/superuser.pass)"

## Usuário e token do ntfy (alerta de limite)

Usuário `beszel`, só escrita em `alerts` (ver `services/ntfy/README.md`, seção Beszel). Token em
`~nas/.config/ntfy/beszel.token` (0600). A notificação do hub usa o formato
`ntfy://:TOKEN@127.0.0.1:8093/alerts?scheme=http`; o `scheme=http` é suposição a testar (o hub está no loopback).

## Subir (no NAS)

Passo 1, dono dos dados (root, `/home/fulano/Apps` é `root:media` sem escrita de grupo):

    sudo install -d -o 952 -g 944 -m 0750 /home/fulano/Apps/beszel

Passo 2, o hub:

    docker compose -f /srv/redemoinho/services/beszel/compose.yaml config -q
    docker compose -f /srv/redemoinho/services/beszel/compose.yaml up -d beszel
    docker ps --filter name=beszel

Passo 3, a chave: o hub grava o par de chaves em `/home/fulano/Apps/beszel` (chave pública em `id_ed25519.pub`;
conferir o nome no primeiro `up`). A linha pública (sem imprimir, só para o `.env`):

    printf 'BESZEL_KEY=%s\n' "$(cat /home/fulano/Apps/beszel/id_ed25519.pub)" > ~/.config/beszel/.env
    chmod 600 ~/.config/beszel/.env

Passo 4, o agente (com a chave):

    docker compose -f /srv/redemoinho/services/beszel/compose.yaml --env-file ~/.config/beszel/.env config -q
    docker compose -f /srv/redemoinho/services/beszel/compose.yaml --env-file ~/.config/beszel/.env up -d beszel-agent

Passo 5, na tela do hub: adicionar o sistema `nas` com o endereço `127.0.0.1:45876` (o hub conecta por SSH no
agente). O NAS aparece com CPU, RAM, disco, temperatura e containers.

## Alerta de limite (no hub)

Notificação: ntfy (`ntfy://:TOKEN@127.0.0.1:8093/alerts?scheme=http`), em Configurações > Notificações.
Limites do sistema `nas`: disco 85%, temperatura 80 °C, CPU 90% por 10 min, RAM 90%, nó fora do ar por 5 min.

Teste (aceite): baixar o limite de disco para 1% por um instante; a mensagem "TESTE" tem de cair no tópico
`alerts`; voltar o limite para 85%.

## Checagem

    # no NAS, loopback
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/api/health
    # pela URL: sem sessão do Authelia, redireciona; fora do gate de IP admin: 404
    curl -s -o /dev/null -w '%{http_code}\n' https://metrics.example.org/

## Riscos anotados

- Socket do Docker montado `:ro` no agente: a leitura de containers passa pelo socket, que dá acesso amplo ao
  daemon mesmo em leitura. Aceito pela sessão (); o agente roda sem root.
- O hub confia no `Remote-Email` vindo só do loopback. Se o Caddy deixar de ser a única porta de entrada, isso vira
  bypass de login: manter o hub em `127.0.0.1`.

## Pendências

- Confirmar na primeira subida: o nome do arquivo de chave no hub, e se o `TRUSTED_AUTH_HEADER` cria o usuário
  sozinho (sem isso, criar o usuário pela tela de administração com o e-mail do Fulano Exemplo).
- Confirmar `scheme=http` na URL do ntfy com o alerta de teste.
- O catálogo (`services.yaml`) e a policy da VPS chegam ao NAS e à VPS só pelo push e pelo deploy da VPS ().
