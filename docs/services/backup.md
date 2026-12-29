# Backup do NAS

O **NAS** gerencia o backup, sem depender do desktop ligado. Três passos, numa unit só (`nas-backup`,
timer diário, 03:30):

1. **Radicale no HD**: `bin/backup-radicale.sh` faz um tar full diário do `~/Apps/radicale`
   (texto puro, ~180 KB) em `/mnt/Backup/Radicale/radicale-AAAA-MM-DD.tar.gz`. Guarda os 30 mais novos no HD.
   Se o tar do dia já existe, não refaz.
1a. **Lute no HD**: `bin/backup-lute.sh` faz um tar full diário do `~/Apps/lute` (SQLite e config do app)
   em `/mnt/Backup/Lute/lute-AAAA-MM-DD.tar.gz`, pela imagem já construída (`infra/lute:3.10.3`, `tar`
   sem rede). Guarda os 30 mais novos no HD; se o tar do dia já existe, não refaz.
1b. **Vaultwarden no HD**: `bin/backup-vaultwarden.sh` faz um dump consistente do banco SQLite
   (`~/Apps/vaultwarden/db.sqlite3`, pela API de backup do sqlite, com `PRAGMA integrity_check` antes do tar)
   e um tar diário em `/mnt/Backup/Vaultwarden/vaultwarden-AAAA-MM-DD.tar.gz` (0600, pasta 0700, root), com `attachments/`,
   `sends/`, `rsa_key*` e `config.json` quando existem. Guarda os 30 mais novos no HD; se o tar do dia já existe, não refaz.
   Roda entre o Radicale e o Syncthing, antes do envio ao B2.
1c. **Authelia no HD**: `bin/backup-authelia.sh` (SSO no NAS desde o arch-328) faz um dump consistente de
   `~/Apps/authelia/db.sqlite3` (API de backup do sqlite, só leitura, com `PRAGMA integrity_check`) e um tar diário em
   `/mnt/Backup/Authelia/authelia-AAAA-MM-DD.tar.gz` (0600, pasta 0700, root) com o banco, `users.yml`,
   `notifications.txt`, os segredos sem os quais o banco não serve (`authelia_storage_key`, que o cifra, inclusive o
   TOTP; `authelia_oidc_hmac_secret` e `authelia_oidc_jwk.pem`, dos tokens OIDC; lidos de `AUTHELIA_SECRETS` do
   `backup.env`) e um `MANIFEST.sha256`. O B2 recebe o tar cifrado pelo crypt, como o resto do HD. Fica **fora** o
   Redis da sessão do Authelia (`~/Apps/authelia-redis`): sessão é descartável e o deploy regera a senha se faltar.
   Sem `~/Apps/authelia` (casa sem SSO no NAS) não faz nada; sem o banco ou uma chave, falha. Guarda os 30 mais
   novos; se o tar do dia já existe, não refaz. Roda depois do Vaultwarden.
2. **Syncthing no HD**: `bin/backup-syncthing.sh` copia cada pasta do Syncthing do NAS
   (`~/Apps/syncthing/<Nome>`) para `/mnt/Backup/Syncthing/<Nome>/`: Biblioteca, mais `config/` (chave de API e ids do Syncthing, cifrados no B2). `rsync -a --delete`: o HD fica igual
   à pasta do Syncthing, com a lixeira `.stversions` (30 dias) junto. Caminho: Syncthing NAS → HD → B2.
   Códigos, Config e Infra saíram do Syncthing (viraram o repo `redemoinho`); a última cópia fica no HD.
2b. **Repos git no HD**: `bin/backup-git.sh` roda `git fsck` em cada repo bare de `~/Apps/git`
   (mídia, instância e, até arquivar, o antigo `redemoinho`) e copia a pasta para `/mnt/Backup/Git/` (`rsync -a --delete`). Repo corrompido para
   a unit antes de sobrescrever a cópia boa. Os outros repos de `~/Repos/` têm o backup no remote deles.
2a. **VPS no HD**: `bin/backup-vps.sh` puxa a VPS (ver a seção "Backup da VPS") e grava
   `/mnt/Backup/VPS/vps-AAAAMMDDTHHMMSSZ.tar.gz.age` (0600, pasta 0700, root). Guarda os 14 mais novos no HD.
   Roda depois do Syncthing e antes do envio ao B2; se a VPS estiver fora, a unit falha antes do B2 (aparece em
   `systemctl --failed`).
