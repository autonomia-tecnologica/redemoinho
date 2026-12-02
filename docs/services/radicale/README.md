# Radicale do NAS (agenda, contatos e tarefas)

Roda **no NAS**, em container próprio, desde 27/11/2026 (`compose.yaml` e `Dockerfile` desta pasta).
Servidor CalDAV/CardDAV para a agenda, os contatos e as tarefas. Os alertas são do app de cada
aparelho (DAVx⁵ + Etar/Tasks), não do servidor.

- Imagem: `infra/radicale:3.9.2`, pacote `radicale==3.9.2` do PyPI (última estável em 27/11/2026).
  Versão nova: troque `RADICALE_VERSION` no `Dockerfile` e a tag `image` no `compose.yaml`.
- Dados: `~/Apps/radicale` (disco B, sem cifra) até o NVMe protegido chegar; depois mudam
  para a partição protegida. Dono `946:944` (grupo `media`).
- Escuta só em `127.0.0.1:5232` do NAS. O Caddy do NAS atende `radicale.<dominio>` (`login: authelia`).
- Login: Authelia da VPS, em `one_factor` (regra `radicale.` em `hosts/vps/host/authelia/configuration.yml`),
  aceitando Basic para o DAVx⁵ e para o Thunderbird (`HeaderAuthorization`; o `basic_challenge` da
  entrada no catálogo põe o desafio para o Thunderbird, que só manda credencial depois dele). O
  Radicale confia no `Remote-User` do Caddy (`[auth] type = http_remote_user`, que lê `Remote-User`;
  `http_x_remote_user` lê `X-Remote-User` e não serve); o Caddy copia o cabeçalho do forward_auth,
  então o cliente não forja o usuário, e a porta só existe no loopback do NAS.

## Subir / atualizar (no NAS)

```sh
docker compose -f /srv/redemoinho/services/radicale/compose.yaml up -d --build
```

## Configurar o DAVx⁵ (aparelho do <usuario>)

- Conta nova, tipo "Login com URL e usuário".
- URL base: `https://radicale.<dominio>/`
- Usuário: `<usuario>`
- Senha: a senha do Authelia (a mesma do login no portal).
- Marcar a agenda (CalDAV) e os contatos (CardDAV) e sincronizar; tarefas entram pela lista do Tasks.

## Configurar o Thunderbird (PC do <usuario>)

Pré-requisito: o PC está na tailnet e `radicale.<dominio>` resolve em `<IP-tailnet>` (o IP do
NAS na tailnet).

1. **Agenda**: botão direito na lista de agendas → **Novo Calendário** → **Na Rede**.
2. Usuário `<usuario>`, local `https://radicale.<dominio>/` e a senha do Authelia (a mesma do
   portal).
3. Marcar **Suporte offline** e clicar em **Procurar calendários**; escolher a agenda e concluir.
4. **Contatos**: o mesmo na lista de endereços (CardDAV, mesma URL e mesmo usuário).
5. **Tarefas**: os VTODO aparecem na aba **Tarefas** do Thunderbird. Os lembretes que ele mostra são
   locais, do próprio Thunderbird (o Radicale só guarda os dados).

Por que o `basic_challenge` existe (campo da entrada `radicale` no `hosts/desktop/services.yaml`): no
forward-auth o Authelia só devolve `WWW-Authenticate` para quem já manda `Authorization`; o DAVx⁵ manda
Basic de cara e funciona, mas o Thunderbird só manda credencial depois do desafio. O campo faz o Caddy
do NAS pôr `WWW-Authenticate: Basic realm="authelia"` na rota `radicale.` (só nela), antes do
`forward_auth`.

## Checagem

    docker compose -f /srv/redemoinho/services/radicale/compose.yaml config -q
    curl -s -o /dev/null -w '%{http_code}\n' https://radicale.<dominio>/   # sem credencial: 401 ou redirect
    curl -sD- -o /dev/null -X PROPFIND -H 'Accept: text/xml' https://radicale.<dominio>/ | grep -i www-authenticate

- Backup do NAS (): o tar do Radicale e o envio ao S3 são de `services/backup/` (unit `nas-backup`). Lista e estado: `docs/services/backup/README.md`.

## Variáveis no NAS ()

 Radicale: CalDAV/CardDAV; dados em `$APPS_ROOT/radicale`.

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/services/radicale/site.env`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/radicale/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/radicale/.env -f /srv/redemoinho/services/radicale/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
