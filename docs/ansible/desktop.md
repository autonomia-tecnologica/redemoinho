# desktop: serviços, backup e alertas

O desktop é o nó `tag:homedesktop` (`<IP-tailnet>`) da tailnet. Pela decisão do arquiteto (`docs/architecture.md`),
o desktop não roda Caddy: a entrada da rede é o Caddy do NAS, e a alternativa cai na VPS. O NAS (`nas`, `tag:homenas`, `<IP-tailnet>`, LAN `<ip-nas-lan>`) atende
`radicale.` (Radicale), `syncthing.` (Syncthing), `vault.` (Vaultwarden), `languagetool.`, `lute.` e `adguard.` pelo próprio Caddy (`desktop-nas.caddy`,
`caddy-sync --node nas`). O `map.` saiu: o mapa vira tela do Redemoinho. Os hosts de mídia vêm do catálogo extra (`extras/media/services.yaml`) pelo mesmo
render, com `--extra-catalog`. O nó de cada host é o `node` do `services.yaml`.
A VPS (`<IP-tailnet>`, `ansible/files/border-server/`) fica com `vpn.`, `auth.` e `apps.` (Headscale, Authelia e o
launcher). O tráfego de serviço não passa pela VPS: vai ponto a ponto entre o aparelho e o nó dono do host.

DNS (à mão, no provedor, sem proxy): `*` A `<IP-tailnet>` (NAS); `apps` A `<IP-tailnet>`;
`vpn` e `auth` com o IP público da VPS (`<IP-publico-VPS>`).

Esta pasta é dona do que roda nesta máquina:

O login padrão é `admin` e o hostname real é `desktop` (o valor mora no `host_vars` da instância; o
role `admin_user` migra a conta antiga do host_vars e grava o hostname/Tailscale, ver
[`deploy.md`](deploy.md)). Os caminhos da home são escritos como `~/`; a definição não fixa usuário.

- `services.yaml`: o catálogo dos serviços do desktop (host, porta, login, exposure, label).
- `tools/desktop/redemoinho-cli/deploy/desktop/render.py`: gera o Caddyfile do nó a partir do catálogo (`--node nas` gera `desktop-nas.caddy` só
  com os serviços desse nó), e faz o lint de portas.
- `tools/desktop/redemoinho-cli/deploy/desktop/gates.py`: calcula o gate de IP de admin (`admin-ips.caddy`) a partir da tailnet.
- `bin/caddy-env.sh`: grava `~/.config/caddy/.env` (0600) com o token do provedor de DNS, lido do cofre.
- `bin/caddy-sync.sh`: a rodada completa (render, gates, validação, instalação, reload). `--node NOME` escolhe o
  nó (padrão `desktop`); o nó `nas` grava `desktop-nas.caddy`, que o compose sobe com `CADDY_CONFIG=desktop-nas.caddy`.
- `bin/iommu-groups.sh`: lista os grupos IOMMU (`/sys/kernel/iommu_groups`) e os dispositivos de cada um, sem root,
  e avisa (saída 1) quando a VL805 não está sozinha no grupo; diagnóstico do passthrough.
- `etc/default/grub`: fonte versionada do `/etc/default/grub`, com `amd_iommu=on iommu=pt` e a VL805
  (`1106:3483`) no `vfio-pci`; não é aplicado sozinho (comando na seção "IOMMU e passthrough da VL805").
- `systemd/caddy-sync.{service,timer}`: roda o `caddy-sync.sh` a cada 2 min, no usuário. O unit é instalado no
  NAS com `--node nas` (drop-in `ansible/files/local-server/`); o desktop não o usa.
- `bin/alerts-daemon.py` + `systemd/alerts-daemon.service`: daemon de alertas no usuário (central do Redemoinho por mTLS e
  tópico de fora, em `notify-send`, sem SSH; seção abaixo).
- `systemd/agent-heartbeat.{service,timer}`: agente de monitoramento do desktop; a cada 5 min publica heartbeat na
  central (`apps/redemoinho/agent/agent.py`, seção "Daemon de alertas").
- `systemd/backup-mount.service`: monta o HD de backup do NAS (`/mnt/Backup` lá) em `/mnt/Backup` aqui, por sshfs.
- `systemd/spotdl-meta.service`: o `download-spotdl.py --meta 500` de `instance/tools/music/`, que completa
  cada década do ranking de música até 500 faixas com áudio; sai com 0 na meta ou em 3 rodadas vazias.
- units de mídia (montagem/túnel do cliente de torrents) saíram daqui: moram no repo extras, em
  `extras/media/services/media/systemd/`. O ansible liga pela lista `trusted_device_services_user` da instância.
  O desktop não baixa torrent nenhum. Junto com a `backup-mount`, param depois de 5 falhas em 10 min
  (`StartLimitBurst`): chave recusada não vira loop que enche o sshd do NAS. Para voltar:
  `systemctl --user reset-failed <unit>` e `start`.
