# desktop: serviços, Caddy (legado), backup e alertas

O desktop é o nó `tag:homedesktop` (`<IP-tailnet>`) da tailnet. Pela decisão do arquiteto (`ARCH.md`), o
desktop não roda Caddy: a entrada da rede é o Caddy do NAS, e a alternativa cai na VPS. O Caddy deste
desktop (`caddy.service` e `caddy-sync.timer`) ainda existe só para a rota `opencode.` (servidor web do
OpenCode, seção "OpenCode remoto"); o dono dessa rota é pergunta aberta (item 393), e a seção "Caddy do
desktop" diz o estado. O NAS (`nas`, `tag:homenas`, `<IP-tailnet>`, LAN `<ip-nas-lan>`) atende
`streaming.`, `series-manager.`, `movie-manager.`, `indexer.`, `subtitles.`, `torrent-client.`, `books.`, `radicale.` (Radicale), `syncthing.` (Syncthing) `photos.` e `languagetool.` pelo próprio Caddy (`desktop-nas.caddy`,
`caddy-sync --node nas`); `map.`. O nó de cada host é o `node` do `services.yaml`.
A VPS (`<IP-tailnet>`, `hosts/vps/`) fica com `vpn.`, `auth.` e `apps.` (Headscale, Authelia e o
launcher). O tráfego de serviço não passa pela VPS: vai ponto a ponto entre o aparelho e o nó dono do host.

DNS (à mão, na Cloudflare, sem proxy): `*` A `<IP-tailnet>` (NAS); `opencode` A `<IP-tailnet>` (desktop);
`apps` A `<IP-tailnet>`; `vpn` e `auth` com o IP público da VPS (`<IP-publico-VPS>`).

Esta pasta é dona do que roda nesta máquina:

- `services.yaml`: o catálogo dos serviços do desktop (host, porta, login, exposure, label).
- `scripts/render.py`: gera o `desktop.caddy` a partir do catálogo (`--node NOME` gera o `desktop-NOME.caddy` só com os
  serviços desse nó), e faz o lint de portas.
- `scripts/gates.py`: calcula o gate de IP de admin (`admin-ips.caddy`) a partir da tailnet.
- `bin/caddy-env.sh`: grava `~/.config/caddy/.env` (0600) com o token da Cloudflare, lido do cofre.
- `bin/opencode-auth.sh`: grava `~/.config/caddy/internal-auth.env` (0600) com o `OPENCODE_AUTHZ` (Basic do
  servidor web do OpenCode), lido do `service.json` do OpenCode.
- `bin/caddy-sync.sh`: a rodada completa (render, gates, validação, instalação, reload). `--node NOME` escolhe o
  nó (padrão `desktop`); o nó `nas` grava `desktop-nas.caddy`, que o compose sobe com `CADDY_CONFIG=desktop-nas.caddy`.
- `bin/iommu-groups.sh`: lista os grupos IOMMU (`/sys/kernel/iommu_groups`) e os dispositivos de cada um, sem root,
  e avisa (saída 1) quando a VL805 não está sozinha no grupo; diagnóstico do passthrough.
- `etc/default/grub`: fonte versionada do `/etc/default/grub`, com `amd_iommu=on iommu=pt` e a VL805
  (`1106:3483`) no `vfio-pci`; não é aplicado sozinho (comando na seção "IOMMU e passthrough da VL805").
- `systemd/caddy-sync.{service,timer}`: roda o `caddy-sync.sh` a cada 2 min, no usuário. No desktop é legado
  (só o `opencode.`); no NAS o mesmo unit roda com `--node nas` (drop-in `hosts/nas/`), e esse uso fica.
- `systemd/caddy.service`: sobe o container do Caddy (`docker compose up -d` em `services/caddy/`), no usuário; o link
  em `~/.config/systemd/user/` aponta para cá (`systemctl --user link`).
- `bin/alerts-daemon.py` + `systemd/alerts-daemon.service`: daemon de alertas no usuário (ntfy do NAS e tópico de fora, em `notify-send`; seção abaixo).
- `systemd/backup-mount.service`: monta o HD de backup do NAS (`/mnt/Backup` lá) em `/mnt/Backup` aqui, por sshfs.
- `systemd/spotdl-meta.service`: o `download-spotdl.py --meta 500` de `instance/tools/music/`, que completa
  cada década do ranking de música até 500 faixas com áudio; sai com 0 na meta ou em 3 rodadas vazias.
- `torrents-mount` (sshfs dos downloads do NAS em `<montagem-da-midia>/Torrents`) e `torrent-client-tunnel` (túnel SSH
  `127.0.0.1:9091` até o RPC do Torrent-client do NAS, que o Torrent-remote usa) saíram daqui: são mídia e moram no repo de
  extras, em `extras/media/services/media/systemd/`. O ansible liga pela lista `desktop_services_user` da instância.
  O desktop não baixa torrent nenhum. As duas e a `backup-mount` param depois de 5 falhas em 10 min
  (`StartLimitBurst`): chave recusada não vira loop que enche o sshd do NAS. Para voltar:
  `systemctl --user reset-failed <unit>` e `start`.
- `deploy.yaml`: caminhos da home escritos como `~/` (a home de quem roda); o manifesto não fixa usuário.
- `systemd/opencode.service`: sobe o servidor do OpenCode no login se ele não estiver de pé; a
  `ExecCondition` só deixa rodar quando `opencode service status` falha, então nunca reinicia um servidor vivo.
- `bin/setup-gamer.sh`: mede o usuário `gamer`, a home do `user`, a biblioteca Steam compartilhada e as
  units; imprime o plano para a pessoa rodar com sudo (nunca eleva privilégio sozinho).
- `systemd/gamer-session.service`: unit de sistema do VT2, com `PAMName=login` e `User=gamer`, que roda o
  `gamer-session` (gamescope + Steam Big Picture).
- `systemd/sunshine.service`: unit de **usuário** do `gamer` (não habilitada), iniciada pelo `gamer-session`
  quando o gamescope sobe; o Sunshine deixa de rodar como `user`.
- `etc/sunshine/`: `sunshine.conf` e `apps.json` do gamer (só "Steam Big Picture", sem Desktop, sem shell).

O container do Caddy (compose, Dockerfile) é de `services/caddy/` (ver o README de lá). A VPS só
**lê** o `services.yaml` daqui (um sentido: `hosts/vps/scripts/render.py` gera a policy, os
grants, o `extra-records.json`, o `apps.json` e o `internal.caddy`). Nenhum script desta pasta importa nada de
`hosts/vps/`: o único contato é ler `hosts/vps/people.yaml` como dado (grupos e tags), e o
daemon de alertas não fala com a VPS (lê o ntfy do NAS e o tópico de fora; o backup, que fala por ssh, roda no NAS).