3. **HD inteiro no B2**: `bin/backup-b2.sh` espelha `/mnt/Backup` em `b2crypt:` (inclui `Syncthing/`) (crypt sobre
   `b2:nas-backup-3a8f2417/backup`, Backblaze B2, região eu-central-003). Mesma senha e salt do antigo remote
   `glacier`. /11/2026 (antes: S3 Deep Archive).

Ordem e falhas: se o HD não estiver montado (`/mnt/Backup` sem `Media/`), a unit falha antes de gravar ou
enviar qualquer coisa (o `backup-syncthing.sh` também confere o HD antes do `--delete`) e aparece em `systemctl --failed`. Log no journal (`journalctl -u nas-backup`).

## Política do envio

- **`rclone sync`**: o B2 fica igual ao HD. O que some do HD some do B2, mas **escondido** (`hide`), não
  apagado: a regra do bucket (`daysFromHidingToDeleting: 90`) apaga o escondido depois de 90 dias. Arquivo
  sobrescrito guarda a versão anterior pelo mesmo prazo.
- Exclusões: `.Trash-1000/**`, `lost+found/**`, `Media/takeout-*.tgz`, `Produtividade/.git/**`. Exclusão
  específica de mídia (banco e arquivos regeneráveis de um serviço de fotos) mora em
  `extras/media/docs/backup.md`; o deploy do extras instala `/etc/nas-backup/extra-excludes`, que este
  script lê quando existe. Aqui o serviço é genérico.
- Tamanho: ~110 GB. Custo: US$ 6,95/TB/mês por GB guardado, 10 GB grátis (~US$ 0,70/mês).

## Credencial do NAS

- Chave de aplicação `nas-backup`, presa ao bucket, com **só** `listBuckets`, `listFiles` e `writeFiles`.
  **Não tem `readFiles` nem `deleteFiles`.** Testado: grava, lista e o `sync` esconde o que sumiu;
  `cat` e `cleanup` (apagar de vez) dão 401. Sem `readFiles`, `copyto` de arquivo solto falha (faz HEAD); o
  `sync` de pasta funciona por listagem.
- A chave fica só em `/etc/nas-backup/rclone.conf` no NAS (`root:root`, `0600`, dentro de `/etc/nas-backup`
  `0700`). A cópia de origem é `~/.config/backup/rclone-nas.conf` no desktop (`0600`, fora do repo).
  A senha do crypt vai já ofuscada.
- A **MASTER key** da conta B2 não fica guardada em disco (saiu do `instance/dotfiles/secrets.enc.yaml`). Para restaurar, gerar uma master nova no painel do B2 (a antiga deixa de valer) e entrar com ela pelo popup (`redemoinho secrets request b2_restore_key_id b2_restore_key`); apagar do sops depois.
  Ela não está no NAS nem em claro. Serve para criar bucket, regra e chaves (a do NAS, e as temporárias de
  restauração da seção "Restaurar") e para apagar essas chaves depois.

## Backup da VPS

Quem puxa é o NAS (não o desktop). `bin/backup-vps.sh` roda como root pela unit e:

- entra na VPS (`admin@<IP-tailnet>`, pela tailnet) com a chave **própria do NAS**, `/etc/nas-backup/vps_backup_ed25519`
  (0600, root, só no NAS; a pública é `vps_backup_ed25519.pub`). A VPS aceita essa chave só com:
  `command="sudo -n /usr/bin/python3 -I /srv/infra/backup/backup-vps-remote.py --vpn-root /srv/vpn --secrets /etc/infra/secrets",from="<IP-tailnet>",restrict`
  (no `/home/admin/.ssh/authorized_keys` da VPS, linha com o comentário `nas-vps-backup`). Ou seja: qualquer comando
  pedido pelo NAS é trocado pelo backup; sem shell, sem pty, sem encaminhamento de porta, e só do IP do NAS na tailnet.
- o lado remoto (`bin/backup-vps-remote.py`, instalado na VPS pelo `redemoinho deploy vps` em
  `/srv/infra/backup/`) escreve um tar.gz pela saída: o banco do Headscale (snapshot pela API de backup
  do sqlite), `noise_private.key`, `derp_server_private.key` e `MANIFEST.sha256`. O Authelia saiu da VPS (arch-328) e
  tem backup próprio no NAS (passo 1c); os tars antigos da VPS, de antes da mudança, ainda trazem o banco dele.