- `deploy.yaml`: caminhos da home escritos como `~/` (a home de quem roda); o manifesto não fixa usuário.
- `bin/setup-gamer.sh`: mede o usuário `gamer`, a home do `user`, a biblioteca Steam compartilhada e as
  units; imprime o plano para a pessoa rodar com sudo (nunca eleva privilégio sozinho).
- `systemd/gamer-session.service`: unit de sistema do VT2, com `PAMName=login` e `User=gamer`, que roda o
  `gamer-session` (gamescope + Steam Big Picture).
- `systemd/sunshine.service`: unit de **usuário** do `gamer` (não habilitada), iniciada pelo `gamer-session`
  quando o gamescope sobe; o Sunshine deixa de rodar como `user`.
- `etc/sunshine/`: `sunshine.conf` e `apps.json` do gamer (só "Steam Big Picture", sem Desktop, sem shell).

O container do Caddy (compose, Dockerfile) é de `services/local-server/caddy/` e roda no NAS (ver o README de lá). A VPS só
**lê** o `services.yaml` daqui (um sentido: `tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py` gera a policy, os
grants, o `config.yaml` e o `extra-records.json`; o `apps.json` vai para o NAS). Nenhum script desta pasta importa nada de
`ansible/files/border-server/`: o único contato é ler `ansible/files/border-server/people.yaml` como dado (grupos e tags), e o
daemon de alertas não fala com a VPS (lê a central do Redemoinho no NAS e o tópico de fora; o backup, que fala por SSH, roda no NAS).

## IOMMU e passthrough da VL805

A VL805 é a controladora USB 3.0 PCIe de 4 portas: `06:00.0`, ID PCI `1106:3483` (`lspci -nn`). O
`etc/default/grub` desta pasta é a fonte versionada do `/etc/default/grub` da máquina: kernel AMD
(`amd_iommu=on`, `iommu=pt`) e a VL805 no `vfio-pci`, sem `intel_iommu` nem o
`vfio-pci.ids=8086:a2af` (resíduo Intel). Aplicar (a sessão não reinicia nem mexe no GRUB real):

    sudo cp -a /etc/default/grub /etc/default/grub.bak.91 && sudo install -m 0644 ~/Repos/redemoinho/ansible/files/trusted-device/etc/default/grub /etc/default/grub && sudo grub-mkconfig -o /boot/grub/grub.cfg

**Não aplicar antes de resolver o isolamento.** Com `vfio-pci.ids=1106:3483`, o `vfio-pci` prende a
VL805 no boot e o host perde as 4 portas USB dela; se o grupo IOMMU não for só dela, a VM também não
abre o grupo. O comando fica registrado para quando a topologia permitir.

Diagnóstico, com `iommu=pt` já ativo: 25 grupos IOMMU. A VL805 (`06:00.0`) está no
**grupo 15 com 10 dispositivos**, não sozinha: `02:00.0`, `02:00.1`, `02:00.2`, `03:00.0`, `03:04.0`,
`03:08.0`, `03:09.0`, `05:00.0`, `06:00.0` e `07:00.0`. O `bin/iommu-groups.sh` lista os grupos e sai
1 quando a VL805 não está sozinha. O que pode resolver: ACS no BIOS (se a placa expuser), outro slot,
ou `pcie_acs_override` (risco de segurança; decisão do arquiteto). Nada disso entrou nesta fatia.

Validar depois do boot: `dmesg | grep -i iommu`, `lspci -nnk -s 06:00.0` (driver `vfio-pci`), `ls
/sys/kernel/iommu_groups/*/devices`, `ansible/files/trusted-device/bin/iommu-groups.sh` e, na VM, `lsusb` com um
pendrive na VL805.

**Anotar em `~/Documents/Biblioteca/Tecnologia/Desktop.md`** (pasta de leitura para a sessão): a VL805 é
`1106:3483`, ocupa `06:00.0` e ficou no grupo IOMMU 15 com 10 dispositivos; o
passthrough não está pronto sem isolamento.

## Caddy do NAS (tooling desta pasta)

Pela decisão do arquiteto (`docs/architecture.md`) o desktop não roda Caddy: o Caddy roda no NAS, e o
tooling que gera e instala a config dele mora em `ansible/files/trusted-device/`. O texto abaixo descreve esse tooling.

Arquivos de `~/.config/caddy/` (fora do repo):