## IOMMU e passthrough da VL805

A VL805 é a controladora USB 3.0 PCIe de 4 portas: `06:00.0`, ID PCI `1106:3483` (`lspci -nn`). O
`etc/default/grub` desta pasta é a fonte versionada do `/etc/default/grub` da máquina: kernel AMD
(`amd_iommu=on`, `iommu=pt`) e a VL805 no `vfio-pci`, sem `intel_iommu` nem o
`vfio-pci.ids=8086:a2af` (resíduo Intel). Aplicar (a sessão não reinicia nem mexe no GRUB real):

    sudo cp -a /etc/default/grub /etc/default/grub.bak.91 && sudo install -m 0644 ~/Repos/redemoinho/hosts/desktop/etc/default/grub /etc/default/grub && sudo grub-mkconfig -o /boot/grub/grub.cfg

**Não aplicar antes de resolver o isolamento.** Com `vfio-pci.ids=1106:3483`, o `vfio-pci` prende a
VL805 no boot e o host perde as 4 portas USB dela; se o grupo IOMMU não for só dela, a VM também não
abre o grupo. O comando fica registrado para quando a topologia permitir.

Diagnóstico, com `iommu=pt` já ativo: 25 grupos IOMMU. A VL805 (`06:00.0`) está no
**grupo 15 com 10 dispositivos**, não sozinha: `02:00.0`, `02:00.1`, `02:00.2`, `03:00.0`, `03:04.0`,
`03:08.0`, `03:09.0`, `05:00.0`, `06:00.0` e `07:00.0`. O `bin/iommu-groups.sh` lista os grupos e sai
1 quando a VL805 não está sozinha. O que pode resolver: ACS no BIOS (se a placa expuser), outro slot,
ou `pcie_acs_override` (risco de segurança; decisão do arquiteto). Nada disso entrou nesta fatia.

Validar depois do boot: `dmesg | grep -i iommu`, `lspci -nnk -s 06:00.0` (driver `vfio-pci`), `ls
/sys/kernel/iommu_groups/*/devices`, `hosts/desktop/bin/iommu-groups.sh` e, na VM, `lsusb` com um
pendrive na VL805.

**Anotar em `~/Documents/Biblioteca/Tecnologia/Desktop.md`** (pasta de leitura para a sessão): a VL805 é
`1106:3483`, ocupa `06:00.0` e ficou no grupo IOMMU 15 com 10 dispositivos; o
passthrough não está pronto sem isolamento.

## Caddy do desktop

**Legado, em saída.** Pela decisão do arquiteto (`ARCH.md`) o desktop não roda Caddy. Este Caddy serve hoje
só `opencode.`, e o estado de ligado ou desligado diverge entre os docs (aqui e em `docs/glossario.md`); não
foi verificado no host. Nada foi desligado nem apagado: o dono novo da rota `opencode.` é a pergunta do
item 393. Enquanto isso, o texto abaixo descreve como ele funciona.

Arquivos de `~/.config/caddy/` (fora do repo):

| arquivo | conteúdo | quem grava |
|---|---|---|
| `.env` (0600) | `CLOUDFLARE_API_TOKEN=...` (DNS-01 do curinga) | `bin/caddy-env.sh` |
| `internal-auth.env` (0600) | `OPENCODE_AUTHZ=Basic ...` (Basic do servidor do OpenCode) | `bin/opencode-auth.sh` |
| `site/desktop.caddy` | config do Caddy (montada em `/etc/caddy`) | `bin/caddy-sync.sh` (via `render.py`) |
| `site/admin-ips.caddy` | `remote_ip` dos nós do grupo `admins` | `bin/caddy-sync.sh` (via `gates.py`) |

Books (NAS) não tem gate de IP: a porta é a tailnet e a ACL (grupo `guest` ou
`admins`, em `hosts/vps/`) decide quem chega. O gate de admin segue a regra: nó com tag pertence à
tag (`tag:homedesktop` → `admins`, em `people.yaml`); nó sem tag pertence ao usuário. Sem nó no grupo,
o gate vale `192.0.2.1` e fecha. Só IPs válidos entram no arquivo.

Login: `login` ausente = `authelia`, o padrão do catálogo: a rota usa o `forward_auth` do Authelia da
VPS (`<IP-tailnet>:9091`). A exceção ao padrão é explícita no `services.yaml` e diz o motivo no `note`:
Photos (`login: oidc`) faz o login OIDC direto no Authelia, sem `forward_auth` (o app de celular não
atravessa `forward_auth`); Vaultwarden faz login no próprio app (`login: app`);
LanguageTool não tem login (`login: none`, este atrás do gate de IP admin). Books (`books.`,
`exposure: guest`, sem `login` no catálogo) tem regra `one_factor` no Authelia para `group:admins` e
`group:guest` (um login só, sem `--enable-auth` no Books). Streaming (`streaming.`, `exposure: guest`,
sem `login` no catálogo) também tem regra `one_factor` para admins e guest, com o SSO do plugin Remote
Auth para o admin; ver "Streaming: SSO pelo Authelia". Radicale (`radicale.`, sem `login` no catálogo)
tem regra `one_factor` própria no Authelia, só para `group:admins`, e o forward-auth aceita Basic
(HeaderAuthorization) para o DAVx⁵; as demais rotas admin seguem `two_factor`.

`auth_strip_headers` (opcional, lista de cabeçalhos HTTP, só com `login` authelia): o render põe
`header_up -<cabeçalho>` dentro do `forward_auth` desse serviço, e só nele; o `reverse_proxy` ao app
segue com o cabeçalho. Motivo (item 395): o Authelia 4.39 trata `Authorization` como credencial e
responde 401 `text/plain` com `WWW-Authenticate` em vez de usar o cookie de sessão. O hub do Beszel
(`metrics.`) manda o token dele nesse cabeçalho nas chamadas `/api`; sem o campo, o `forward_auth` repassa
o cabeçalho e o Authelia recusa essas chamadas (no access log do Caddy do NAS, 401 só nas com
`Authorization`; as sem ele dão 200). Com o campo, o Authelia só vê o cookie, e o hub continua recebendo o
`Authorization` pelo `reverse_proxy`. Hoje só `metrics` declara o campo. Bloco gerado do `metrics`:

    forward_auth 192.0.2.6:9091 {
        uri /api/authz/forward-auth
        copy_headers Remote-User Remote-Groups Remote-Name Remote-Email
        header_up -Authorization
    }
    reverse_proxy 127.0.0.1:8090

