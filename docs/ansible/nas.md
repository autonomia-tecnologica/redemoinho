# NAS: o que roda lá e de onde vem

Índice de tudo que está instalado no NAS (`ssh nas`) e não vem só de pacote do Debian. Regra
(`README.md` da raiz): cada arquivo tem fonte no repo; nada mora só no NAS. Arquivo novo instalado no NAS
entra aqui no mesmo passo.

Varredura de leitura feita (`/etc/systemd/system`, `~nas/.config/systemd/user`, `/usr/local/{bin,sbin}`,
`/etc/docker`, `/etc/sudoers.d`, cron, `/etc/modprobe.d`, `/etc/sysctl.d`, fstab, crypttab, containers). Nada foi
instalado nem alterado no NAS.

Os arquivos marcados como **espelho** estão em `ansible/files/nas/` ou no repo, e o `test-mirror.sh` compara cada um com o
NAS. Segredo não é espelhado: aparece só como caminho.

## Deploy por Ansible (padrão; `deploy.py` é o legado)

O padrão do repo é Ansible para as três máquinas. O NAS tem o playbook `ansible/playbooks/nas.yml` e os
roles `nas` (`ansible/roles/nas`) e `nas_nut` (`ansible/roles/nas_nut`), todos públicos. A instância
guarda **só valor**: o manifesto (`instance/hosts/nas/deploy.yaml`, modelo público
`ansible/files/nas/deploy.example.yaml`), o inventário e o `host_vars` em
`instance/ansible/inventory/host_vars/nas/` e a config unificada `instance/redemoinho.conf`.
Nenhum playbook, role, compose, unit ou configuração fica copiado na instância; o valor usado por um
template do role (`nas_media_mount`, `nas_apps_root`) vem do `host_vars`. Nada é aplicado sozinho:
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
| `repos` | clona se faltar, recusa clone sujo, avança só com `pull --ff-only`; fixa `core.sshCommand` da deploy key |
| `units` | units systemd (cópia ou link para o clone), `daemon-reload`, enable/start, restart só do que mudou |
| `dropins` | drop-ins; só reinicia o serviço pai com `restart: true` e `restart_target` |
| `files` | cópias do clone do host (root:root em `system`) e os arquivos gerados do `redemoinho.conf` (`nas-dns-ll.env`, `cups.env`, `nftables-lan.nft`, `watch-vps/site.env`); o `--diff` não mostra o conteúdo |
| `system` | `/etc` (`daemon.json`, sshd, `resolv.conf.head`): seção `system_files`, `validate` e `reload` opcionais |
| `sudoers` | seção `sudoers`: `/etc/sudoers.d/<nome>` 0440, validado por `visudo -cf` antes de entrar |
| `symlinks` | `backup-mount` etc. |
| `stacks` | gera o `site.env` de cada stack a partir do `redemoinho.conf` e roda `docker compose up -d` (ver abaixo) |
| `firewall` | `nftables.conf` com `nft -c -f`; roda no deploy inteiro quando a instância lista o role e `nas_firewall_src` está declarado (a tag `firewall` só estreita; sem `never`) |
| `nut` | NUT do nobreak; desligado por `nas_nut_enabled: false`; ver abaixo |

- **`.env` por stack, sem pasta na instância:** o role lê a config unificada
  `instance/redemoinho.conf` e escreve `~/.config/<stack>/site.env` (0600) sempre atualizado. O `.env`
  do host (que pode guardar segredo, como a senha do banco do Photos) nunca é sobrescrito: quando
  existe, entra depois do `site.env` no `--env-file` e vence no mesmo nome. `env_file:` do manifesto
  continua aceito como terceira fonte. Segredo de verdade vem do cofre (sops) ou do próprio host;
  nunca do repo público. O role confere, antes do `up -d`, variável vazia do compose e volume
  montado no próprio clone.
- **`--check`/`--diff`:** `--check` não clona nem escreve; sem clone ele avisa e encerra o host. Com clone, mostra
  o `pull` que faria (revisão do remote por `ls-remote`), os diffs das cópias e os stacks fora do ar.
  Segunda rodada sem mudança dá `changed=0` (testado).
- **NUT (nobreak) desligado:** `nas_nut_enabled: false` por padrão e a tag `nut` não leva `never`; o opt-in é
  `nas_nut_enabled: true` na instância (a tag `--tags nut` só estreita o que roda). Chama o `services/nut/bin/install.sh` já testado (senhas
  nascem no host; token do ntfy por pipe, nunca argv; `no_log`), só se o stack mudou desde a última aplicação.
  Antes de ligar: cabo USB conectado e `ansible-playbook ... --check --tags nut`.
- **Valores reais:** só na instância, em um arquivo (`instance/redemoinho.conf`) mais o `host_vars` do
  inventário; o público usa `example.test`, `192.0.2.x` e `/CAMINHO/...` (o role recusa manifesto
  com `CAMINHO` ou `CHANGEME`).
- Testes: `make test-ansible` (`ansible/tests/test_nas.py`: roda o role de verdade, local, com repos git e docker
  falsos).

### Lacunas frente ao `deploy.py` (por isso ele não foi removido)

- `--rollback REV`: o Ansible não tem; o equivalente é fixar a revisão no clone do NAS (`git checkout`) à mão
  e reaplicar com `-e` (ainda não implementado como variável).
- Relatório `--json`/`--plan --offline` e o rótulo IGUAL/DIFERE: o Ansible dá `--check --diff` e o resumo
  `changed=`, sem saída JSON própria.
- Conferência de dono/modo de arquivos já instalados e de `docker compose ps` por stack: o Ansible confere
  conteúdo e modo ao copiar, mas não tem um relatório separado; o `test-mirror.sh` segue sendo o espelho.
- `repos[].local` (clone no desktop) e a checagem de fonte da instância no desktop antes de falar com o NAS: o
  role só olha o clone do host.
- Pacotes `optional`: o role não instala os opcionais (o `deploy.py` só os reportava).
- Ainda manual (fora dos dois): CUPS, fstab, `crypttab`, NUT (preparado, desligado), cifra do NVMe.

Até a pessoa aplicar o playbook uma vez com `--check` e conferir `changed=0` no NAS, o `deploy.py` continua
válido; a seção abaixo descreve o legado.

## Deploy legado (fonte única: `instance/hosts/nas/deploy.yaml` + `deploy.py`)