| arquivo | conteúdo | quem grava |
|---|---|---|
| `.env` (0600) | `DNS_API_TOKEN=...` (DNS-01 do curinga) | `bin/caddy-env.sh` |
| `site/desktop-nas.caddy` | config do Caddy (montada em `/etc/caddy`) | `bin/caddy-sync.sh` (via `deploy/desktop/render.py`) |
| `site/admin-ips.caddy` | `remote_ip` dos nós do grupo `admins` | `bin/caddy-sync.sh` (via `deploy/desktop/gates.py`) |

Serviço guest não tem gate de IP: a porta é a tailnet e a ACL (grupo `guest` ou
`admins`, em `ansible/files/border-server/`) decide quem chega. O gate de admin segue a regra: nó com tag pertence à
tag (`tag:homedesktop` → `admins`, em `people.yaml`); nó sem tag pertence ao usuário. Sem nó no grupo,
o gate vale `192.0.2.1` e fecha. Só IPs válidos entram no arquivo.

Login: `login` ausente = `authelia`, o padrão do catálogo: a rota usa o `forward_auth` do Authelia do
NAS (`<IP-tailnet-NAS>:9092`, o `authelia.upstream`; arch-328). A exceção ao padrão é explícita no `services.yaml` e diz o motivo no `note`:
serviço `oidc` faz o login direto no Authelia, sem `forward_auth`; Vaultwarden faz login no próprio app
(`login: app`); LanguageTool não tem login (`login: none`, atrás do gate de IP admin). Serviço guest com
login authelia tem regra `one_factor` própria no Authelia (admins e guest). Radicale (`radicale.`, sem
`login` no catálogo) tem regra `one_factor` própria no Authelia, só para `group:admins`, e o forward-auth
aceita Basic (HeaderAuthorization) para o DAVx⁵; as demais rotas admin seguem o curinga `one_factor` de `group:admins` (sem 2FA, sec-207). As regras
nominais de mídia ficam no fragmento do extras (`extras/media/authelia/access_control.yml`).

`auth_strip_headers` (opcional, lista de cabeçalhos HTTP, só com `login` authelia): o render põe
`header_up -<cabeçalho>` dentro do `forward_auth` desse serviço, e só nele; o `reverse_proxy` ao app
segue com o cabeçalho. Motivo (item 395): o Authelia 4.39 trata `Authorization` como credencial e
responde 401 `text/plain` com `WWW-Authenticate` em vez de usar o cookie de sessão. O hub do Beszel
(`metrics.`) manda o token dele nesse cabeçalho nas chamadas `/api`; sem o campo, o `forward_auth` repassa
o cabeçalho e o Authelia recusa essas chamadas (no access log do Caddy do NAS, 401 só nas com
`Authorization`; as sem ele dão 200). Com o campo, o Authelia só vê o cookie, e o hub continua recebendo o
`Authorization` pelo `reverse_proxy`. No catálogo núcleo nenhum serviço declara o campo; o Jellyfin do
extras declara. Forma do bloco gerado (dentro do `route` que tira os `Remote-*` do cliente; ver
`docs/services/caddy.md`):

    route {
        request_header -Remote-User
        request_header -Remote-Groups
        request_header -Remote-Name
        request_header -Remote-Email
        forward_auth 192.0.2.5:9092 {
            uri /api/authz/forward-auth
            copy_headers Remote-User Remote-Groups Remote-Name Remote-Email
            header_up -Authorization
        }
        reverse_proxy 127.0.0.1:8090
    }

`header_up` dentro de `forward_auth` passa no `caddy validate` da imagem do NAS (Caddy 2.11.9).
`proxy_login` (credencial injetada pelo Caddy, sec-206) está no cabeçalho do `services.yaml` e em
`docs/services/caddy.md`.

Primeiro uso (já feito, registrado aqui para refazer numa máquina nova):

    bash ~/Repos/redemoinho/ansible/files/trusted-device/bin/caddy-env.sh                      # 1. grava ~/.config/caddy/.env (0600)
    docker compose --env-file ~/.config/caddy/site.env --env-file ~/.config/caddy/.env \
      -f ~/Repos/redemoinho/services/local-server/caddy/compose.yaml build          # 2. imagem infra/caddy:2.11.9-dns01
    mkdir -p ~/.local/state/caddy ~/.local/share/caddy ~/.config/caddy/site
    systemctl --user link ~/Repos/redemoinho/ansible/files/trusted-device/systemd/caddy-sync.service \
      ~/Repos/redemoinho/ansible/files/trusted-device/systemd/caddy-sync.timer
    systemctl --user enable --now caddy-sync.timer                         # 3. timer: gates a cada 2 min
    systemctl --user start caddy-sync.service                              # 3b. primeira rodada já (gera desktop-nas.caddy)
    docker compose --env-file ~/.config/caddy/site.env --env-file ~/.config/caddy/.env \
      -f ~/Repos/redemoinho/services/local-server/caddy/compose.yaml up -d          # 4. sobe o Caddy

