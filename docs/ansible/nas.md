# NAS: o que roda lá e de onde vem

Índice de tudo que está instalado no NAS (`ssh nas`) e não vem só de pacote do Debian. Regra
(`README.md` da raiz): cada arquivo tem fonte no repo; nada mora só no NAS. Arquivo novo instalado no NAS
entra aqui no mesmo passo.

Varredura de leitura feita (`/etc/systemd/system`, `~admin/.config/systemd/user`, `/usr/local/{bin,sbin}`,
`/etc/docker`, `/etc/sudoers.d`, cron, `/etc/modprobe.d`, `/etc/sysctl.d`, fstab, crypttab, containers). Nada foi
instalado nem alterado no NAS.

Os arquivos marcados como **espelho** estão em `ansible/files/local-server/` ou no repo, e o `test-mirror.sh` compara cada um com o
NAS. Segredo não é espelhado: aparece só como caminho.

## Deploy por Ansible

O padrão do repo é Ansible para as três máquinas. O NAS tem o playbook `ansible/playbooks/nas.yml` e os
roles `local_server` (`ansible/roles/local_server`), `local_server_nut` (`ansible/roles/local_server_nut`) e `api`
(`ansible/roles/api`), todos públicos. A instância
guarda **só valor**: o manifesto (`instance/hosts/nas/deploy.yaml`, modelo público
`ansible/files/local-server/deploy.example.yaml`), o inventário e o `host_vars` em
`instance/ansible/inventory/host_vars/nas/` e a config unificada `instance/redemoinho.yaml`.
Nenhum playbook, role, compose, unit ou configuração fica copiado na instância; o valor usado por um
template do role (`local_server_media_mount`, `local_server_apps_root`) vem do `host_vars`. Nada é aplicado sozinho:
a pessoa roda, do checkout:

```sh
redemoinho deploy nas --check                      # só simula
redemoinho deploy nas                              # aplica
redemoinho deploy nas --tags units,stacks          # uma seção

# equivalente direto, da pasta ansible/:
cd ansible
ansible-playbook -i ../instance/ansible/inventory playbooks/nas.yml --check --diff
```

| tag | o que faz |
|---|---|
| `packages` | pacotes apt do manifesto (`package_manager: apt`, `packages`) |
| `repos` | publica a árvore de trabalho do desktop em `path` (sem `.git`, sem outros repos e sem o backlog privado), grava o selo `.redemoinho-artifact` e recusa caminho de dado; sem clone, `pull` ou deploy key |
| `units` | units systemd (cópia ou link para a árvore), `daemon-reload`, enable/start, restart só do que mudou |
| `dropins` | drop-ins; só reinicia o serviço pai com `restart: true` e `restart_target` |
| `files` | cópias da árvore publicada (root:root em `system`) e os arquivos gerados do `redemoinho.yaml` (`nas-dns-ll.env`, `cups.env`, `nftables-lan.nft`, `watch-vps/site.env`); o `--diff` não mostra o conteúdo |
| `system` | `/etc` (`daemon.json`, sshd, `resolv.conf.head`): seção `system_files`, `validate` e `reload` opcionais |
| `sudoers` | seção `sudoers`: `/etc/sudoers.d/<nome>` 0440, validado por `visudo -cf` antes de entrar |
| `credentials` | seção `credentials`: senha do usuário default do papel gerada uma vez no host e os arquivos do Caddy (ver "Credencial injetada"); roda também com `stacks` |
| `obsolete` | seção `obsolete`: apaga o caminho abandonado só quando o `requires` existe; `*` no último pedaço casa nomes, ausente não é erro, `restart_stack` reinicia o stack |
| `symlinks` | `backup-mount` etc. |
| `stacks` | gera o `site.env` de cada stack a partir do `redemoinho.yaml` e roda `docker compose up -d` (ver abaixo) |
| `api` | API do Redemoinho no NAS: copia `apps/redemoinho/backend/`, o compose, os certificados e o `upstream.env`, e sobe o container em loopback (ver abaixo) |
| `firewall` | `nftables.conf` com `nft -c -f`; roda no deploy inteiro quando a instância lista o role e `local_server_firewall_src` está declarado (a tag `firewall` só estreita; sem `never`) |
| `nut` | NUT do nobreak; desligado por `local_server_nut_enabled: false`; ver abaixo |

- **`.env` por stack, sem pasta na instância:** o role lê a config unificada
  `instance/redemoinho.yaml` e escreve `~/.config/<stack>/site.env` (0600) sempre atualizado. O `.env`
  do host (que pode guardar segredo, como a senha do banco de um serviço) nunca é sobrescrito: quando
  existe, entra depois do `site.env` no `--env-file` e vence no mesmo nome. `env_file:` do manifesto
  continua aceito como terceira fonte. Segredo de verdade vem do cofre (sops), do próprio host ou,
  se é efêmero e nasce na VPS, da VPS (abaixo); nunca do repo público. O role confere, antes do `up -d`, variável vazia do compose e volume
  montado na própria árvore.
- **`--check`/`--diff`:** `--check` não escreve; sem artefato publicado ele avisa e encerra o host.
- **O deploy converge ou falha dizendo onde:** cada stack é aplicada isolada (`guarded.yml`): uma que quebra
  não impede as outras. O `up` é `docker compose up -d --wait --wait-timeout`, o próprio Compose esperando
  cada serviço ficar rodando (ou saudável, se há `healthcheck`). Se não ficar, o erro traz o motivo e as
  últimas linhas do log, e no fim o deploy falha uma vez listando todas as stacks. `redemoinho deploy nas`
  sem erro quer dizer: o estado do repo está de pé. O mesmo vale para a VPS (role `stacks`).
- **Caddy:** o container roda `0:1000` sem capacidades; o role garante `~/.local/{share,state}/caddy` com
  grupo 1000 e `2775` o `access.log` como `root:1000 0640` e toda a árvore `~/.local/share/caddy` (certificados, locks) como `root:1000`, o dono que o contêiner precisa.
  Com o artefato, mostra o sha256 que publicaria, os diffs das cópias e os stacks fora do ar.
  Segunda rodada sem mudança dá `changed=0` (testado).
- **NUT (nobreak) desligado:** `local_server_nut_enabled: false` por padrão e a tag `nut` não leva `never`; o opt-in é
  `local_server_nut_enabled: true` na instância (a tag `--tags nut` só estreita o que roda). Chama o `services/local-server/nut/bin/install.sh` já testado (senhas
  nascem no host; token do ntfy por pipe, nunca argv; `no_log`), só se o stack mudou desde a última aplicação.
  Antes de ligar: cabo USB conectado e `ansible-playbook ... --check --tags nut`.
- **Valores reais:** só na instância, em um arquivo (`instance/redemoinho.yaml`) mais o `host_vars` do
  inventário; o público usa `example.test`, `192.0.2.x` e `/CAMINHO/...` (o role recusa manifesto
  com `CAMINHO` ou `CHANGEME`).
- Testes: `make test-ansible` (`tests/ansible/test_nas.py`: roda o role de verdade, local, com árvores git e
  docker falsos).

## API do Redemoinho no NAS (role `api`)

O registro `arch-135` decidiu a API do Redemoinho no NAS, com a VPS só como alternativa de leitura. O
role `api` (`ansible/roles/api`) instala em `/srv/redemoinho-api/`:

| caminho | conteúdo |
|---|---|
| `/srv/redemoinho-api/backend/` | cópia de `apps/redemoinho/backend/` vinda do artefato publicado no NAS |
| `/srv/redemoinho-api/compose.yaml`, `Dockerfile` | container `infra/redemoinho-api:0.2.0`, usuário 10002, `read_only`, `cap_drop: ALL` |
| `/srv/redemoinho-api/certs/` | `ca.pem` e `revoked.txt` do pacote do desktop |
| `/srv/redemoinho-api/etc/upstream.env` | URLs de Beszel e ntfy (loopback); os tokens de leitura vêm do deploy/instância (402/403), vazio = fonte unknown |
| `/srv/redemoinho-api/data/` | SQLite do histórico e da fila de enrollment; `netmap.json` do dashboard |
| `~/.config/caddy/site/redemoinho-ca.pem` | CA do `client_auth` do Caddy do NAS |