- cifra com **age** para a chave **pública** de `vps-age-recipient.txt` (a mesma de `dotfiles/.sops.yaml`; não é segredo,
  então cifrar não precisa de segredo no NAS). Grava `/mnt/Backup/VPS/vps-AAAAMMDDTHHMMSSZ.tar.gz.age`, 0600.
  Guarda os 14 mais novos (`BACKUP_KEEP`). Sem o HD montado (`/mnt/Backup`), não grava nada.
- o `known_hosts` é fixo (`/etc/nas-backup/known_hosts_vps`, chave da VPS conferida pela tailnet): `StrictHostKeyChecking=yes`.
- `age` é do Debian (`apt install age`; 1.2.1). Sem ele, o script sai com erro.

Instalação (uma vez; já feita): a chave do NAS foi criada no NAS
(`ssh-keygen -t ed25519 -N "" -f /etc/nas-backup/vps_backup_ed25519`, dono root, 0600); o `known_hosts_vps` veio da
chave pública da VPS (`/etc/ssh/ssh_host_ed25519_key.pub`, mesma impressão digital nos dois lados); a linha de
`authorized_keys` acima foi posta no admin da VPS. A chave privada não sai do NAS e não entra no repo.

Ensaio de restauração (feito, em pasta temporária no desktop, apagada depois; só nomes de arquivo e
resultados de checagem foram anotados, nenhum conteúdo de segredo):

1. Baixar o arquivo do NAS (`sudo cat /mnt/Backup/VPS/vps-....tar.gz.age`) para uma pasta vazia do desktop.
2. Decifrar com a chave privada do age do desktop (`~/.config/sops/age/keys.txt`, a mesma do sops):
   `age -d -i ~/.config/sops/age/keys.txt -o b.tar.gz vps-....tar.gz.age`.
3. `mkdir x && tar -xzf b.tar.gz -C x && cd x && sha256sum -c --quiet MANIFEST.sha256`.
4. Conferir os bancos (`python3 -I -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("pragma integrity_check").fetchone()[0])' db/headscale.sqlite`, e o mesmo para `db/authelia.sqlite3`): tem de dar `ok`. Conferir também que o banco do Authelia tem `totp_configurations` e o do Headscale tem `nodes`.
5. Restaurar numa VPS de teste (ou container descartável): os bancos e as chaves para `/srv/vpn/headscale/` e
   `/srv/vpn/authelia/`, `users.yml` para `/srv/vpn/authelia/`, JWK e `authelia_storage_key` para
   `/etc/infra/secrets/authelia/`, com as permissões que cada container exige. Subir o Headscale e o Authelia e conferir
   `headscale nodes list` e o login com TOTP.

Resultado do ensaio: arquivo decifrou; o tar tem os 8 arquivos esperados (`db/authelia.sqlite3`,
`db/headscale.sqlite`, `keys/noise_private.key`, `keys/derp_server_private.key`, `secrets/authelia_oidc_jwk.pem`,
`secrets/authelia_storage_key`, `authelia/users.yml`, `MANIFEST.sha256`); `MANIFEST` confere; os dois bancos dão
`integrity_check` = ok; o banco do Authelia tem `totp_configurations` e o do Headscale tem `nodes` (6 linhas). A
restauração numa VPS de teste **não** foi feita (fica para quando precisar; o passo 5 é o roteiro).

Testes: `tests/services/local-server/backup/test_backup_vps.py` (age e sqlite de verdade, ssh substituído por stub que exige não
mandar comando; cobre a chave pública, o roundtrip, a falha sem arquivo, o HD desmontado e a retenção).

## Stack

- `compose.yaml`: dois serviços, cada um no seu container.
  - `radicale-tar`: a imagem já construída do Radicale (`infra/radicale:3.9.2`), com `entrypoint: tar`,
    uid `946:944`, sem rede, sem capacidades.
  - `rclone`: `rclone/rclone:1.76.0` (última estável, lançada). Root só para
    ler o HD (há pastas de serviço com modo 700 de outro uid), com `cap_drop: ALL` e só `DAC_READ_SEARCH`.
    O HD entra `:ro`.
- `bin/backup-syncthing.sh` roda no host (root), não no container: só lê `~/Apps/syncthing` e escreve no HD.
- `systemd/nas-backup.service` (oneshot, de sistema, `RequiresMountsFor=/mnt/Backup ~`) e
  `systemd/nas-backup.timer` (diário, 03:30, `Persistent=true`). Instalados em `/etc/systemd/system/` no NAS.