O `site.env` (provedor e versão do módulo) é gravado pelo role `local_server`. Sem a imagem (passo 2), a
rodada do `caddy-sync.sh` falha na validação e não troca nada. Sem o `desktop-nas.caddy` no `site/` (passo 3b), o Caddy não sobe.

Validação do Caddy (sem subir nada; é o que o `caddy-sync.sh` faz antes de trocar a config):

    docker run --rm -e DNS_PROVIDER=<provedor> -e DNS_API_TOKEN=validar -v <pasta>:/etc/caddy:ro infra/caddy:2.11.9-dns01 \
      caddy validate --config /etc/caddy/desktop-nas.caddy --adapter caddyfile

O `desktop-nas.caddy` é gerado com `python3 -I tools/desktop/redemoinho-cli/deploy/desktop/render.py "$(mktemp -d)" --node nas`.

## Serviços de mídia

Serviços de mídia moram em `redemoinho-extras`, em `extras/media/`: stack, units, docs e testes.
O núcleo não cita aplicação de mídia; o catálogo extra (`extras/media/services.yaml`) entra no
render do Caddy com `--extra-catalog`, e o SSO do servidor de mídia está em
`extras/media/docs/media-sso.md`.

## Backup da VPS: saiu do desktop

O backup diário da VPS roda no **NAS** (`services/local-server/backup/bin/backup-vps.sh`, na unit
`nas-backup`, com cópia no HD de backup e no B2). Os arquivos `bin/backup-vps*` e os units
`vps-backup.{service,timer}` saíram deste repo; nada mais agenda o backup pelo desktop. Para a
descrição, a restauração e o ensaio, ver `docs/services/backup.md`, seção "Backup da VPS".

## Daemon de alertas

Monitoramento nunca depende de SSH (`sec-094`): nenhum daemon desta seção chama o cliente SSH nem usa chave SSH, e o
freio `tests/test_ssh_usage.py` reprova se voltar a usar. O desenho tem três peças:

- **Agente** (`apps/redemoinho/agent/agent.py`, unit `agent-heartbeat.{service,timer}`): a cada 5 min publica heartbeat e
  um estado curto (uptime, carga, uso do disco raiz e units com falha) em `POST /api/heartbeat` da API do Redemoinho, com
  certificado próprio (CN `redemoinho-agent-desktop`). NAS e VPS rodam o mesmo agente (units em
  `ansible/files/local-server/systemd/` e `ansible/files/border-server/cloud-init/units/`).
- **Central** (API do Redemoinho no NAS, `docs/ansible/vps/host/api.md`): guarda o último heartbeat de cada máquina e,
  sem heartbeat há 15 min de uma máquina declarada, publica "Agente <máquina> sem sinal" no ntfy da casa; na volta,
  "Agente <máquina> voltou". O aviso volta ao histórico da central, que o celular e este daemon leem.
- **Daemon** (`bin/alerts-daemon.py`, Python stdlib, unit `--user` `alerts-daemon.service`, `Restart=always`): lê a
  central a cada 60 s (`GET /api/alerts`, mTLS, certificado de aparelho só leitura) e o tópico de fora em
  `https://ntfy.sh` (tópico em `~/.config/alerts-app/public-topic`), e mostra em `notify-send`.

Regras do daemon:

- Alerta novo da central (id ainda não visto) notifica uma vez; severidade `critical` vira urgente. Na primeira
  leitura só notifica o que começou nos últimos 15 min, para o histórico não inundar a tela.
- Do tópico de fora, duplicata pelo `sequence_id` (ou título e texto) em 10 min aparece uma vez; prioridade 4 ou
  mais vira urgente. É por ele que chega a queda do próprio NAS (`watch-nas` da VPS) e da VPS (`watch-vps` do NAS).
- Vigia da fonte (`sec-097`): "sem heartbeat" é alerta da central sobre uma máquina; "fonte indisponível" é o daemon
  sem conseguir ler a central. Credencial recusada (401/403), TLS recusado ou configuração ausente avisam na hora,
  uma vez, como "Central de alertas: fonte indisponível", e nunca como máquina fora do ar. Central sem resposta, ou
  respondendo sem ler o ntfy (`bus: stale`), avisa uma vez depois de 15 min. Na volta, "Central de alertas voltou",
  só se a falha foi avisada.

Configuração (fora do repo, no usuário):

| arquivo | conteúdo |
|---|---|
| `~/.config/alerts-daemon/url` | `https://api.<dominio>` |
| `~/.config/alerts-daemon/client.pem`, `client.key` (0600) | certificado de aparelho do desktop (CN `desktop-alertas`), só leitura |
| `~/.config/redemoinho-agent/url` | `https://api.<dominio>` |
| `~/.config/redemoinho-agent/agent.pem`, `agent.key` (0600) | certificado de agente (CN `redemoinho-agent-desktop`) |