`header_up` dentro de `forward_auth` é aceito pela doc do Caddy (o `forward_auth` aceita os
subdiretivos do `reverse_proxy`; o exemplo oficial usa `header_up`); a versão exata em que passou a valer
não está na doc. Validação com `caddy validate` não foi feita nesta fatia (sem imagem local e sem acesso
ao docker). Confirmar no NAS com `diag5_401_origem` (sem 401 nas chamadas `/api` do hub).

Primeiro uso (já feito, registrado aqui para refazer numa máquina nova):

    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml build          # 1. imagem infra/caddy:2.11.9-cf0.2.4
    bash ~/Repos/redemoinho/hosts/desktop/bin/caddy-env.sh                      # 2. grava ~/.config/caddy/.env (0600)
    mkdir -p ~/.local/state/caddy ~/.local/share/caddy ~/.config/caddy/site
    systemctl --user link ~/Repos/redemoinho/hosts/desktop/systemd/caddy-sync.service \
      ~/Repos/redemoinho/hosts/desktop/systemd/caddy-sync.timer
    systemctl --user enable --now caddy-sync.timer                         # 3. timer: gates a cada 2 min
    systemctl --user start caddy-sync.service                              # 3b. primeira rodada já (gera desktop.caddy)
    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml up -d          # 4. sobe o Caddy

Sem a imagem (passo 1), a rodada do `caddy-sync.sh` falha na validação e não troca nada. Sem o
`desktop.caddy` no `site/` (passo 3b), o Caddy não sobe.

Validação do Caddy (sem subir nada; é o que o `caddy-sync.sh` faz antes de trocar a config):

    docker run --rm -e CLOUDFLARE_API_TOKEN=validar -v <pasta>:/etc/caddy:ro infra/caddy:2.11.9-cf0.2.4 \
      caddy validate --config /etc/caddy/desktop.caddy --adapter caddyfile

O `desktop.caddy` é gerado com `python3 -I hosts/desktop/scripts/render.py "$(mktemp -d)"`.

## Streaming: SSO pelo Authelia

O Streaming roda no NAS (`redemoinho-media/services/streaming/`), mas a rota `streaming.<dominio>` é
gerada daqui (`desktop-nas.caddy`, nó `nas`). O catálogo saiu de `login: app` para o padrão do Authelia:

- `streaming.<dominio>` passa pelo Caddy do NAS, com `forward_auth` `one_factor` para `group:admins` e
  `group:guest`, e chega ao Streaming.
- Guest: depois do Authelia, cai na página normal do Streaming e entra no acesso anônimo/`visitante`
  (sem conta por pessoa; o limite de 10 Mbit/s do `visitante` vale). O `Remote-User`/`Remote-Groups`
  vão juntos na requisição, mas o plugin só age no endpoint de SSO.
- Admin: abre `https://streaming.<dominio>/sso/RemoteAuth/Login` (atalho ou botão de SSO do Streaming) e
  o plugin Remote Auth lê `Remote-User`/`Remote-Groups` e loga na conta `<usuario>`, sem a senha do
  Streaming. O endpoint só responde quando a requisição passa pelo Caddy, que injeta o segredo.
- LAN (`http://<ip-nas-lan>:8096`, TV e apps): fora do Caddy, sem `forward_auth`, o login é o normal
  do Streaming. O endpoint de SSO na LAN responde 401 (falta o segredo do Caddy).

### Pré-requisitos (fora deste repo)

No Streaming (dados em `~/Apps/streaming/etc/streaming/`, no NAS):

1. Instalar o plugin **Remote Auth** (repositório
   `https://raw.githubusercontent.com/BlackDark/streaming-plugin-remoteauth/main/manifest.json` em
   Dashboard > Plugins > Repositórios) e reiniciar o container.
2. Em Dashboard > Plugins > Remote Auth:
   - **Username Header**: `Remote-User`; **Groups Header**: `Remote-Groups`; **Groups Delimiter**: `,`.
   - **Secret Header Name**: `X-Remote-Auth-Secret`; **Secret Header Value**: o valor de
     `~nas/.config/caddy/site/streaming-sso-secret` (abaixo).
   - **Admin Group**: `admins`; **Role Mapping**: `admins` com admin e todas as bibliotecas;
     **Default Role** vazio (guest que chamar o endpoint leva 403); **Auto-create Users** desligado
     (a conta `<usuario>` já existe; guest não ganha conta no Streaming).
   - **Allow password login** ligado (híbrido): a LAN continua no login normal e o Infuse segue
     funcionando. A senha do `<usuario>` no Streaming não é usada no dia a dia; deixe uma aleatória
     (ou desconhecida) na conta.
   - A conta Streaming tem de existir e se chamar exatamente `<usuario>` (o header é case-sensitive).
3. Opcional: em Dashboard > Branding, um botão para `/sso/RemoteAuth/Login`, para o admin não
   decorar a URL.
4. Manter um admin local de emergência (conta com senha no cofre), fora do SSO.

### Segredo do plugin (no NAS, nunca no repo)

O arquivo `~nas/.config/caddy/site/streaming-sso-secret` (0600) é montado no Caddy do NAS como
`/etc/caddy/streaming-sso-secret` (o `site/` já é montado em `/etc/caddy`). O catálogo só referencia o
caminho: o `render.py` gera `header_up X-Remote-Auth-Secret {file./etc/caddy/streaming-sso-secret}` e
o `desktop-nas.caddy` não contém o valor. Gerar uma vez, sem imprimir e sem quebra de linha:

    ssh nas 'umask 077; mkdir -p ~/.config/caddy/site; test -s ~/.config/caddy/site/streaming-sso-secret || printf %s "$(openssl rand -hex 32)" > ~/.config/caddy/site/streaming-sso-secret; chmod 600 ~/.config/caddy/site/streaming-sso-secret'

Para colar o mesmo valor no plugin (aparece só no terminal do <usuario>, não no repo):

    ssh nas 'cat ~/.config/caddy/site/streaming-sso-secret'

O arquivo é lido a cada requisição, então não é preciso recriar o container. Trocar o valor exige
atualizar o plugin e o arquivo juntos.

### Ordem de aplicação

1. Segredo no NAS (o Caddy lê o arquivo a cada requisição).
2. Plugin e conta `<usuario>` no Streaming (passos acima), com o segredo colado no plugin. Até aqui nada
   muda no acesso.
3. Authelia na VPS (`hosts/vps/scripts/deploy.sh`): só acrescenta a regra `one_factor` para
   `streaming.`; como o Caddy do NAS ainda não manda `streaming.` para o `forward_auth`, nada muda no
   acesso.
4. Catálogo/Caddy no NAS: `python3 hosts/nas/deploy.py --apply` no desktop e
   `ssh nas 'systemctl --user start caddy-sync.service'` (ou esperar o timer). A partir daqui o guest
   entra pela regra `one_factor`.