- **Root nunca executa o checkout**: `/srv/redemoinho` é do `nas` e puxado do GitHub, então a unit
  (`User=root`) roda só a cópia `root:root` instalada pelo role `local_server` (`files` do `instance/hosts/nas/deploy.yaml`) em
  `/usr/local/lib/redemoinho/`: `backup/bin/*.sh` (`0755`), `backup/compose.yaml`, `backup/vps-age-recipient.txt`
  (a chave age de destino também é confiança do root) e `uptime-kuma/bin/push.sh`. Depois de editar um script
  no repo, o efeito no NAS só vem com `redemoinho deploy nas`. O token do Kuma do backup é do root, em
  `/etc/nas-backup/kuma/push-nas-backup.token` (`root:root`, `0600`; `KUMA_TOKEN_DIR` da unit), copiado uma vez
  do `nas` (não é versionado). Teste: `tests/tools/desktop/redemoinho-cli/deploy/nas/test_root_units.py` reprova unit `User=root` com
  `ExecStart` dentro de `/srv/redemoinho*`.

## Subir e checar (no NAS)

```sh
sudo bash /usr/local/lib/redemoinho/backup/bin/backup-b2.sh --dry-run         # só lista; não envia
sudo systemctl start nas-backup.service                              # roda já (tar + envio)
journalctl -u nas-backup -n 80 --no-pager
docker compose -f /usr/local/lib/redemoinho/backup/compose.yaml config -q
```

## Restaurar

- **VPS** (Headscale e chaves): arquivo `/mnt/Backup/VPS/vps-*.tar.gz.age`; passos na seção "Backup da VPS" (decifrar, conferir o MANIFEST, restaurar numa VPS de teste).
- **Authelia** (NAS): tar do dia em `/mnt/Backup/Authelia/`. Extrair em pasta vazia, `sha256sum -c MANIFEST.sha256`,
  parar o stack `authelia`, pôr `db.sqlite3` e `notifications.txt` em `~/Apps/authelia/` e as três chaves em
  `~/.config/authelia/secrets/` (dono 954:944, 0400) e rodar `redemoinho deploy nas` (o `users.yml` sai do cofre; o
  deploy não regera chave que existe). A sessão não volta: o deploy regera a senha do Redis se faltar e todo mundo
  loga de novo.
- **Radicale**: tar do dia no HD (`/mnt/Backup/Radicale/`). Extrair em pasta vazia; os `.ics` ficam em
  `collections/collection-root/<usuario>/`. Conferir: 27 VTODO e 28 VEVENT nos `.ics` (o `.Radicale.cache` repete
  os itens e não conta).
- **HD inteiro** (passo a passo testado): `rclone copy b2crypt:<pasta> <destino>` com um
  `rclone.conf` que tem as seções `b2` (chave temporária, só leitura) e `b2crypt` (copiada do NAS). Sem espera nem
  taxa de restauração; baixar é grátis até 3x o guardado por mês. Arquivo apagado há menos de 90 dias:
  `--b2-versions` ou `--b2-version-at`.
  1. **Master**: gerar no painel do B2 e gravar pelo popup em `b2_restore_key_id` / `b2_restore_key` (sops+age); é a **MASTER key**
     da conta B2, não uma chave de leitura; sai do sops no fim (`sops unset`). Ela só serve para criar a chave temporária e apagá-la. Nunca em argv,
     saída, log ou arquivo em claro na pasta de trabalho: passar por stdin ou variável de processo.
  2. **Chave temporária** (desktop, `python3 -I` com `urllib`): `b2_authorize_account` com a master; `b2_list_buckets`
     para o `bucketId` de `nas-backup-3a8f2417`; `b2_create_key` com `capabilities` = `listBuckets`, `listFiles`,
     `readFiles`, `bucketId` desse bucket, `validDurationInSeconds` = 3600, nome `teste-115-leitura`. Guardar só o
     `keyId` (arquivo 0600 fora do repo, para apagar depois).
  3. **Conf no NAS**: `d=$(mktemp -d)` (fora de `/srv/redemoinho`), `chmod 700 "$d"`; `[b2]` (`type = b2`, `account` e `key`
     da temporária) vai por stdin do `ssh nas` para `$d/rclone.conf`; depois `sudo awk '/^\[/{p=($0=="[b2crypt]")} p'
     /etc/nas-backup/rclone.conf >> "$d/rclone.conf"`; `chmod 600`. O rclone roda pelo contêiner, conf montado `:ro`:
     `sudo docker run --rm -v "$d":/cfg:ro -v "$r":/restore rclone/rclone:1.76.0 --config /cfg/rclone.conf ...`
     (`$r` é uma pasta vazia de destino).
  4. **Escrita negada**: `copyto` de um arquivo pequeno para `b2crypt:Syncthing/teste-escrita-negada-115b.txt` tem
     de falhar com `401 unauthorized` (teste: rc=1; o rclone tenta 3 vezes, uns 2 min).
  5. **Restauração**: `copy 'b2crypt:Syncthing/Biblioteca/<caminho>' /restore` (um `.md` pequeno). `sha256sum` do
     restaurado e do HD (`/mnt/Backup/Syncthing/Biblioteca/<caminho>`) têm de bater (teste: `Núcleo de Inflação.md`,
     1073 bytes, iguais).
  6. **Limpeza**: `b2_delete_key` com a master (pela API); conferir com `b2_list_keys` que a chave não aparece;
     `sudo rm -rf` de `$d` e `$r` no NAS; apagar o arquivo com o `keyId`.