Os dois certificados saem da CA do Redemoinho no desktop, com a chave gerada aqui (o comando está em
`docs/services/ntfy.md`, seção "Agentes e vigia central"). O token antigo `desktop` do ntfy não é mais usado: revogue
(`ntfy user del desktop`) depois de o daemon novo estar no ar.

Instalar (usuário, sem root):

    systemctl --user link ~/Repos/redemoinho/ansible/files/trusted-device/systemd/alerts-daemon.service
    systemctl --user link ~/Repos/redemoinho/ansible/files/trusted-device/systemd/agent-heartbeat.service
    systemctl --user link ~/Repos/redemoinho/ansible/files/trusted-device/systemd/agent-heartbeat.timer
    systemctl --user enable --now alerts-daemon.service agent-heartbeat.timer

Ver: `systemctl --user status alerts-daemon.service`, `journalctl --user -u alerts-daemon.service` e
`python3 ~/Repos/redemoinho/apps/redemoinho/agent/agent.py --dry-run` (mostra o estado, não envia).

Os checks do antigo `vps-monitor` (health, certificado, nó homedesktop, disco da VPS) saíram com o script; viram
monitores do Uptime Kuma (`services/local-server/uptime-kuma/`).

## Syncthing do desktop

Par do Syncthing do NAS (`docs/services/syncthing.md`, que tem a configuração e a regra do `.stignore`).

- Pacote `syncthing` 2.1.7 do Manjaro (`pacman`, instalado com `pkexec`). Serviço de **usuário**, o
  unit que o pacote traz: `systemctl --user enable --now syncthing.service`. Sem unit no repo (é o do pacote).
- Estado e config: `~/.local/state/syncthing/` (chave de API no `config.xml`, fora do repo).
- GUI em `127.0.0.1:8384` (padrão do Syncthing, só loopback).
- Protocolo em `tcp://<IP-tailnet>:22000` (só tailnet), sem descoberta global nem relay. Nó NAS:
  `tcp://<IP-tailnet>:22000`, ID `3Q6AC34-27STJ2Z-7X5REZQ-6X5OUVQ-X6QFG4J-JYAZJAV-3NXLCVO-RWYNOQA`.
- Pasta `biblioteca`: `~/Documents/Biblioteca` (send & receive, compartilhada com o NAS). `.stignore` na raiz (cópia
  de `services/local-server/syncthing/stignore`, que não sincroniza): sem filtro, a pasta inteira.
- Se a unit cair ao subir antes da tailnet (o `<IP-tailnet>` ainda não existe), `systemctl --user restart syncthing`.

## Deploy do desktop (Ansible)

O desktop também roda pelo `redemoinho deploy`, com um comando só. O playbook fica na instância
(`instance/hosts/desktop/ansible/`), conecta `local` e pede a senha do sudo uma vez (`-K`).

```sh
redemoinho deploy desktop                    # aplica (sem pacotes)
redemoinho deploy desktop --check            # só mostra o que mudaria (--check --diff)
redemoinho deploy desktop --tags <X>         # só um assunto (ex.: sway, zshrc, ohmyzsh, units)
```

Tags: `dotfiles` (com `link`, `zshrc`, `ohmyzsh`, `untrack_zshrc` e uma por assunto: `sway`, `waybar`, `yazi`,
`rofi`, `ghostty`, `nvim`, `micro`, `gtk`, `shell`, `session`), `env`, `files`, `nftables`, `units`,
`alerts`, `stacks` e `theme`. Segredo nunca entra no playbook: o `.env` do Beszel é só o caminho
`~/.config/beszel/.env`. A lista do que é aplicado está em [`../deploy.md`](deploy.md).

Pacotes (`trusted_device_packages`, tag `packages`) rodam no deploy inteiro quando a instância lista o role; a tag
só estreita. Para ver o que falta sem instalar:

```sh
redemoinho deploy desktop --check --tags packages   # mostra o que falta
redemoinho deploy desktop --tags packages           # instala os faltantes
```

A lista curada é `dotfiles/pkg/arch-base.txt`; a completa é `pkglist.txt` da instância mais os packages
do `deploy.yaml`. O opt-in é a instância listar o role, não a tag.

## Lint e testes

    python3 -I tools/desktop/redemoinho-cli/deploy/desktop/render.py --lint          # toda porta publicada em services/<local>/<stack> e ansible/files/<host> está no catálogo
    pytest tests/tools/desktop/redemoinho-cli/deploy/desktop                          # venv de scratch; pytest não vem no sistema