5. Verificação.

Não inverta 3 e 4: se o Caddy passar a mandar `streaming.` para o Authelia antes da regra, o curinga
`two_factor` (só `group:admins`) barra o guest. Se o catálogo for aplicado antes do plugin,
`streaming.<dominio>` não cai: o Authelia pede o login (`one_factor`) e o Streaming mostra o login
normal; só o SSO do admin fica indisponível até o plugin entrar. O guest continua entrando como
`visitante`. O contrário (plugin antes do catálogo) também é seguro: o plugin só age no endpoint, que
ainda não recebe o segredo do Caddy e responde 401.

### Verificação

    curl -sS -o /dev/null -w '%{http_code}\n' http://<ip-nas-lan>:8096/sso/RemoteAuth/Login   # 401: sem o segredo do Caddy
    curl -sS -o /dev/null -w '%{http_code}\n' https://streaming.<dominio>/sso/RemoteAuth/Login    # 302 para auth.; logado, 200
    docker logs streaming                                                                          # sem erro do plugin

No navegador: como `carla` (guest), `https://streaming.<dominio>` cai no `visitante`; como `<usuario>`
(admin), o endpoint de SSO entra na conta `<usuario>` sem senha do Streaming; na LAN, o `8096` segue no
login normal.

O `Remote-User`/`Remote-Groups` só existem na requisição Caddy -> Streaming (o `copy_headers` do
`forward_auth`); o segredo só no `header_up` do `reverse_proxy`. Nenhum dos dois é copiado para a
resposta ao navegador, e o `desktop-nas.caddy` gerado não contém o valor do segredo.

## OpenCode remoto

O servidor web do OpenCode (`opencode serve`, que escuta só `127.0.0.1:49374`) é publicado em
`opencode.<dominio>` pelo Caddy do desktop: login pelo Authelia (forward_auth `two_factor`, regra
curinga da VPS), gate de IP admin (`admin-ips.caddy`) e o Basic do próprio servidor injetado pelo Caddy.

Fluxo:

    bash ~/Repos/redemoinho/hosts/desktop/bin/opencode-auth.sh              # 1. grava OPENCODE_AUTHZ em ~/.config/caddy/internal-auth.env (0600)
    docker compose -f ~/Repos/redemoinho/services/caddy/compose.yaml up -d   # 2. recria o container para ler o env_file
    opencode pair --url https://opencode.<dominio>                    # 3. pareia o cliente

O script lê a senha de `~/.local/state/opencode/service.json` (0600, campo `password`) e monta
`Basic base64("opencode:" + senha)`; nunca imprime o valor. A senha vive só nesse `service.json` do OpenCode
(não duplicar no cofre). Se ela mudar, rode o script de novo e recrie o container; trocar a senha derruba as
sessões web.

Depois de reiniciar a máquina, a unit `systemd/opencode.service` sobe o servidor sozinha, sem abrir uma sessão:
ligar uma vez com `systemctl --user link ~/Repos/redemoinho/hosts/desktop/systemd/opencode.service` +
`systemctl --user enable opencode.service`. A senha continua no `service.json` do OpenCode e o
`internal-auth.env` do Caddy não muda, a não ser que a senha mude, aí rode o `bin/opencode-auth.sh` de novo.

## Backup da VPS: saiu do desktop

O backup diário da VPS roda no **NAS** (`services/backup/bin/backup-vps.sh`, na unit
`nas-backup`, com cópia no HD de backup e no B2). Os arquivos `bin/backup-vps*` e os units
`vps-backup.{service,timer}` saíram deste repo; nada mais agenda o backup pelo desktop. Para a
descrição, a restauração e o ensaio, ver `docs/services/backup.md`, seção "Backup da VPS".

## Daemon de alertas

`bin/alerts-daemon.py` (Python stdlib; unit `--user` `alerts-daemon.service`, `Restart=always`) faz no desktop o que o
APK antigo fazia no A17 (`apps/alertas/`, fora do build), com as mesmas regras:

- Fontes: o NAS, por `ssh nas`, que roda `curl -sN` no loopback do ntfy com o token **só de leitura** de `alerts*`
  (usuário `desktop`; `~nas/.config/ntfy/desktop.token`, 0600; o token é lido e usado dentro do NAS, nunca passa por
  argv ou log daqui; criado como o `alerts-heartbeat`, ver `docs/services/ntfy.md`). E o tópico de fora, em
  `https://ntfy.sh`, com o tópico lido de `~/.config/alerts-app/public-topic` (fora do repo).
- Heartbeat (`alerts-heartbeat`, só do NAS) nunca vira notificação; alimenta o vigia.
- Duplicata: pelo `sequence_id` (ou título e texto), em 10 min; vale entre as duas fontes.
- Vigia: sem heartbeat do NAS há 15 min (inclui ssh fora do ar), "NAS sem sinal" uma vez; na volta, "NAS voltou a
  responder". No start há 15 min de carência. Prioridade 4 ou mais vira urgente.
- Reconecta com espera de 5 s a 60 s.

Instalar (usuário, sem root):

    systemctl --user link ~/Repos/redemoinho/hosts/desktop/systemd/alerts-daemon.service
    systemctl --user enable --now alerts-daemon.service

Ver: `systemctl --user status alerts-daemon.service` e `journalctl --user -u alerts-daemon.service`.

Os checks do antigo `vps-monitor` (health, certificado, nó homedesktop, disco da VPS) saíram com o script; viram
monitores do Uptime Kuma (`services/uptime-kuma/`).

## Syncthing do desktop

Par do Syncthing do NAS (`docs/services/syncthing.md`, que tem a configuração e a regra do `.stignore`).

- Pacote `syncthing` 2.1.7 do Manjaro (`pacman`, instalado com `pkexec`). Serviço de **usuário**, o
  unit que o pacote traz: `systemctl --user enable --now syncthing.service`. Sem unit no repo (é o do pacote).
- Estado e config: `~/.local/state/syncthing/` (chave de API no `config.xml`, fora do repo).
- GUI em `127.0.0.1:8384` (padrão do Syncthing, só loopback).
- Protocolo em `tcp://<IP-tailnet>:22000` (só tailnet), sem descoberta global nem relay. Nó NAS:
  `tcp://<IP-tailnet>:22000`, ID `3Q6AC34-27STJ2Z-7X5REZQ-6X5OUVQ-X6QFG4J-JYAZJAV-3NXLCVO-RWYNOQA`.
- Pasta `biblioteca`: `~/Documents/Biblioteca` (send & receive, compartilhada com o NAS). `.stignore` na raiz (cópia
  de `services/syncthing/stignore`, que não sincroniza): sem filtro, a pasta inteira.
