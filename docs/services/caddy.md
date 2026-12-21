# caddy (NAS, entrada única da rede)

Pela decisão arquitetural registrada em `decisions/data/*.jsonl`, o ponto único de entrada
da rede é o Caddy do NAS; a alternativa, quando o NAS não atende, cai na VPS; o desktop não roda Caddy.
Este doc descreve o container do Caddy do NAS. Ele escuta só no IP da tailnet do próprio nó, porque usa
`network_mode: host` e o Caddyfile do nó faz `bind` nesse IP (`desktop-nas.caddy`). Quem decide o nó de
cada host é o `node` do `ansible/files/desktop/services.yaml`.

- NAS: o nó dono. Atende os hosts do catálogo núcleo (`radicale.`, `vault.`, `languagetool.`,
  `adguard.`) e, com `--extra-catalog`, os hosts do extras (`calibre.`, `jellyfin.`...) e do
  catálogo da instância (`visualizer.`).
- `*.<dominio>` aponta para o NAS (`<IP-tailnet>`).
- `vpn.` e `auth.` são da VPS (o `auth.` só repassa, pela tailnet, ao Authelia do NAS em `<IP-tailnet>:9092`;
  arch-328); `apps.` é do NAS (página `apps`, atrás do Authelia); o `forward_auth` do Caddy do NAS vai ao
  Authelia local, no mesmo IP. `api.` é do NAS e o Caddy do NAS termina o mTLS de
  aparelho antes de falar com a API em loopback.

Esta pasta guarda só a imagem e o compose. A config não mora aqui:

- `~/.config/caddy/site/` (montada em `/etc/caddy`): `desktop-nas.caddy` e `admin-ips.caddy` (o único
  gate de IP; `files-ips.caddy` saiu). Gerados por `ansible/files/desktop/bin/caddy-sync.sh` a partir de
  `ansible/files/desktop/services.yaml` (render) e do `tailscale status` + grupos de `people.yaml` (gates).
  Não editar à mão.
- `~/.config/caddy/.env` (0600): `DNS_API_TOKEN`, o token DNS-01 do curinga. Gravado por
  `ansible/files/desktop/bin/caddy-env.sh` a partir do cofre sops (a chave é a
  `DNS_TOKEN_VAULT_KEY` da instância). Nunca no repo, nunca em argv.
- `~/.config/caddy/internal-auth.env` (0600, opcional): senhas internas que o Caddy injeta no serviço,
  como um token de serviço interno. O ntfy e o Syncthing saíram do Caddy no 401.
- `~/.config/caddy/site/creds/` (dentro do `site/`, então `/etc/caddy/creds/` no container, sem montagem
  a mais): as credenciais do `proxy_login` (ver abaixo). O `caddy-sync.sh` não apaga nem copia esta pasta;
  quem grava é o deploy do NAS. O Caddy lê cada arquivo a cada pedido (`{file.…}`), então trocar a senha
  não pede `caddy reload`.
- `~/.local/share/caddy` → `/data` (certificados).
- `~/.local/state/caddy` → `/var/log/caddy` (`access.log`, rotação pelo próprio Caddy). Leitura sem root:
  o compose roda o processo como `user: "0:1000"` (uid 0, grupo 1000) e o `output file` do `render.py`
  tem `mode 0640`; o arquivo sai `root:1000 0640`, e o usuário `admin` (gid 1000 no NAS) lê. A rotação herda
  o modo (testado: os `.gz` saem `0640 root:1000`). Arquivos antigos foram ajustados uma vez com
  `chown root:1000` e `chmod 0640`. Teste: `ssh nas 'tail -1 /home/admin/.local/state/caddy/access.log'`.
  Mudar `user:` exige recriar o container (não basta o `caddy reload`).
- `$CADDY_CONFIG` (padrão `desktop-nas.caddy`): o Caddyfile do nó dentro de `/etc/caddy`.
- Ponto de troca do TLS: `nas_caddy_tls` do role `nas`. `dns01` (padrão, produção) não
  escreve nada a mais no `/etc/redemoinho/caddy.env` e o Caddyfile emite o curinga por DNS-01. `static`
  existe só para o `redemoinho lab` (o role e o render exigem domínio `.test`): vira `CADDY_TLS=static`, o `render.py` tira o `acme_dns` e cada site
  serve `/etc/caddy/tls-server.crt` e `tls-server.key`, certificado da CA interna do lab.

## Login nas rotas do Authelia

Toda rota com `login` authelia sai num `route` (ordem literal; num `handle` o Caddy poria o
`request_header` depois do `forward_auth`) que começa tirando `Remote-User`, `Remote-Groups`,
`Remote-Name` e `Remote-Email` do cliente. Assim nada que venha antes do `forward_auth`
(`public_paths`, respostas fixas) nem depois dele vê um cabeçalho de identidade forjado: os
`Remote-*` que chegam ao app são só os que o Authelia devolveu. O `bypass_paths`, que não passa pelo
Authelia, tira os mesmos cabeçalhos no `reverse_proxy`.