Os testes cobrem o catálogo, o Caddyfile do nó, o lint, os grupos e IPs dos gates, a instalação
atômica, os scripts `bin/` do Caddy, o daemon de alertas (relógio e notify injetados, sem rede).
 tem testes próprios: as units e a config do Sunshine são lidas (usuário `gamer`, VT2,
PAM, só o Steam na lista) e o `bin/setup-gamer.sh` roda com `getent`, `id`, `systemctl` e `sudo` de
stub no PATH, sem criar usuário nem tocar em `/etc`.
O backup da VPS tem os seus testes em `tests/services/local-server/backup/`.

O lint ignora `ansible/files/border-server` (VPS). Os demais compose e `.service` são lidos.

## Bind só em loopback (serviço não é exposto por si só)

Toda porta publicada de um serviço do desktop fica em `127.0.0.1` (ou só no IP da tailnet, pelo
Caddy). A LAN não vê nada disso, salvo as exceções abaixo.

| serviço | onde está o bind | estado |
|---|---|---|
| serviços de mídia | ver `extras/media/` (stack próprio, fora do núcleo) | bind e exposição documentados no extras |
| Radicale `5232` | `services/local-server/radicale/compose.yaml`, **no NAS** | em `127.0.0.1` do NAS |
| Lute `5001` | `services/local-server/lute/compose.yaml`, **no NAS** | em `127.0.0.1` do NAS |
| LanguageTool `8081` | `services/local-server/languagetool/compose.yaml`, **no NAS** (saiu do desktop) | em `127.0.0.1` do NAS; o Caddy do NAS atende `languagetool.` |
| **Sunshine** `47984`, `47989`, `47990`, `48010` (TCP); `47998-48000`, `48002`, `48010` (UDP) | sessão do `gamer` (gamescope no VT2), escuta em `0.0.0.0` | **única exceção de entrada do nftables**: só da LAN (`enp7s0`, `<rede-lan>`); o processo roda como `gamer`, não como `user`; ver "Firewall do desktop" |
| KDE Connect `1716`, `sdb` da TV `26097`/`26099`, Steam `27036` | nativos no desktop, escutam em `0.0.0.0` | **fechados pelo nftables** na LAN (KDE Connect não usado, só fechado, não desinstalado) |

## Firewall do desktop

`/etc/nftables.conf` espelhado em `ansible/files/trusted-device/etc/nftables.conf`. Tabela própria `inet desktop`, sem
`flush ruleset` (o Docker põe as regras dele em `ip filter`/`ip nat`, que ficam intactas). Unit `nftables`
do Arch habilitada; o `ExecStop` da unit do Arch não apaga nada, então não há drop-in.

- `input`: `policy drop`. Liberados: `ct state invalid` (drop), `established,related`, `lo`, ICMP/ICMPv6, `tailscale0`
  inteira (Caddy em `<IP-tailnet>:80/443`, Syncthing em `<IP-tailnet>:22000`), DHCP/DHCPv6 de `enp7s0` (sem isso o
  boot perde o IP, porque o nftables carrega antes da rede) e o Sunshine da LAN.
- Sem chain `forward`: o Docker filtra o encaminhamento nas tabelas dele. Uma chain `drop` aqui derrubaria os
  containers (drop é final).
- Containers que falam com serviços do host pelo gateway da bridge (`docker0`/`br-*`) **são bloqueados** na
  `input` (diferente do NAS, que libera `br-*`).
- Nomes por `iifname`, não `iif`: `tailscale0` pode não existir no boot quando o arquivo carrega.
- `waydroid0`: DHCP/DNS do dnsmasq do Waydroid (UDP 53/67, TCP 53) liberados na `input`, porque o `accept` da tabela `inet lxc` é outra chain no mesmo hook e não salva do `policy drop`.
- Waydroid: `waydroid.cfg` com `binder = anbox-binder` (idem `vnd` e `hw`), `auto_adb = True` e `persist.waydroid.suspend = false` em `[properties]`; depois `waydroid upgrade --offline`.
- Aplicar pelo Ansible: `redemoinho deploy desktop --tags firewall --check` (só mostra) e depois sem `--check`.
  Roda no deploy inteiro só se a instância lista o role. O role `trusted_device_firewall` valida com `nft -c` antes de trocar, arma o reversor
  de 120 s, carrega as regras e espera a confirmação local: em outro terminal, `touch` no arquivo
  `~/.local/state/redemoinho/firewall-confirmar`, em até 60 s. Sem a confirmação, o reversor restaura a tabela
  anterior e nada é gravado para o boot. Como não há conexão ssh para testar, a confirmação é a pessoa que dá.
  O valor da LAN (`trusted_device_firewall_lan_net`) é da instância e vira `define lan_net` em `/etc/nftables-lan.nft`.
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