- Se a unit cair ao subir antes da tailnet (o `<IP-tailnet>` ainda não existe), `systemctl --user restart syncthing`.

## Deploy do desktop (Ansible)

O desktop também roda pelo `redemoinho deploy`, com um comando só. O playbook fica na instância
(`<instância>/hosts/desktop/ansible/`), conecta `local` e pede a senha do sudo uma vez (`-K`).

```sh
redemoinho deploy desktop                    # aplica (sem pacotes)
redemoinho deploy desktop --check            # só mostra o que mudaria (--check --diff)
redemoinho deploy desktop --tags <X>         # só um assunto (ex.: sway, zshrc, units)
```

Tags: `dotfiles` (com `link`, `zshrc`, `untrack_zshrc` e uma por assunto: `sway`, `waybar`, `yazi`,
`rofi`, `ghostty`, `nvim`, `micro`, `gtk`, `shell`, `session`), `env`, `files`, `nftables`, `units`,
`alerts`, `stacks` e `theme`. Segredo nunca entra no playbook: o `.env` do Beszel é só o caminho
`~/.config/beszel/.env`. A lista do que é aplicado está em [`../deploy.md`](deploy.md).

Pacotes (`desktop_packages`, tag `packages`) rodam no deploy inteiro quando a instância lista o role; a tag
só estreita. Para ver o que falta sem instalar:

```sh
redemoinho deploy desktop --check --tags packages   # mostra o que falta
redemoinho deploy desktop --tags packages           # instala os faltantes
```

A lista curada é `dotfiles/pkg/arch-base.txt`; a completa é `pkglist.txt` da instância mais os packages
do `deploy.yaml`. O opt-in é a instância listar o role, não a tag.

## Lint e testes

    python3 -I hosts/desktop/scripts/render.py --lint          # toda porta publicada em services/* e hosts/* está no catálogo
    pytest hosts/desktop/scripts/tests                          # venv de scratch; pytest não vem no sistema

Os testes cobrem o catálogo, o `desktop.caddy`, o lint, os grupos e IPs dos gates, a instalação
atômica, os scripts `bin/` do Caddy, o daemon de alertas (relógio e notify injetados, sem rede).
 tem testes próprios: as units e a config do Sunshine são lidas (usuário `gamer`, VT2,
PAM, só o Steam na lista) e o `bin/setup-gamer.sh` roda com `getent`, `id`, `systemctl` e `sudo` de
stub no PATH, sem criar usuário nem tocar em `/etc`.
O backup da VPS tem os seus testes em `services/backup/tests/`.

O lint ignora `hosts/vps` (VPS). Os demais compose e `.service` são lidos.

## Bind só em loopback (serviço não é exposto por si só)

Toda porta publicada de um serviço do desktop fica em `127.0.0.1` (ou só no IP da tailnet, pelo
Caddy). A LAN não vê nada disso, salvo as exceções abaixo.

| serviço | onde está o bind | estado |
|---|---|---|
| Photos `2283` | `redemoinho-media/services/photos/docker-compose.yml`: `127.0.0.1:2283:2283` | em loopback; o Caddy do desktop faz o proxy direto |
| Series-manager `8989`, Movie-manager `7878`, Indexer `9696`, Subtitles `6767`, Torrent-client RPC `9091` | `redemoinho-media/services/media/compose.yaml`, **no NAS** (no desktop o stack de mídia está desligado) | em `127.0.0.1` |
| Books `8080` | `redemoinho-media/services/books/compose.yaml`, **no NAS** (no desktop a unit nativa está desligada) | em `127.0.0.1` |
| Radicale `5232` | `services/radicale/compose.yaml`, **no NAS** | em `127.0.0.1` do NAS |
| LanguageTool `8081` | `services/languagetool/compose.yaml`, **no NAS** (saiu do desktop) | em `127.0.0.1` do NAS; o Caddy do NAS atende `languagetool.` |
| **Streaming `8096`** (NAS, não mais o desktop) | `redemoinho-media/services/streaming/compose.yaml` (NAS) | **`0.0.0.0:8096` (decisão do <usuario>)**, ver abaixo |
| Torrent-client P2P | `redemoinho-media/services/media/compose.yaml` (NAS): **sem porta publicada**; o Torrent-client usa a rede do `vpn-client` (Surfshark) | todo o tráfego sai pela VPN, nada abre no roteador |
| **Sunshine** `47984`, `47989`, `47990`, `48010` (TCP); `47998-48000`, `48002`, `48010` (UDP) | sessão do `gamer` (gamescope no VT2), escuta em `0.0.0.0` | **única exceção de entrada do nftables**: só da LAN (`enp7s0`, `<rede-lan>`); o processo roda como `gamer`, não como `user`; ver "Firewall do desktop" |
| KDE Connect `1716`, `sdb` da TV `26097`/`26099`, Steam `27036` | nativos no desktop, escutam em `0.0.0.0` | **fechados pelo nftables** na LAN (KDE Connect não usado, só fechado, não desinstalado) |

## Firewall do desktop

`/etc/nftables.conf` espelhado em `hosts/desktop/etc/nftables.conf`. Tabela própria `inet desktop`, sem
`flush ruleset` (o Docker põe as regras dele em `ip filter`/`ip nat`, que ficam intactas). Unit `nftables`
do Arch habilitada; o `ExecStop` da unit do Arch não apaga nada, então não há drop-in.

- `input`: `policy drop`. Liberados: `ct state invalid` (drop), `established,related`, `lo`, ICMP/ICMPv6, `tailscale0`
  inteira (Caddy em `<IP-tailnet>:80/443`, Syncthing em `<IP-tailnet>:22000`), DHCP/DHCPv6 de `enp7s0` (sem isso o
  boot perde o IP, porque o nftables carrega antes da rede) e o Sunshine da LAN.
- Sem chain `forward`: o Docker filtra o encaminhamento nas tabelas dele. Uma chain `drop` aqui derrubaria os
  containers (drop é final).
- Containers que falam com serviços do host pelo gateway da bridge (`docker0`/`br-*`) **são bloqueados** na
  `input` (diferente do NAS, que libera `br-*`). Hoje o único container de serviço do desktop é o `caddy`
  (voltou com o `opencode.`).
