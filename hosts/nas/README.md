# NAS: o que roda lá e de onde vem

Índice de tudo que está instalado no NAS (`ssh nas`) e não vem só de pacote do Debian. Regra
(`README.md` da raiz): cada arquivo tem fonte no repo; nada mora só no NAS. Arquivo novo instalado no NAS
entra aqui no mesmo passo.

Varredura de leitura feita em 27/11/2026 (`/etc/systemd/system`, `~nas/.config/systemd/user`, `/usr/local/{bin,sbin}`,
`/etc/docker`, `/etc/sudoers.d`, cron, `/etc/modprobe.d`, `/etc/sysctl.d`, fstab, crypttab, containers). Nada foi
instalado nem alterado no NAS.

Os arquivos marcados como **espelho** estão em `hosts/nas/` ou no repo, e o `test-espelho.sh` compara cada um com o
NAS. Segredo não é espelhado: aparece só como caminho.

## Deploy (fonte única: `deploy.yaml` + `deploy.py`)

O deploy do NAS é declarativo: `hosts/nas/deploy.yaml` diz os repos (caminho no NAS e remote), as
units, os drop-ins, os symlinks e os stacks Compose; `hosts/nas/deploy.py` aplica. Roda no desktop e
fala com o NAS por `ssh nas` (como o `test-espelho.sh`).

```sh
python3 hosts/nas/deploy.py --check        # só lê; sai 1 se houver drift (padrão)
python3 hosts/nas/deploy.py --apply        # clona/puxa, instala o que difere, reload/restart e up -d
python3 hosts/nas/deploy.py --check --json # saída para automação
python3 hosts/nas/deploy.py --rollback REV # checkout do rev em cada repo e reaplica
```

- `--check`: clone de cada repo (existe, limpo, commit, branch e origin), arquivos byte a byte com
  modo/dono, symlinks e `docker compose ps`. Não escreve no NAS.
- `--apply`: clona o que falta e faz `pull --ff-only` no que existe; instala só o diferente; roda
  `daemon-reload` e reinicia só a unit mudada (as units disparadas por timer não são reiniciadas);
  `docker compose up -d` só no stack que mudou ou caiu. Termina com o check.
- `--rollback REV`: checkout do rev em cada repo e reaplica. O mesmo REV precisa existir nos três
  repos; se faltar em algum, aborta sem escrever. Rollback por repo é decisão pendente.
- Sudo: `--check` e `--apply` autenticam uma vez (`ssh -t nas sudo -v`) e usam `sudo -n` no resto;
  o `sudoers` tem `timestamp_type=global`. Nenhum segredo entra no manifesto, em argv ou na saída.
- Suíte: `make test-hosts/nas` (unittest, com runner falso; sem ssh, root ou Docker).

Estado em 01/12/2026: o bare de `redemoinho-media` ainda não existe e o repo local não tem remote,
por isso `remote: null` no manifesto; o `--apply` aborta antes de qualquer escrita enquanto esse
remote não existir (preflight de todos os repos). Decisão do Fulano Exemplo: nome do bare antes de clonar
em produção. O clone da instância (`redemoinho-instancia.git`) já existe e está no manifesto.