O container escuta só em `127.0.0.1:8712` (`REDEMOINHO_API_TRUST_PROXY=1`). O Caddy do NAS atende
`api.<dominio>` na tailnet com `tls { client_auth { mode verify_if_given ... } }`, valida o
certificado quando o aparelho o apresenta, termina o mTLS e repassa o certificado do cliente em
`X-Redemoinho-Client-Cert` (base64 DER) e o IP em `X-Redemoinho-Client-IP`. O placeholder é
`{http.request.tls.client.certificate_der_base64}`, não o PEM: o PEM tem quebras de linha, que o
cabeçalho HTTP/2 recusa (issue caddy#3767), e o Caddy documenta o DER base64 como a forma estável.
O modo é `verify_if_given`, não `require_and_verify`: o `POST /api/enroll` acontece antes de o
aparelho ter certificado, e o Caddy não tem exceção por rota. A API exige o cabeçalho nas rotas
protegidas, só o aceita vindo do loopback, decodifica o DER e reconfere cadeia, validade,
`clientAuth` e revogação; cabeçalho de outra origem é forja e responde 401. O Beszel e o ntfy são
lidos no loopback do próprio NAS, então a antiga aresta `r-api-data` deixa de atravessar a tailnet.

Opt-in e aplicação, da raiz do checkout:

```sh
# uma única vez, no desktop: cria a CA local (pede passphrase)
python3 apps/redemoinho/backend/admin.py init

# o deploy copia a CA pública e a revogação, gera upstream.env e netmap.json,
# sobe o container e deixa o Caddy regerar o site
redemoinho deploy nas --tags api
systemctl --user start caddy-sync.service   # como o dono do Caddy; o timer também o faz
```

O DNS `api.<dominio>` resolve pelo A do `extra-records.json` para o IP da tailnet do NAS
(`LOCAL_SERVER_TAILNET_IP` na instância). O curinga `*.<dominio>` já aponta para o NAS; se existir um A
explícito de `api` no provedor de DNS apontando para a VPS, a pessoa o remove. Sem `LOCAL_SERVER_TAILNET_IP`
na instância, o render não inventa valor: o registro fica como passo da pessoa.

## Aplicar no NAS

O repo público não traz os valores reais deste host (caminho do disco de mídia, rede da LAN, domínio
do vigia, caminho do Beszel). Eles vivem num arquivo só, `instance/redemoinho.yaml`, e o role gera a
partir dele os `.env`/`site.env` e os arquivos de `/etc` no host. Passos, na raiz do checkout no
desktop:

1. Manifesto real existe e sem placeholder: `grep -c CAMINHO instance/hosts/nas/deploy.yaml` deve dar `0`.
   Se faltar, `cp ansible/files/local-server/deploy.example.yaml instance/hosts/nas/deploy.yaml` e troque
   `/CAMINHO/DO/DISCO-DE-MIDIA` pelo caminho do disco (`sed -i 's#/CAMINHO/DO/DISCO-DE-MIDIA#<caminho>#g' instance/hosts/nas/deploy.yaml`).
2. Valores presentes: `ls instance/redemoinho.yaml instance/ansible/inventory/host_vars/nas/vars.yml`.
   O preflight reprova o nome de uma variável obrigatória que falte (nunca o valor).
3. Conferir o que muda: `redemoinho deploy nas --check`.
4. Aplicar: `redemoinho deploy nas`. O role aplica manifesto, units, drop-ins, gera
   `nftables-lan.nft`/`cups.env`/`nas-dns-ll.env` e o `site.env` de cada stack a partir do
   `redemoinho.yaml`, aplica o sudoers (template com `local_server_apps_root`), o drop-in `requires-media.conf`
   (gerado de `local_server_media_mount`, sem reiniciar o Docker) e sobe os stacks.
   Na primeira vez, a conta ainda é a antiga: rode antes `redemoinho deploy nas --login-user <conta-antiga>`
   (o role `admin_user` cria `admin`, move a home e encerra; a rodada seguinte, já como `admin`, converge o resto).
5. Subtitle-fix (decisão da pessoa; o deploy não liga o timer): `systemctl --user enable --now subtitle-fix-worker.timer`, rodado como `admin` no NAS.
6. Conferência do espelho: `NAS_MEDIA_ROOT=<caminho-do-disco> bash tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh`.
7. Segunda rodada sem mudança: `redemoinho deploy nas --check` (o role sai `changed=0`).

## Sistema

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `/etc/docker/daemon.json` (`data-root` = `/srv/docker`) | `ansible/files/local-server/etc/docker/daemon.json` | `sudo install -m 0644 ansible/files/local-server/etc/docker/daemon.json /etc/docker/daemon.json` e `sudo systemctl restart docker` (derruba os containers por um instante) | sim |
| `/etc/sudoers.d/admin` (sudo estreito: tudo pede senha; `NOPASSWD` só `smartctl -H` dos discos e `ssh-keygen -y` da chave do Beszel) | template público `ansible/roles/local_server/templates/sudoers-nas.j2`, preenchido por `local_server_apps_root` | antes, dar senha ao `admin` (`sudo passwd admin`; sem senha o sudo interativo não funciona); o role valida com `visudo -cf` antes de instalar com 0440. O `test-mirror.sh` autentica uma vez (`ssh -t nas sudo -v`) e usam o timestamp global; `backup-mount` e instalação à mão pedem senha (`ssh -t nas sudo...`) | sim |
| `/etc/ssh/sshd_config.d/10-sem-senha.conf` (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin no`) | `ansible/files/local-server/etc/ssh/sshd_config.d/10-sem-senha.conf` | `sudo install -m 0644 -o root -g root ansible/files/local-server/etc/ssh/sshd_config.d/10-sem-senha.conf /etc/ssh/sshd_config.d/10-sem-senha.conf`; `sudo sshd -t` antes; `sudo systemctl reload ssh` (com uma sessão ssh aberta, para reverter se quebrar; reload não derruba sessão) | sim |
| `/etc/nftables.conf` (firewall: tabela `inet nas`, LAN mínima e bloqueio da rede do Docker) | `ansible/files/local-server/etc/nftables.conf` | `sudo install -m 0644 -o root -g root ansible/files/local-server/etc/nftables.conf /etc/nftables.conf`; `sudo nft -c -f /etc/nftables.conf` antes; `sudo systemctl restart nftables`. Não usar `flush ruleset` (apaga as regras do Docker). O original do Debian (`flush ruleset` e chains vazias) fica em `~admin/nftables.conf.debian-orig` | sim |
| `/etc/cups/cupsd.conf` (CUPS só na LAN e no loopback, sem painel e sem mDNS) | `services/local-server/cups/etc/cups/cupsd.conf.in` | `sudo /srv/redemoinho/services/local-server/cups/bin/install.sh` (o role gera `/etc/redemoinho/cups.env` a partir do `instance/redemoinho.yaml`; o script instala conf e fila) | sim |
| `/usr/share/cups/drv/<arquivo-driver>.drv` (modelo <modelo-driver> para o brlaser 6.2.7) | `services/local-server/cups/etc/cups/drv/<arquivo-driver>.drv` | o mesmo `install.sh` (sai sozinho quando o pacote trouxer o modelo) | sim |
| `/etc/resolv.conf.head` (DNS do host: Quad9 direto, sem depender do AdGuard) | `ansible/files/local-server/etc/resolv.conf.head` | `sudo install -m 0644 -o root -g root ansible/files/local-server/etc/resolv.conf.head /etc/resolv.conf.head`; o dhcpcd põe o bloco na frente no próximo lease; para já, `sudo sh -c '{ cat /etc/resolv.conf.head; cat /etc/resolv.conf; } > /etc/resolv.conf.tmp && mv /etc/resolv.conf.tmp /etc/resolv.conf'` | sim |
| `/etc/systemd/system/nas-dns-ll.service` (`<dns-ipv6-ll>` no `enp3s0`, DNS IPv6 da casa) | `ansible/files/local-server/etc/systemd/system/nas-dns-ll.service` | `sudo install -m 0644 -o root -g root ansible/files/local-server/etc/systemd/system/nas-dns-ll.service /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now nas-dns-ll.service` | sim |
| `/etc/systemd/system/nftables.service.d/nas.conf` (drop-in: `ExecStop` só apaga `inet nas`, sem o `flush ruleset` do Debian) | `ansible/files/local-server/etc/systemd/system/nftables.service.d/nas.conf` | `sudo install -D -m 0644 -o root -g root ansible/files/local-server/etc/systemd/system/nftables.service.d/nas.conf /etc/systemd/system/nftables.service.d/nas.conf`; `sudo systemctl daemon-reload`; `sudo systemctl enable nftables` | sim |
| `/etc/systemd/system/nas-backup.service` e `.timer` | `services/local-server/backup/systemd/` | `sudo install -m 0644 services/local-server/backup/systemd/nas-backup.* /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now nas-backup.timer` | sim |
| `/etc/systemd/system/ntfy-heartbeat.service` e `.timer` (heartbeat da central de alertas, a cada 5 min, usuário `admin`) | `services/local-server/ntfy/systemd/ntfy-heartbeat.service`, `.timer` | `sudo install -m 0644 -o root -g root services/local-server/ntfy/systemd/ntfy-heartbeat.service services/local-server/ntfy/systemd/ntfy-heartbeat.timer /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now ntfy-heartbeat.timer` (o script é `services/local-server/ntfy/bin/heartbeat.sh`, espelhado) | sim |
| `/etc/systemd/system/watch-vps.service` e `.timer` (vigia da VPS com aviso no ntfy.sh, a cada 2 min, usuário `admin`;; lê `DOMAIN` de `~admin/.config/watch-vps/site.env`, gerado pelo role a partir de `DOMAIN` do `instance/redemoinho.yaml`) | `ansible/files/local-server/systemd/watch-vps.service`, `.timer` | `sudo install -m0644 -o root -g root ansible/files/local-server/systemd/watch-vps.service ansible/files/local-server/systemd/watch-vps.timer /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now watch-vps.timer` (o script é `ansible/files/local-server/bin/watch-vps.sh`, espelhado; sai pelo Syncthing em `/srv/redemoinho/ansible/files/local-server/bin/`) | sim |
| `/etc/systemd/system/docker.service.d/requires-media.conf` | template público `ansible/roles/local_server/templates/docker-requires-media.conf.j2`, preenchido por `local_server_media_mount` | `redemoinho deploy nas --tags dropins` (sem reiniciar o Docker) | sim |
| pacote `age` (Debian 13, `apt install age`; 1.2.1) | nenhuma | `sudo apt-get install -y age` (o backup da VPS cifra com ele) | não |
| pacotes `cups` 2.4.10 e `printer-driver-brlaser` 6.2.7 | nenhuma | `sudo /srv/redemoinho/services/local-server/cups/bin/install.sh` (instala o que faltar) | não |
| `/usr/local/sbin/backup-mount` (link simbólico) | ver `extras/media/docs/nas.md` (serviço de fotos) | no clone do extras | sim |
| `/etc/fstab`, linha do `~` | (sem arquivo; a linha é esta) | `<uuid-disco> ~ ext4 defaults,noatime,nofail 0 2` (disco B, mídia; `nofail`) | não |
| `/etc/crypttab`, linha `nvme_crypt` do NVMe | `ansible/files/local-server/etc/crypttab` | depois do LUKS2 criado, trocar o placeholder pelo UUID real e `sudo install -m 0600 -o root -g root ansible/files/local-server/etc/crypttab /etc/crypttab`; `sudo update-initramfs -u -k all` | não (template: o UUID é da máquina) |

O `/etc/crypttab` do NAS tem a linha `nvme_crypt` do NVMe. O HD de backup (LUKS) continua fora dele de
propósito: a senha é digitada à mão por `backup-mount` a cada boot. O desenho e o runbook estão em
[Cifra do NVMe](#cifra-do-nvme-item-293-02122026). O `fstab` do sistema novo usa UUID do NVMe e dos discos de
dados: o `sda5` monta em `/mnt/Torrents`, com a raiz do sistema de arquivos dedicada aos torrents, e
`/srv/Torrents` é um bind de `/mnt/Torrents`; `/var` e `/srv` viraram diretórios do LV `system`.

## Cifra do NVMe

Decisão do arquiteto: o disco inteiro é cifrado. O LUKS2 cobre o sistema e a `protected`, com LVM dentro; o
`/boot` fica em claro, porque o GRUB não abre LUKS2 com Argon2id. O destravamento é a senha digitada no
console do NAS (físico hoje; no KVM-over-IP, HDMI + teclado USB HID na tailnet, quando ele existir), não uma
senha de rede. Tang/Clevis saiu do plano. O liga-sozinho depois de queda deixa de valer: o boot para no prompt
até alguém digitar. O HD de backup continua com a senha à mão por `backup-mount` e não entra no `crypttab`.

Estado: o NVMe de 256 GB já está em uso (`nvme0n1`, `TME38MB256`) e o Debian foi copiado do disco A por
`rsync` + `chroot` + GRUB, sem reinstalação. O disco A segue intacto como rollback até a validação completa.
Os comandos destrutivos (`sgdisk --zap-all`, `luksFormat`, `mkfs.ext4`) só rodam depois de backup e com o disco
certo confirmado por `lsblk`.

### Desenho

| Peça | Escolha | Por quê |
|---|---|---|
| Tabela do NVMe | GPT: `p1` 1 GiB ESP (vfat), `p2` 2 GiB `/boot` (ext4, em claro), `p3` o resto | firmware e GRUB leem kernel e initrd sem abrir LUKS; o initramfs abre o resto |
| Cifra | LUKS2 com Argon2id em `p3`, label e mapper `nvme_crypt` | padrão do `cryptsetup`; a senha é digitada, nunca gravada |
| LVM | VG `nas`, LV `system` (ext4, 80 GiB, `/`) e LV `protected` (ext4, o resto, `/mnt/Protected`) | ajustar tamanho sem refazer partição; `protected` separa Radicale, banco e miniaturas de mídia |
| Initramfs | `cryptsetup-initramfs` e a opção `initramfs` na linha do `crypttab` | o hook abre o LUKS antes do root; no Debian 13 a opção explícita garante a inclusão |
| Destrave | senha no console físico (KVM-over-IP quando existir) | sem senha de rede; o KVM fica só na tailnet e no nobreak |
| Recuperação | segunda passphrase no slot 1, fora do NAS; header backup no HD de backup | abre o disco se a senha principal se perder; nada disso fica no repo |

| `crypttab` | `/dev/mapper` | LVM | `fstab` |
|---|---|---|---|
| `nvme_crypt UUID=...` | `/dev/mapper/nvme_crypt` | é o PV do VG `nas`, não monta direto | nenhuma linha |
| | | `/dev/nas/system` | `/` |
| | | `/dev/nas/protected` | `/mnt/Protected` |

### a) Partição e LUKS2

O `/boot` em claro é a parte que o GRUB lê. Só a `p3` é LUKS2; a ESP e o `/boot` não têm dado de aplicação.

```sh
# Confira o disco antes de qualquer escrita: modelo, serial e tamanho.
lsblk -o NAME,SIZE,TYPE,MODEL,SERIAL
sudo apt-get install -y cryptsetup cryptsetup-initramfs lvm2

sudo sgdisk --zap-all /dev/nvme0n1
sudo sgdisk --new=1:0:+1G --typecode=1:ef00 --change-name=1:ESP \
  --new=2:0:+2G --typecode=2:8300 --change-name=2:boot \
  --new=3:0:0 --typecode=3:8309 --change-name=3:nvme_crypt /dev/nvme0n1
sudo partprobe /dev/nvme0n1

# luksFormat pede a passphrase principal no console. Não use --key-file,
# não passe a senha por argv e não a deixe no histórico do shell.
sudo cryptsetup isLuks /dev/nvme0n1p3 ||
  sudo cryptsetup luksFormat --type luks2 --label nvme_crypt /dev/nvme0n1p3
```

### b) LVM dentro do LUKS

O `system` recebe o Debian inteiro (inclusive Docker e `/srv`); o `protected` recebe os dados sensíveis dos
serviços. No NVMe de 256 GB, o `system` ficou com 80 GiB (≈62 GiB livres) e o `protected` com o resto (≈155 GiB).
O disco de torrents não entra aqui: ele é o `sda5`, montado em `/mnt/Torrents`, e `/srv/Torrents` é um bind
dele.

```sh
sudo cryptsetup status nvme_crypt >/dev/null 2>&1 ||
  sudo cryptsetup open /dev/nvme0n1p3 nvme_crypt
sudo pvs /dev/mapper/nvme_crypt >/dev/null 2>&1 ||
  sudo pvcreate /dev/mapper/nvme_crypt
sudo vgs nas >/dev/null 2>&1 ||
  sudo vgcreate nas /dev/mapper/nvme_crypt
sudo lvs nas/system >/dev/null 2>&1 ||
  sudo lvcreate -L 80G -n system nas
sudo lvs nas/protected >/dev/null 2>&1 ||
  sudo lvcreate -l 100%FREE -n protected nas
sudo blkid /dev/nas/system >/dev/null 2>&1 ||
  sudo mkfs.ext4 -L system /dev/nas/system
sudo blkid /dev/nas/protected >/dev/null 2>&1 ||
  sudo mkfs.ext4 -L protected /dev/nas/protected
```

### c) Initramfs e `crypttab`

No sistema novo (ou dentro do `chroot` de (d)), instale o hook, ponha o UUID real na linha do `crypttab` e
regenere o initramfs:

```sh
apt-get install -y --no-install-recommends cryptsetup-initramfs lvm2
LUKS_UUID=$(blkid -s UUID -o value /dev/nvme0n1p3)
sed "s/SUBSTITUIR-PELO-UUID-DO-LUKS/$LUKS_UUID/" \
  /srv/redemoinho/ansible/files/local-server/etc/crypttab > /etc/crypttab
chmod 0600 /etc/crypttab
update-initramfs -u -k all

# O initramfs tem que ter o cryptsetup; confira o kernel mais novo.
kver=$(ls /boot/vmlinuz-* | sort -V | tail -1 | sed 's#.*/vmlinuz-##')
lsinitramfs "/boot/initrd.img-$kver" | grep -m1 -E 'cryptsetup|libcryptsetup'
```

Não há `ansible/files/local-server/etc/cryptsetup-initramfs/conf-hook`: o pacote `cryptsetup-initramfs` já instala o hook e o
binário no initramfs, e `KEYFILE_PATTERN` só serve para incluir keyfile, que não existe aqui. A opção
`initramfs` na linha do `crypttab` é o que garante a abertura antes do root no Debian 13.

### d) Migração do disco A (rsync, chroot e GRUB)

A cópia foi feita do próprio sistema em uso, sem live USB: parar o Docker e os timers, montar os destinos e
copiar com o disco A ainda no ar. O rsync não usa `-x` de propósito: `/srv` e `/var` do disco A são partições
separadas e precisam ser copiadas; os discos de dados e os sistemas de arquivos virtuais ficam de fora por
`--exclude`. O conteúdo de `/srv/Torrents` não é copiado porque continua no `sda5`, que depois vira
`/mnt/Torrents`.

```sh
NEW=/mnt/new
sudo mkdir -p "$NEW" "$NEW/boot" "$NEW/boot/efi" "$NEW/mnt/Protected"
sudo mount /dev/nas/system "$NEW"
sudo mount /dev/nvme0n1p2 "$NEW/boot"
sudo mount /dev/nvme0n1p1 "$NEW/boot/efi"
sudo mount /dev/nas/protected "$NEW/mnt/Protected"

sudo systemctl stop docker.socket docker
sudo rsync -aHAX --numeric-ids --info=progress2 \
  --exclude=/proc --exclude=/sys --exclude=/dev --exclude=/run --exclude=/tmp \
  --exclude=/mnt --exclude=/boot/efi --exclude=/lost+found --exclude=/srv/Torrents \
  / "$NEW/"
sudo mkdir -p "$NEW/tmp" && sudo chmod 1777 "$NEW/tmp"
```

`/swapfile` não é copiado do disco antigo: o swap novo é um arquivo no LV `system`, criado depois (veja o
`fstab` abaixo).

Entre no sistema novo e rode (c), o `fstab` e o GRUB:

```sh
for d in dev proc sys run; do sudo mount --rbind "/$d" "$NEW/$d"; done
sudo chroot "$NEW" /bin/bash
# dentro do chroot:
#   1. rode os comandos de (c), inclusive o update-initramfs
#   2. escreva o fstab com os UUIDs do NVMe e dos discos de dados
ROOT_UUID=$(blkid -s UUID -o value /dev/nas/system)
PROT_UUID=$(blkid -s UUID -o value /dev/nas/protected)
BOOT_UUID=$(blkid -s UUID -o value /dev/nvme0n1p2)
ESP_UUID=$(blkid -s UUID -o value /dev/nvme0n1p1)
MEDIA_UUID=$(blkid -s UUID -o value /dev/sdb1)
TORRENTS_UUID=$(blkid -s UUID -o value /dev/sda5)
cat > /etc/fstab <<EOF
UUID=$ROOT_UUID     /                ext4  defaults,noatime  0 1
UUID=$BOOT_UUID     /boot            ext4  defaults,noatime  0 2
UUID=$ESP_UUID      /boot/efi        vfat  umask=0077        0 2
UUID=$PROT_UUID     /mnt/Protected   ext4  defaults,noatime  0 2
UUID=$MEDIA_UUID    /CAMINHO/DO/DISCO-DE-MIDIA       ext4  defaults,noatime,nofail 0 2
/mnt/Protected/Apps /CAMINHO/DO/DISCO-DE-MIDIA/Apps  none  bind,x-systemd.requires-mounts-for=/mnt/Protected,x-systemd.requires-mounts-for=/CAMINHO/DO/DISCO-DE-MIDIA,nofail 0 0
UUID=$TORRENTS_UUID /mnt/Torrents    ext4  defaults,noatime,nofail 0 2
/mnt/Torrents /srv/Torrents none bind,x-systemd.requires-mounts-for=/mnt/Torrents 0 0
/swapfile           none             swap  sw                0 0
EOF
[ -e /swapfile ] || { fallocate -l 8G /swapfile && chmod 600 /swapfile && mkswap /swapfile; }
apt-get install -y grub-efi-amd64
grub-install --target=x86_64-efi --efi-directory=/boot/efi \
  --bootloader-id=debian --recheck /dev/nvme0n1
update-grub
# teste a passphrase antes de sair; o volume já está aberto, o teste só confere o slot
cryptsetup open --test-passphrase /dev/nvme0n1p3
exit
```

Desmonte e reinicie escolhendo o NVMe no firmware. Mantenha o disco A como está até o primeiro boot e alguns
dias de uso; ele é o ponto de volta. O `sda5` não é apagado: ele entra como `/mnt/Torrents`, com a raiz
dedicada aos torrents, e o bind em `/srv/Torrents`. A raiz do `sda5` ainda tem as pastas do `/srv` antigo
(`docker`, `redemoinho`, `redemoinho-media`, `redemoinho-extras` e `redemoinho-instancia`) como sobra da
migração; elas saem no ajuste descrito abaixo, depois de conferir que as versões vivas estão no LV `system`.
O `/srv` e o `/var` antigos viram diretórios dentro do LV `system`, e o swap antigo vira o
`/swapfile` de 8 GiB (sem hibernação); não replique as linhas antigas do fstab.

O `APPS_ROOT` dos stacks continua `/CAMINHO/DO/DISCO-DE-MIDIA/Apps`: o bind de `/mnt/Protected/Apps` por cima mantém os caminhos
e os compose como estão e põe os dados dos serviços no LV cifrado. Se o `sdb` faltar, o bind não monta
(`nofail`), mas os dados continuam em `/mnt/Protected/Apps` e voltam ao montar o disco.

```sh
for d in dev proc sys run; do sudo umount -R "$NEW/$d"; done
sudo umount "$NEW/boot/efi" "$NEW/boot" "$NEW"
sudo cryptsetup close nvme_crypt
```

No primeiro boot, confira o que abriu:

```sh
lsblk -f
findmnt / /boot /boot/efi /mnt/Protected /CAMINHO/DO/DISCO-DE-MIDIA /mnt/Torrents /srv/Torrents
sudo cryptsetup status nvme_crypt
systemctl --failed
```

### e) Slot de recuperação

Depois do primeiro boot bom, adicione a segunda passphrase. Ela é forte, diferente da principal, e mora num
gerenciador de senhas do `admin` que não dependa do NAS (o Vaultwarden roda dentro do disco cifrado, então não
serve para abrir o próprio disco) e numa cópia em papel lacrado fora do NAS. Não vai para o repo, para o chat,
para argv nem para o histórico do shell.

```sh
sudo cryptsetup luksAddKey /dev/nvme0n1p3   # principal primeiro, recuperação depois
sudo cryptsetup luksDump /dev/nvme0n1p3     # confira os slots 0 e 1
sudo cryptsetup open --test-passphrase --key-slot 1 /dev/nvme0n1p3
```

O header backup ajuda se o header corromper, mas não substitui a passphrase. Guarde-o no HD de backup (que já é
LUKS) e numa cópia offline, com modo `0600`; ele contém material que permite ataque offline à passphrase.

```sh
sudo cryptsetup luksHeaderBackup /dev/nvme0n1p3 \
  --header-backup-file "/mnt/Backup/nvme-luks-header-$(date +%F).img"
sudo chmod 600 /mnt/Backup/nvme-luks-header-*.img
```

Teste a recuperação de verdade: reinicie e digite a passphrase do slot 1, ou abra o disco por um live USB. Se
a recuperação não abrir, o desenho não está pronto. Para tirar um slot perdido, use `luksKillSlot` com o número
certo, nunca por chute.

### f) O que muda no boot

- O boot para no prompt do initramfs (`Please unlock disk nvme_crypt`) e espera a senha no console. Não há SSH,
  Tailscale, Docker, Caddy nem alerta do próprio NAS antes disso.
- Enquanto não houver KVM, o console físico faz o destrave. Com o KVM, ele precisa estar ligado no mesmo nobreak
  do NAS e acessível pela tailnet, com HDMI e USB HID conectados: sem o KVM, uma queda de energia deixa o NAS
  parado mesmo com a energia de volta.
- O liga-sozinho do BIOS pode continuar ligado: ele só leva o NAS até o prompt. O serviço não volta sozinho.
- O HD de backup continua manual: depois do boot, `sudo backup-mount` pede a senha do HD. O serviço de fotos e o timer de
  backup esperam `/mnt/Backup` montado, como hoje.
- Reinício e desligamento também passam pelo prompt no próximo boot. O Uptime Kuma vai marcar o NAS como fora
  durante a janela sem senha; isso é esperado.

Validação desta preparação, sem NAS: `make test-ansible/files/local-server` (ou `pytest tests/tools/desktop/redemoinho-cli/deploy/nas`) e `make test-root`. No
NAS, depois da aplicação: `lsblk -f`, `cryptsetup luksDump`, boot parando no console do KVM e `cryptsetup open`
com a passphrase de recuperação.

### Ajuste do disco de torrents

A raiz do `sda5` precisa ser só dos torrents. O conteúdo de `/mnt/Torrents/Torrents` sobe para
`/mnt/Torrents`, o bind passa a ser `/mnt/Torrents -> /srv/Torrents` e as pastas do `/srv` antigo
(`docker`, `redemoinho`, `redemoinho-media`, `redemoinho-extras`, `redemoinho-instancia`) saem do disco.
O caminho dos serviços continua `/srv/Torrents`, então o cliente de torrents não precisa reaprender os downloads.

Primeiro a parte reversível: parar o que usa `/srv/Torrents`, soltar o bind, mover os torrents para a raiz e
ajustar o `fstab`. As guardas abortam se `/srv` estiver no mesmo disco, se o Docker usar
`/mnt/Torrents` ou se as versões vivas não existirem.

```sh
sudo bash -s <<'EOF'
set -euo pipefail
MNT=/mnt/Torrents
SRC=$MNT/Torrents
BIND=/srv/Torrents

findmnt -no TARGET "$BIND" | grep -qx "$BIND" || { echo "ERRO: $BIND não é o bind"; exit 1; }
[ "$(findmnt -no MAJ:MIN "$BIND")" = "$(findmnt -no MAJ:MIN "$MNT")" ] || { echo "ERRO: $BIND não vem do mesmo disco"; exit 1; }
[ "$(findmnt -no FSROOT "$BIND")" = "/Torrents" ] || { echo "ERRO: o bind não é de $SRC"; exit 1; }
[ "$(stat -c %d /srv)" != "$(stat -c %d "$MNT")" ] || { echo "ERRO: /srv e $MNT no mesmo dispositivo"; exit 1; }
docker info -f '{{.DockerRootDir}}' | grep -qv '^/mnt/Torrents/' || { echo "ERRO: Docker usa $MNT"; exit 1; }
for d in docker redemoinho redemoinho-media redemoinho-extras redemoinho-instancia; do
  test -d "/srv/$d" || { echo "ERRO: falta /srv/$d"; exit 1; }
  if mountpoint -q "$MNT/$d"; then echo "ERRO: $MNT/$d é montagem"; exit 1; fi
done
if mountpoint -q "$SRC"; then echo "ERRO: $SRC é montagem"; exit 1; fi
coll=$(comm -12 <(ls -A "$SRC" | sort) <(ls -A "$MNT" | grep -vx Torrents | sort))
[ -z "$coll" ] || { echo "ERRO: nomes colidem: $coll"; exit 1; }

ids=$(for c in $(docker ps -q); do
  if docker inspect -f '{{range .Mounts}}{{println .Source}}{{end}}' "$c" | grep -qx /srv/Torrents; then echo "$c"; fi
done)
if [ -n "$ids" ]; then docker stop $ids; fi

umount "$BIND"
find "$SRC" -mindepth 1 -maxdepth 1 -exec mv -t "$MNT" -- {} +
rmdir "$SRC"

cp -a /etc/fstab /etc/fstab.bak
sed -i -E 's#^/mnt/Torrents/Torrents([[:space:]]+)/srv/Torrents#/mnt/Torrents\1/srv/Torrents#' /etc/fstab
grep -Eq '^/mnt/Torrents[[:space:]]+/srv/Torrents' /etc/fstab || { echo "ERRO: fstab não bateu"; exit 1; }
systemctl daemon-reload
mkdir -p /srv/Torrents
mount /srv/Torrents
if [ -n "$ids" ]; then docker start $ids; fi

findmnt "$MNT"
findmnt "$BIND"
ls -A "$MNT"
EOF
```

Depois de conferir que `/mnt/Torrents` tem os torrents e que `/srv` tem as versões vivas (`ls -la /srv`,
`docker info`), remova as sobras do disco:

```sh
sudo bash -s <<'EOF'
set -euo pipefail
for d in docker redemoinho redemoinho-media redemoinho-extras redemoinho-instancia; do
  test -d "/srv/$d" || { echo "FALTA /srv/$d; não apague nada"; exit 1; }
  if mountpoint -q "/mnt/Torrents/$d"; then echo "/mnt/Torrents/$d é montagem"; exit 1; fi
done
rm -rf /mnt/Torrents/docker /mnt/Torrents/redemoinho \
  /mnt/Torrents/redemoinho-media /mnt/Torrents/redemoinho-extras \
  /mnt/Torrents/redemoinho-instancia
ls -A /mnt/Torrents
du -sh /mnt/Torrents
EOF
```

O disco A deixa de ser um rollback completo do `/srv`: o sistema antigo ainda sobe, mas sem as pastas
removidas. Se o rollback importar, copie essas pastas para outro lugar antes do `rm -rf`.

### Console de boot: KVM-over-IP

O prompt do LUKS aparece antes de sistema, rede e VNC: num PC comum (a placa do NAS não tem IPMI), só um
KVM-over-IP vê e digita ali. Ele é HDMI + teclado/mouse USB HID + rede, independente do SO, e é o equivalente
ao console da VPS. Requisitos que importam para este desenho:

| requisito | motivo |
|---|---|
| HDMI 1080p60 de captura e USB HID | ver o prompt e digitar a passphrase; o NAS usa a iGPU (Quick Sync) para transcodificação de mídia |
| Controle de power/reset (ATX) | ligar o NAS depois de queda sem ir até ele |
| VNC ou WebRTC no navegador | o Redemoinho embute por WebView; VNC é o caminho mais curto (noVNC) |
| Tailscale/WireGuard e nada de nuvem obrigatória | o console não pode depender de conta de terceiro nem de porta aberta |
| Senha própria e atualização de firmware | é o aparelho mais sensível da casa: digita no bootloader e dá reset |

Candidatos (conferir o firmware atual antes de comprar; a escolha e a compra ficam com o <usuario>):

| modelo | faixa | nota |
|---|---|---|
| PiKVM v4 | ~US$180–300 | mais maduro e open source; VNC + web, Tailscale nativo, ATX |
| JetKVM | ~US$70 | pequeno e barato; console web por WebRTC, Tailscale; ATX opcional |
| GL.iNet Comet (GL-RM1) | ~US$60–90 | console web, ecossistema GL.iNet com Tailscale |
| NanoKVM / BliKVM | ~US$30–100 | baratos; conferir dependência de nuvem e update |

Regras de implantação:

- **Só na tailnet**, sem port forward e sem exposição pública; o admin do KVM restrito aos aparelhos do `admin`
  (ACL do Headscale), como o resto da casa.
- **No mesmo nobreak do NAS** e subindo antes do prompt; se o KVM estiver desligado, o NAS fica parado mesmo
  com a energia de volta, é o modo de falha aceito na decisão de cifrar o disco inteiro.
- **Clipboard desligado** no KVM quando ele oferecer a opção: é por ele que a passphrase trafega.
- **Nenhuma senha no Redemoinho**: a API só faz ponte do console; a passphrase é digitada por você no
  vídeo do KVM, não passa por rota, log, argv nem variável de ambiente.
- **Acesso ao console pelo Redemoinho** exige mTLS de aparelho, enrollment, 2FA e biometria, como toda a API nativa;
  ofuscação de código é custo extra, não controle de segurança.

## Usuário `admin` (systemd --user)

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `~admin/.config/systemd/user/caddy-sync.service` (link) | `ansible/files/trusted-device/systemd/caddy-sync.service` | `systemctl --user link /srv/redemoinho/ansible/files/trusted-device/systemd/caddy-sync.service` | sim |
| `~admin/.config/systemd/user/caddy-sync.timer` (link) | `ansible/files/trusted-device/systemd/caddy-sync.timer` | `systemctl --user link /srv/redemoinho/ansible/files/trusted-device/systemd/caddy-sync.timer`; `systemctl --user enable --now caddy-sync.timer` | sim |
| `~admin/.config/systemd/user/caddy-sync.service.d/nas.conf` | `ansible/files/local-server/systemd/user/caddy-sync.service.d/nas.conf` | `install -D -m 0644 ansible/files/local-server/systemd/user/caddy-sync.service.d/nas.conf ~/.config/systemd/user/caddy-sync.service.d/nas.conf`; `systemctl --user daemon-reload` (troca o `ExecStart` para `--node nas`) | sim |
| `~admin/.config/systemd/user/uptime-kuma-watchdog.service` e `.timer` (vigia de containers, HD e SMART para o Kuma, a cada 5 min) | `services/local-server/uptime-kuma/systemd/uptime-kuma-watchdog.service`, `.timer` | `systemctl --user link` dos dois, `systemctl --user daemon-reload`, `systemctl --user enable --now uptime-kuma-watchdog.timer` (só depois dos monitores Push existirem) | sim |

## `/srv/redemoinho`: artefato do deploy

`/srv/redemoinho` não é clone. O `redemoinho deploy nas` publica ali a árvore de trabalho do checkout
do desktop (sem `.git`, sem os outros repos e sem o backlog privado), e grava o selo
`.redemoinho-artifact` com o sha256 da árvore e `worktree`. O servidor não clona, não faz `pull` e não
tem deploy key. Commit e push são publicação, não deploy.

O repositório nu (*bare*) no NAS, em `~/Apps/git`, é remoto de preservação: a pessoa empurra a instância
(e o que quiser espelhar) para lá, e o backup copia esses repos. Ele não é fonte de arquivo para role
nem para stack; quem precisa de arquivo recebe do artefato.

| No NAS | Fonte | Como publicar |
|---|---|---|
| `/srv/redemoinho` (artefato, dono `admin`) | árvore de trabalho do checkout | `redemoinho deploy nas`; o selo guarda sha256 e `worktree` |

O `test-mirror.sh` compara o sha256 do selo com a árvore de trabalho local (o mesmo tar do deploy).
Para conferir à mão, use o script; ele lista o veredito e não imprime conteúdo.

Não há migração de clone no NAS: o `migrate-public-remote.sh` saiu junto com o clone. Se um NAS antigo
ainda tiver `/srv/redemoinho/.git`, o deploy substitui a árvore e o `.git` não volta. O bare antigo em
`~/Apps/git` continua servindo de preservação.

## Stacks Docker Compose

Cada stack roda a partir de `/srv/redemoinho/services/<stack>/` (ou `ansible/files/<host>/`): `/srv/redemoinho` é a
árvore do artefato, dono `admin`, que o `redemoinho deploy nas` publica. Mudou compose ou arquivo
montado: rode `redemoinho deploy nas`; ele publica a árvore de trabalho e sobe só o stack que mudou. Os
stacks de mídia moram no repo extras (`extras/media/services/`) e são documentados em
`extras/media/docs/nas.md`; o manifesto do núcleo não cita aplicação de mídia.

**O repo é o estado.** Todo deploy sobrescreve a configuração do servidor; lá só persistem os dados.
O `~/.config/<stack>/.env` é gerado (segredo que a pessoa precisa ter vem do cofre, por `stack_secrets`
na instância; segredo efêmero, como o client OIDC, nasce no próprio NAS, por `local_server_oidc_clients` do role e a
seção `oidc_clients` do manifesto, sem cofre), o anterior fica ao lado com data no nome, e `/etc/redemoinho/backup.env` alimenta o backup. Passos de
`echo >> .env` nos docs de serviço não valem mais. Exceção: os stacks em `stack_keep_env`.

Os containers e os projetos Compose em execução:

| Projeto | Arquivos (mesmo caminho no repo) | Segredo fora do repo | Nota |
|---|---|---|---|
| `authelia` | `services/local-server/authelia/compose.yaml`, `configuration.yml`, `redis.conf`, `assets/` | `~admin/.config/authelia/secrets/` (dono 954, `0700`; gerados no NAS) e `users.yml` do cofre | SSO da casa (arch-328): Authelia `4.39.28` em `<IP-tailnet-NAS>:9092` (o 9091 é do Transmission) e o Redis da sessão `redis:8.12.0-alpine` em `127.0.0.1:6379`. Dados em `~/Apps/authelia` (dono 954:944); backup em `services/local-server/backup/bin/backup-authelia.sh`. Ver "SSO no NAS". |
| `apps` | `services/local-server/apps/compose.yaml`, `Dockerfile`, `app.py`, `static/` | nenhum | Página `apps.` (imagem local `infra/apps:0.5.0`, `127.0.0.1:8700`, uid 10001, só leitura). Login `authelia` (admins e guests); o app lê o `Remote-Groups`. `apps.json` e ícones das extensões em `~/Apps/apps`, postos pelo deploy. |
| `caddy` | `services/local-server/caddy/compose.yaml`, `Dockerfile` | `~admin/.config/caddy/.env` | Site em `~admin/.config/caddy/site/`: `desktop-nas.caddy`, `admin-ips.caddy`, `redemoinho-ca.pem`. O Caddyfile é gerado por `tools/desktop/redemoinho-cli/deploy/desktop/render.py` (`caddy-sync --node nas`); a CA do Redemoinho vem do role `api` e não é espelhada; o certificado do servidor é o curinga do Caddy. |
| `api` | `/srv/redemoinho-api/compose.yaml`, `Dockerfile` e `backend/` (do role `api`) | `/srv/redemoinho-api/etc/upstream.env` (`0440`) | API do Redemoinho no loopback `127.0.0.1:8712`; o Caddy do NAS termina o mTLS e repassa o certificado. Dados em `/srv/redemoinho-api/data`; CA e revogação em `/srv/redemoinho-api/certs`. |
| `languagetool` (projeto Compose `infra-languagetool`) | `services/local-server/languagetool/compose.yaml`, `README.md` | nenhum | Corretor de textos (LanguageTool 6.8). Porta `127.0.0.1:8081`; o Caddy do NAS atende `languagetool.<dominio>` (`exposure: admin`, sem login, gate de IP). O projeto manteve o nome histórico no NAS; o manifesto preserva para não duplicar o container. |
| `netmap` | `services/local-server/netmap/compose.yaml`, `app/index.html`, `README.md` | nenhum | Mapa textual da rede. `caddy:2.11.9-alpine` servindo só arquivo estático em `127.0.0.1:8094`, sem rota no Caddy desde o item 475; o mapa vira tela do Redemoinho. A página é gerada por `services/local-server/netmap/build.py` a partir dos YAMLs. |
| `radicale` | `services/local-server/radicale/compose.yaml`, `Dockerfile`, `config` | nenhum | nenhuma |
| `lute` | `services/local-server/lute/compose.yaml`, `Dockerfile`, `config.yml` | nenhum | Lute v3 (leitura de idiomas), imagem `infra/lute:3.10.3`, porta `127.0.0.1:5001`, rota `lute.<dominio>` (`exposure: admin`, authelia). Desligado por padrão: sobe se `SERVICES_ENABLED` o listar; backup em `services/local-server/backup/bin/backup-lute.sh`. |
| `vaultwarden` | `services/local-server/vaultwarden/compose.yaml`, `env.example` | `SSO_CLIENT_SECRET` no `.env` gerado (nasce no NAS, `local_server_oidc_clients`; sem cofre); sem `ADMIN_TOKEN` | Cofre de senhas, SSO pelo OIDC do Authelia com o login próprio como reserva (`docs/services/vaultwarden.md`). Imagem `vaultwarden/server:1.37.5`. Dados em `~/Apps/vaultwarden`; backup em `services/local-server/backup/bin/backup-vaultwarden.sh`. |
| `adguard` | `services/local-server/adguard/compose.yaml`, `README.md` | nenhum (sem segredo: painel sem login próprio, `users: []`; config em `~/Apps/adguard/conf`, gerada pelo AdGuard, não espelhada) | DNS da casa. Imagem `adguard/adguardhome:v1.0.0`, `network_mode: host`: 53 em `<ip-nas-lan>`, `<dns-ipv6-ll>` e tailnet; Redemoinho `127.0.0.1:3000` pelo Caddy (`adguard.`). Subir: `docs/services/adguard.md`. |
| `ntfy` | `services/local-server/ntfy/compose.yaml`, `server.yml`, `README.md` | tokens por consumidor dentro do ntfy, `0600`; sem `NTFY_AUTHZ` no Caddy | Push da casa. Imagem `binwiederhier/ntfy:v2.38.3`. Porta `127.0.0.1:8093`; `exposure: internal` desde o 401 (sem Caddy e sem Authelia); dados em `~/Apps/ntfy`. |
| `uptime-kuma` | `services/local-server/uptime-kuma/compose.yaml`, `README.md`, `bin/*.sh`, `systemd/` | `~admin/.config/uptime-kuma/` (tokens de push e do ntfy, 0600) | Painel "está de pé". Imagem `louislam/uptime-kuma:2.5.12`, `network_mode: host`, porta `127.0.0.1:3001`; `exposure: internal` desde o 401 (sem Caddy e sem Authelia). Dados em `~/Apps/uptime-kuma` (a criar com root). Subir: `docs/services/uptime-kuma.md`. |
| `beszel` | `services/local-server/beszel/compose.yaml`, `README.md` | `~admin/.config/beszel/` (dir `0700`: `superuser.pass` e `.env` com a chave pública, `0600`); token do ntfy em `~admin/.config/ntfy/beszel.token` | Métricas (hub e agente). Hub em `127.0.0.1:8090`, agente em `127.0.0.1:45876`; `exposure: internal` desde o 401. O caminho de leitura do Redemoinho é a pendência do 398/400. Ver `docs/services/beszel.md`. |
| `syncthing` | `services/local-server/syncthing/compose.yaml` (`README.md` e `stignore` do stack) | nenhum (config e chave de API em `~/Apps/syncthing/config`, fora do repo) | Biblioteca e Códigos, Config, Infra (Harness saiu); dist (APKs da suíte + iconpack). Imagem `syncthing/syncthing:2.1.7`. GUI `internal` desde o 401 (sem Caddy/Authelia); o celular sincroniza pelo protocolo em `tcp:22000`. |
| `backup` (sem `up`: roda pela unit `nas-backup`) | `services/local-server/backup/compose.yaml`, `bin/*.sh` | `/etc/nas-backup/rclone.conf` | `docs/services/backup.md`. |

## Credencial injetada (`credentials`)

Para app que só tem login próprio, o Caddy injeta o usuário default do papel (`sec-206`, item 3;
`proxy_login` do catálogo). A seção `credentials` do manifesto (no NAS, vem do fragmento
`extras/media/deploy/nas.yaml`) declara cada um, e o role (`tasks/credentials.yml`) cria:

| caminho no NAS | modo | o que é |
|---|---|---|
| `~admin/.config/redemoinho/secrets/<svc>/<credencial>` | pasta `0700`, arquivo `0600` do `admin` | a senha pura (32 hex, 128 bits), gerada **uma vez** no NAS por `files/secrets-derive.py`; o deploy nunca regera o que existe. `<svc>/<credencial>` vem do `name` (`calibre-admin` é `calibre/admin`). O que estava em `~/.config/app-credentials/<name>` é movido uma vez, sem regerar |
| `~admin/.config/caddy/site/creds/<caddy_file>` (`/etc/caddy/creds/` no Caddy) | pasta `0750`, arquivo `0640`, grupo 1000 | `json_body`: `{"Username":"<user>","Pw":"<senha>"}`; `basic`: `Basic <base64 de user:senha>`. Regravado pelo script a partir da senha (o valor não passa pelo controlador); o Caddy lê a cada pedido, sem reload |
| `~admin/.config/<stack>/<name>.password` (com `stack`, `env`, `owner`) | `0400`, dono `owner` (o uid do app) | a senha pura que o app lê; `<env>=<caminho>` entra no `~/.config/<stack>/.env`. Mudou o arquivo, o stack reinicia |

Ler a senha (TV, emergência): `cat ~/.config/redemoinho/secrets/<svc>/<credencial>` no NAS, como `admin`. Trocar: apagar
esse arquivo e rodar `redemoinho deploy nas` (gera outra, regrava os derivados e reinicia o stack que lê). Voltar:
tirar a entrada de `credentials` e apagar os três arquivos à mão; o deploy não apaga credencial.
Em `--check` nada é gerado. O `caddy-sync.sh` (`gates.py install`) só escreve o Caddyfile e o
`admin-ips.caddy` no `site/`; não apaga a pasta `creds/`.

## Cliente OIDC do Authelia (`local_server_oidc_clients`)

Segredo efêmero de um app que loga pelo OIDC do Authelia (Vaultwarden, Radarr, Immich) nasce no NAS e só mora
aqui (sec-208). O role (`tasks/oidc_clients.yml`, antes das stacks) gera `~admin/.config/oidc-clients/<name>`
(pasta `0700`, arquivo `0600`, 32 bytes em hex), só se faltar, e escreve `<env>=<valor>` no `.env` do `stack`
declarado. O stack `authelia` (tasks/sso.yml) deriva o digest pbkdf2-sha512 para `~/.config/authelia/secrets/<digest>`
(só se faltar ou não conferir, `ansible/files/shared/bin/authelia_digest.py`); o Authelia lê só o digest.
Declaração: `local_server_oidc_clients_core` no role (`vaultwarden`) somado à seção `oidc_clients` do manifesto (o
fragmento `extras/media/deploy/nas.yaml` traz `radarr` e `immich`): `{name, digest, stack, env}` ou, para o app
que lê a config de um arquivo, `{name, digest, stack, file: {repo, template, dest, restart}}`. Com `file`, o
`stack.yml` inclui `tasks/oidc_files.yml` antes do `.env` e do `up -d`: renderiza o template do repo (no
controlador, com `oidc_secret` e `local_server_values`) em `~/<dest>` (`0600`, pasta `0700`, dono o usuário do deploy),
só reescreve se mudou e, se mudou, reinicia só os serviços de `restart`. Sem segredo válido o stack para ali e o
arquivo anterior fica. É assim que o Immich recebe o `immich.json` (`extras/media/services/immich/immich.json.j2`,
`restart: [immich-server]`); a recuperação de emergência (senha local) está no README do Immich.

Perdeu ou quer trocar: apagar o arquivo e rodar `redemoinho deploy nas` (regera, refaz o digest, reinicia o
Authelia e o stack que lê). O valor nunca passa pela VPS nem pelo cofre, nem vai para log ou `--diff`.

## SSO no NAS (Authelia e Redis da sessão)

O Authelia mora no NAS (arch-328): o Caddy do NAS faz `forward_auth` local (`<IP-tailnet-NAS>:9092`) e o Caddy
da VPS só repassa o `auth.<dominio>` público pela tailnet (sec-208; a policy deixa `tag:proxy` alcançar só o
9092 do NAS). O stack `authelia` (tasks/sso.yml, antes do `up -d`; falha só derruba este stack):

**Firewall da 9092** (`ansible/files/local-server/etc/nftables.conf`, tabela `inet nas`): a ACL do Headscale não é a
única barreira. Antes das regras que aceitam tudo da `tailscale0`, da `docker0` e das `br-*`, a 9092 aceita só
`ip saddr $border_server_tailnet_ip` na `tailscale0` (o `BORDER_SERVER_TAILNET_IP` do `redemoinho.yaml`, gravado pelo role em
`/etc/nftables-lan.nft`; só IPv4 passa no assert, para nenhum valor injetar regra) e o loopback (o Caddy do NAS,
`network_mode: host`, chega ao próprio IP da tailnet pelo `lo`). O resto cai: outro nó da tailnet, todo IPv6
(inclusive `fd7a::/48`; o Authelia escuta só no IPv4 da tailnet e o relay da VPS usa esse IPv4), a LAN e os
containers das bridges. O Authelia roda em host network e sem `ports:`: o Docker não publica a 9092, então não
há DNAT nem FORWARD que contorne a cadeia `input` (o teste `tests/ansible/test_nas_firewall.py` reprova se o
compose mudar isso e carrega o ruleset num laboratório `unshare -rn`).

| caminho no NAS | dono e modo | o que é |
|---|---|---|
| `~admin/.config/authelia/secrets/` | `954:944`, pasta `0700`, arquivos `0400` | `authelia_session_secret`, `authelia_storage_key`, `authelia_reset_jwt_secret`, `authelia_oidc_hmac_secret`, `authelia_redis_password` (hex) e `authelia_oidc_jwk.pem` (RSA 4096), gerados só se faltarem; os digests dos clientes OIDC; o digest do Headscale (lido da VPS) |
| `~admin/.config/authelia/secrets/redis_requirepass.conf` | `954:944`, `0444` | `requirepass <senha>`, derivado de `authelia_redis_password`; montado sozinho no Redis (o `redis-server` roda como `redis`) |
| `~admin/.config/authelia/configuration.yml` | `admin`, `0644` | a config do repo com os fragmentos das extensões (`local_server_sso_authelia_fragments`) fundidos no controlador (`merge_extras.py`); sem segredo |
| `~/Apps/authelia/` | `954:944` | `users.yml` (do cofre, `vpn_authelia_users_yml`, `0600`), `db.sqlite3` e `notifications.txt` |
| `~/Apps/authelia-redis/` | do `redis` da imagem | AOF da sessão; descartável, fora do backup |

Mudou algo disso, o stack reinicia antes do `up -d`. Só um arquivo vem da VPS: o digest do Headscale
(`/etc/infra/secrets/headscale/headscale_oidc_client_secret_digest`), conferido no formato `$pbkdf2-sha512$...`;
o segredo em claro do Headscale fica na VPS (é onde ele mora). Sem a VPS e com o digest já aqui, segue com ele.

**Migração única** (`local_server_sso_migrate_from_border_server: true`): sem `db.sqlite3` no NAS, o deploy lê da VPS o banco (snapshot
pela API de backup do sqlite num arquivo `0600` em `/run`, apagado depois), as notificações e os três segredos que o
banco precisa (`authelia_storage_key`, que cifra o banco; `authelia_oidc_hmac_secret` e a JWK, dos tokens OIDC).
Grava os segredos primeiro (sem sobrescrever) e o banco por último, depois do `integrity_check`. O banco guarda o
`sub` OIDC de cada pessoa: um banco novo quebraria os vínculos do Headscale, do Vaultwarden e do Immich, então
VPS inacessível na primeira rodada é falha (nunca sobe vazio). Nada é apagado na VPS (isso é
`redemoinho deploy vps --tags border_server_sso_purge`). A sessão não migra: cada pessoa loga uma vez de novo. Casa nova,
sem SSO antigo: a VPS sem o banco vira instalação limpa (ou `local_server_sso_migrate_from_border_server: false` nos host_vars).

A página `apps` (tasks/apps.yml) recebe o `apps.json` do render do catálogo, feito no controlador com os valores
da casa e os argumentos do `redemoinho deploy nas` (`local_server_apps_render_args`), e os ícones das extensões
(`local_server_apps_extra_icons`, só nome em slug).

## Bind no IP da tailnet no boot

O publish da 8096 do Jellyfin no IP da tailnet e o Caddy (`network_mode: host`) abrem socket num IP que só
existe depois que o `tailscaled` conecta. O Docker não tenta de novo o container cujo publish falhou no boot,
então a instância instala `ansible/files/local-server/etc/sysctl.d/60-ip-nonlocal-bind.conf`
(`net.ipv4.ip_nonlocal_bind = 1`, `system_files`). Ordenar o Docker depois do `tailscaled` não basta: o
serviço pronto não quer dizer IP atribuído, e sem internet no boot o Jellyfin nem subiria para a LAN. Vale no
próximo boot (já: `sudo sysctl --system`). Voltar: tirar a entrada, apagar o arquivo e
`sudo sysctl -w net.ipv4.ip_nonlocal_bind=0`.

## Serviços de mídia

Os stacks, units, segredos e o procedimento de hardlink dos serviços de mídia moram no repo
`redemoinho-extras`, em `extras/media/` (documentação em `extras/media/docs/nas.md`). O núcleo só
aponta: nada de aplicação de mídia aqui.

## Impressora (CUPS)

- Fila `<fila-impressora>`: <marca-impressora> <modelo-impressora> no USB do NAS (`usb://<marca-impressora>/<modelo-impressora>?serial=<serial-impressora>`),
  driver brlaser no modelo <modelo-driver> (`/usr/share/cups/drv/<arquivo-driver>.drv`), compartilhada, A4,
  padrão do servidor. **Não espelhada** de propósito: o PPD e o estado moram em `/etc/cups` e a fila é
  criada/atualizada pelo `install.sh` (rodar de novo não duplica).
- Serve em `http://<ip-nas-lan>:631/printers/<fila-impressora>`, sem anunciar nada: **sem painel**
  (`WebInterface No`; GET responde “Interface web está desabilitada” e `/admin` dá 426, não 404) e **sem
  mDNS/Avahi** (pacote purgado, 5353 fechada). O cliente Windows chega por IP: na rede principal direto, na rede do <roteador-wifi>
  via NAT. O `cupsd` escuta só `127.0.0.1:631` e `<ip-nas-lan>:631`; não responde na tailnet nem em
  IPv6. O nftables repete: só TCP 631 de `<rede-lan>` na `enp3s0`. O `cups-browsed` (que veio com o
  `cups-filters`) fica desligado: a fila é fixa e não se quer fila dinâmica criada por descoberta.
- O IP vem por DHCP: `<ip-nas-lan>` está reservado no <roteador-principal>. Detalhes, cliente novo e desfazer:
  `docs/services/cups.md`.
- Valores da casa (rede da LAN, IP do NAS, link-local do DNS, dados da impressora) não ficam no repo:
  o role gera `/etc/nftables-lan.nft` (`LAN_NET`, `NUT_CLIENT`, `BORDER_SERVER_TAILNET_IP`), `/etc/redemoinho/nas-dns-ll.env`
  (`DNS_LL`) e `/etc/redemoinho/cups.env` (`PRINTER_*`, `LOCAL_SERVER_LAN_IP`, `LAN_NET`) a partir do
  `instance/redemoinho.yaml`; os modelos são `ansible/files/local-server/examples/nftables-lan.example.nft`,
  `ansible/files/local-server/examples/nas-dns-ll.env.example` e `services/local-server/cups/cups.env.example`. Placeholders `<...>`
  nos docs apontam para essas chaves.

## Dados sincronizados (não são código; instalados à mão)

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `~/Apps/syncthing/Biblioteca/.stignore` (sem filtro: a pasta inteira) | `services/local-server/syncthing/stignore` | `sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/local-server/syncthing/stignore ~/Apps/syncthing/Biblioteca/.stignore` (o `.stignore` não sincroniza: cada nó tem a sua cópia) | sim |
| `~/Apps/syncthing/{Códigos,Config,Infra}/.stignore` (só cache) | `services/local-server/syncthing/stignore-pastas` | `sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/local-server/syncthing/stignore-pastas ~/Apps/syncthing/<Nome>/.stignore` (um por pasta; não sincroniza) | sim |

O catálogo que o `caddy-sync --node nas` lê (`/srv/redemoinho/ansible/files/trusted-device/services.yaml` e `scripts/render.py`) chega pelo Syncthing; o timer do NAS regera o `desktop-nas.caddy`. O domínio e os IPs da tailnet vêm de `/etc/redemoinho/caddy.env`, gerado pelo role `nas` a partir do `instance/redemoinho.yaml`; o catálogo público fica só com placeholders (`example.test`, `192.0.2.x`).

## Segredos (só cito; nunca espelhado nem lido para este índice)

- `/srv/redemoinho-api/etc/upstream.env` (`root`, `0440`): URLs do Beszel e do ntfy da API do Redemoinho. Os tokens de leitura são provisionados pelo deploy/instância quando os usuários de leitura existirem (itens 402/403); vazio deixa a fonte `unknown` e nunca é preenchimento manual. Gerado em `instance/api/deploy/` e copiado pelo role `api`; nunca no repo.
- `/etc/nas-backup/rclone.conf` (`root`, `0600`): chave B2 `nas-backup` e senha do crypt. Origem:
  `docs/services/backup.md`, seção Credencial.
- `~admin/.config/caddy/.env` (`0600`): token do provedor de DNS (`DNS_API_TOKEN`). Fora do repo (`Biblioteca/Tecnologia/README.md`).
- `~admin/.config/caddy/internal-auth.env` (`0600`): no NAS, sem as credenciais do ntfy e do Syncthing (401); o arquivo só existe se outro serviço local precisar de uma senha interna.
- `~admin/.config/ntfy/alerts-test.token` (`0600`, dir `0700`): token só de escrita do publicador de teste no ntfy. Ver `docs/services/ntfy.md`.
- `~admin/.config/ntfy/public-topic` (`0600`): tópico público do ntfy.sh, cópia do desktop (`~/.config/alerts-app/public-topic`); o vigia `watch-vps` lê. Copiado à mão, nunca impresso.
- `~admin/.config/ntfy/heartbeat.token` (`0600`): token só de escrita em `alerts-heartbeat` (heartbeat da central, usuário `alerts-heartbeat` do ntfy). Ver `docs/services/ntfy.md`, seção Heartbeat.
- `~admin/.config/uptime-kuma/` (dir `0700`): `ntfy.token` (só escrita em `alerts`) e `push-<nome>.token` (monitores Push), `0600`. Ver `docs/services/uptime-kuma.md`.
- `~admin/.config/beszel/` (dir `0700`): `superuser.pass` (senha do superusuário do hub) e `.env` (chave pública do hub), `0600`. Ver `docs/services/beszel.md`.
- `~admin/.config/ntfy/beszel.token` (`0600`): token só de escrita em `alerts` (usuário `beszel`). Ver `docs/services/ntfy.md`.
- `~admin/.config/caddy/internal-auth.env` (`0600`): sem `SYNCTHING_GUI_AUTH` desde o 401; a GUI do Syncthing
  é interna e usa a senha do próprio `config.xml`. Ver `docs/services/syncthing.md`, seção GUI interna.
- Segredos de mídia: ver `extras/media/docs/nas.md`.
- `/etc/nas-backup/vps_backup_ed25519` (`root`, `0600`; `.pub` ao lado): chave SSH do backup da VPS, só do
  NAS. A VPS aceita só o comando forçado (`command=`, `from="<IP-tailnet>"`, `restrict`). `known_hosts_vps` é a chave
  pública da VPS, fixada. Ver `docs/services/backup.md`, seção Backup da VPS.
- `~admin/.docker/.token_seed` (e `buildx/`): estado do Docker buildx, com semente de token. Não é config do repo.
- `~admin/.ssh/authorized_keys`: chaves públicas de acesso. Não espelhado. Hoje: a `id_ed25519.pub` do
  <usuario>, que adota no deploy e no `ssh nas`. A `nas_ed25519` foi
  tirada; a chave do agente sai daqui. Revogar: tirar a linha da chave.

## Derivados e restos (não são config; não espelhados)

- `~admin/.local/state/caddy/access.log` (~8 MB): log de acesso do Caddy. `root:1000 0640`, aplicado pelo deploy (o Caddy roda com grupo 1000, `services/local-server/caddy/compose.yaml`; o usuário `admin` lê sem sudo, rotação incluída; ver `docs/services/caddy.md`).
- `~admin/dryrun2.log`, `~admin/dryrun3.log`, `~admin/send1.log`: logs de rodadas de teste do backup, fora do
  repo. Apagar é decisão da pessoa.
- Volumes e redes Docker dos serviços extraídos (cache de modelos, `backup_default` etc.): estado do Docker, não config.

## Padrão do Debian (não é config própria; sem espelho)

`/etc/sudoers.d/README`, `/etc/cron.d/popularity-contest`, `/etc/cron.daily/*`, `/etc/cron.weekly/man-db`,
`/etc/modprobe.d/intel-microcode-blacklist.conf` (do pacote `intel-microcode`), `/etc/modules-load.d/modules.conf`
(link), `/etc/sysctl.d/README.sysctl`. `/usr/local/bin` vazio. Crontabs de usuário: nenhum.

## Teste de espelho

`bash tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh` (da raiz do repo). Compara os pares
(NAS × repo) por `ssh nas` + `sudo cat` + `cmp` e confere o sha256 do selo
`/srv/redemoinho/.redemoinho-artifact` contra a árvore de trabalho local. Só imprime caminhos e
veredito. Sai com 1 se algo difere.

, o `sudo cat` do teste **não está na allowlist** do sudoers: ele passa a pedir a senha do `admin` e,
como o script usa `ssh -o BatchMode=yes` (sem tty), falha com “no tty present”. Para rodar, libere `sudo cat` só na hora
(fora da allowlist permanente) ou adapte o teste para uma sessão com `ssh -t`. A automação do NAS não depende dele.

O que roda de `/srv/redemoinho` não é comparado arquivo a arquivo: o teste confere o sha256 do artefato
publicado contra a árvore local. Os pares são só o que está instalado fora da árvore (`/etc`,
`/usr/local`, units do usuário `admin`, `.stignore` da Biblioteca).

- Unit que roda script do espelho chama `/usr/bin/bash <script>`, nunca o script direto: o Syncthing grava tudo
  0644 (`ignorePerms`), e exec direto falha com `203/EXEC`.