O deploy do NAS é declarativo: o manifesto real, `instance/hosts/nas/deploy.yaml` (o público traz só o
modelo `ansible/files/nas/deploy.example.yaml`, com placeholders), diz os repos (caminho no NAS e remote), as
units, os drop-ins, os symlinks e os stacks Compose; `ansible/scripts/nas/deploy.py` aplica. Roda no desktop e
fala com o NAS por `ssh nas` (como o `test-mirror.sh`).

```sh
python3 ansible/scripts/nas/deploy.py --check        # só lê; sai 1 se houver drift (padrão)
python3 ansible/scripts/nas/deploy.py --apply        # clona/puxa, instala o que difere, reload/restart e up -d
python3 ansible/scripts/nas/deploy.py --check --json # saída para automação
python3 ansible/scripts/nas/deploy.py --rollback REV # checkout do rev em cada repo e reaplica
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
- Suíte: `make test-ansible/files/nas` (unittest, com runner falso; sem ssh, root ou Docker).

Estado: o bare de `redemoinho-media` ainda não existe e o repo local não tem remote,
por isso `remote: null` no manifesto; o `--apply` aborta antes de qualquer escrita enquanto esse
remote não existir (preflight de todos os repos). Decisão do <usuario>: nome do bare antes de clonar
em produção. O clone da instância (`redemoinho-instancia.git`) já existe e está no manifesto.

O `core` (`/srv/redemoinho`) já declara o repo público e a deploy key no manifesto; enquanto
a aplicação no NAS não for feita, o bare antigo ainda é o que atualiza produção. A ordem e o ponto de
volta estão em [Remote git do redemoinho](#remote-git-do-redemoinho-item-273-01122026).

A tabela abaixo continua como **referência histórica** do que foi instalado à mão. O que está no
manifesto passa a ser conferido/aplicado pelo `deploy.py`; o que ainda não está (ex.: `daemon.json`,
`sudoers`, `nftables.conf`, `sshd`, CUPS e fstab) segue manual e é o que a tabela registra.

## Aplicar no NAS

O repo público não traz os valores reais deste host (caminho do disco de mídia, rede da LAN, domínio
do vigia, caminho do Beszel). Eles vivem num arquivo só, `instance/redemoinho.conf`, e o role gera a
partir dele os `.env`/`site.env` e os arquivos de `/etc` no host. Passos, na raiz do checkout no
desktop:

1. Manifesto real existe e sem placeholder: `grep -c CAMINHO instance/hosts/nas/deploy.yaml` deve dar `0`.
   Se faltar, `cp ansible/files/nas/deploy.example.yaml instance/hosts/nas/deploy.yaml` e troque
   `/CAMINHO/DO/DISCO-DE-MIDIA` pelo caminho do disco (`sed -i 's#/CAMINHO/DO/DISCO-DE-MIDIA#<caminho>#g' instance/hosts/nas/deploy.yaml`).
2. Valores presentes: `ls instance/redemoinho.conf instance/ansible/inventory/host_vars/nas/vars.yml`.
   O preflight reprova o nome de uma variável obrigatória que falte (nunca o valor).
3. Conferir o que muda: `redemoinho deploy nas --check`.
4. Aplicar: `redemoinho deploy nas`. O role aplica manifesto, units, drop-ins, gera
   `nftables-lan.nft`/`cups.env`/`nas-dns-ll.env` e o `site.env` de cada stack a partir do
   `redemoinho.conf`, aplica o sudoers (template com `nas_apps_root`), o drop-in `requires-media.conf`
   (gerado de `nas_media_mount`, sem reiniciar o Docker) e sobe os stacks.
5. Subtitle-fix (decisão da pessoa; o deploy não liga o timer): `systemctl --user enable --now subtitle-fix-worker.timer`, rodado como `nas` no NAS.
6. Conferência do espelho: `NAS_MEDIA_ROOT=<caminho-do-disco> bash ansible/scripts/nas/test-mirror.sh`.
7. Segunda rodada sem mudança: `redemoinho deploy nas --check` (o role sai `changed=0`).

Sem `instance/hosts/nas/deploy.yaml`, `deploy.py` para com `deploy: falta o manifesto real ...` e não fala com o NAS;
`--offline` lê o modelo só para conferir a estrutura.

O `ansible/scripts/nas/deploy.py` é legado e continua servindo de conferência (`--check`, `--apply`,
`--rollback`), mas **não** aplica o drop-in do disco, o sudoers nem os arquivos gerados do
`instance/redemoinho.conf` (`site.env`, `cups.env`, `nftables-lan.nft`, `nas-dns-ll.env`): isso é do role
`nas`. O caminho é `redemoinho deploy nas`.

## Sistema

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `/etc/docker/daemon.json` (`data-root` = `/srv/docker`) | `ansible/files/nas/etc/docker/daemon.json` | `sudo install -m 0644 ansible/files/nas/etc/docker/daemon.json /etc/docker/daemon.json` e `sudo systemctl restart docker` (derruba os containers por um instante) | sim |
| `/etc/sudoers.d/nas` (sudo estreito: tudo pede senha; `NOPASSWD` só `smartctl -H` dos discos e `ssh-keygen -y` da chave do Beszel) | template público `ansible/roles/nas/templates/sudoers-nas.j2`, preenchido por `nas_apps_root` | antes, dar senha ao `nas` (`sudo passwd nas`; sem senha o sudo interativo não funciona); o role valida com `visudo -cf` antes de instalar com 0440. O `deploy.py` e o `test-mirror.sh` autenticam uma vez (`ssh -t nas sudo -v`) e usam o timestamp global; `backup-mount` e instalação à mão pedem senha (`ssh -t nas sudo...`) | sim |
| `/etc/ssh/sshd_config.d/10-sem-senha.conf` (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin no`) | `ansible/files/nas/etc/ssh/sshd_config.d/10-sem-senha.conf` | `sudo install -m 0644 -o root -g root ansible/files/nas/etc/ssh/sshd_config.d/10-sem-senha.conf /etc/ssh/sshd_config.d/10-sem-senha.conf`; `sudo sshd -t` antes; `sudo systemctl reload ssh` (com uma sessão ssh aberta, para reverter se quebrar; reload não derruba sessão) | sim |
| `/etc/nftables.conf` (firewall: tabela `inet nas`, LAN mínima e bloqueio da rede do Docker) | `ansible/files/nas/etc/nftables.conf` | `sudo install -m 0644 -o root -g root ansible/files/nas/etc/nftables.conf /etc/nftables.conf`; `sudo nft -c -f /etc/nftables.conf` antes; `sudo systemctl restart nftables`. Não usar `flush ruleset` (apaga as regras do Docker). O original do Debian (`flush ruleset` e chains vazias) fica em `~nas/nftables.conf.debian-orig` | sim |
| `/etc/cups/cupsd.conf` (CUPS só na LAN e no loopback, sem painel e sem mDNS) | `services/cups/etc/cups/cupsd.conf.in` | `sudo /srv/redemoinho/services/cups/bin/install.sh` (o role gera `/etc/redemoinho/cups.env` a partir do `instance/redemoinho.conf`; o script instala conf e fila) | sim |
| `/usr/share/cups/drv/<arquivo-driver>.drv` (modelo <modelo-driver> para o brlaser 6.2.7) | `services/cups/etc/cups/drv/<arquivo-driver>.drv` | o mesmo `install.sh` (sai sozinho quando o pacote trouxer o modelo) | sim |
| `/etc/resolv.conf.head` (DNS do host: Quad9 direto, sem depender do AdGuard) | `ansible/files/nas/etc/resolv.conf.head` | `sudo install -m 0644 -o root -g root ansible/files/nas/etc/resolv.conf.head /etc/resolv.conf.head`; o dhcpcd põe o bloco na frente no próximo lease; para já, `sudo sh -c '{ cat /etc/resolv.conf.head; cat /etc/resolv.conf; } > /etc/resolv.conf.tmp && mv /etc/resolv.conf.tmp /etc/resolv.conf'` | sim |
| `/etc/systemd/system/nas-dns-ll.service` (`<dns-ipv6-ll>` no `enp3s0`, DNS IPv6 da casa) | `ansible/files/nas/etc/systemd/system/nas-dns-ll.service` | `sudo install -m 0644 -o root -g root ansible/files/nas/etc/systemd/system/nas-dns-ll.service /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now nas-dns-ll.service` | sim |
| `/etc/systemd/system/nftables.service.d/nas.conf` (drop-in: `ExecStop` só apaga `inet nas`, sem o `flush ruleset` do Debian) | `ansible/files/nas/etc/systemd/system/nftables.service.d/nas.conf` | `sudo install -D -m 0644 -o root -g root ansible/files/nas/etc/systemd/system/nftables.service.d/nas.conf /etc/systemd/system/nftables.service.d/nas.conf`; `sudo systemctl daemon-reload`; `sudo systemctl enable nftables` | sim |
| `/etc/systemd/system/nas-backup.service` e `.timer` | `services/backup/systemd/` | `sudo install -m 0644 services/backup/systemd/nas-backup.* /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now nas-backup.timer` | sim |
| `/etc/systemd/system/ntfy-heartbeat.service` e `.timer` (heartbeat da central de alertas, a cada 5 min, usuário `nas`) | `services/ntfy/systemd/ntfy-heartbeat.service`, `.timer` | `sudo install -m 0644 -o root -g root services/ntfy/systemd/ntfy-heartbeat.service services/ntfy/systemd/ntfy-heartbeat.timer /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now ntfy-heartbeat.timer` (o script é `services/ntfy/bin/heartbeat.sh`, espelhado) | sim |
| `/etc/systemd/system/watch-vps.service` e `.timer` (vigia da VPS com aviso no ntfy.sh, a cada 2 min, usuário `nas`;; lê `DOMAIN` de `~nas/.config/watch-vps/site.env`, gerado pelo role a partir de `DOMAIN` do `instance/redemoinho.conf`) | `ansible/files/nas/systemd/watch-vps.service`, `.timer` | `sudo install -m0644 -o root -g root ansible/files/nas/systemd/watch-vps.service ansible/files/nas/systemd/watch-vps.timer /etc/systemd/system/`; `sudo systemctl daemon-reload`; `sudo systemctl enable --now watch-vps.timer` (o script é `ansible/scripts/nas/bin/watch-vps.sh`, espelhado; sai pelo Syncthing em `/srv/redemoinho/ansible/scripts/nas/bin/`) | sim |
| `/etc/systemd/system/docker.service.d/requires-media.conf` | template público `ansible/roles/nas/templates/docker-requires-media.conf.j2`, preenchido por `nas_media_mount` | `redemoinho deploy nas --tags dropins` (sem reiniciar o Docker) | sim |
| pacote `age` (Debian 13, `apt install age`; 1.2.1) | nenhuma | `sudo apt-get install -y age` (o backup da VPS cifra com ele) | não |
| pacotes `cups` 2.4.10 e `printer-driver-brlaser` 6.2.7 | nenhuma | `sudo /srv/redemoinho/services/cups/bin/install.sh` (instala o que faltar) | não |
| `/usr/local/sbin/backup-mount` (link simbólico) | `redemoinho-media/services/photos/bin/backup-mount.sh` | no checkout de `redemoinho-media`: `sudo ln -s "$PWD/services/photos/bin/backup-mount.sh" /usr/local/sbin/backup-mount` | sim |
| `/etc/fstab`, linha do `~` | (sem arquivo; a linha é esta) | `<uuid-disco> ~ ext4 defaults,noatime,nofail 0 2` (disco B, mídia; `nofail`) | não |
| `/etc/crypttab`, linha `nvme_crypt` do NVMe | `ansible/files/nas/etc/crypttab` | depois do LUKS2 criado, trocar o placeholder pelo UUID real e `sudo install -m 0600 -o root -g root ansible/files/nas/etc/crypttab /etc/crypttab`; `sudo update-initramfs -u -k all` | não (template: o UUID é da máquina) |