**Portas de mídia.** O bind, a exposição e o P2P dos serviços de mídia são documentados no repo
extras (`extras/media/`), junto do stack. O núcleo não abre porta nova por causa de mídia; a 8096 da TV
continua na LAN por decisão da pessoa, sem regra de nftables nova.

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

    bash ~/Repos/redemoinho/ansible/files/trusted-device/bin/setup-gamer.sh          # 1. vê o plano
    bash ~/Repos/redemoinho/ansible/files/trusted-device/bin/setup-gamer.sh --check  # 2. sai 1 enquanto faltar algo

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
NAS, `services/local-server/beszel/`). Escuta em `<IP-tailnet>:45876` (`LISTEN`, só a tailnet). Uid `1000:1000`, sem grupo docker:
os containers vêm do `docker-socket-proxy` (`127.0.0.1:2375`, só leitura, `POST=0`, socket `:ro` só no proxy). Rede do host. A chave pública do hub fica em `~/.config/beszel/.env` (0600,
fora do repo), lida com `--env-file`. Ela sai de `ssh nas sudo -n ssh-keygen -y -f ~/Apps/beszel/id_ed25519`
e nunca é impressa.

Dono no Ansible: role `trusted_device_stack` (tag `trusted_device_stack`; só roda se a instância lista o role). Roda como o usuário da sessão, sem `become`:
confere que o `.env` e o compose existem (só a existência, nunca o conteúdo) e sobe com `docker compose --env-file
... -f ... up -d`. Precisa que o usuário tenha acesso ao socket do Docker (grupo `docker`). A instância escolhe o
stack em `trusted_device_stack_selected`; lista vazia falha de propósito. Subir:

    cd ~/Repos/redemoinho/ansible
    ansible-playbook -i instance/hosts/desktop/ansible/inventory playbooks/site.yml --tags trusted_device_stack --check
    ansible-playbook -i instance/hosts/desktop/ansible/inventory playbooks/site.yml --tags trusted_device_stack

À mão, o equivalente é `docker compose -f ~/Repos/redemoinho/services/trusted-device/beszel/compose.yaml --env-file
~/.config/beszel/.env up -d`.

O hub alcança este agente pelo grant `tag:homenas` -> `tag:homedesktop:45876` (`tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py`).
Enquanto a policy com esse grant não for deployada na VPS, o hub mostra o desktop como `down`.

## Deploy do desktop por Ansible

O desktop (papel `desktop`, conexão `local`, sem ssh) é aplicado pelo mesmo `ansible/playbooks/site.yml`
da VPS, com os roles `trusted_device_*` (opt-in: a instância lista as features em
`instance/hosts/desktop/ansible/inventory/host_vars/desktop/features.yml`). Nada roda sozinho e a sessão
não executa nada privilegiado: as tarefas com root são o `pacman -S` (tag `packages`) e as do firewall (tag
`firewall`; só roda se a instância lista o role).

| tag | role | o que faz |
|---|---|---|
| `packages` | `trusted_device_packages` | lê `dotfiles/pkg/pkglist.txt`, descobre o que falta (`pacman -T`) e instala só isso (`-S --needed`, root); a lista AUR só avisa |
| `dotfiles` | `trusted_device_dotfiles` | `dotfiles/bin/link-configs.sh` inteiro (público + instância; a instância vence) |
| `zshrc` | `trusted_device_dotfiles` | só `.zshrc` (o público, em `dotfiles/home/.zshrc`; a instância só sobrepõe) e `.zprofile` |
| `ohmyzsh` | `trusted_device_dotfiles` | clona `~/.oh-my-zsh` (`--depth=1`) só quando falta; atualizar é `omz update`. A rede fica aqui, não no `dotfiles/` |
| `ui` | `trusted_device_dotfiles` | Sway, Waybar, dunst, GTK, Rofi e i3blocks (prefixo sem arquivo é ignorado) |
| `theme` | `trusted_device_theme` | `redemoinho theme`, só quando `brand/tokens.json` mudou (carimbo em `~/.local/state/redemoinho/`) |
| `services` | `trusted_device_services` | link das units de `ansible/files/trusted-device/systemd/` em `~/.config/systemd/user` e `enable`/`start` (`systemd --user`) |
| `firewall` | `trusted_device_firewall` | nftables com reversor de 120 s e confirmação local (ver "Firewall do desktop"); só se a instância lista o role, root por tarefa |
| `login` | `trusted_device_login` | greetd + ReGreet (no `cage`), PAM do greetd com `pam_gnome_keyring` (destrava o keyring pela senha do login), sessão `redemoinho-sway`; confere pacotes e o tema gerado, troca o login do próximo boot (`enable`, sem `start`) e confere que ficou habilitado; não precisa do `gamer`; só se a instância lista o role, root por tarefa |
| `system` | `trusted_device_system` | units de sistema (`gamer-session`), `/etc/default/grub` (só grava; o `grub-mkconfig` é aviso), o wrapper `gamer-session` e as configs do Sunshine na home do `gamer` (o usuário precisa existir); só se a instância lista o role, root por tarefa |
| `secrets` | `trusted_device_secrets` | cofre sops+age em arquivo 0600 no `$HOME`, `no_log` |
| `trusted_device_stack` | `trusted_device_stack` | sobe os stacks de `trusted_device_stack_selected` (hoje o Beszel) como o usuário, sem root; só se a instância lista o role |