- Nomes por `iifname`, não `iif`: `tailscale0` pode não existir no boot quando o arquivo carrega.
- `waydroid0`: DHCP/DNS do dnsmasq do Waydroid (UDP 53/67, TCP 53) liberados na `input`, porque o `accept` da tabela `inet lxc` é outra chain no mesmo hook e não salva do `policy drop`.
- Waydroid: `waydroid.cfg` com `binder = anbox-binder` (idem `vnd` e `hw`), `auto_adb = True` e `persist.waydroid.suspend = false` em `[properties]`; depois `waydroid upgrade --offline`.
- Aplicar pelo Ansible: `redemoinho deploy desktop --tags firewall --check` (só mostra) e depois sem `--check`.
  Roda no deploy inteiro só se a instância lista o role. O role `desktop_firewall` valida com `nft -c` antes de trocar, arma o reversor
  de 120 s, carrega as regras e espera a confirmação local: em outro terminal, `touch` no arquivo
  `~/.local/state/redemoinho/firewall-confirmar`, em até 60 s. Sem a confirmação, o reversor restaura a tabela
  anterior e nada é gravado para o boot. Como não há conexão ssh para testar, a confirmação é a pessoa que dá.
  O valor da LAN (`desktop_firewall_lan_net`) é da instância e vira `define lan_net` em `/etc/nftables-lan.nft`.
- Aplicar à mão (sem Ansible, só em emergência): `pkexec` com `nft -c -f` antes; `nft -f /etc/nftables.conf`;
  `systemctl enable nftables`. A unit é `oneshot` sem `RemainAfterExit`, então `systemctl is-active` mostra
  `inactive (dead)` mesmo com as regras carregadas: conferir com `nft list table inet desktop`.
- **UDP 41641 de entrada liberado** em `enp7s0` (IPv4 e IPv6), para o WireGuard do Tailscale (decisão da sessão,
  mesmo padrão do NAS).
- **Pendência em aberto:** o NAS (`<IP-tailnet>`) ainda não alcança `<IP-tailnet>` (ping, 443 e 22000 sem resposta),
  mesmo com UDP 41641 liberado. Os pacotes WireGuard do NAS chegam à `enp7s0` e nenhum ICMP do NAS aparece no
  `tailscale0`. Suspeita: política de ACL da tailnet, aplicada pelo próprio `tailscaled` depois do nftables (não
  confirmado; checar a ACL no painel do Tailscale para `tagged-devices` → desktop). desktop → NAS segue ok.
- Desfazer: `pkexec sh -c 'nft delete table inet desktop; systemctl disable nftables'`. Backup do estado antes do
   em `/var/backups/desktop-119/` (`nftables.conf.antes`, `ruleset.antes.txt`).

**Streaming em `0.0.0.0:8096`, agora no NAS.** O Streaming roda no NAS (`redemoinho-media/services/streaming/`),
e não mais no desktop. Ele escuta na LAN de propósito, por causa da TV. Decisão: ele
fecha o bind no próprio Streaming (Painel > Rede > endereços de bind), sem regra de nftables nova. Até lá, a
LAN alcança o 8096 do NAS diretamente, contornando o Caddy e a ACL da VPS.

**Torrent-client P2P.** Deixou de ser exceção pública: o Torrent-client roda na rede do `vpn-client`
(`network_mode: service:vpn-client`) e a porta 51413 não é mais publicada nem aberta no roteador. O Surfshark não
tem port forwarding, então chegam menos peers; em troca nada de P2P entra pela rede de casa.

## Moonlight isolado: gamer em gamescope

O Moonlight deixa de servir a sessão do `user` e passa a servir só a sessão do
usuário `gamer`: Steam Big Picture dentro do gamescope, num VT próprio, com o
Sunshine rodando como `gamer`. O objetivo é que um defeito no Sunshine (ou no
jogo) caia como `gamer`, sem leitura da home do `user` e sem comando na sessão
do Sway.

Como fica:

- `gamer` é um usuário próprio, nos grupos `video`, `render` e `games`; não entra
  em `wheel`, `docker`, `libvirt` nem `disk`. A home do `user` fica sem
  permissão para outros (hoje `0700`; `0750` também serve).
- A biblioteca Steam fica em `/srv/games/steam-library`, fora das duas homes, no
  grupo `games` com setgid (`2775`), compartilhada entre `user` e `gamer`.
- `gamer-session.service` (unit de sistema) toma o VT2 com `PAMName=login`
  (`Conflicts=getty@tty2.service`) e roda `/usr/local/bin/gamer-session`, cuja
  fonte é `dotfiles/home/.local/bin/gamer-session`. O wrapper sobe
  `gamescope --backend drm --steam -- steam -gamepadui`, espera o socket
  Wayland, exporta `WAYLAND_DISPLAY` para o `systemd --user` e inicia
  `sunshine.service`.
- `sunshine.service` é uma unit de **usuário** do `gamer` (a do pacote,
  `app-dev.lizardbyte.app.Sunshine.service`, fica mascarada). Ela roda
  `/usr/bin/sunshine` com `XDG_CURRENT_DESKTOP=gamescope`; a captura é KMS no VT
  ativo, e a lista de apps tem uma entrada só, "Steam Big Picture".
- A troca para o VT do jogo é manual (Ctrl+Alt+F2), decisão da pessoa. O Sway fica no VT1; o VT2 não tem Sway, então Alt+Tab não tem para
  onde escapar: ele fica preso ao Steam/gamescope.

### Instalar

Pacotes que já estão na máquina e o desenho assume: `gamescope`, `steam` e
`sunshine-bin` (binário, fora do repositório oficial do Arch; traz a regra udev
do `/dev/uinput`). A instalação de pacote não é feita pela sessão de IA.

O `bin/setup-gamer.sh` só mede e imprime; ele não chama sudo, não cria usuário e
não escreve em disco. Rodar de novo mostra apenas o que falta.

    bash ~/Repos/redemoinho/hosts/desktop/bin/setup-gamer.sh          # 1. vê o plano
    bash ~/Repos/redemoinho/hosts/desktop/bin/setup-gamer.sh --check  # 2. sai 1 enquanto faltar algo

Rode os comandos do plano na ordem. Eles criam o `gamer` (sem senha: a sessão
PAM é aberta pelo systemd, não por um login no getty), a pasta da biblioteca, a
config e as units, e habilitam `gamer-session.service`. Se quiser um login de
console para o gamer, rode `sudo passwd gamer` depois.

O script compara unit e wrapper com o repo: mudou um deles, ele volta no plano.
Depois de instalar a mudança com a sessão ativa, `sudo systemctl restart
gamer-session.service`. A config do Sunshine (`apps.json`, `sunshine.conf`) é
instalada só na primeira vez; depois dela, quem manda é a home do gamer (o painel
web edita). A sessão sobe no boot; para economizar GPU, `sudo systemctl disable
gamer-session.service` e `sudo systemctl start gamer-session.service` quando for
jogar. Depois:

1. Entre no VT2 (Ctrl+Alt+F2). O `gamescope` sobe com o Steam Big Picture.
2. Na primeira vez, o Sunshine pede a senha do painel web em
   `https://127.0.0.1:47990` (acessível também pela LAN, coberto pela regra do
   nftables). O pareamento do Moonlight é feito no mesmo painel. Credencial e
   pareamento ficam em `~gamer/.config/sunshine/`, nunca no repo.