Hoje o `/etc/crypttab` do NAS está vazio: o NVMe ainda não chegou e o HD de backup (LUKS) não abre no boot,
porque a senha é digitada à mão por `backup-mount`. O espelho `ansible/files/nas/etc/crypttab` já traz a linha do NVMe
para quando ele chegar; o desenho e o runbook estão em [Cifra do NVMe](#cifra-do-nvme-item-293-02122026). As
demais linhas do fstab são da instalação (raiz, `/boot/efi`, `/srv`, `/var`, swap).

## Cifra do NVMe

Decisão do arquiteto: quando o NVMe chegar, o disco inteiro é cifrado. O LUKS2 cobre o sistema e a
`protegida`, com LVM dentro; o `/boot` fica em claro, porque o GRUB não abre LUKS2 com Argon2id. O destravamento
é a senha digitada no console do KVM-over-IP (HDMI + teclado USB HID na tailnet), não uma senha de rede.
Tang/Clevis saiu do plano. O liga-sozinho depois de queda deixa de valer: o boot para no prompt até alguém
digitar. O HD de backup continua com a senha à mão por `backup-mount` e não entra no `crypttab`.

Estado: o NVMe ainda não chegou e o Debian roda no disco A (500 GB), sem cifra. Nada aqui é
aplicado pela sessão; o runbook é para o <usuario>, com o KVM ligado no nobreak e testado antes. Os comandos
destrutivos (`sgdisk --zap-all`, `luksFormat`, `mkfs.ext4`) só rodam depois de backup e com o disco certo
confirmado por `lsblk`.

### Desenho

| Peça | Escolha | Por quê |
|---|---|---|
| Tabela do NVMe | GPT: `p1` 1 GiB ESP (vfat), `p2` 2 GiB `/boot` (ext4, em claro), `p3` o resto | firmware e GRUB leem kernel e initrd sem abrir LUKS; o initramfs abre o resto |
| Cifra | LUKS2 com Argon2id em `p3`, label e mapper `nvme_crypt` | padrão do `cryptsetup`; a senha é digitada, nunca gravada |
| LVM | VG `nas`, LV `sistema` (ext4, `/`) e LV `protegida` (ext4, `/mnt/Protegida`) | ajustar tamanho sem refazer partição; `protegida` separa Radicale, banco e miniaturas do Photos |
| Initramfs | `cryptsetup-initramfs` e a opção `initramfs` na linha do `crypttab` | o hook abre o LUKS antes do root; no Debian 13 a opção explícita garante a inclusão |
| Destrave | senha no console do KVM | sem senha de rede; o KVM fica só na tailnet e no nobreak |
| Recuperação | segunda passphrase no slot 1, fora do NAS; header backup no HD de backup | abre o disco se a senha principal se perder; nada disso fica no repo |

| `crypttab` | `/dev/mapper` | LVM | `fstab` |
|---|---|---|---|
| `nvme_crypt UUID=...` | `/dev/mapper/nvme_crypt` | é o PV do VG `nas`, não monta direto | nenhuma linha |
| | | `/dev/nas/sistema` | `/` |
| | | `/dev/nas/protegida` | `/mnt/Protegida` |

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

O `sistema` recebe o Debian inteiro (inclusive Docker e `/srv`); a `protegida` recebe os dados que não podem
ficar na mídia sem cifra. O tamanho de 250 GiB do `sistema` serve para NVMe de 500 GB; ajuste antes de criar.

```sh
sudo cryptsetup status nvme_crypt >/dev/null 2>&1 ||
  sudo cryptsetup open /dev/nvme0n1p3 nvme_crypt
sudo pvs /dev/mapper/nvme_crypt >/dev/null 2>&1 ||
  sudo pvcreate /dev/mapper/nvme_crypt
sudo vgs nas >/dev/null 2>&1 ||
  sudo vgcreate nas /dev/mapper/nvme_crypt
sudo lvs nas/sistema >/dev/null 2>&1 ||
  sudo lvcreate -L 250G -n sistema nas
sudo lvs nas/protegida >/dev/null 2>&1 ||
  sudo lvcreate -l 100%FREE -n protegida nas
sudo blkid /dev/nas/sistema >/dev/null 2>&1 ||
  sudo mkfs.ext4 -L sistema /dev/nas/sistema
sudo blkid /dev/nas/protegida >/dev/null 2>&1 ||
  sudo mkfs.ext4 -L protegida /dev/nas/protegida
```

### c) Initramfs e `crypttab`

No sistema novo (ou dentro do `chroot` de (d)), instale o hook, ponha o UUID real na linha do `crypttab` e
regenere o initramfs:

```sh
apt-get install -y --no-install-recommends cryptsetup-initramfs lvm2
LUKS_UUID=$(blkid -s UUID -o value /dev/nvme0n1p3)
sed "s/SUBSTITUIR-PELO-UUID-DO-LUKS/$LUKS_UUID/" \
  /srv/redemoinho/ansible/files/nas/etc/crypttab > /etc/crypttab
chmod 0600 /etc/crypttab
update-initramfs -u -k all

# O initramfs tem que ter o cryptsetup; confira o kernel mais novo.
kver=$(ls /boot/vmlinuz-* | sort -V | tail -1 | sed 's#.*/vmlinuz-##')
lsinitramfs "/boot/initrd.img-$kver" | grep -m1 -E 'cryptsetup|libcryptsetup'
```

Não há `ansible/files/nas/etc/cryptsetup-initramfs/conf-hook`: o pacote `cryptsetup-initramfs` já instala o hook e o
binário no initramfs, e `KEYFILE_PATTERN` só serve para incluir keyfile, que não existe aqui. A opção
`initramfs` na linha do `crypttab` é o que garante a abertura antes do root no Debian 13.

### d) Migração do disco A (rsync, chroot e GRUB)

Faça com um Debian live (ou o instalador em modo rescue), o disco A intacto e o NVMe recém-criado. O rsync não
usa `-x` de propósito: `/srv` e `/var` do disco A são partições separadas e precisam ser copiadas; os discos de
dados e os sistemas de arquivos virtuais ficam de fora por `--exclude`.

```sh
OLD=/mnt/old
NEW=/mnt/new
sudo mkdir -p "$OLD" "$NEW" "$NEW/boot" "$NEW/boot/efi"
sudo mount /dev/disk/by-label/<raiz-do-disco-A> "$OLD"   # veja `lsblk -f` antes
sudo mount /dev/nas/sistema "$NEW"
sudo mount /dev/nvme0n1p2 "$NEW/boot"
sudo mount /dev/nvme0n1p1 "$NEW/boot/efi"

sudo rsync -aHAX --numeric-ids --info=progress2 \
  --exclude=/proc --exclude=/sys --exclude=/dev --exclude=/run --exclude=/tmp \
  --exclude=~ --exclude=/mnt/Backup --exclude=/boot/efi \
  "$OLD/" "$NEW/"
sudo mkdir -p "$NEW/tmp" && sudo chmod 1777 "$NEW/tmp"
```

Entre no sistema novo e rode (c), o `fstab` e o GRUB:

```sh
for d in dev proc sys run; do sudo mount --rbind "/$d" "$NEW/$d"; done
sudo chroot "$NEW" /bin/bash
# dentro do chroot:
#   1. rode os comandos de (c), inclusive o update-initramfs
#   2. escreva o fstab com o UUID novo de /boot e da ESP
BOOT_UUID=$(blkid -s UUID -o value /dev/nvme0n1p2)
ESP_UUID=$(blkid -s UUID -o value /dev/nvme0n1p1)
cat > /etc/fstab <<EOF
/dev/nas/sistema    /              ext4  defaults,noatime  0 1
UUID=$BOOT_UUID     /boot          ext4  defaults,noatime  0 2
UUID=$ESP_UUID      /boot/efi      vfat  umask=0077        0 2
/dev/nas/protegida  /mnt/Protegida ext4  defaults,noatime  0 2
/swapfile           none           swap  sw                0 0
EOF
[ -e /swapfile ] || { fallocate -l 8G /swapfile && chmod 600 /swapfile && mkswap /swapfile; }
swapon /swapfile 2>/dev/null || true
apt-get install -y grub-efi-amd64
grub-install --target=x86_64-efi --efi-directory=/boot/efi \
  --bootloader-id=debian --recheck /dev/nvme0n1
update-grub
# teste a passphrase antes de sair; o volume já está aberto, o teste só confere o slot
cryptsetup open --test-passphrase /dev/nvme0n1p3
exit
```

Desmonte e reinicie escolhendo o NVMe no firmware. Mantenha o disco A como está até o primeiro boot e alguns
dias de uso; ele é o ponto de volta. Só depois ele vira a partição de fotos. O `/srv` e o `/var` antigos viram
diretórios dentro do LV `sistema`, e o swap antigo vira o `/swapfile` (sem hibernação); não replique as linhas
antigas do fstab.

```sh
for d in dev proc sys run; do sudo umount -R "$NEW/$d"; done
sudo umount "$NEW/boot/efi" "$NEW/boot" "$NEW" "$OLD"
sudo cryptsetup close nvme_crypt
```

No primeiro boot, confira o que abriu:

```sh
lsblk -f
findmnt / /boot /boot/efi /mnt/Protegida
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
- O KVM precisa estar ligado no mesmo nobreak do NAS e acessível pela tailnet, com HDMI e USB HID conectados.
  Sem o KVM, uma queda de energia deixa o NAS parado mesmo com a energia de volta.
- O liga-sozinho do BIOS pode continuar ligado: ele só leva o NAS até o prompt. O serviço não volta sozinho.
- O HD de backup continua manual: depois do boot, `sudo backup-mount` pede a senha do HD. O Photos e o timer de
  backup esperam `/mnt/Backup` montado, como hoje.
- Reinício e desligamento também passam pelo prompt no próximo boot. O Uptime Kuma vai marcar o NAS como fora
  durante a janela sem senha; isso é esperado.

Validação desta preparação, sem NAS: `make test-ansible/files/nas` (ou `pytest ansible/scripts/nas/tests`) e `make test-root`. No
NAS, depois da aplicação: `lsblk -f`, `cryptsetup luksDump`, boot parando no console do KVM e `cryptsetup open`
com a passphrase de recuperação.

### Console de boot: KVM-over-IP

O prompt do LUKS aparece antes de sistema, rede e VNC: num PC comum (a placa do NAS não tem IPMI), só um
KVM-over-IP vê e digita ali. Ele é HDMI + teclado/mouse USB HID + rede, independente do SO, e é o equivalente
ao console da VPS. Requisitos que importam para este desenho:

| requisito | motivo |
|---|---|
| HDMI 1080p60 de captura e USB HID | ver o prompt e digitar a passphrase; o NAS usa a iGPU (Quick Sync) para o Streaming |
| Controle de power/reset (ATX) | ligar o NAS depois de queda sem ir até ele |
| VNC ou WebRTC no navegador | o painel embute por WebView; VNC é o caminho mais curto (noVNC) |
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
- **Nenhuma senha no painel**: a API só faz ponte do console; a passphrase é digitada por você no
  vídeo do KVM, não passa por rota, log, argv nem variável de ambiente.
- **Acesso ao console pelo painel** exige mTLS de aparelho, enrollment, 2FA e biometria, como toda a API nativa;
  ofuscação de código é custo extra, não controle de segurança.

## Usuário `nas` (systemd --user)

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `~nas/.config/systemd/user/caddy-sync.service` (link) | `ansible/files/desktop/systemd/caddy-sync.service` | `systemctl --user link /srv/redemoinho/ansible/files/desktop/systemd/caddy-sync.service` | sim |
| `~nas/.config/systemd/user/caddy-sync.timer` (link) | `ansible/files/desktop/systemd/caddy-sync.timer` | `systemctl --user link /srv/redemoinho/ansible/files/desktop/systemd/caddy-sync.timer`; `systemctl --user enable --now caddy-sync.timer` | sim |
| `~nas/.config/systemd/user/caddy-sync.service.d/nas.conf` | `ansible/files/nas/systemd/user/caddy-sync.service.d/nas.conf` | `install -D -m 0644 ansible/files/nas/systemd/user/caddy-sync.service.d/nas.conf ~/.config/systemd/user/caddy-sync.service.d/nas.conf`; `systemctl --user daemon-reload` (troca o `ExecStart` para `--node nas`) | sim |
| `~nas/.config/systemd/user/uptime-kuma-watchdog.service` e `.timer` (vigia de containers, HD e SMART para o Kuma, a cada 5 min) | `services/uptime-kuma/systemd/uptime-kuma-watchdog.service`, `.timer` | `systemctl --user link` dos dois, `systemctl --user daemon-reload`, `systemctl --user enable --now uptime-kuma-watchdog.timer` (só depois dos monitores Push existirem) | sim |

## Remote git do redemoinho

`/srv/redemoinho` é um clone do repo público `git@github.com:org-exemplo/redemoinho.git`
(branch `main`), por SSH com deploy key só de leitura. O deploy do dia a dia é `python3
ansible/scripts/nas/deploy.py --apply` no desktop: ele exige o `origin` já migrado, mantém o `core.sshCommand`
na chave e faz `pull --ff-only`, sem bare e sem hook `post-receive` no caminho. O bare antigo
`~/Apps/git/redemoinho.git` não alimenta mais produção depois da migração e pode ser
arquivado; até lá, ele segue como está para permitir a volta.

| No NAS | Fonte | Como instalar |
|---|---|---|
| `/srv/redemoinho` (clone, dono `nas`) | repo público | `python3 ansible/scripts/nas/deploy.py --apply`; `origin` = URL pública e `core.sshCommand` = `ssh -i /home/nas/.ssh/redemoinho_deploy -o IdentitiesOnly=yes` |
| `~nas/.ssh/redemoinho_deploy` (privada, `0600`) e `.pub` | nenhuma (gerada no NAS) | do desktop: `ssh nas 'bash -s' < ansible/scripts/nas/bin/setup-deploy-key.sh` (roda como `nas`, sem sudo) |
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

Esta fatia é preparatória: muda `instance/hosts/nas/deploy.yaml`, o `deploy.py`, os scripts de chave e migração,
o `test-mirror.sh` e esta documentação. Nada no NAS é tocado por ela; o deploy antigo continua igual
até a aplicação. A ordem abaixo assume que o `main` público já recebeu o snapshot sanitizado e contém este commit.

A aplicação no NAS depende disto: o `main` público precisa estar atualizado com o histórico
sanitizado. O checkout local é o histórico pré-rewrite (com `instance/dotfiles/secrets.enc.yaml` e dados reais)
e não é empurrado para o repo público; quem publica o snapshot sanitizado é a publicação do snapshot sanitizado. Daqui em diante, o
checkout local serve para rodar o `deploy.py` e mandar os scripts por stdin, não para push no público.

No NAS, em quatro passos (o primeiro gera a chave, o segundo imprime a pública para o GitHub, o
terceiro semeia o `known_hosts` e o quarto testa a leitura):

```sh
ssh nas 'bash -s' < ansible/scripts/nas/bin/setup-deploy-key.sh
ssh nas cat ~/.ssh/redemoinho_deploy.pub
ssh nas 'ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts'
ssh nas 'GIT_SSH_COMMAND="ssh -i /home/nas/.ssh/redemoinho_deploy -o IdentitiesOnly=yes" git ls-remote git@github.com:org-exemplo/redemoinho.git main'
```

No desktop, migrar o clone e aplicar:

```sh
ssh nas 'bash -s' < ansible/scripts/nas/bin/migrate-public-remote.sh
python3 ansible/scripts/nas/deploy.py --apply
ssh nas git -C /srv/redemoinho remote -v
bash ansible/scripts/nas/test-mirror.sh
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
ssh nas 'git -C /srv/redemoinho remote set-url origin ~/Apps/git/redemoinho.git && git -C /srv/redemoinho config --unset core.sshCommand'
```

Só depois de `remote -v` e `test-mirror.sh` limpos, o bare antigo pode ser arquivado (decisão do
<usuario>; ele contém dado pessoal e o backup em B2 segue a política do `services/backup`):

```sh
ssh nas 'mv ~/Apps/git/redemoinho.git ~/Apps/git/redemoinho.git.arquivado'
```

Depois do arquivamento, o remote `nas` do checkout do desktop não serve mais para push; a atualização
do repo público é do 256 e o deploy continua por `deploy.py --apply`. O checkout local, que é o
histórico pré-rewrite, não empurra para o público.

Backup do bare: `services/backup/bin/backup-git.sh` (HD e B2); arquivar o bare é decisão do <usuario> e
inclui decidir o que fazer com a cópia no B2.

## Stacks Docker Compose

Cada stack roda a partir de `/srv/redemoinho/services/<stack>/` (ou `ansible/files/<host>/`): `/srv/redemoinho` é um
clone do repo público, dono `nas`, que o `deploy.py --apply` avança. Mudou
compose ou arquivo montado: depois que a publicação do snapshot sanitizado atualizar o `main` público, rode `python3
ansible/scripts/nas/deploy.py --apply` no desktop; ele faz o `pull --ff-only` e sobe só o stack que mudou. Os
stacks de mídia (`books`, `photos`, `streaming` e `media`) vêm do clone do repo `redemoinho-media`.
Os containers e os projetos Compose em execução:

| Projeto | Arquivos (mesmo caminho no repo) | Segredo fora do repo | Nota |
|---|---|---|---|
| `caddy` | `services/caddy/compose.yaml`, `Dockerfile` | `~nas/.config/caddy/.env` | Site em `~nas/.config/caddy/site/`: `desktop-nas.caddy` e `admin-ips.caddy`, gerados por `ansible/scripts/desktop/render.py` (`caddy-sync --node nas`); não espelhados aqui. |
| `books` | `redemoinho-media/services/books/compose.yaml`, `Dockerfile` | nenhum | nenhuma |
| `photos` | `redemoinho-media/services/photos/docker-compose.yml`, `README.md` | `~nas/.config/photos/.env`, `~nas/.config/photos/photos.json` | `photos.json` é gerado por `redemoinho-media/services/photos/render-config.sh` no desktop. |
| `infra-desktop` (stack `services/media`) | `redemoinho-media/services/media/compose.yaml`, `media-env.sh`, `subtitles-init/10-animetosho.sh` | `~nas/.config/media/.env` | O nome do projeto ficou com o de quando a stack estava no desktop. |
| `streaming` | `redemoinho-media/services/streaming/compose.yaml` | nenhum | nenhuma |
| `languagetool` (projeto Compose `infra-languagetool`) | `services/languagetool/compose.yaml`, `README.md` | nenhum | Corretor de textos (LanguageTool 6.8). Porta `127.0.0.1:8081`; o Caddy do NAS atende `languagetool.<dominio>` (`exposure: admin`, sem login, gate de IP). O projeto manteve o nome histórico no NAS; o manifesto preserva para não duplicar o container. |
| `netmap` | `services/netmap/compose.yaml`, `app/index.html`, `README.md` | nenhum | Mapa textual da rede. `caddy:2.11.9-alpine` servindo só arquivo estático em `127.0.0.1:8094`; o Caddy do NAS atende `map.<dominio>` (`exposure: admin`, Authelia e gate de IP). A página é gerada por `services/netmap/build.py` a partir dos YAMLs. |
| `radicale` | `services/radicale/compose.yaml`, `Dockerfile`, `config` | nenhum | nenhuma |
| `vaultwarden` | `services/vaultwarden/compose.yaml`, `README.md` | nenhum (sem `.env`: sem `ADMIN_TOKEN`) | Cofre de senhas. Imagem `vaultwarden/server:1.37.5`. Dados em `~/Apps/vaultwarden`; backup em `services/backup/bin/backup-vaultwarden.sh`. |
| `adguard` | `services/adguard/compose.yaml`, `README.md` | nenhum (sem segredo: painel sem login próprio, `users: []`; config em `~/Apps/adguard/conf`, gerada pelo AdGuard, não espelhada) | DNS da casa. Imagem `adguard/adguardhome:v1.0.0`, `network_mode: host`: 53 em `<ip-nas-lan>`, `<dns-ipv6-ll>` e tailnet; painel `127.0.0.1:3000` pelo Caddy (`adguard.`). Subir: `docs/services/adguard.md`. |
| `ntfy` | `services/ntfy/compose.yaml`, `server.yml`, `README.md` | tokens por consumidor dentro do ntfy, `0600`; sem `NTFY_AUTHZ` no Caddy | Push da casa. Imagem `binwiederhier/ntfy:v2.38.3`. Porta `127.0.0.1:8093`; `exposure: internal` desde o 401 (sem Caddy e sem Authelia); dados em `~/Apps/ntfy`. |
| `uptime-kuma` | `services/uptime-kuma/compose.yaml`, `README.md`, `bin/*.sh`, `systemd/` | `~nas/.config/uptime-kuma/` (tokens de push e do ntfy, 0600) | Painel "está de pé". Imagem `louislam/uptime-kuma:2.5.12`, `network_mode: host`, porta `127.0.0.1:3001`; `exposure: internal` desde o 401 (sem Caddy e sem Authelia). Dados em `~/Apps/uptime-kuma` (a criar com root). Subir: `docs/services/uptime-kuma.md`. |
| `beszel` | `services/beszel/compose.yaml`, `README.md` | `~nas/.config/beszel/` (dir `0700`: `superuser.pass` e `.env` com a chave pública, `0600`); token do ntfy em `~nas/.config/ntfy/beszel.token` | Métricas (hub e agente). Hub em `127.0.0.1:8090`, agente em `127.0.0.1:45876`; `exposure: internal` desde o 401. O caminho de leitura do painel é a pendência do 398/400. Ver `docs/services/beszel.md`. |
| `syncthing` | `services/syncthing/compose.yaml` (`README.md` e `stignore` do stack) | nenhum (config e chave de API em `~/Apps/syncthing/config`, fora do repo) | Biblioteca e Códigos, Config, Infra (Harness saiu); dist (APKs da suíte + iconpack). Imagem `syncthing/syncthing:2.1.7`. GUI `internal` desde o 401 (sem Caddy/Authelia); o celular sincroniza pelo protocolo em `tcp:22000`. |
| `backup` (sem `up`: roda pela unit `nas-backup`) | `services/backup/compose.yaml`, `bin/*.sh` | `/etc/nas-backup/rclone.conf` | `docs/services/backup.md`. |

## Hardlink do Movie-manager/Series-manager

O *arr só importa por hardlink quando a raiz de download e a raiz de mídia estão no mesmo
filesystem. O procedimento abaixo confere o filesystem e o import real, sem inventar caminho:
`<download_root>` é o caminho de host montado no Movie-manager/Series-manager como pasta de download (o
`/downloads` do container) e `<media_root>` é o caminho de host da raiz de mídia (`/movies` ou
`/tv`). Os dois saem de `docker inspect` (abaixo). Nada aqui cria unit, root novo ou pasta fixa.

```sh
ssh nas "docker inspect movie-manager series-manager torrent-client --format '{{.Name}}{{range .Mounts}} {{.Source}}->{{.Destination}}{{end}}'"
```

### Prova de filesystem (o comando que o <usuario> aplica)

Da raiz do repo no desktop, com os dois caminhos reais no lugar dos placeholders:

```sh
ssh nas 'bash -s -- <download_root> <media_root>' < ansible/scripts/nas/bin/hardlink-check.sh
```

O `hardlink-check.sh` não é instalado no NAS nem entra no `test-mirror.sh`: vai por `bash -s`, sem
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

Estado (`~/Documents/Biblioteca/Tecnologia/NAS.md`): o Torrent-client baixa no NVMe e a mídia mora
no HDD do `~`. O esperado hoje é `device` diferente e cópia, não hardlink. Se o probe
confirmar isso, o aceite não está atendido e a saída (mover a raiz de download para o
mesmo filesystem da mídia, ou aceitar a cópia) é decisão do <usuario>; nenhuma alteração é feita por
este procedimento.

Validação sem NAS: `bash ansible/scripts/nas/tests/test_hardlink.sh` (cria dois nomes em `$HOME/.cache`,
confere `stat -c '%i %h'` e o texto desta seção) e `make test-ansible/files/nas`. No NAS, depois do probe:
`bash ansible/scripts/nas/test-mirror.sh`.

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
  o role gera `/etc/nftables-lan.nft` (`LAN_NET`, `NUT_CLIENT`), `/etc/redemoinho/nas-dns-ll.env`
  (`DNS_LL`) e `/etc/redemoinho/cups.env` (`PRINTER_*`, `NAS_LAN_IP`, `LAN_NET`) a partir do
  `instance/redemoinho.conf`; os modelos são `ansible/files/nas/examples/nftables-lan.example.nft`,
  `ansible/files/nas/examples/nas-dns-ll.env.example` e `services/cups/cups.env.example`. Placeholders `<...>`
  nos docs apontam para essas chaves.

## Dados sincronizados (não são código; instalados à mão)

| No NAS | Fonte no repo | Como instalar | Espelho |
|---|---|---|---|
| `~/Apps/syncthing/Biblioteca/.stignore` (sem filtro: a pasta inteira) | `services/syncthing/stignore` | `sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/syncthing/stignore ~/Apps/syncthing/Biblioteca/.stignore` (o `.stignore` não sincroniza: cada nó tem a sua cópia) | sim |
| `~/Apps/syncthing/{Códigos,Config,Infra}/.stignore` (só cache) | `services/syncthing/stignore-pastas` | `sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/syncthing/stignore-pastas ~/Apps/syncthing/<Nome>/.stignore` (um por pasta; não sincroniza) | sim |

O catálogo que o `caddy-sync --node nas` lê (`/srv/redemoinho/ansible/files/desktop/services.yaml` e `scripts/render.py`) chega pelo Syncthing; o timer do NAS regera o `desktop-nas.caddy`.

## Segredos (só cito; nunca espelhado nem lido para este índice)

- `/etc/nas-backup/rclone.conf` (`root`, `0600`): chave B2 `nas-backup` e senha do crypt. Origem:
  `docs/services/backup.md`, seção Credencial.
- `~nas/.config/caddy/.env` (`0600`): token da Cloudflare. Fora do repo (`Biblioteca/Tecnologia/README.md`).
- `~nas/.config/caddy/internal-auth.env` (`0600`): no NAS, sem as credenciais do ntfy e do Syncthing (401); o arquivo só existe se outro serviço local precisar de uma senha interna.
- `~nas/.config/ntfy/alerts-test.token` (`0600`, dir `0700`): token só de escrita do publicador de teste no ntfy. Ver `docs/services/ntfy.md`.
- `~nas/.config/ntfy/public-topic` (`0600`): tópico público do ntfy.sh, cópia do desktop (`~/.config/alerts-app/public-topic`); o vigia `watch-vps` lê. Copiado à mão, nunca impresso.
- `~nas/.config/ntfy/heartbeat.token` (`0600`): token só de escrita em `alerts-heartbeat` (heartbeat da central, usuário `alerts-heartbeat` do ntfy). Ver `docs/services/ntfy.md`, seção Heartbeat.
- `~nas/.config/uptime-kuma/` (dir `0700`): `ntfy.token` (só escrita em `alerts`) e `push-<nome>.token` (monitores Push), `0600`. Ver `docs/services/uptime-kuma.md`.
- `~nas/.config/beszel/` (dir `0700`): `superuser.pass` (senha do superusuário do hub) e `.env` (chave pública do hub), `0600`. Ver `docs/services/beszel.md`.
- `~nas/.config/ntfy/beszel.token` (`0600`): token só de escrita em `alerts` (usuário `beszel`). Ver `docs/services/ntfy.md`.
- `~nas/.config/caddy/internal-auth.env` (`0600`): sem `SYNCTHING_GUI_AUTH` desde o 401; a GUI do Syncthing
  é interna e usa a senha do próprio `config.xml`. Ver `docs/services/syncthing.md`, seção GUI interna.
- `~nas/.config/photos/.env` e `~nas/.config/photos/photos.json` (`0600`): variáveis do compose e segredo do client OIDC.
  Ver `redemoinho-media/services/photos/README.md`.
- `~nas/.config/media/.env` (`0600`): variáveis da stack `media`. Fora do repo (`Biblioteca/Tecnologia/README.md`).
- `/etc/nas-backup/vps_backup_ed25519` (`root`, `0600`; `.pub` ao lado): chave SSH do backup da VPS, só do
  NAS. A VPS aceita só o comando forçado (`command=`, `from="<IP-tailnet>"`, `restrict`). `known_hosts_vps` é a chave
  pública da VPS, fixada. Ver `docs/services/backup.md`, seção Backup da VPS.
- `~nas/.docker/.token_seed` (e `buildx/`): estado do Docker buildx, com semente de token. Não é config do repo.
- `~nas/.ssh/authorized_keys`: chaves públicas de acesso. Não espelhado. Hoje: a `id_ed25519.pub` do
  <usuario>, que adota no deploy e no `ssh nas`. A `nas_ed25519` foi
  tirada; a chave do agente sai daqui. Revogar: tirar a linha da chave.

## Derivados e restos (não são config; não espelhados)

- `~nas/.local/state/caddy/access.log` (~8 MB): log de acesso do Caddy. `root:nas 0640` (o Caddy roda com grupo 1000, `services/caddy/compose.yaml`; o usuário `nas` lê sem sudo, rotação incluída; ver `docs/services/caddy.md`).
- `~nas/dryrun2.log`, `~nas/dryrun3.log`, `~nas/send1.log`: logs de rodadas de teste do backup, fora do
  repo. Apagar é decisão da pessoa.
- Volumes e redes Docker (`photos_model-cache`, `backup_default` etc.): estado do Docker, não config.

## Padrão do Debian (não é config própria; sem espelho)

`/etc/sudoers.d/README`, `/etc/cron.d/popularity-contest`, `/etc/cron.daily/*`, `/etc/cron.weekly/man-db`,
`/etc/modprobe.d/intel-microcode-blacklist.conf` (do pacote `intel-microcode`), `/etc/modules-load.d/modules.conf`
(link), `/etc/sysctl.d/README.sysctl`. `/usr/local/bin` vazio. Crontabs de usuário: nenhum.

## Teste de espelho (legado)

O caminho principal agora é `python3 ansible/scripts/nas/deploy.py --check`, que cobre repos, units,
drop-ins, symlinks e stacks. O `test-mirror.sh` continua como conferência histórica dos pares
instalados fora do manifesto.

`bash ansible/scripts/nas/test-mirror.sh` (da raiz do repo). Compara os pares (NAS × repo) por `ssh nas` +
`sudo cat` + `cmp` e confere o clone: commit, limpeza, `origin` no repo público e `core.sshCommand` da
deploy key. Só imprime caminhos e veredito. Sai com 1 se algo difere.

, o `sudo cat` do teste **não está na allowlist** do sudoers: ele passa a pedir a senha do `nas` e,
como o script usa `ssh -o BatchMode=yes` (sem tty), falha com “no tty present”. Para rodar, libere `sudo cat` só na hora
(fora da allowlist permanente) ou adapte o teste para uma sessão com `ssh -t`. A automação do NAS não depende dele.

O que roda de `/srv/redemoinho` não é mais comparado arquivo a arquivo: o teste confere que
o clone do NAS está no mesmo commit que o HEAD local e sem mudança local; confere também que ele
puxa do repo público e que o `core.sshCommand` aponta para a deploy key. Os pares são só o que está instalado fora do
clone (`/etc`, `/usr/local`, units do usuário `nas`, `.stignore` da Biblioteca); o hook `post-receive` saiu da lista
junto com o bare antigo.

- Unit que roda script do espelho chama `/usr/bin/bash <script>`, nunca o script direto: o Syncthing grava tudo
  0644 (`ignorePerms`), e exec direto falha com `203/EXEC`.
