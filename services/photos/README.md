# Photos (NAS)

Stack de fotos e vídeos do Fulano Exemplo, no NAS desde 27/11/2026 (antes no desktop). Definição em `docker-compose.yml` (Photos `v3.3.3`,
Postgres, Valkey e machine learning). Todos os dados (biblioteca, Postgres, Fotos e Vídeos) moram no HD de backup (LUKS), montado à mão no NAS em `/mnt/Backup`; nada do Photos fica no disco do NAS.

**Depois de cada boot do NAS:** `ssh -t nas sudo backup-mount` (pede a senha do LUKS, monta e sobe o stack). Para soltar o HD: `ssh -t nas sudo backup-mount --lock`.

Acesso: `https://photos.<dominio>` pelo **Caddy do NAS** (`services/caddy` + `desktop-nas.caddy`), que escuta
só no IP da tailnet (`192.0.2.10`). O Caddy fala com `127.0.0.1:2283` direto; a VPS não está no caminho
(o tráfego de serviço é ponto a ponto). Só do **IP de admin** (`admin-ips.caddy`). O nome `photos` cai no curinga `*` (NAS, `192.0.2.10`). Login pelo **OIDC do Authelia da VPS**
(client `photos`), não por `forward_auth`: o app de celular do Photos não passa por forward_auth. O 2FA vem
da policy do client (`admins_2fa`: `two_factor` e `group:admins`). O `tailscale serve` que publicava a porta
saiu ( e 6.ª rodada): não existe mais `serve --tcp` nesta cadeia.

## Peças

| Onde | O que |
|---|---|
| `docker-compose.yml` | Porta publicada só em `127.0.0.1:2283`; o Caddy do NAS faz o proxy. `mem_limit` 3g no server e no ML (o NAS tem 8 GB). Monta `~/.config/photos/photos.json` em `/run/photos/config.json` (ro) e põe `PHOTOS_CONFIG_FILE` nele. |
| `bin/backup-mount.sh` | No NAS como `/usr/local/sbin/backup-mount`: abre o LUKS do HD de backup, monta em `/mnt/Backup` e sobe o stack; `--lock` faz o inverso. Sem o HD os binds não existem e os containers não sobem. |
| `render-config.sh` | Roda no desktop (tem a chave da VPS) e o resultado vai ao NAS por `ssh nas 'cat > ~/.config/photos/photos.json'`. Gera `~/.config/photos/photos.json` (0600, pasta 0700) com o segredo do client OIDC lido da VPS por ssh em pipe. Idempotente. |
| `~/.config/photos/.env` (no NAS, 0600) | Variáveis do compose (banco, caminhos). Fora do repo (Biblioteca/Tecnologia/README.md). |
| `~/.config/photos/photos.json` | Config OAuth com o segredo em claro. Fora do repo, nunca versionado. |
| `../desktop/services.yaml` | Host `photos`, `exposure: admin`, `login: oidc`, porta 2283, `node: nas` (rota no Caddy do NAS). |
| `../vps/host/authelia/configuration.yml` | Client `photos` (digest), redirect URIs e policy `admins_2fa`. |

Valores da config OAuth gerada (`render-config.sh`): `enabled`, `issuerUrl` `https://auth.<dominio>`,
`clientId` `photos`, `clientSecret`, `scope` `openid profile email`, `buttonText` `Entrar com Authelia`,
`autoRegister` `false`, `autoLaunch` `false`, `mobileOverrideEnabled` `true`, `mobileRedirectUri`
`https://photos.<dominio>/api/oauth/mobile-redirect`, `tokenEndpointAuthMethod` `client_secret_post`.

## Fotos do celular

O app do celular sobe ao Photos; o **modelo de armazenamento** (`storageTemplate` no `photos.json`, gerado por
`render-config.sh`) move cada foto de `upload/` para `/data/library/<rótulo>/{{y}}-{{MM}}-{{dd}}T{{HH}}-{{mm}}-{{ss}}.<ext>`
(hora local, fuso do container). O `/data/library` do container é `/mnt/Backup/Media/Fotos/Celular` no HD, então as fotos
moram junto das outras, mas continuam do Photos (álbum e rosto ficam; apagar no Photos apaga o arquivo). O rótulo do
usuário é `Fulano Exemplo` e a biblioteca externa "HD Externo" exclui `**/Celular/**` (os dois na UI, ficam no banco); sem a
exclusão as fotos entrariam duplicadas. Foto antiga que ficar em `upload/`: Administração → Tarefas → "Storage Template
Migration" (27/11/2026: 29 movidas, contagem de assets igual, sem duplicata).