`proxy_login` (catálogo, sec-206 item 3) é a credencial injetada quando o app só tem login próprio.
Admin é quem tem `admins` (ou o `admin_group` declarado) como item inteiro de `Remote-Groups`
(`header_regexp`, `^(.*,)?\s*admins\s*(,.*)?$`: `notadmins` não casa); o resto é guest.

- `json_body` (Jellyfin): `request_body { set … }` troca o corpo do POST de login. O admin recebe o
  conteúdo de `/etc/caddy/creds/<admin_file>`; o guest, o `guest_body` do catálogo. O `Authorization`
  do cliente (o `MediaBrowser …` do Jellyfin) segue intacto ao app. `fixed_responses` são respondidos
  pelo próprio Caddy antes do Authelia (no Jellyfin, o `/Users/Public` com um cartão sem senha), e
  `admin_only_paths` dão 403 a quem não é admin (as rotas de troca de senha).
- `form_body` (Prowlarr): o mesmo `request_body { set … }` no POST de `path` (`/login`), com o
  formulário urlencoded de `/etc/caddy/creds/<admin_file>` e `Content-Type`
  `application/x-www-form-urlencoded`, só para admin. Não há credencial de guest: o mesmo POST de quem
  não é admin recebe 403 (por isso só vale com `exposure admin`). São duas matchers complementares
  depois do `forward_auth`, como no `json_body`. A senha vai só do Caddy ao app; o navegador clica em
  Login com os campos vazios e recebe o cookie de sessão do app (sem `rememberMe`: cookie de sessão).
- `basic` (Calibre e os *arr, menos o Prowlarr): `header_up Authorization {file./etc/caddy/creds/<arquivo>}` no
  `reverse_proxy`, e o `Authorization` do cliente sai do `forward_auth` e é trocado no app. Com
  `guest_file` o admin e o guest recebem arquivos diferentes, e o `bypass_paths` recebe o do guest.

O `path` do Caddy casa sem diferenciar maiúsculas e depois de decodificar `%xx` e juntar barras, como
o Jellyfin roteia. Arquivo que falta vira valor vazio (o Caddy registra o erro no log): o login do
admin falha, não vira guest nem admin de outro jeito.

Conteúdo dos arquivos em `site/creds/`. O processo do Caddy é uid 0 sem `CAP_DAC_OVERRIDE`, com grupo
1000 (`user: "0:1000"`): ele lê pelo grupo, então a pasta fica 0750 e os arquivos 0640, com grupo 1000 e
nada para `other` (0600 do `admin` não seria lido). O Caddy tira o `\n` final.

| arquivo | conteúdo |
|---|---|
| `jellyfin-login-admin.json` | `{"Username":"admin","Pw":"<senha forte do admin>"}` |
| `calibre-basic`, `calibre-basic-guest` | `Basic <base64 de usuario:senha>` (admin e guest do Calibre) |
| `sonarr-basic`, `bazarr-basic` | `Basic <base64 de admin:senha>` |
| `prowlarr-login-admin.form` | `username=admin&password=<senha forte do admin>` (urlencoded, sem `\n`) |

## Imagem

`Dockerfile` (cópia de `ansible/files/vps/host/caddy/Dockerfile`, que continua na VPS): Caddy 2.11.9
com o módulo `caddy-dns` do provedor de DNS. Tag: `infra/caddy:2.11.9-dns01` (fixa, sem `latest`).

O provedor é valor da instância (arch-049), na seção `values` de `instance/redemoinho.yaml`. Sem valor, o
build, o compose, o `caddy-sync.sh` ou o deploy param dizendo qual chave falta:

| chave | o que é | exemplo |
|---|---|---|
| `DNS_PROVIDER` | nome do módulo em `github.com/caddy-dns/<nome>`; também é o nome no `acme_dns` | `exemplo` |
| `DNS_MODULE_VERSION` | versão exata do módulo | `v1.2.3` |
| `DNS_TOKEN_VAULT_KEY` | nome da chave do token no cofre (o nome, nunca o valor) | `dns01_token` |

O provedor precisa aceitar um token único (`acme_dns <provedor> <token>`). Trocar de provedor é mudar as
chaves, rodar o `caddy-env.sh` e o deploy do NAS e da VPS: o `up` refaz a imagem.

    docker compose --env-file ~/.config/caddy/site.env --env-file ~/.config/caddy/.env \
      -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml build

## Operação

Primeiro uso, subida e a ordem completa estão em `docs/ansible/files/nas.md`.
Resumo do dia a dia:

    docker compose --env-file ~/.config/caddy/site.env --env-file ~/.config/caddy/.env \
      -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml up -d      # sobe
    docker compose --env-file ~/.config/caddy/site.env --env-file ~/.config/caddy/.env \
      -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml logs -f    # logs
    systemctl --user status caddy-sync.timer                           # gates a cada 2 min

A rodada `caddy-sync.sh` valida com a imagem antes de trocar qualquer arquivo e só recarrega o
Caddy (`caddy reload`, sem reiniciar o container) quando algum arquivo mudou.

## Checagem sem subir nada

    python3 -I ~/Repos/redemoinho/tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint
    docker compose --env-file ~/.config/caddy/site.env --env-file ~/.config/caddy/.env \
      -f ~/Repos/redemoinho/services/nas/caddy/compose.yaml config -q