O `core` (`/srv/redemoinho`) já declara o repo público e a deploy key no manifesto (); enquanto
a aplicação no NAS não for feita, o bare antigo ainda é o que atualiza produção. A ordem e o ponto de
volta estão em [Remote git do redemoinho](#remote-git-do-redemoinho-branch).

A tabela abaixo continua como **referência histórica** do que foi instalado à mão. O que está no
manifesto passa a ser conferido/aplicado pelo `deploy.py`; o que ainda não está (ex.: `daemon.json`,
`sudoers`, `nftables.conf`, `sshd`, CUPS e fstab) segue manual e é o que a tabela registra.

## Sistema

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `/etc/docker/daemon.json` (`data-root` = `/srv/docker`) | `hosts/nas/etc/docker/daemon.json` | `sudo install -m 0644 hosts/nas/etc/docker/daemon.json /etc/docker/daemon.json` e `sudo systemctl restart docker` (derruba os containers por um instante) | sim |
| `/etc/sudoers.d/nas` (sudo estreito: tudo pede senha; `NOPASSWD` só `smartctl -H` dos discos e `ssh-keygen -y` da chave do Beszel; ) | `hosts/nas/etc/sudoers.d/nas` | antes, dar senha ao `nas` (`sudo passwd nas`; sem senha o sudo interativo não funciona); `sudo visudo -c -f hosts/nas/etc/sudoers.d/nas`; `sudo install -m 0440 -o root -g root hosts/nas/etc/sudoers.d/nas /etc/sudoers.d/nas`; `sudo visudo -c`. O `deploy.py` e o `test-espelho.sh` autenticam uma vez (`ssh -t nas sudo -v`) e usam o timestamp global; `backup-mount` e instalação à mão pedem senha (`ssh -t nas sudo ...`) | sim |
| `/etc/ssh/sshd_config.d/10-sem-senha.conf` (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin no`; ) | `hosts/nas/etc/ssh/sshd_config.d/10-sem-senha.conf` | `sudo install -m 0644 -o root -g root hosts/nas/etc/ssh/sshd_config.d/10-sem-senha.conf /etc/ssh/sshd_config.d/10-sem-senha.conf`; `sudo sshd -t` antes; `sudo systemctl reload ssh` (com uma sessão ssh aberta, para reverter se quebrar; reload não derruba sessão) | sim |
| `/etc/nftables.conf` (firewall: tabela `inet nas`, LAN mínima e bloqueio da rede do Docker; ) | `hosts/nas/etc/nftables.conf` | `sudo install -m 0644 -o root -g root hosts/nas/etc/nftables.conf /etc/nftables.conf`; `sudo nft -c -f /etc/nftables.conf` antes; `sudo systemctl restart nftables`. Não usar `flush ruleset` (apaga as regras do Docker). O original do Debian (`flush ruleset` e chains vazias) fica em `~nas/nftables.conf.debian-orig` | sim |
| `/etc/cups/cupsd.conf` (CUPS só na LAN e no loopback, sem painel e sem mDNS; ) | `services/cups/etc/cups/cupsd.conf` | `sudo /srv/redemoinho/services/cups/bin/install.sh` (instala conf e fila; ) | sim |
| `/usr/share/cups/drv/<arquivo-driver>.drv` (modelo <modelo-driver> para o brlaser 6.2.7; ) | `services/cups/etc/cups/drv/<arquivo-driver>.drv` | o mesmo `install.sh` (sai sozinho quando o pacote trouxer o modelo) | sim |
| `/etc/resolv.conf.head` (DNS do host: Quad9 direto, sem depender do AdGuard; ) | `hosts/nas/etc/resolv.conf.head` | `sudo install -m 0644 -o root -g root hosts/nas/etc/resolv.conf.head /etc/resolv.conf.head`; o dhcpcd põe o bloco na frente no próximo lease; para já, `sudo sh -c '{ cat /etc/resolv.conf.head; cat /etc/resolv.conf; } > /etc/resolv.conf.tmp && mv /etc/resolv.conf.tmp /etc/resolv.conf'` | sim |
| `/etc/systemd/system/nas-dns-ll.service` (`<dns-ipv6-ll>` no `enp3s0`, DNS IPv6 da casa; ) | `hosts/nas/etc/systemd/system/nas-dns-ll.service` | `sudo install -m 0644 -o root -g root hosts/nas/etc/systemd/system/nas-dns-ll.service /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now nas-dns-ll.service` | sim |
| `/etc/systemd/system/nftables.service.d/nas.conf` (drop-in: `ExecStop` só apaga `inet nas`, sem o `flush ruleset` do Debian; ) | `hosts/nas/etc/systemd/system/nftables.service.d/nas.conf` | `sudo install -D -m 0644 -o root -g root hosts/nas/etc/systemd/system/nftables.service.d/nas.conf /etc/systemd/system/nftables.service.d/nas.conf`; `sudo systemctl daemon-reload`; `sudo systemctl enable nftables` | sim |
| `/etc/systemd/system/nas-backup.service` e `.timer` | `services/backup/systemd/` | `sudo install -m 0644 services/backup/systemd/nas-backup.* /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now nas-backup.timer` | sim |
| `/etc/systemd/system/ntfy-heartbeat.service` e `.timer` (heartbeat da central de alertas, a cada 5 min, usuário `nas`; ) | `services/ntfy/systemd/ntfy-heartbeat.service`, `.timer` | `sudo install -m 0644 -o root -g root services/ntfy/systemd/ntfy-heartbeat.service services/ntfy/systemd/ntfy-heartbeat.timer /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now ntfy-heartbeat.timer` (o script é `services/ntfy/bin/heartbeat.sh`, espelhado) | sim |
| `/etc/systemd/system/watch-vps.service` e `.timer` (vigia da VPS com aviso no ntfy.sh, a cada 2 min, usuário `nas`; ) | `hosts/nas/systemd/watch-vps.service`, `.timer` | `sudo install -m0644 -o root -g root hosts/nas/systemd/watch-vps.service hosts/nas/systemd/watch-vps.timer /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now watch-vps.timer` (o script é `hosts/nas/bin/watch-vps.sh`, espelhado; sai pelo Syncthing em `/srv/redemoinho/hosts/nas/bin/`) | sim |
| `/etc/systemd/system/docker.service.d/requires-media.conf` | `redemoinho-media/services/media/systemd/docker-requires-media.conf` | no checkout de `redemoinho-media`: `sudo install -D -m 0644 services/media/systemd/docker-requires-media.conf /etc/systemd/system/docker.service.d/requires-media.conf`; `sudo systemctl daemon-reload` (o cabeçalho do arquivo diz o mesmo) | sim |
| pacote `age` (Debian 13, `apt install age`; 1.2.1) | nenhuma | `sudo apt-get install -y age` (o backup da VPS cifra com ele; ) | não |
| pacotes `cups` 2.4.10 e `printer-driver-brlaser` 6.2.7 () | nenhuma | `sudo /srv/redemoinho/services/cups/bin/install.sh` (instala o que faltar) | não |
| `/usr/local/sbin/backup-mount` (link simbólico) | `redemoinho-media/services/photos/bin/backup-mount.sh` | no checkout de `redemoinho-media`: `sudo ln -s "$PWD/services/photos/bin/backup-mount.sh" /usr/local/sbin/backup-mount` | sim |
| `/etc/fstab`, linha do `/home/fulano` | (sem arquivo; a linha é esta) | `UUID=<uuid> /home/fulano ext4 defaults,noatime,nofail 0 2` (disco B, mídia; `nofail`) | não |

O `/etc/crypttab` está vazio de propósito: o HD de backup (LUKS) não abre no boot; a senha é digitada à mão por
`backup-mount`. As demais linhas do fstab são da instalação (raiz, `/boot/efi`, `/srv`, `/var`, swap).

## Usuário `nas` (systemd --user)

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `~nas/.config/systemd/user/caddy-sync.service` (link) | `hosts/desktop/systemd/caddy-sync.service` | `systemctl --user link /srv/redemoinho/hosts/desktop/systemd/caddy-sync.service` | sim |
| `~nas/.config/systemd/user/caddy-sync.timer` (link) | `hosts/desktop/systemd/caddy-sync.timer` | `systemctl --user link /srv/redemoinho/hosts/desktop/systemd/caddy-sync.timer`; `systemctl --user enable --now caddy-sync.timer` | sim |
| `~nas/.config/systemd/user/caddy-sync.service.d/nas.conf` | `hosts/nas/systemd/user/caddy-sync.service.d/nas.conf` | `install -D -m 0644 hosts/nas/systemd/user/caddy-sync.service.d/nas.conf ~/.config/systemd/user/caddy-sync.service.d/nas.conf`; `systemctl --user daemon-reload` (troca o `ExecStart` para `--node nas`) | sim |
| `~nas/.config/systemd/user/uptime-kuma-vigia.service` e `.timer` (vigia de containers, HD e SMART para o Kuma, a cada 5 min;  e 145) | `services/uptime-kuma/systemd/uptime-kuma-vigia.service`, `.timer` | `systemctl --user link` dos dois, `systemctl --user daemon-reload`, `systemctl --user enable --now uptime-kuma-vigia.timer` (só depois dos monitores Push existirem) | sim |

## Usuário `tizen` (watchdog da TV, )

Unit de **usuário** (não entra em `/etc/systemd/system`, por isso não está em `deploy.yaml`):
o `install.sh` do stack é a fonte e o instalador. Roda como `tizen`, sem root, e reaplica
`tv-root-apply --only ota,privacy` a cada boot da TV.

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `/etc/systemd/user/tv-root-watchdog.service` | `services/tizenlite-watchdog/systemd/tv-root-watchdog.service` | `sudo /srv/redemoinho/services/tizenlite-watchdog/install.sh` (também instala `/usr/local/lib/tizenlite-watchdog/`, `/usr/local/bin/{tv-root,tv-root-watchdog,samsung-tv-root,tv-root-apply}`, o usuário `tizen` e `/etc/default/tv-root`) | não (instalado pelo `install.sh`; versões e sha256 no README do stack) |
| `sdb` (Samsung, Tizen Studio) | nenhuma | copiar para `/usr/local/bin/sdb` (download da Samsung; não é do repo) | não |

Detalhe, passos que só o Fulano Exemplo faz (sdb, Host PC IP, porta 26101, DHCP) e validação:
`services/tizenlite-watchdog/README.md`.

## Remote git do redemoinho (, 01/12/2026)

`/srv/redemoinho` é um clone do repo público `git@github.com:org-exemplo/redemoinho.git`
(branch `main`), por SSH com deploy key só de leitura. O deploy do dia a dia é `python3
hosts/nas/deploy.py --apply` no desktop: ele exige o `origin` já migrado, mantém o `core.sshCommand`
na chave e faz `pull --ff-only`, sem bare e sem hook `post-receive` no caminho. O bare antigo
`/home/fulano/Apps/git/redemoinho.git` não alimenta mais produção depois da migração e pode ser
arquivado; até lá, ele segue como está para permitir a volta.

| No NAS | Fonte | Como instalar |
|---|---|---|
| `/srv/redemoinho` (clone, dono `nas`) | repo público | `python3 hosts/nas/deploy.py --apply`; `origin` = URL pública e `core.sshCommand` = `ssh -i /home/nas/.ssh/redemoinho_deploy -o IdentitiesOnly=yes` |
| `~nas/.ssh/redemoinho_deploy` (privada, `0600`) e `.pub` | nenhuma (gerada no NAS) | do desktop: `ssh nas 'bash -s' < hosts/nas/bin/setup-deploy-key.sh` (roda como `nas`, sem sudo) |
| `~nas/.ssh/known_hosts`, linha do `github.com` | nenhuma | `ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts`; conferir a fingerprint publicada pelo GitHub antes |

Autenticação:

- A deploy key é ed25519, gerada no NAS pelo `setup-deploy-key.sh`; a privada fica só em
  `~nas/.ssh/redemoinho_deploy` (`0600`) e a pública vai para GitHub > Settings > Deploy keys, **sem**
  "Allow write access" (só leitura).
- O repo guarda só o caminho da chave (`ssh_key` em `deploy.yaml`), nunca a chave. O `deploy.py`
  mantém `core.sshCommand` no clone; um `git pull` manual em `/srv/redemoinho` usa a mesma chave sem
  variável de ambiente.
- O `known_hosts` do usuário `nas` precisa ter a chave do `github.com` antes do primeiro `pull`: o
  `deploy.py` roda por `ssh` sem terminal, e host desconhecido falha em vez de perguntar.

### Preparação e aplicação

Esta fatia é preparatória: muda `hosts/nas/deploy.yaml`, o `deploy.py`, os scripts de chave e migração,
o `test-espelho.sh` e esta documentação. Nada no NAS é tocado por ela; o deploy antigo continua igual
até a aplicação. A ordem abaixo assume que o `main` público já passou pelo 256 e contém este commit.

A aplicação no NAS depende do : o `main` público precisa estar atualizado com o histórico
sanitizado. O checkout local é o histórico pré-rewrite (com `dotfiles/secrets.enc.yaml` e dados reais)
e não é empurrado para o repo público; quem publica o snapshot sanitizado é o 256. Daqui em diante, o
checkout local serve para rodar o `deploy.py` e mandar os scripts por stdin, não para push no público.

No NAS, em quatro passos (o primeiro gera a chave, o segundo imprime a pública para o GitHub, o
terceiro semeia o `known_hosts` e o quarto testa a leitura):

```sh
ssh nas 'bash -s' < hosts/nas/bin/setup-deploy-key.sh
ssh nas cat ~/.ssh/redemoinho_deploy.pub
ssh nas 'ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts'
ssh nas 'GIT_SSH_COMMAND="ssh -i /home/nas/.ssh/redemoinho_deploy -o IdentitiesOnly=yes" git ls-remote git@github.com:org-exemplo/redemoinho.git main'
```

No desktop, migrar o clone e aplicar:

```sh
ssh nas 'bash -s' < hosts/nas/bin/migrate-public-remote.sh
python3 hosts/nas/deploy.py --apply
ssh nas git -C /srv/redemoinho remote -v
bash hosts/nas/test-espelho.sh
```

O `migrate-public-remote.sh` roda uma vez: exige o clone limpo e no `main`, confere a deploy key,
busca o `main` público e faz `reset --hard` para ele (o histórico público foi reescrito, então não há
fast-forward do clone antigo). Depois disso o `deploy.py --apply` é idempotente e só faz `pull
--ff-only`, como no dia a dia; enquanto o `origin` ainda for o bare, o `--apply` aborta no preflight e
manda rodar a migração. Depois da migração, não empurre mais para `nas`: o bare antigo tem outro
histórico e reverteria o clone. A atualização do repo público é do 256; o checkout local, que é o
histórico pré-rewrite, não empurra para ele. Se a migração parar antes do `reset`, o clone segue no
commit antigo e produção não cai; para voltar ao caminho antigo enquanto o bare existir:

```sh
ssh nas 'git -C /srv/redemoinho remote set-url origin /home/fulano/Apps/git/redemoinho.git && git -C /srv/redemoinho config --unset core.sshCommand'
```

Só depois de `remote -v` e `test-espelho.sh` limpos, o bare antigo pode ser arquivado (decisão do
Fulano Exemplo; ele contém dado pessoal e o backup em B2 segue a política do `services/backup`):

```sh
ssh nas 'mv /home/fulano/Apps/git/redemoinho.git /home/fulano/Apps/git/redemoinho.git.arquivado-20261201'
```

Depois do arquivamento, o remote `nas` do checkout do desktop não serve mais para push; a atualização
do repo público é do 256 e o deploy continua por `deploy.py --apply`. O checkout local, que é o
histórico pré-rewrite, não empurra para o público.

Backup do bare: `services/backup/bin/backup-git.sh` (HD e B2); arquivar o bare é decisão do Fulano Exemplo e
inclui decidir o que fazer com a cópia no B2.

## Stacks Docker Compose

Cada stack roda a partir de `/srv/redemoinho/services/<stack>/` (ou `hosts/<host>/`): `/srv/redemoinho` é um
clone do repo público, dono `nas`, que o `deploy.py --apply` avança (; antes era um bare local
com hook `post-receive`, , e antes disso `/srv/home`, link para as pastas do Syncthing). Mudou
compose ou arquivo montado: depois que o 256 atualizar o `main` público, rode `python3
hosts/nas/deploy.py --apply` no desktop; ele faz o `pull --ff-only` e sobe só o stack que mudou. Os
stacks de mídia (`books`, `photos`, `streaming` e `media`) vêm do clone do repo `redemoinho-media`.
Os containers e os projetos Compose em execução (27/11/2026):

| Projeto | Arquivos (mesmo caminho no repo) | Segredo fora do repo | Nota |
|---|---|---|---|
| `caddy` | `services/caddy/compose.yaml`, `Dockerfile` | `~nas/.config/caddy/.env` | Site em `~nas/.config/caddy/site/`: `desktop-nas.caddy` e `admin-ips.caddy`, gerados por `hosts/desktop/scripts/render.py` (`caddy-sync --node nas`); não espelhados aqui. |
| `books` | `redemoinho-media/services/books/compose.yaml`, `Dockerfile` | nenhum | nenhuma |
| `photos` | `redemoinho-media/services/photos/docker-compose.yml`, `README.md` | `~nas/.config/photos/.env`, `~nas/.config/photos/photos.json` | `photos.json` é gerado por `redemoinho-media/services/photos/render-config.sh` no desktop. |
| `infra-desktop` (stack `services/media`) | `redemoinho-media/services/media/compose.yaml`, `media-env.sh`, `subtitles-init/10-animetosho.sh` | `~nas/.config/media/.env` | O nome do projeto ficou com o de quando a stack estava no desktop. |
| `streaming` | `redemoinho-media/services/streaming/compose.yaml` | nenhum | nenhuma |
| `visualizer` | `instance/services/visualizer/compose.yaml`, `Caddyfile`, `api/`, `README.md` | nenhum | PWA do Visualizador (, desde 29/11/2026; saiu do desktop) e API REST (). Containers `visualizer` (Caddy, `127.0.0.1:8092`) e `visualizer-api` (Python + yt-dlp/ffmpeg, sem porta no host; Caddy fala `api:8093`). Biblioteca em `/home/fulano/Playlists` (fora do Syncthing), copiada do desktop por `instance/services/visualizer/scripts/sync-library.sh`; `:ro` no Caddy e `rw` na API. Sobe/atualiza no checkout da instância: `docker compose -f services/visualizer/compose.yaml up -d --build`. |
| `languagetool` (projeto Compose `infra-languagetool`) | `services/languagetool/compose.yaml`, `README.md` | nenhum | Corretor de textos (LanguageTool 6.8), desde 29/11/2026 (). Porta `127.0.0.1:8081`; o Caddy do NAS atende `languagetool.<dominio>` (`exposure: admin`, sem login, gate de IP). O projeto manteve o nome histórico no NAS; o manifesto preserva para não duplicar o container. |
| `netmap` | `services/netmap/compose.yaml`, `app/index.html`, `README.md` | nenhum | Mapa textual da rede, desde 01/12/2026 (). `caddy:2.11.9-alpine` servindo só arquivo estático em `127.0.0.1:8094`; o Caddy do NAS atende `map.<dominio>` (`exposure: admin`, Authelia e gate de IP). A página é gerada por `services/netmap/build.py` a partir dos YAMLs. |
| `radicale` | `services/radicale/compose.yaml`, `Dockerfile`, `config` | nenhum | nenhuma |
| `vaultwarden` | `services/vaultwarden/compose.yaml`, `README.md` | nenhum (sem `.env`: sem `ADMIN_TOKEN`) | Cofre de senhas, desde 28/11/2026 (). Imagem `vaultwarden/server:1.37.5`. Dados em `/home/fulano/Apps/vaultwarden`; backup em `services/backup/bin/backup-vaultwarden.sh`. |
| `adguard` | `services/adguard/compose.yaml`, `README.md` | nenhum (sem segredo: painel sem login próprio, `users: []`; config em `/home/fulano/Apps/adguard/conf`, gerada pelo AdGuard, não espelhada) | DNS da casa, desde 29/11/2026 (). Imagem `adguard/adguardhome:v1.0.0`, `network_mode: host`: 53 em `<ip-nas-lan>`, `<dns-ipv6-ll>` e tailnet; painel `127.0.0.1:3000` pelo Caddy (`adguard.`). Subir: `services/adguard/README.md`. |
| `ntfy` | `services/ntfy/compose.yaml`, `server.yml`, `README.md` | nenhum (usuário `caddy` e tokens dentro do ntfy; `NTFY_AUTHZ` em `~nas/.config/caddy/internal-auth.env`) | Push da casa, desde 29/11/2026 (). Imagem `binwiederhier/ntfy:v2.38.3`. Porta `127.0.0.1:8093`; login pelo Authelia no Caddy (`exposure: admin`); dados em `/home/fulano/Apps/ntfy`. |
| `uptime-kuma` | `services/uptime-kuma/compose.yaml`, `README.md`, `bin/*.sh`, `systemd/` | `~nas/.config/uptime-kuma/` (tokens de push e do ntfy, 0600) | Painel "está de pé", desde 29/11/2026 (). Imagem `louislam/uptime-kuma:2.5.12`, `network_mode: host`, porta `127.0.0.1:3001`; o Caddy do NAS atende `status.`. Dados em `/home/fulano/Apps/uptime-kuma` (a criar com root). Subir: `services/uptime-kuma/README.md`. |
| `beszel` | `services/beszel/compose.yaml`, `README.md` | `~nas/.config/beszel/` (dir `0700`: `superuser.pass` e `.env` com a chave pública, `0600`); token do ntfy em `~nas/.config/ntfy/beszel.token` | Métricas (hub e agente), desde 29/11/2026 (). Hub em `127.0.0.1:8090`, agente em `127.0.0.1:45876`; dados `/home/fulano/Apps/beszel` (dono `952:944`). Ver `services/beszel/README.md`. |
| `syncthing` | `services/syncthing/compose.yaml` (`README.md` e `stignore` do stack) | nenhum (config e chave de API em `/home/fulano/Apps/syncthing/config`, fora do repo) | Biblioteca () e Códigos, Config, Infra (), desde 28/11/2026 (Harness saiu em 29/11/2026); dist (APKs da suíte + iconpack, ), desde 01/12/2026 (a pasta Apps antiga saiu). Imagem `syncthing/syncthing:2.1.7`. |
| `backup` (sem `up`: roda pela unit `nas-backup`) | `services/backup/compose.yaml`, `bin/*.sh` | `/etc/nas-backup/rclone.conf` | `services/backup/README.md`. |

## Hardlink do Movie-manager/Series-manager ()

O *arr só importa por hardlink quando a raiz de download e a raiz de mídia estão no mesmo
filesystem. O procedimento abaixo confere o filesystem e o import real, sem inventar caminho:
`<download_root>` é o caminho de host montado no Movie-manager/Series-manager como pasta de download (o
`/downloads` do container) e `<media_root>` é o caminho de host da raiz de mídia (`/movies` ou
`/tv`). Os dois saem de `docker inspect` (abaixo). Nada aqui cria unit, root novo ou pasta fixa.

```sh
ssh nas "docker inspect movie-manager series-manager torrent-client --format '{{.Name}}{{range .Mounts}} {{.Source}}->{{.Destination}}{{end}}'"
```

### Prova de filesystem (o comando que o Fulano Exemplo aplica)

Da raiz do repo no desktop, com os dois caminhos reais no lugar dos placeholders:

```sh
ssh nas 'bash -s -- <download_root> <media_root>' < hosts/nas/bin/hardlink-check.sh
```

O `hardlink-check.sh` não é instalado no NAS nem entra no `test-espelho.sh`: vai por `bash -s`, sem
root e sem arquivo novo no servidor.

O script cria `.hardlink-probe.<pid>` na raiz de download, faz o hardlink na raiz de mídia, imprime
`stat -c '%d %i %h %n'` dos dois e apaga os dois arquivos. A conferência é esta:

- `device` igual nas duas raízes; se sair `DIFERENTE: raízes em filesystems distintos`, o hardlink
  não é possível entre elas e o import vai copiar.
- as duas linhas do `stat` com o mesmo inode (`%i`) e `nlink` (`%h`) 2.
- saída final `OK: hardlink no mesmo filesystem`; qualquer outra coisa é falha do item.

A raiz de mídia precisa aceitar escrita pelo usuário `nas` (ou pelo grupo `media`, se o script rodar
com esse grupo). O probe é um arquivo oculto, removido no fim mesmo com erro.

### Import real e log

1. No Movie-manager/Series-manager, Settings > Media Management > **Use Hardlinks instead of Copy** ligado, e Log
   Level `Debug` em Settings > General.
2. Faça um import de teste (Manual Import de um arquivo pequeno) e, antes de o *arr apagar a origem,
   compare o arquivo importado com o original:

```sh
f='<media_root>/<pasta>/<arquivo>'; stat -c '%i %h %n' "$f"; find <download_root> -xdev -inum "$(stat -c '%i' "$f")" -print
```

O aceite é `nlink` 2 no importado e o `find` devolvendo o original na raiz de download. `nlink` 1 ou
`find` vazio significa cópia (ou origem já apagada), não hardlink. O `stat` é a prova; o log só ajuda
a ver o caminho escolhido:

```sh
ssh nas "docker logs movie-manager 2>&1 | grep -iE 'hardlink|copying|cross-device'"
ssh nas "docker logs series-manager 2>&1 | grep -iE 'hardlink|copying|cross-device'"
```

`Hardlinking` confirma o modo; `Copying`, `cross-device link` ou nada de import apontam cópia. O log
`Debug` do *arr é curto e some na rotação, então o `stat` vale mais que ele.

Estado em 01/12/2026 (`~/Biblioteca/Tecnologia/NAS.md`): o Torrent-client baixa no NVMe e a mídia mora
no HDD do `/home/fulano`. O esperado hoje é `device` diferente e cópia, não hardlink. Se o probe
confirmar isso, o aceite do  não está atendido e a saída (mover a raiz de download para o
mesmo filesystem da mídia, ou aceitar a cópia) é decisão do Fulano Exemplo; nenhuma alteração é feita por
este procedimento.

Validação sem NAS: `bash hosts/nas/tests/test_hardlink.sh` (cria dois nomes em `$HOME/.cache`,
confere `stat -c '%i %h'` e o texto desta seção) e `make test-hosts/nas`. No NAS, depois do probe:
`bash hosts/nas/test-espelho.sh`.

## Impressora (CUPS, )

- Fila `<modelo-impressora>`: <marca-impressora> <modelo-impressora> no USB do NAS (`usb://<marca-impressora>/<modelo-impressora>?serial=<serial-impressora>`),
  driver brlaser no modelo <modelo-driver> (`/usr/share/cups/drv/<arquivo-driver>.drv`), compartilhada, A4,
  padrão do servidor. **Não espelhada** de propósito: o PPD e o estado moram em `/etc/cups` e a fila é
  criada/atualizada pelo `install.sh` (rodar de novo não duplica).
- Serve em `http://<ip-nas-lan>:631/printers/<modelo-impressora>`, sem anunciar nada: **sem painel**
  (`WebInterface No`; GET responde “Interface web está desabilitada” e `/admin` dá 426, não 404) e **sem
  mDNS/Avahi** (pacote purgado, 5353 fechada). O cliente Windows chega por IP: na rede 100 direto, na 68
  via NAT. O `cupsd` escuta só `127.0.0.1:631` e `<ip-nas-lan>:631`; não responde na tailnet nem em
  IPv6. O nftables repete: só TCP 631 de `<rede-lan>` na `enp3s0`. O `cups-browsed` (que veio com o
  `cups-filters`) fica desligado: a fila é fixa e não se quer fila dinâmica criada por descoberta.
- O IP vem por DHCP: `<ip-nas-lan>` está reservado na <roteador-principal> (rede 100). Detalhes, cliente novo e desfazer:
  `services/cups/README.md`.

## Dados sincronizados (não são código; instalados à mão)

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `/home/fulano/Apps/syncthing/Biblioteca/.stignore` (sem filtro: a pasta inteira) | `services/syncthing/stignore` | `sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/syncthing/stignore /home/fulano/Apps/syncthing/Biblioteca/.stignore` (o `.stignore` não sincroniza: cada nó tem a sua cópia) | sim |
| `/home/fulano/Apps/syncthing/{Códigos,Config,Infra}/.stignore` (só cache) | `services/syncthing/stignore-pastas` | `sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/syncthing/stignore-pastas /home/fulano/Apps/syncthing/<Nome>/.stignore` (um por pasta; não sincroniza) | sim |

O catálogo que o `caddy-sync --node nas` lê (`/srv/redemoinho/hosts/desktop/services.yaml` e `scripts/render.py`) chega pelo Syncthing; o timer do NAS regera o `desktop-nas.caddy`.

## Segredos (só cito; nunca espelhado nem lido para este índice)

- `/etc/nas-backup/rclone.conf` (`root`, `0600`): chave B2 `nas-backup` () e senha do crypt. Origem:
  `services/backup/README.md`, seção Credencial.
- `~nas/.config/caddy/.env` (`0600`): token da Cloudflare. Fora do repo (`Biblioteca/Tecnologia/README.md`).
- `~nas/.config/caddy/internal-auth.env` (`0600`): também `NTFY_AUTHZ` (Bearer do usuário interno `caddy` no ntfy; ver `services/ntfy/README.md`).
- `~nas/.config/ntfy/alerts-test.token` (`0600`, dir `0700`): token só de escrita do publicador de teste no ntfy. Ver `services/ntfy/README.md`.
- `~nas/.config/ntfy/public-topic` (`0600`): tópico público do ntfy.sh (), cópia do desktop (`~/.config/alerts-app/public-topic`); o vigia `watch-vps` lê. Copiado à mão, nunca impresso.
- `~nas/.config/ntfy/heartbeat.token` (`0600`): token só de escrita em `alerts-heartbeat` (heartbeat da central, , usuário `alerts-heartbeat` do ntfy). Ver `services/ntfy/README.md`, seção Heartbeat.
- `~nas/.config/uptime-kuma/` (dir `0700`): `ntfy.token` (só escrita em `alerts`) e `push-<nome>.token` (monitores Push), `0600`. Ver `services/uptime-kuma/README.md`.
- `~nas/.config/beszel/` (dir `0700`): `superuser.pass` (senha do superusuário do hub) e `.env` (chave pública do hub), `0600`. Ver `services/beszel/README.md`.
- `~nas/.config/ntfy/beszel.token` (`0600`): token só de escrita em `alerts` (usuário `beszel`). Ver `services/ntfy/README.md`.
- `~nas/.config/caddy/internal-auth.env` (`0600`): `SYNCTHING_GUI_AUTH`, senha interna Caddy → Syncthing, gerada no
  NAS. Ver `services/syncthing/README.md`, seção Senha interna.
- `~nas/.config/photos/.env` e `~nas/.config/photos/photos.json` (`0600`): variáveis do compose e segredo do client OIDC.
  Ver `redemoinho-media/services/photos/README.md`.
- `~nas/.config/media/.env` (`0600`): variáveis da stack `media`. Fora do repo (`Biblioteca/Tecnologia/README.md`).
- `/etc/nas-backup/vps_backup_ed25519` (`root`, `0600`; `.pub` ao lado): chave SSH do backup da VPS (), só do
  NAS. A VPS aceita só o comando forçado (`command=`, `from="192.0.2.10"`, `restrict`). `known_hosts_vps` é a chave
  pública da VPS, fixada. Ver `services/backup/README.md`, seção Backup da VPS.
- `~nas/.docker/.token_seed` (e `buildx/`): estado do Docker buildx, com semente de token. Não é config do repo.
- `~nas/.ssh/authorized_keys`: chaves públicas de acesso. Não espelhado. Hoje: `agent_ed25519` do agente
  com `from="192.0.2.10/10"` (só pela tailnet) e a `id_ed25519.pub` do Fulano Exemplo (, 29/11/2026). A
  `nas_ed25519` foi tirada (o agente é a única chave do cliente em `ssh nas`). Revogar: tirar a linha da chave.

## Derivados e restos (não são config; não espelhados)

- `~nas/.local/state/caddy/access.log` (~8 MB): log de acesso do Caddy. `root:nas 0640` (o Caddy roda com grupo 1000, `services/caddy/compose.yaml`; o usuário `nas` lê sem sudo, rotação incluída; ver `services/caddy/README.md`).
- `~nas/dryrun2.log`, `~nas/dryrun3.log`, `~nas/send1.log`: logs de rodadas de teste do backup, de 27/11/2026, fora do
  repo. Apagar é decisão do Fulano Exemplo.
- Volumes e redes Docker (`photos_model-cache`, `backup_default` etc.): estado do Docker, não config.

## Padrão do Debian (não é config própria; sem espelho)

`/etc/sudoers.d/README`, `/etc/cron.d/popularity-contest`, `/etc/cron.daily/*`, `/etc/cron.weekly/man-db`,
`/etc/modprobe.d/intel-microcode-blacklist.conf` (do pacote `intel-microcode`), `/etc/modules-load.d/modules.conf`
(link), `/etc/sysctl.d/README.sysctl`. `/usr/local/bin` vazio. Crontabs de usuário: nenhum.

## Teste de espelho (legado)

O caminho principal agora é `python3 hosts/nas/deploy.py --check`, que cobre repos, units,
drop-ins, symlinks e stacks. O `test-espelho.sh` continua como conferência histórica dos pares
instalados fora do manifesto.

`bash hosts/nas/test-espelho.sh` (da raiz do repo). Compara os pares (NAS × repo) por `ssh nas` +
`sudo cat` + `cmp` e confere o clone: commit, limpeza, `origin` no repo público e `core.sshCommand` da
deploy key. Só imprime caminhos e veredito. Sai com 1 se algo difere.

Desde o , o `sudo cat` do teste **não está na allowlist** do sudoers: ele passa a pedir a senha do `nas` e,
como o script usa `ssh -o BatchMode=yes` (sem tty), falha com “no tty present”. Para rodar, libere `sudo cat` só na hora
(fora da allowlist permanente) ou adapte o teste para uma sessão com `ssh -t`. A automação do NAS não depende dele.

Desde 29/11/2026 () o que roda de `/srv/redemoinho` não é mais comparado arquivo a arquivo: o teste confere que
o clone do NAS está no mesmo commit que o HEAD local e sem mudança local; desde o  confere também que ele
puxa do repo público e que o `core.sshCommand` aponta para a deploy key. Os pares são só o que está instalado fora do
clone (`/etc`, `/usr/local`, units do usuário `nas`, `.stignore` da Biblioteca); o hook `post-receive` saiu da lista
junto com o bare antigo.

- Unit que roda script do espelho chama `/usr/bin/bash <script>`, nunca o script direto: o Syncthing grava tudo
  0644 (`ignorePerms`), e exec direto falha com `203/EXEC`.