3. Se o `user` tinha o Sunshine no usuário dele, desligue a unit antiga:
   `systemctl --user disable --now app-dev.lizardbyte.app.Sunshine.service`.

### Biblioteca Steam compartilhada

Sem baixar de novo: a pasta `steamapps` sai da home do `user` para a pasta
compartilhada, e o `user` continua chegando nela por um link. Como root, uma
vez (ajuste o caminho se o Steam do `user` estiver em outro lugar):

    sudo install -d -m 2775 -o user -g games /srv/games/steam-library
    sudo rsync -aH --info=progress2 ~/.local/share/Steam/steamapps/ /srv/games/steam-library/steamapps/
    sudo chown -R user:games /srv/games/steam-library/steamapps
    sudo chmod -R g+rwX /srv/games/steam-library/steamapps
    sudo find /srv/games/steam-library/steamapps -type d -exec chmod g+s {} +

Com o Steam do `user` fechado, troque a pasta por um link (a biblioteca não
sai do lugar):

    mv ~/.local/share/Steam/steamapps ~/.local/share/Steam/steamapps.antes-103
    ln -s /srv/games/steam-library/steamapps ~/.local/share/Steam/steamapps

No Steam do `gamer`, em Configurações > Armazenamento, adicione
`/srv/games/steam-library` como unidade. O login é com a mesma conta Steam do
`user` (é o que faz a biblioteca valer sem baixar de novo); o primeiro login é
feito no VT2. `compatdata` e `shadercache` também são compartilhados (ficam
dentro de `steamapps`); o `chmod -R g+rwX` cobre o que o Steam criar com máscara
022. Não rode os dois Steam ao mesmo tempo: a conta é a mesma e a config se cruza.

### Validar

    ls -ld ~                         # drwx------ ou drwxr-x---: outros sem acesso
    sudo -u gamer ls ~               # Permission denied
    id gamer                                   # video, render, games; sem wheel/docker
    loginctl list-sessions                     # sessão do gamer no tty2
    sudo -u gamer XDG_RUNTIME_DIR=/run/user/$(id -u gamer) systemctl --user status sunshine
    journalctl -u gamer-session -b          # se o VT2 cair para o texto

Do Moonlight: a lista mostra só "Steam Big Picture"; conectar e abrir o Steam.
No VT2: `echo $XDG_CURRENT_DESKTOP` responde `gamescope`, `swaymsg` falha (não há
Sway naquele VT) e Alt+Tab não traz janela do desktop. Áudio: `wpctl status` e
`pactl info` na sessão do gamer; `/dev/uinput` e `/dev/uhid` devem ter ACL do
`gamer` enquanto o VT2 está ativo (`getfacl /dev/uinput /dev/uhid`), sem precisar
do grupo `input` (o grupo
`input` deixaria o gamer ler o teclado físico do `user`). Sem o grupo `input`,
teclado e mouse físicos não chegam ao gamescope; o controle remoto chega pelo
`uinput` do Sunshine, que é o alvo deste item. Para jogar localmente com
teclado/mouse, a escolha é adicionar o gamer ao grupo `input` e aceitar a leitura
do teclado do `user` enquanto o gamer estiver logado.

### Limites conhecidos

- **KMS captura o VT ativo.** Troque para o VT2 antes de conectar do Moonlight.
  Enquanto o VT1 (Sway) estiver ativo, o KMS pode mostrar o Sway; o cliente
  pareado é o seu, mas o fluxo combinado é: Ctrl+Alt+F2, depois conectar.
- O Steam mantém navegador e loja dentro da sessão (limite já registrado).
- Duas instâncias de PipeWire (a do `user` e a do `gamer`) podem disputar a
  placa de som. Se a sessão do gamer ficar sem áudio, confira `wpctl status` e,
  como teste de máquina, pare o PipeWire do `user` enquanto o VT2 estiver ativo.
- O Sunshine continua escutando nas mesmas portas, e a única entrada para ele
  continua sendo a regra da LAN no nftables; nada é exposto fora da LAN.

### Desfazer

    sudo systemctl disable --now gamer-session.service
    sudo rm /etc/systemd/system/gamer-session.service /usr/local/bin/gamer-session
    sudo rm -r /home/gamer/.config/systemd/user/sunshine.service \
      /home/gamer/.config/systemd/user/app-dev.lizardbyte.app.Sunshine.service \
      /home/gamer/.config/sunshine
    sudo systemctl daemon-reload
    sudo userdel gamer

`userdel` sem `-r` preserva `/home/gamer` (Steam, pareamento); a biblioteca em
`/srv/games/steam-library` fica inteira. Para voltar o Steam do `user` à pasta
antiga, troque o link `steamapps` por `steamapps.antes-103`.

## Agente do Beszel

`beszel/compose.yaml`: agente `henrygd/beszel-agent:0.21.2` (tag exata), o mesmo do NAS, só agente (o hub é o do
NAS, `services/beszel/`). Escuta em `<IP-tailnet>:45876` (`LISTEN`, só a tailnet). Uid `1000:1000`, sem grupo docker:
os containers vêm do `docker-socket-proxy` (`127.0.0.1:2375`, só leitura, `POST=0`, socket `:ro` só no proxy). Rede do host. A chave pública do hub fica em `~/.config/beszel/.env` (0600,
fora do repo), lida com `--env-file`. Ela sai de `ssh nas sudo -n ssh-keygen -y -f ~/Apps/beszel/id_ed25519`
e nunca é impressa.

Dono no Ansible: role `desktop_stack` (tag `desktop_stack`; só roda se a instância lista o role). Roda como o usuário da sessão, sem `become`:
confere que o `.env` e o compose existem (só a existência, nunca o conteúdo) e sobe com `docker compose --env-file
... -f ... up -d`. Precisa que o usuário tenha acesso ao socket do Docker (grupo `docker`). A instância escolhe o
stack em `desktop_stack_selected`; lista vazia falha de propósito. Subir:

    cd ~/Repos/redemoinho/ansible
    ansible-playbook -i <instância>/hosts/desktop/ansible/inventory playbooks/site.yml --tags desktop_stack --check
    ansible-playbook -i <instância>/hosts/desktop/ansible/inventory playbooks/site.yml --tags desktop_stack

À mão, o equivalente é `docker compose -f ~/Repos/redemoinho/hosts/desktop/beszel/compose.yaml --env-file
~/.config/beszel/.env up -d`.

O hub alcança este agente pelo grant `tag:homenas` -> `tag:homedesktop:45876` (`hosts/vps/scripts/render.py`).
Enquanto a policy com esse grant não for deployada na VPS, o hub mostra o desktop como `down`.