## Segredo do client (fluxo)

1. Na VPS, `bootstrap.sh gen` cria `/etc/infra/secrets/photos/oidc_client_secret` (em claro, 0400, só
   root) e o digest `/etc/infra/secrets/authelia/photos_oidc_client_secret_digest` (o Authelia lê o digest).
   Se o arquivo já existe, não é regenerado.
2. No desktop, `render-config.sh` lê o valor em claro com `ssh admin@<vps> sudo cat ...` e grava o JSON.
   O valor passa só por pipe: não entra em argv, variável de ambiente nem no repo.
3. Trocar o segredo: apague o arquivo na VPS, rode `gen` (gera outro e refaz o digest), `up` (reinicia o
   Authelia pelo manifesto) e `render-config.sh` no desktop, copie o JSON ao NAS e rode `sudo backup-mount` (ou `docker compose up -d`) lá.

## Subir (ordem)

1. `deploy.sh` (ou `bootstrap.sh gen` na VPS) com o Authelia já com o client `photos`.
2. No desktop: `services/photos/render-config.sh --dry-run` e depois `services/photos/render-config.sh`.
   O compose exige o `photos.json` (`create_host_path: false`): sem ele o `up` falha, de propósito.
3. `docker compose --env-file ~/.config/photos/.env -f services/photos/docker-compose.yml config -q` (confere).
4. `docker compose --env-file ~/.config/photos/.env -f services/photos/docker-compose.yml up -d`.
5. Entre em `https://photos.<dominio>` (do IP de admin), clique em `Entrar com Authelia` e faça o 2FA.

## Aviso: vínculo da conta pelo e-mail (ler antes do primeiro login)

O Photos liga o login OAuth à conta existente pelo **e-mail** (comportamento descrito no brief da
fatia; a doc consultada não confirma se o vínculo é por e-mail ou por `sub`, então trate como a
verificar no primeiro login). Por isso o e-mail da conta do Photos tem de ser igual ao e-mail do
usuário no Authelia:

- Hoje o `Fulano Exemplo` no Authelia tem o e-mail `fulano@example.org` (`users.yml`, segredo
  `vpn_authelia_users_yml`). A conta do Photos pode ter outro e-mail. **Confira** em Photos >
  Administração (usuários) antes de logar.
- Para alinhar, escolha uma das opções:
  - trocar o e-mail do `Fulano Exemplo` no Authelia pelo da conta do Photos (edite o `users.yml` pelo sops,
    `request-secret.sh` / `deploy.sh`, e reinicie o Authelia pelo `up`); ou
  - vincular à mão: entre no Photos com a senha atual e, em Configurações da conta > OAuth, vincule
    a identidade do Authelia.
- **Não ative `autoRegister`**: com ele, um login sem conta correspondente criaria uma conta nova e vazia
  (e o e-mail certo ficaria preso a ela).

## Não verificado (nesta fatia)

- Se `PHOTOS_CONFIG_FILE` torna todas as chaves `oauth` somente leitura na UI (a doc diz que desabilita a
  edição de outras propriedades; o alcance exato não foi confirmado).
- Se o container do Photos lê o `photos.json` com o usuário dele (modo 0600 no host): o `up` e o login real
  confirmam. Se não ler, ajuste o dono ou o modo, não o modo do repo.
- Se o vínculo OAuth é por e-mail ou por `sub` (ver aviso acima).
- Fluxo do app de celular (mobile-redirect): só testado no login real pelo app.
- Campos do Authelia 4.39.28 (client, policies, `token_endpoint_auth_method`) conferidos na doc da versão
  atual; `client_secret` como digest pbkdf2-sha512 é o mesmo formato já usado pelo client do Headscale.

## Validação feita (sem SSH, sem deploy)

- `render-config.sh`: `bash -n`, `--dry-run`, geração com ssh falso (0600, pasta 0700, idempotente,
  segredo fora de argv).
- `docker compose config` do compose com cópia que aponta o `env_file` para um arquivo vazio de teste
  (o hook de segredos não deixa criar `.env` no scratchpad): ok, `PHOTOS_CONFIG_FILE`, mount ro e
  `127.0.0.1:2283` conferidos.