- **Vaultwarden**: extrair o tar do dia em pasta vazia; parar o container (`docker compose -f /srv/redemoinho/services/local-server/vaultwarden/compose.yaml down`),
  mover `~/Apps/vaultwarden` para o lado, extrair o tar em `~/Apps/vaultwarden`, `chown -R 948:944` e subir de novo.
  Conferir (o NAS não tem o binário `sqlite3`; usa o python): `python3 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('pragma integrity_check').fetchone())" ~/Apps/vaultwarden/db.sqlite3` deve dar `('ok',)`.

## Status

-: bucket, regra de 90 dias e chave criados e testados do desktop. `rclone.conf` instalado
  no NAS; primeiro envio completo às 16:22 (sucesso, 103 GiB, 46 mil arquivos no bucket). Bucket S3 `backup-rclone-crypt` e usuário IAM `backup-nas` apagados.
-: `bin/backup-syncthing.sh` no lugar do envio direto do Syncthing; `Produtividade/` do HD
  congelado, marcado "a remover" em `docs/services/backup.md` (não apagado sem confirmação explícita do <usuario>).
-: `bin/backup-vaultwarden.sh` na unit `nas-backup`, antes do `backup-syncthing.sh` e do `backup-b2.sh`.
-: `bin/backup-vps.sh` e `bin/backup-vps-remote.py` vieram do desktop (`ansible/files/trusted-device/bin/`);
  os units `vps-backup.{service,timer}` do desktop saíram do repo. ACL: `tag:homenas` -> `tag:proxy:22` (só isso;
  `render.py`, teste `test_policy_homenas_ssh_only_to_proxy`, `policy.hujson` regenerado, deploy com `--com-testes`).
  A `authelia_storage_key` entrou no backup. Rodada completa do `nas-backup` (systemctl start, `Result=success`):
  o HD ganhou dois arquivos `VPS/vps-<carimbo>.tar.gz.age` (111727 bytes cada; o
  primeiro é a rodada de teste do passo sozinho, o segundo é o da unit); o `rclone lsl b2crypt:VPS` mostra os dois
  no B2 com o mesmo tamanho. Ensaio de restauração: ver a seção "Backup da VPS".

## Variáveis no NAS

Backup do NAS: a unit `nas-backup` (roda como root) executa os scripts de `bin/`
(Radicale, Vaultwarden, Syncthing, repos git, VPS e HD inteiro para o B2).

## O que acrescentar ao `.env` no NAS

A unit lê `~/.config/backup/.env` do usuário da unit (`EnvironmentFile=-%h/.config/backup/.env`).
Os valores reais ficam em `instance/redemoinho.yaml`, fora do git.

    echo 'APPS_ROOT=<caminho-dos-dados-do-NAS>' >> ~/.config/backup/.env
    echo 'BORDER_SERVER_SSH=<usuario>@<IP-tailnet-VPS>' >> ~/.config/backup/.env

Sem `APPS_ROOT` ou `BORDER_SERVER_SSH`, o script para com a mensagem do `${VAR:?}`.
Para disparar já: `sudo systemctl start nas-backup`.

Nota: a unit roda como root, então `%h` é a home de root. Se a unit passar a rodar como
um usuário, o caminho do `.env` acompanha a home dele.