## Deploy do desktop por Ansible

O desktop (papel `desktop`, conexão `local`, sem ssh) é aplicado pelo mesmo `ansible/playbooks/site.yml`
da VPS, com os roles `desktop_*` (opt-in: a instância lista as features em
`instance/hosts/desktop/ansible/inventory/host_vars/desktop/features.yml`). Nada roda sozinho e a sessão
não executa nada privilegiado: as tarefas com root são o `pacman -S` (tag `packages`) e as do firewall (tag
`firewall`; só roda se a instância lista o role).

| tag | role | o que faz |
|---|---|---|
| `packages` | `desktop_packages` | lê `instance/dotfiles/pkg/pkglist.txt`, descobre o que falta (`pacman -T`) e instala só isso (`-S --needed`, root); a lista AUR só avisa |
| `dotfiles` | `desktop_dotfiles` | `dotfiles/bin/link-configs.sh` inteiro (público + instância; a instância vence) |
| `zshrc` | `desktop_dotfiles` | só `.zshrc` (o real, em `instance/dotfiles/home/`) e `.zprofile` |
| `ui` | `desktop_dotfiles` | Sway, Waybar, dunst, GTK, Rofi e i3blocks (prefixo sem arquivo é ignorado) |
| `theme` | `desktop_theme` | `redemoinho theme`, só quando `brand/tokens.json` mudou (carimbo em `~/.local/state/redemoinho/`) |
| `services` | `desktop_services` | link das units de `hosts/desktop/systemd/` em `~/.config/systemd/user` e `enable`/`start` (`systemd --user`) |
| `firewall` | `desktop_firewall` | nftables com reversor de 120 s e confirmação local (ver "Firewall do desktop"); só se a instância lista o role, root por tarefa |
| `login` | `desktop_login` | greetd + ReGreet (no `cage`), PAM do greetd com `pam_gnome_keyring` (destrava o keyring pela senha do login), sessão `redemoinho-sway`; confere pacotes e o tema gerado, troca o login do próximo boot (`enable`, sem `start`) e confere que ficou habilitado; não precisa do `gamer`; só se a instância lista o role, root por tarefa |
| `system` | `desktop_system` | units de sistema (`gamer-session`), `/etc/default/grub` (só grava; o `grub-mkconfig` é aviso), o wrapper `gamer-session` e as configs do Sunshine na home do `gamer` (o usuário precisa existir); só se a instância lista o role, root por tarefa |
| `secrets` | `desktop_secrets` | cofre sops+age em arquivo 0600 no `$HOME`, `no_log` |
| `desktop_stack` | `desktop_stack` | sobe os stacks de `desktop_stack_selected` (hoje o Beszel) como o usuário, sem root; só se a instância lista o role |

```sh
cd ~/Repos/redemoinho/ansible
INV=../instance/hosts/desktop/ansible/inventory
ansible-playbook -i $INV playbooks/site.yml --check --diff               # simula tudo, sem sudo
ansible-playbook -i $INV playbooks/site.yml --tags zshrc                 # só o shell
ansible-playbook -i $INV playbooks/site.yml --tags dotfiles,ui,theme     # dotfiles e tema
ansible-playbook -i $INV playbooks/site.yml --tags packages -K           # pacotes (pede a senha do sudo)
```

Conflito (arquivo da pessoa no lugar do link) falha de propósito: o role nunca usa `--force`; resolva
com `dotfiles/bin/link-configs.sh --force`. O `deploy.yaml` do desktop segue para as units de sistema e
o Caddy até o Ansible cobrir isso (ver lacunas em `docs/ansible/ansible.md`).

## O que o `deploy.yaml` declara

Cada entrada de `hosts/desktop/deploy.yaml` tem dono no Ansible (o role que aplica) ou fica marcada como
fora do playbook, de propósito. O teste `ansible/tests/test_desktop.py` (`ManifestOwnership`) reprova entrada
sem dono e obriga a linha do "fora" aqui. O `deploy.yaml` segue sendo lido pelo motor antigo até o item 327.

| entrada | dono | nota |
|---|---|---|
| units `caddy.service`, `caddy-sync.service`, `caddy-sync.timer`, `alerts-daemon.service`, `backup-mount.service`, `spotdl-meta.service`, `opencode.service` | `desktop_services` | link em `~/.config/systemd/user`; o que liga é a lista da instância (`desktop_services_user`), hoje só o `caddy-sync.timer` |
| unit `gamer-session.service` | `desktop_system` (tag `system`) | cópia em `/etc/systemd/system`, `enable` sem `start` |
| unit `sunshine.service` (do usuário gamer) | `desktop_system` | cópia na home do gamer, desligada |
| arquivo `nftables` | `desktop_firewall` (tag `firewall`) | ver "Firewall do desktop" |
| arquivo `grub` | `desktop_system` | só grava `/etc/default/grub`; o `grub-mkconfig` fica como aviso para a pessoa |
| arquivo `gamer-session-wrapper` | `desktop_system` | `/usr/local/bin/gamer-session` |
| arquivos `sunshine-conf` e `sunshine-apps` | `desktop_system` | configs na home do gamer; o playbook só confere que o usuário existe |
| pacotes `docker`, `openssh`, `tailscale`, `sshfs`, `fuse3`, `python`, `syncthing`, `gamescope` | `desktop_packages` | o role lê a pkglist da instância: ela precisa trazer os oito (conferir antes de aplicar) |
| repo `core` | fora do playbook, de propósito | o checkout é a fonte; quem atualiza é o git da pessoa |
| stack `caddy` | fora do playbook, de propósito | o `caddy.service` é dono do compose; o stack fica só declarado no manifesto |
| pacote `steam` | fora do playbook, de propósito | app que a pessoa instala por conta própria (a visão deixa Steam e Flatpak de fora) |
| pacote `sunshine-bin` (opcional) | fora do playbook, de propósito | pacote do AUR; a pessoa instala e o playbook só avisa |
| stack `beszel` | `desktop_stack` (tag `desktop_stack`; só se a instância lista o role) | sobe `hosts/desktop/beszel/compose.yaml` como o usuário, sem root; o `.env` fica em `~/.config/beszel/.env` (só a existência é conferida). Não usa o role `stacks`, que é da VPS e roda como root |

Perguntas abertas (o item 336 segue aberto até elas):

1. **Usuário `gamer`:** a suposição do item era o playbook criar o usuário. O `setup-gamer.sh` e o HARNESS dizem
   que criar usuário é decisão da pessoa; por isso o role só confere e falha com a mensagem. Decidir.
2. **Pacotes:** conferir que a pkglist da instância traz os oito pacotes acima.