```sh
cd ~/Repos/redemoinho/ansible
INV=../instance/hosts/desktop/ansible/inventory
ansible-playbook -i $INV playbooks/site.yml --check --diff               # simula tudo, sem sudo
ansible-playbook -i $INV playbooks/site.yml --tags zshrc                 # só o shell
ansible-playbook -i $INV playbooks/site.yml --tags ohmyzsh               # clone do oh-my-zsh (rede, sem sudo)
ansible-playbook -i $INV playbooks/site.yml --tags dotfiles,ui,theme     # dotfiles e tema
ansible-playbook -i $INV playbooks/site.yml --tags packages -K           # pacotes (pede a senha do sudo)
```

Conflito (arquivo da pessoa no lugar do link) falha de propósito: o role nunca usa `--force`; resolva
com `dotfiles/bin/link-configs.sh --force`. O `deploy.yaml` do desktop segue para as units de sistema até o Ansible cobrir
isso (ver lacunas em `docs/ansible/ansible.md`).

## O que o `deploy.yaml` declara

Cada entrada de `ansible/files/trusted-device/deploy.yaml` tem dono no Ansible (o role que aplica) ou fica marcada como
fora do playbook, de propósito. O teste `tests/ansible/test_trusted_device.py` (`ManifestOwnership`) reprova entrada
sem dono e obriga a linha do "fora" aqui. O `deploy.yaml` segue sendo lido pelo motor antigo até o item 327.

| entrada | dono | nota |
|---|---|---|
| units `alerts-daemon.service`, `backup-mount.service`, `spotdl-meta.service` | `trusted_device_services` | link em `~/.config/systemd/user`; o que liga é a lista da instância (`trusted_device_services_user`) |
| unit `gamer-session.service` | `trusted_device_system` (tag `system`) | cópia em `/etc/systemd/system`, `enable` sem `start` |
| unit `sunshine.service` (do usuário gamer) | `trusted_device_system` | cópia na home do gamer, desligada |
| arquivo `nftables` | `trusted_device_firewall` (tag `firewall`) | ver "Firewall do desktop" |
| arquivo `grub` | `trusted_device_system` | só grava `/etc/default/grub`; o `grub-mkconfig` fica como aviso para a pessoa |
| arquivo `gamer-session-wrapper` | `trusted_device_system` | `/usr/local/bin/gamer-session` |
| arquivos `sunshine-conf` e `sunshine-apps` | `trusted_device_system` | configs na home do gamer; o playbook só confere que o usuário existe |
| pacotes `docker`, `openssh`, `tailscale`, `sshfs`, `fuse3`, `python`, `syncthing`, `gamescope` | `trusted_device_packages` | o role lê a pkglist da instância: ela precisa trazer os oito (conferir antes de aplicar) |
| repo `core` | fora do playbook, de propósito | o checkout é a fonte; quem atualiza é o git da pessoa |
| stack `caddy` | fora do playbook, de propósito | o `caddy.service` é dono do compose; o stack fica só declarado no manifesto |
| pacote `steam` | fora do playbook, de propósito | app que a pessoa instala por conta própria (a visão deixa Steam e Flatpak de fora) |
| pacote `sunshine-bin` (opcional) | fora do playbook, de propósito | pacote do AUR; a pessoa instala e o playbook só avisa |
| stack `beszel` | `trusted_device_stack` (tag `trusted_device_stack`; só se a instância lista o role) | sobe `services/trusted-device/beszel/compose.yaml` como o usuário, sem root; o `.env` fica em `~/.config/beszel/.env` (só a existência é conferida). Não usa o role `stacks`, que é da VPS e roda como root |

Perguntas abertas (o item 336 segue aberto até elas):

1. **Usuário `gamer`:** a suposição do item era o playbook criar o usuário. O `setup-gamer.sh` e o HARNESS dizem
   que criar usuário é decisão da pessoa; por isso o role só confere e falha com a mensagem. Decidir.
2. **Pacotes:** conferir que a pkglist da instância traz os oito pacotes acima.
