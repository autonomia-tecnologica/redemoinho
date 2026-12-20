# Laboratório E2E (`redemoinho lab`)

Desenho do laboratório que sobe a rede Redemoinho inteira, do zero, em VMs, e a testa pelo mesmo
caminho da produção: bootstrap, Ansible, tailnet, TLS, DNS, mTLS do Redemoinho e o app no celular.

E2E aqui é replicar o ambiente real, não simplificá-lo. O que é regra na produção (Caddy só no IP
da tailnet, `ssh_lock` na VPS, firewall do NAS) vale igual no lab, e o teste prova que vale. Tudo o
que o lab precisa nasce no `up` e morre no `destroy`; nada é mantido entre rodadas, nada vem da
`instance/` real e nada depende de serviço externo de conta (sem Cloudflare, sem Let's Encrypt).

Não é a VM vitrine do [`redemoinho emulation`](redemoinho-emulation.md), que existe para
demonstração em Windows/macOS, nem o [`redemoinho vm`](redemoinho-vm.md), que sobe uma VM por
vez com a rede presa a um túnel WireGuard. O laboratório é descartável, headless e roda local.

## Objetivo

- Subir VPS, NAS e desktop vazios e levá-los ao estado de produção pelo bootstrap e pelos roles.
- Validar a borda: Headscale, Authelia e Caddy na VPS, com `ssh_lock` e tailnet reais.
- Validar a casa: Caddy (só no IP da tailnet), AdGuard, API do Redemoinho e serviços do NAS.
- Validar o Redemoinho: enrollment, mTLS, `/api/status`, `/api/alerts` e o vigia, pela tailnet.
- Validar o desktop: Arch, Sway, dotfiles e tema, headless.
- Injetar falhas: VPS fora, certificado revogado, firewall e reinício.

## Escopo

| nó | imagem | RAM | vCPU | disco | papel |
|---|---|---|---|---|---|
| `vps` | Debian cloud (versão da VPS real) | 1 GB | 2 | 20 GB | Headscale, Authelia, Caddy; nó da tailnet |
| `nas` | Debian 13 cloud | 2 GB | 2 | 30 GB | Caddy, AdGuard, API do Redemoinho e serviços |
| `desktop` | Arch cloud | 4 GB | 4 | 30 GB | Sway, dotfiles, tema e Waydroid (o celular) |

Cerca de 7 GB de RAM e 80 GB de disco esparso. Cabe no desktop atual, não cabe em CI.

O celular é o Waydroid dentro da VM `desktop`, como o `arch-124` já prevê para validar o tema. O
desktop e o celular compartilham a identidade de tailnet da VM; o app acessa o Redemoinho pela tailnet
como o celular real. Um nó de tailnet separado para o celular fica como quarta VM, se a ACL de
mobile pedir.

### Fora do escopo

- VM de roteador: a fronteira LAN/WAN da casa fica simplificada (ver Rede). Pode entrar depois.
- Biometria forte: o gate do Redemoinho não abre no Waydroid. Enrollment, mTLS, leitura e vigia são
  testáveis; a interface completa é validada no A17.
- Hardware real do NAS (nobreak, impressora, discos, mídia, câmera): o lab confere configuração e
  saúde, não o equipamento. O manifesto do NAS do lab não leva `crypttab`, NUT, CUPS nem `smartctl`.
- Nada do host é tocado: nem o Waydroid, nem a sessão gráfica, nem a tailnet da pessoa.

## Rede sem root

O host não usa bridge, TAP, `sudo` nem serviço residente.

- Cada VM tem uma NIC de internet com slirp, como o acesso que um servidor real tem ao provedor:
  é por ela que `apt` e `pacman` baixam pacotes e que a tailnet alcança o control plane.
- O NAS e o desktop têm também uma NIC de LAN da casa, ligada por `-netdev stream` a um hub em
  socket unix num diretório `0700` do estado do lab. O hub é um shim Python de L2 plana (ARP e IPv4).
  A VPS fica só na NIC de internet, como na produção. A NIC de LAN do NAS casa pelo MAC com
  `enp3s0`, que é o nome que o firewall do NAS espera.
- Não se usa multicast (`dgram`/`mcast` vaza para a LAN do host) nem TCP em `127.0.0.1` para o hub
  (qualquer processo local injetaria quadros).
- A gerência é um `hostfwd` do slirp preso a `127.0.0.1`. Serve para o bootstrap. Depois que o
  firewall do NAS e o `ssh_lock` da VPS entram, o controlador alcança as VMs pela tailnet.
- A borda (fatia 3): a 443 da VPS ganha um `hostfwd` a mais em `127.0.0.1:<edge_port>` (no
  `lab.json`), e cada VM ganha um `guestfwd` de `10.0.2.100:443` para um relay
  (`redemoinho-lab relay <edge_port>`, um processo por conexão). `10.0.2.100` faz o papel do IP
  público da VPS (`VPS_PUBLIC_IP` do lab e o IPv4 do DERP). Um bloco no `/etc/hosts` de cada VM
  aponta `vpn.lab.test` e `auth.lab.test` para ele; a mesma linha vai aos modelos
  `hosts.*.tmpl` do cloud-init, que reescreve o `/etc/hosts` a cada boot (`manage_etc_hosts` do seed).
- O `guestfwd` só leva TCP: o STUN (UDP 3478) da VPS não chega, então os caminhos até a VPS vão por
  DERP na 443. NAS e desktop se falam direto pela LAN do hub.
- Os slirp de NAS e desktop usam `restrict=on` depois do bootstrap, para que só a tailnet e a LAN
  do lab os alcancem, como na casa atrás do roteador.

## Controlador

O `apply` roda no host com `tailscaled` em modo userspace, nó do próprio Headscale do lab
(`lab/lab_controller.py`). Antes da tailnet existir, o bootstrap usa o `hostfwd`. O host nunca entra
na tailnet real:

- `tailscaled --tun=userspace-networking` com `--statedir` e `--socket` no estado do lab
  (`controller/` e `run/tailscaled.sock`); todo `tailscale` do lab passa `--socket=` desse arquivo, e
  nada usa o socket padrão do host, que é o da tailnet da pessoa.
- O controlador chega ao Headscale por um proxy CONNECT local (`redemoinho-lab proxy`, em
  `127.0.0.1`, porta no `lab.json`) que só aceita `vpn.lab.test:443`, `auth.lab.test:443` e
  `10.0.2.100:443`, todos para o `edge_port`; o resto recebe 403. `SSL_CERT_FILE` é a CA do lab.
- Entra como `admin` sem tag (`group:admins`, acesso total pela ACL), com hostname `lab-controller`,
  `--accept-dns=false` e `--accept-routes=false`.
- Pela tailnet, o SSH do lab usa `ProxyCommand tailscale --socket=… nc %h %p` e a porta 22 do nó.
  `redemoinho lab ssh <nó>` entra pela tailnet quando o nó já tem IP gravado e o `tailscaled` do lab
  está no ar; `--mgmt` força a gerência (que some na VPS depois do `ssh_lock`).
- `down` para o `tailscaled` e o proxy; `apply` e `test` os religam com o mesmo estado.

## TLS, DNS e tailnet

- O domínio de teste é `lab.test`; os nomes de serviço vêm do Headscale e do AdGuard como na
  produção (`arch-209`), para não esconder erro de DNS.
- No `up` o lab gera uma CA interna (`lab/lab_pki.py`: ECDSA P-256, 30 dias, `nameConstraints`
  só para `lab.test`) e o certificado de servidor `lab.test` e `*.lab.test`, em `keys/pki/`.
- Ponto de troca do TLS no Caddy da VPS: o `Caddyfile` importa `tls.caddy`, que o role `vps_host`
  copia de `host/caddy/tls/<modo>.caddy` conforme `vps_host_caddy_tls`. `dns01` (padrão, produção)
  mantém o `acme_dns cloudflare`; `static` (lab) usa `tls /etc/caddy/tls/server.{crt,key}`, que vêm
  do cofre do lab pelo role `secrets`. Os sites gerados pelo render também importam `tls_site`. Com
  `static`, o stack `caddy` deixa de exigir o token da Cloudflare (`arch-300`).
- Ponto de troca do TLS no Caddy do NAS (`arch-301`): `nas_caddy_tls` do role `nas` (`dns01` por padrão)
  vira `CADDY_TLS` no `/etc/redemoinho/caddy.env`, que o `render.py` do `caddy-sync` lê. Com `dns01` o
  `caddy.env` não ganha linha nenhuma e o Caddyfile sai byte a byte igual ao de antes (teste); com
  `static` (lab) o bloco global perde o `acme_dns cloudflare` e cada site serve
  `tls /etc/caddy/tls-server.crt /etc/caddy/tls-server.key` (o do Redemoinho mantém o `client_auth` no
  mesmo bloco). Os dois arquivos entram no `tls-files.txt`, que o `caddy-sync` copia para validar; o
  preparo da casa (`lab/lab_house.py`) os grava no site do Caddy a partir de `keys/pki/`, com o
  `.env` do Caddy vazio (sem token).
- A CA do lab é instalada no repositório de confiança do sistema de cada VM (Debian
  `update-ca-certificates`, Arch `update-ca-trust`; o `tailscaled` é reiniciado quando ela muda) e,
  na fatia 5, do Android do Waydroid. O APK não embute CA nem pina certificado.
- O Headscale da VPS confia na CA pelo override `services/vps/edge/compose.trust-host.yaml`
  (`/etc/ssl/certs` do host, só leitura), que o role `stacks` recebe em `stacks_compose_overrides`:
  ele precisa validar o emissor OIDC `https://auth.lab.test`.
- A CA de cliente do Redemoinho (mTLS) é a mesma do `pki.py` e do `admin.py`, sempre com `--ca-dir` no
  estado do lab (`keys/api/`). O pacote do role `panel` vem do `prepare-deploy.sh` real, com
  `PANEL_CA_DIR`, `PANEL_STAGE_DIR` e `REDEMOINHO_APP_CONFIG` no lab e `XDG_CONFIG_HOME` também no
  lab, para que nem o padrão do `pki.config_dir()` caia na pasta da pessoa. A passphrase da CA é um
  arquivo `0600` do estado, entregue ao `admin.py` por stdin numa sessão sem terminal (o `getpass` cai
  no stdin), nunca em argv ou ambiente. `lab_house.check_ca_dir` recusa qualquer pasta fora do estado e
  a pasta padrão da CA da API da pessoa (`.config/redemoinho-api` da home, ou a do `$XDG_CONFIG_HOME`),
  inclusive por link; há teste rodando o `admin.py` e o `prepare-deploy.sh` de verdade com uma pasta da
  pessoa presente, que fica intocada.
- Certificados do Redemoinho no lab: o de admin (CN `redemoinho-admin`, pelo `prepare-deploy.sh`), o de agente
  do NAS (CN `redemoinho-agent-nas`, `sec-096`, em `keys/api-agents/nas/`) e o de aparelho do teste, que
  nasce no desktop VM a cada `test casa`.
- A tailnet de teste é o Headscale do lab, subido pelo role `stacks` na VPS. Ela não se conecta à
  tailnet real.
- Usuários do Headscale (`admin` e `convidado`) são criados pela CLI do Headscale no `apply`: na
  produção eles nascem no primeiro login OIDC pelo navegador, que o lab não tem.
- As chaves de pré-registro nascem no `apply`, pela CLI do Headscale (ele não importa chave gerada
  fora), uma por nó, de uso único e com 1 h de validade: NAS com `tag:homenas`, desktop com
  `tag:homedesktop`, controlador sem tag. A VPS entra pelo role `tailnet` real (`tag:proxy`). A chave
  fica em `keys/preauth/` (0600) e vai à VM por stdin, para um arquivo temporário que o
  `tailscale up --auth-key=file:` lê e que é apagado logo depois.
- DNS: os nós entram com `--accept-dns=true` e usam o MagicDNS do Headscale (`extra_records` do
  render). O AdGuard do NAS sobe pelo stack real (`services/nas/adguard`), com DNS no IP da LAN e no da
  tailnet do NAS e a interface em `127.0.0.1:3000`. A configuração dele é estado do AdGuard na produção;
  no lab, o preparo da casa escreve uma mínima (upstream Quad9 por DoT, como o compose documenta) cujas
  reescritas fazem o papel do DNS público da Cloudflare (`arch-209`): `*.lab.test` para o NAS, `apps.`
  para a VPS pela tailnet e `vpn.`/`auth.` para a borda. O lab reescreve o arquivo só quando a versão
  dele muda (carimbo ao lado), porque o AdGuard regrava o arquivo sozinho.
- A ACL da tailnet não abre a 53 do NAS para `tag:homedesktop` (só 22, 443 e Syncthing): o desktop chega
  ao AdGuard pela LAN, como em casa; pela tailnet, os nomes vêm do MagicDNS.

## Imagens e cloud-init

- Debian genericcloud para VPS e NAS (a versão de cada um igual à real: NAS em 13) e Arch cloud para
  o desktop, com URL datada e sha256 fixados em `deps/pins/lab-images.txt`. A verificação
  reaproveita o `emulation/lib.py verify`, com um manifesto de uma linha gerado do pin. O Debian
  publica só `SHA512SUMS`: o sha256 fixado vem do arquivo cujo SHA-512 confere com ele. A VPS usa
  Debian 13 até a versão da VPS real ser confirmada.
- O seed ISO usa o rótulo `CIDATA` e os nomes `user-data`, `meta-data` e `network-config` (v2,
  estático), conferidos antes de subir (o rótulo é lido do descritor primário do ISO).
- O `network-config` casa cada NIC pelo MAC fixo de `lab/topology.json`: a de internet vira `wan0`
  (`10.0.2.15/24`, o endereço fixo do slirp), a de LAN do NAS vira `enp3s0` e a do desktop `lan0`,
  na LAN `10.77.0.0/24`.
- O `user-data` cria a conta `admin` com a chave SSH do lab, define o hostname e a rede. Sem senha,
  sem root por SSH e sem dado da instância real. Root dentro do guest é o `become` do Ansible.
- O provisionamento do desktop é só o `apply desktop`; o lab não usa o `provision-sway.sh` do NAS.
- O repo entra na VM por tarball curado da árvore de trabalho, como o deploy sem git faz no NAS.
  Nada do `$HOME` do host entra.
- QEMU, xorriso e openssh entram em `deps/arch/lab.txt` (o `curl` já está em `deps/arch/vm.txt`).
  O controle de VM reaproveita o `qmp_send` do `redemoinho vm`.

## Instância de laboratório

A instância é gerada no `up` (e conferida de novo em cada `apply`), no mesmo formato da real, e passa
pelo mesmo deploy. O dono é `lab/lab_instance.py`; nada é lido da `instance/` real, de `~/.config` nem
das chaves da pessoa.

| arquivo no estado do lab | papel |
|---|---|
| `config/config.yaml` | o `AT_WS_CONFIG` do deploy: `deploy.root` absoluto em `instance/` do lab e os três hosts com `ssh: true`, `dir: ""` e inventário absoluto |
| `instance/redemoinho.yaml` | valores da casa sintéticos (`DOMAIN: lab.test`, endereços do lab, `extensions: []`) |
| `instance/ansible/inventory/` | `hosts.yml` (vps e nas), `group_vars/all.yml` com `redemoinho_instance_marker: redemoinho-lab` e `host_vars/<nó>/{features,vars,connection}.yml` |
| `instance/hosts/desktop/ansible/inventory/` | o inventário do desktop, no mesmo lugar do real, mas por SSH |
| `instance/hosts/nas/deploy.yaml` | o manifesto do NAS do lab: artefato `core` em `/srv/redemoinho`, pacotes apt, o `sshd` sem senha, as units `caddy-sync` com o drop-in do NAS e os stacks `adguard` e `caddy` (entradas do manifesto real) |
| `instance/apps/redemoinho/config.json` | o `api_url` do Redemoinho do lab (`https://api.lab.test`), lido pelo `prepare-deploy.sh` |
| `instance/painel/deploy/` | o pacote do role `panel` (`ca.pem`, `revoked.txt`, `upstream.env` sem token, `netmap.json`), feito pelo `prepare-deploy.sh` real |
| `instance/dotfiles/secrets.enc.yaml` | cofre sops com `lab_probe`, o certificado e a chave TLS do lab e o `users.yml` do Authelia, cifrado para a chave age do lab |
| `keys/age.txt` | chave age gerada no `up`, fora da instância como a real fica fora do repo |
| `keys/pki/` | CA do lab e certificado de servidor (`ca.{crt,key}`, `server.{crt,key}`) |
| `keys/authelia/` | senhas dos usuários do lab (`admin`, `convidado`) e o `users.yml` com o hash pbkdf2-sha512 |
| `keys/preauth/` | chaves de pré-registro do Headscale, uma por nó, de uso único |
| `keys/api/` | a CA da API do lab (`admin.py --ca-dir`): `ca.{pem,key}` cifrada, `admin.{pem,key}`, `issued/` e `revoked.txt` |
| `keys/api.passphrase` | a passphrase da CA da API do lab (`0600`), entregue por stdin |
| `keys/api-agents/<nó>/` | certificado de agente do lab (CN `redemoinho-agent-<nó>`) |

- Os arquivos determinísticos são reescritos a cada `up` e `apply`; a chave age, a CA, o certificado e
  as senhas nascem uma vez e só somem no `destroy`. O cofre é cifrado de novo só quando o conteúdo
  muda (carimbo `keys/vault.sha256`). O texto claro passa por arquivo JSON `0600` no estado e é apagado
  logo depois; se o arquivo cifrado não tiver o bloco `sops:` ou contiver um valor, o lab o apaga e falha.
- `connection.yml` aponta cada nó para a gerência (`127.0.0.1` e a porta do `lab.json`), porque a porta
  pode mudar a cada `up`; depois que o nó entra na tailnet, aponta para o IP dele, porta 22, com o
  `ProxyCommand` do controlador.
- O manifesto do NAS do lab não leva `crypttab`, NUT, CUPS nem `smartctl`; a seção `sudoers` também fica
  de fora, porque o template do role traz a allowlist do `smartctl`.
- Antes de a VPS entrar na tailnet, `VPS_TAILNET_IP` do lab é `127.0.0.1` (o deploy usa esse valor
  como `ansible_host`, então ele aponta para a gerência, e o Authelia escuta em `127.0.0.1:9091`).
  `TAILNET_IP_PC` e `TAILNET_IP_NAS` começam como marcadores em `100.64.0.0/10`. O `apply` grava os
  IPs reais no `lab.json` (`tailnet`) e reescreve a instância com eles; a segunda passada dos roles da
  VPS já usa o IP da tailnet.
- A VPS do lab roda as features reais na ordem de produção: `bootstrap`, `vps_sync`, `base`, `secrets`,
  `vps_host`, `firewall`, `stacks` (`redis`, `authelia`, `caddy`, `headscale`), `tailnet` e `ssh_lock`.
  Os jails do fail2ban ficam de fora: todo o tráfego do lab chega do mesmo `10.0.2.2` do slirp.
- O NAS do lab liga o role `panel` (`panel_enabled: true`, `panel_src_dir` no artefato) e o TLS
  `static` do Caddy (`nas_caddy_tls: static`); `APPS_ROOT` é `/srv/apps`.

### `apply`

`redemoinho lab apply [vps|nas|desktop]` (sem nó: os três, nessa ordem) roda o `redemoinho deploy` real
como processo filho, com o plano de controle do lab:

- `AT_WS_CONFIG`, `WS_STATE`, `TMPDIR`, `ANSIBLE_HOME`, `ANSIBLE_LOCAL_TEMP`, o diretório de
  `ControlPath` e as coleções ficam no estado do lab; `ANSIBLE_*`, `SOPS_*`, `AT_*`, `WS_*` e o
  `SSH_AUTH_SOCK` da pessoa não passam.
- Um `ssh-agent` próprio, em `run/agent.sock`, guarda só a chave do lab e morre no fim; o SSH usa
  `-F /dev/null` e o `known_hosts` do lab.
- `community.sops`, na versão fixada em `ansible/requirements.yml`, é instalada em `ansible/collections`
  do estado quando falta; o `plan` mostra se está presente. O sops abre o cofre só com a chave age do lab.
- O become não pede senha: as VMs descartáveis têm a regra de sudo do cloud-init, e o deploy roda com
  `--no-ask-become-pass`. Na produção o sudo continua pedido uma vez por deploy (`arch-190`).
- Passos da VPS: preparo (CA, `/etc/hosts`), `--tags bootstrap`, roles (sem `tailnet` e `ssh_lock`,
  que levam a tag `never`, `arch-198`), usuários do Headscale e entrada do controlador, `--tags tailnet`, IP da VPS gravado,
  roles de novo pelo IP da tailnet e, por fim, `--tags ssh_lock`. Antes do `ssh_lock` o lab confere que
  o controlador lê o banner SSH da VPS pela tailnet; sem isso, não trava. Depois do `ssh_lock` o
  `lab.json` guarda `ssh_lock: true` e o caminho de volta é só a tailnet.
- O `ssh_lock` do lab usa `ssh_lock_controller_probe: connection`: o controlador userspace não tem
  rota de kernel para a tailnet, então a prova antes da troca é uma conexão nova pelo inventário
  (`wait_for_connection`, com `ansible_host` igual ao IP da tailnet). O padrão `tcp` segue igual.
- NAS: preparo (CA, `/etc/hosts`, `tailscale` do repositório oficial, que o manifesto do NAS ainda
  não declara), preparo da casa, `nas.yml` com os roles `nas` (manifesto do lab) e `panel`, entrada na
  tailnet com `tag:homenas` e o passo `casa`. O preparo da casa (`lab/lab_house.py`) faz, no host, a CA
  do Redemoinho e o pacote do `prepare-deploy.sh`; no NAS, o Docker do repositório oficial (a produção o
  instalou à mão), o usuário no grupo `docker`, o `linger` das units de usuário, o site do Caddy com o
  certificado `static` e o `.env` vazio, as pastas de dados do Caddy com `g+w` e a configuração do
  AdGuard. O passo `casa`, depois da entrada, reescreve o AdGuard com o IP da tailnet e dispara o
  primeiro `caddy-sync.service` real (o timer faz os seguintes).
- Desktop (fatia 5, `lab/lab_desktop.py` e `lab/lab_android.py`): `--tags bootstrap`; o checkout; os
  roles reais `desktop_packages`, `desktop_dotfiles` e `desktop_theme`; preparo; entrada com
  `tag:homedesktop`; a sessão Sway; e o celular.
  - Checkout: a produção clona o repo no desktop; o lab publica a árvore de trabalho do host em
    `~/Repos/redemoinho` da VM (o `desktop_checkout` padrão), por tar no stdin do SSH, com os
    `--exclude` lidos do `ansible/roles/nas/tasks/repo.yml` (uma lista só) e o selo
    `.redemoinho-artifact`. A republicação apaga a árvore e mantém `brand/dist/`, a saída do
    `redemoinho theme`, como um `git pull` manteria.
  - Pacotes: `desktop_packages_base_files` aponta para o `dotfiles/pkg/arch-base.txt` deste checkout no
    host (o role lê a lista no controlador, que na produção é o próprio desktop) e a lista do lab soma
    `git`, `jq`, `rsync`, `tailscale` e `waydroid` (do repositório `extra` do Arch).
  - Tema: `desktop_theme_command` é o `redemoinho` do checkout da VM (na produção, o link de
    `~/.local/bin` vem do `redemoinho harness update`) e `desktop_theme_reload: false`, porque o apply
    roda fora da sessão.
  - Sessão: a produção entra pelo greetd (`desktop_login`, fora do lab); o lab sobe o Sway como unit
    de usuário `lab-sway` (linger ligado), com `WLR_BACKENDS=headless` e o renderizador `pixman`, sem
    GPU, saída `HEADLESS-1` em 1920x1080. Se a config ligada mudou, o Sway é reiniciado (um `reload`
    não roda as linhas `exec` da barra e do papel de parede).
  - Celular: ver [Celular (Waydroid na VM)](#celular-waydroid-na-vm).
- A saída de cada passo vai para o terminal e para `logs/apply-<nó>.log`; o resumo lê o `PLAY RECAP` e
  mostra `changed` por passo. A segunda rodada precisa ficar `changed=0`.

O estado fica em `$XDG_DATA_HOME/redemoinho-lab`, com `0700` e uma marca `.redemoinho-lab`: o
`destroy` só apaga diretório com a marca. Apagar o diretório apaga o lab.

## Ciclo de vida

```sh
redemoinho lab plan                 # topologia, recursos, imagens e ações, sem escrever
redemoinho lab up                   # baixa/confere imagens, gera estado, sobe hub e VMs
redemoinho lab status               # VMs, IPs, portas de gerência e saúde
redemoinho lab ssh nas              # SSH pela gerência ou pela tailnet
redemoinho lab logs vps             # serial e log do hub
redemoinho lab apply [vps|nas|desktop]  # bootstrap e roles pelo deploy real
redemoinho lab snapshot <nó> <tag>  # snapshot do qcow2 com a VM parada
redemoinho lab test borda           # C4 a C10 com evidência por caso
redemoinho lab test casa            # C8, C11, C13, C14, enrollment, alertas e heartbeat
redemoinho lab test desktop         # pacotes, dotfiles, tema, Sway headless e screenshot
redemoinho lab test celular         # binder/Waydroid, CA no Android, APK, C12, C13 e C14 pelo app
redemoinho lab screenshot desktop|celular  # PNG em screenshots/ do estado
redemoinho lab down                 # desliga VMs e hub, preserva os discos
redemoinho lab destroy              # apaga todo o estado
```

- `up` e `down` não pedem root no host; se precisarem, falham e explicam o motivo.
- `up` recusa subir se o lab já estiver no ar; `down` é idempotente.
- `test` não abre janela, não toca no Waydroid nem na tailnet do host.
- O `lab` é declarado por `path` no `commands.json`, como o `vm`. A fatia 1 implementa `plan`, `up`,
  `status`, `ssh`, `logs`, `down` e `destroy`; a fatia 2, o `apply`; a fatia 3, a borda no `apply` e
  `test borda`; a fatia 4, a casa no `apply` e `test casa`; a fatia 5, o desktop e o celular no
  `apply`, `test desktop`, `test celular` e `screenshot`; `snapshot` vem depois.
- `test borda` (`lab/lab_test.py`) roda C4, C5, C6, C7, C9, C10 e a ACL da porta 22, e imprime o
  comando e o resumo da saída de cada um; só passa com a evidência. A senha do Authelia vai à VM por
  stdin e ao `curl` por stdin, nunca em argv.
- `test casa` (`lab/lab_test_house.py`) usa o desktop VM como cliente da tailnet, no papel do celular
  da fatia 5: C8 (as escutas 80/443 do NAS só no IP da tailnet; pela LAN e pela `wan0` recusa), C11
  (MagicDNS e AdGuard pela LAN, mais um nome público pelo upstream), C13 (401 sem certificado), E1
  (chave e CSR no desktop VM, `POST /api/enroll`, aprovação, `GET /api/enroll/<nonce>` e
  `GET /api/status` 200 em mTLS), alertas (`GET /api/alerts`), HB (heartbeat com o certificado de
  agente, `sec-096`: o de agente publica e não lê, o de aparelho não publica) e C14 (revogação pelo
  caminho real: `admin.py revoke`, `prepare-deploy.sh` e `redemoinho deploy nas --tags panel`, e então
  401). A aprovação é a do desktop dividida em dois, porque o controlador do host não alcança a
  tailnet (C6): a CA do lab assina no host (`admin.py sign`) e o desktop VM posta o certificado com o
  certificado de admin, que é o que o `admin.py approve` envia. Chave e certificado vão à VM por stdin,
  numa pasta `0700` apagada no fim.
- `test desktop` (`lab/lab_test_desktop.py`): D1 (`pacman -T` do `arch-base.txt` e do acréscimo do lab),
  D2 (`~/.config/sway/config` e os demais dotfiles são links para o checkout; Oh My Zsh presente), D3
  (carimbo do tema igual ao sha256 do `brand/tokens.json`, cores do Sway e CSS do GTK e da Waybar), D4
  (`lab-sway` ativo, `HEADLESS-1` 1920x1080, config dos dotfiles carregada, Waybar no ar) e D5 (`grim`
  da sessão em `screenshots/`, conferido pelo tamanho do PNG).
- `test celular` (`lab/lab_test_phone.py`): W1 (binder e Waydroid), W2 (CA do lab no armazém do sistema
  Android e APK instalado), C13 (curl do Android sem certificado: 401) e C12 e C14 feitos pelo app (ver
  [Celular](#celular-waydroid-na-vm)).
- `plan` e `up` aceitam `--only nas,desktop` (subconjunto de nós) e `--accel auto|kvm|tcg`; sem
  `/dev/kvm` utilizável o `auto` cai em TCG e avisa. `down --force` pula o ACPI.
- `destroy` mostra o que apaga e pede `destroy` digitado, ou `--yes`; `--keep-images` guarda só as
  imagens base, que são públicas e conferidas de novo no próximo `up`.
- O hub e o QMP precisam de `socket(AF_UNIX)`; num sandbox com seccomp que o recusa, o `up` falha
  antes de escrever e explica.

## Celular (Waydroid na VM)

Fatia 5 (`lab/lab_android.py`, passo `celular` do `apply desktop`). Nada disso toca o Waydroid do host.

- Binder (spike): o kernel do Arch cloud (7.3.6-arch1-2) traz o binder em Rust embutido
  (`CONFIG_ANDROID_BINDER_IPC_RUST=y`, `CONFIG_ANDROID_BINDER_IPC` desligado e
  `CONFIG_ANDROID_BINDER_DEVICES=""`). Não há módulo `binder_linux`, mas o binderfs existe
  (`binder` em `/proc/filesystems`) e o Waydroid cria por ele `anbox-binder`, `anbox-hwbinder` e
  `anbox-vndbinder`. Sem ashmem, o Waydroid usa memfd (`sys.use_memfd=true`). Não foi preciso
  kernel alternativo nem o plano B.
- `waydroid init -s VANILLA` (LineageOS 20, Android 13, sem Google), `waydroid-container` e a sessão
  como unit de usuário `lab-waydroid` sobre o Sway headless. Sem GPU, o Waydroid escolhe sozinho
  `ro.hardware.gralloc=default` e `ro.hardware.egl=swiftshader`.
- CA do lab no armazém do sistema Android: `/var/lib/waydroid/overlay/system/etc/security/cacerts/`
  com o nome `openssl x509 -subject_hash_old` + `.0`; quando muda, a sessão reinicia. O Android 13
  ainda lê `/system/etc/security/cacerts` (o 14 passa ao APEX do Conscrypt).
- APK: `apps/redemoinho/build.py` real, com uma config do lab em `apk/config.json` do estado (`api_url`
  `https://api.lab.test`, chave de assinatura em `keys/redemoinho-app/`, nunca a `~/.config/redemoinho-app`
  da pessoa, cache em `tmp/`). Sem `--ca` e sem pino: o app confia no sistema. Refeito só quando a
  fonte do app ou a config mudam (carimbo); instalado com `waydroid app install`.
- Rede: o Android sai pelo NAT do Waydroid (`waydroid0`) e pela VM; resolve `api.lab.test` pelo
  dnsmasq do Waydroid, que usa o resolvedor da VM (MagicDNS). É o mesmo nó de tailnet do desktop.
- `test celular` dirige o app como uma pessoa: `pm clear` (zera dados e chaves do Keystore),
  `uiautomator dump` para achar os botões e `input tap`. O nonce e o CSR são lidos da tela do app; a
  CA do lab assina no host e o desktop VM aprova com o certificado de admin (a aprovação dividida da
  fatia 4, por causa do C6). O app consulta `GET /api/enroll/<nonce>`, instala o certificado e cai
  no estado "Sem leitor biométrico". A leitura em mTLS feita pelo app é a do vigia de alertas
  (`WatchJob`, disparado com `cmd jobscheduler run`), conferida no log da API no NAS.
- Limite: o gate biométrico não abre no Waydroid (sem leitor). A aba Início, que lê `/api/status`,
  fica atrás dele; o app não faz essa leitura no lab. Ela é validada no A17.
- `waydroid shell` não exporta `EXTERNAL_STORAGE`; o `uiautomator` morre sem ele e o lab o define.
- Suspensão: sem ninguém na tela, o Android apaga a tela e o Waydroid congela o container
  (`suspend_action = freeze`), o que trava todo `waydroid shell`. O lab liga
  `persist.waydroid.suspend=false`, `svc power stayon true` e um `screen_off_timeout` máximo.

## Cenários E2E

| cenário | o que precisa passar |
|---|---|
| boot e rede | SSH nas três VMs, ping na LAN, internet e tailnet |
| do zero | bootstrap e roles aplicam em VMs vazias; a segunda rodada fica `changed=0` |
| borda | Headscale, Authelia e Caddy sobem; TLS com a CA do lab responde; `ssh_lock` ativo |
| tailnet | os nós entram e a ACL permite só o esperado |
| casa | Caddy só no IP da tailnet; fora da tailnet nada responde; AdGuard e painel respondem |
| painel, enrollment | o app posta o CSR, o admin aprova e o `GET /api/status` responde 200 em mTLS pela tailnet |
| painel, revogação | revogar o certificado devolve 401 e o estado aparece |
| painel, alertas | o app lê `/api/alerts` e o vigia agenda |
| desktop | Sway sobe headless, o tema é aplicado e o `screenshot` mostra a sessão |
| falha de borda | derrubar a VPS: a tailnet cai, o NAS continua local e o teste registra o que ficou inacessível |
| reinício | `down` e `up` sem apagar discos: serviços voltam e a tailnet reconecta |

## Casos de conectividade entre as quatro máquinas

Quatro nós: `vps`, `nas`, `desktop` e `celular` (o Waydroid dentro do `desktop`). Cada caso diz
quem fala com quem e o que prova. Ordem de execução: cada bloco só roda se o anterior passou.

| # | caso | prova |
|---|---|---|
| C1 | SSH de gerência nas três VMs por `127.0.0.1` | as VMs subiram e o cloud-init terminou |
| C2 | `ping` NAS e desktop pela LAN (`enp3s0`/`lan0`) | o hub L2 encaminha ARP e IPv4 nos dois sentidos |
| C3 | cada VM resolve nome público e baixa um pacote | a NIC de internet funciona nas três |
| C4 | `tailscale status` na VPS, no NAS e no desktop mostra os três nós | Headscale registra todos com a chave de pré-registro |
| C5 | `tailscale ping` entre cada par (6 sentidos) | a tailnet fecha em malha, direta na LAN ou por DERP |
| C6 | o controlador (userspace) alcança as três VMs só pela tailnet | o `apply` continua possível depois do firewall e do `ssh_lock` |
| C7 | SSH na VPS só pelo IP da tailnet; pela internet recusa | o `ssh_lock` vale |
| C8 | `curl` ao Caddy do NAS pelo IP da tailnet responde; pela LAN e pela gerência não | o Caddy só escuta na tailnet |
| C9 | o Caddy da VPS responde TLS com a CA do lab em `auth.lab.test` e `vpn.lab.test` | cadeia de confiança e nomes do lab |
| C10 | login no Authelia com usuário do lab devolve sessão; sem login o serviço protegido redireciona | o forward-auth do Caddy funciona |
| C11 | o desktop resolve os nomes do lab pelo DNS da tailnet (AdGuard) | MagicDNS e DNS do NAS |
| C12 | o celular (Waydroid) faz o enrollment, e `GET /api/status` no Redemoinho responde 200 em mTLS pela tailnet | celular, desktop e NAS conversam por inteiro |
| C13 | o mesmo pedido sem o certificado de cliente é recusado | o mTLS é obrigatório |
| C14 | revogar o certificado do celular devolve 401 | a revogação chega ao Redemoinho |
| C15 | derrubar a VPS: a tailnet existente segue entre NAS e desktop, o Authelia some, o NAS continua local | o comportamento de falha esperado de cada nó |
| C16 | `down` e `up` sem apagar discos: C4, C5 e C8 voltam a passar | reinício limpo |

C1 a C3 só dependem da fatia 1. A fatia 2 entrega o cenário "do zero" (bootstrap e roles de base nas
VMs vazias, segunda rodada `changed=0`) pela gerência; os nós já ficam com `tailscale` instalado, mas
sem Headscale ainda não há tailnet. C4 a C7 pedem as fatias 2 e 3. C8 a C14, as fatias 3 a 5 (a
fatia 4 entrega C8, C11, C13, C14 e o backend do C12 com o desktop VM como cliente). C15 e C16, a
fatia 6.

## Segurança

- Nenhum valor, chave ou segredo da instância real entra no lab; tudo nasce no `up`.
- Chaves, CA e cofre ficam no estado, com `0700`, e somem no `destroy`.
- Sem 9p do `$HOME`; o SSH de gerência escuta só em `127.0.0.1`; o lab não publica porta.
- No host a sessão nunca usa root. Dentro das VMs descartáveis o `become` do Ansible é root do guest.

## Limites e riscos

- Sem VM de roteador, não há NAT da casa nem firewall de roteador: a LAN é um L2 plano e a internet
  vem do slirp de cada VM.
- O celular compartilha a tailnet da VM desktop; a ACL de um celular separado não é testada.
- Spike da fatia 5 resolvido: o kernel do Arch cloud serve (binder em Rust e binderfs, ver
  [Celular](#celular-waydroid-na-vm)). Se um kernel futuro do Arch cloud perder o binder, o plano B
  segue sendo um Android headless em outra VM.
- A CA no Android do Waydroid vai pelo overlay do sistema; num Android 14 ou mais novo o armazém do
  sistema passa ao APEX do Conscrypt e o overlay de `/system` deixa de bastar.
- Fatia 5: o papel de parede do Sway do lab sai na cor de reserva (`#061b31`). O `sway-wallpaper` dos
  dotfiles procura `brand/dist/wallpapers/redemoinho-3840x2160.png`, mas o `redemoinho theme` de hoje
  só gera os papéis de parede do celular (1080x2340 e 1080x2400); no host o arquivo existe por ser
  sobra de uma geração antiga. Vale para a produção numa máquina nova.
- O hub é um shim e não deve ser usado fora do lab.
- O limite do nftables na 80/443 da VPS (por IP de origem) veria todo o lab como `10.0.2.2` e
  cortou o controle e o DERP no E2E. O `firewall_src` do lab é `/etc/infra/lab/infra.nft`, as regras
  reais sem as duas linhas desse limite, escritas pelo preparo da VPS; o limite não é testado no lab.
- O relay da borda abre um processo Python por conexão TCP à 443; serve ao lab, não a carga.
- Achado do E2E da fatia 3 (vale para a produção): no boot da VPS há um ciclo. O Authelia escuta em
  `VPS_TAILNET_IP:9091`, que só existe depois que o `tailscaled` fala com o Headscale; o Headscale só
  sobe com o emissor OIDC (`auth.`, o Authelia) no ar (`only_start_if_oidc_is_available`). No lab,
  depois de `down`/`up`, os dois ficaram reiniciando até o IP ser posto à mão no `lo` da VPS.
- Achado do E2E da fatia 3, em aberto: o controlador userspace (tailscale 1.104.7 do host) recebe o
  mapa e responde ao disco (`tailscale ping` dá pong), mas o WireGuard nunca fecha com as VMs
  (`rx 0`), por DERP só ou com caminho direto; entre as VMs (1.106.4) a tailnet funciona. Sem isso,
  C6 e C7 não passam e o `apply` recusa o `ssh_lock` (a trava confere a 22 pela tailnet antes).
- Fatia 4, por causa do C6: o firewall do NAS (`nas_firewall_src`) não é aplicado no lab. Ele derruba a
  22 da `wan0` (a gerência) e o controlador ainda não entra pela tailnet; aplicar trancaria o NAS. O C8
  prova o `bind` do Caddy no IP da tailnet, não o nftables. Entra quando o C6 passar.
- Fatia 4: a aprovação do enrollment no lab é dividida (a CA assina no host, o desktop VM posta com o
  certificado de admin), porque o `admin.py approve` do host precisaria alcançar a tailnet (C6).
- Fatia 4: `apply nas` sozinho não reescreve os `extra_records` da VPS. Se a VPS foi aplicada antes de o
  NAS ter IP de tailnet, o MagicDNS aponta `*.lab.test` para o marcador `100.64.0.10` até um
  `apply vps` (ou o `apply` completo, que roda os roles da VPS de novo depois das entradas).
- Fatia 4: o primeiro `up -d` do Caddy do NAS compila a imagem com `xcaddy` (módulo da Cloudflare, mesmo
  sem uso no `static`) e baixa os módulos Go pelo slirp: alguns minutos. O primeiro `caddy-sync` achava
  o container em laço de reinício (sem Caddyfile) como `Running` e falhava no `docker exec`; o
  `caddy-sync.sh` passou a conferir também `Restarting` (vale para a produção).
- Fatia 4: o vigia central (`REDEMOINHO_API_AGENTS` e o tópico do ntfy) não roda no lab, que não sobe o ntfy;
  o heartbeat do agente é exercitado por `curl` com o certificado de agente, não pela unit
  `agent-heartbeat`.
- O primeiro boot do Arch baixa pacotes e demora; snapshots reduzem o custo.
- O Arch só abre SSH uns 50 s depois do boot: o `cloud-final` espera o `Time Synchronized` do
  systemd-timesyncd, e o sshd já vem habilitado na imagem. Medido no E2E local (KVM); `status` mostra
  "ssh ainda não responde" nesse intervalo e não é falha. O Debian responde em cerca de 10 s.
- `redemoinho lab` precisa rodar fora do sandbox da sessão (har-187); dentro dele o `up` falha antes de
  escrever e o `status` enxerga as VMs como paradas, porque o namespace de PID esconde os processos.
- A CI valida só topologia, templates, argumentos e o hub real com clientes falsos. O E2E é local.
- O artefato `core` do NAS é a árvore de trabalho: qualquer arquivo que mude entre duas rodadas (outra
  sessão editando, ou os arquivos-marcador que o sandbox da sessão cria na raiz enquanto um comando
  dele roda) faz a segunda rodada republicar o artefato. Para conferir `changed=0`, rode as duas
  rodadas seguidas, sem outro comando no meio.

## Fatias de implementação

1. Núcleo: topologia, imagens, cloud-init, hub, `plan`/`up`/`status`/`down`, testes com binários
   falsos e nenhuma VM real.
2. Instância gerada no `up` e Ansible: bootstrap, roles de base e idempotência.
3. Borda: Headscale, Authelia, Caddy, CA e DNS do lab, com `ssh_lock`.
4. Casa e painel: serviços do NAS, ponto de troca de TLS, CA de cliente e certificados.
5. Desktop e celular: Sway headless, tema, Waydroid na VM, APK e enrollment.
6. Cenários de falha, `make e2e`, documentação e freios estáticos.

## Validação

- Suíte estática com `qemu-img`, `qemu-system-x86_64`, `curl` e `xorriso` falsos, como em
  [`tests/tools/desktop/redemoinho-cli/emulation`](../../tests/tools/desktop/redemoinho-cli/emulation),
  mais o hub real com clientes falsos.
- E2E real local, headless, com `redemoinho lab test`; não entra em `make check`.
- Critério de aceite no item 502 do backlog local.

## Em aberto

- VM de roteador dedicada, como quarta ou quinta máquina.
- Android headless em VM própria, só se um kernel futuro perder o binder.
- Teste do gate biométrico no A17 desde a primeira rodada ou só no fim.
