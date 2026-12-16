# Syncthing do NAS (sincroniza a Biblioteca e a pasta dist)

Roda **no NAS**, em container próprio. É o nó central da Biblioteca: o
desktop e o celular sincronizam com ele. A primeira pasta é a `Biblioteca/`, inteira. O NAS é ponte (sempre ligado); ninguém usa os arquivos de lá.

## O que é cada coisa

- Imagem: `syncthing/syncthing:2.1.7` (tag exata, a mesma versão do pacote do desktop). Atualizar: trocar a
  tag no `compose.yaml` e as duas pontas no mesmo dia (versões diferentes do Syncthing podem não conversar).
- Dono `947:944` (grupo `media`). Sem auto-upgrade (`STNOUPGRADE=1` e `autoUpgradeIntervalH` 0).
- **Config** (chave de API, device ID, senha da GUI): `~/Apps/syncthing/config`. Não vai para o repo.
- **Dados**: `$APPS_ROOT/syncthing/Biblioteca` (`/CAMINHO/DO/DISCO-DE-MIDIA/Apps/syncthing/Biblioteca`, bind de
  `/mnt/Protected/Apps/syncthing/Biblioteca`, no LV cifrado).
- **Pasta** `biblioteca` (rótulo "Biblioteca"): `/data/Biblioteca` no container, tipo *send & receive*,
  compartilhada com `desktop` e com o próprio NAS. `ignorePerms` ligado: os arquivos recebidos ficam `0644`.
- Device ID do NAS (público, não é segredo): `3Q6AC34-27STJ2Z-7X5REZQ-6X5OUVQ-X6QFG4J-JYAZJAV-3NXLCVO-RWYNOQA`.
  Do desktop: `YTPMVL7-QND4FOI-7B5FACZ-APEJX3R-DZPWR5S-O4Z62BR-SHEGURG-KSQCSAF`.

## Rede (só tailnet, sem descoberta global)

- **GUI**: `127.0.0.1:8384` do NAS (porta publicada só no loopback). Serviço `internal` no catálogo
  desde o 401: não há rota no Caddy nem regra no Authelia. Para abrir a GUI, use um túnel SSH
  (`ssh -L 8384:127.0.0.1:8384 nas`) ou o próprio nó da tailnet; o firewall continua fechado.
- **Protocolo**: `<IP-tailnet>:22000/tcp`, só na tailnet. A porta do container escuta `tcp://0.0.0.0:22000` e
  a publicação é só TCP (o QUIC/UDP não sai). Sem descoberta global, sem descoberta local, sem relay, sem NAT.
  Endereços fixos: no NAS, o desktop é `tcp://<IP-tailnet>:22000`; no desktop, o NAS é
  `tcp://<IP-tailnet>:22000`. **O celular não usa a GUI**: ele entra como mais um nó na tailnet e disca
  `tcp://<IP-tailnet-do-NAS>:22000`, exatamente como o desktop; a GUI não participa da sincronização.
- **ACL** (`tools/desktop/redemoinho-cli/deploy/vps/render_vps.py`, `NAS_SYNC`): `tag:homedesktop` → `tag:homenas` em `tcp:22000`.
  O desktop disca; o grupo `admins` já alcança tudo (o celular da pessoa entra por aí). Um aparelho
  `guest` precisaria de grant próprio para `tag:homenas:22000`.
- Se o Docker subir antes da tailnet, a publicação em `<IP-tailnet>` falha até o IP existir (o `restart:
  unless-stopped` tenta de novo).

## Lixeira (versionamento no NAS)

A pasta `biblioteca` do NAS tem versionamento *Trash Can* com 30 dias: arquivo apagado
ou sobrescrito por outro aparelho fica em `~/Apps/syncthing/Biblioteca/.stversions/` e sai depois de 30 dias.
Recuperar: GUI (`127.0.0.1:8384` por túnel/tailnet) → pasta Biblioteca → Versões, ou copiar de `.stversions`. Configurado pela API (fica no
`config.xml`, fora do repo). Apagar a pasta raiz num nó não apaga nos outros (o marcador `.stfolder` some e a pasta
para com erro); apagar subpasta ou arquivo apaga em todos.

## Pastas Códigos, Config e Infra (encerradas)

Sincronizaram entre o desktop e o NAS (ids `codigos`, `config`, `infra`) até virarem o repo
`redemoinho`: versionamento pelo git, com o repo público no GitHub e o NAS puxando por HTTPS público
(`README.md` da raiz). Saíram dos dois nós e do
`compose.yaml`. A última cópia ficou só no HD, em `/mnt/Backup/Syncthing/{Códigos,Config,Infra}/`, como arquivo (e no B2);
a do NAS foi apagada, depois de igualar o HD a ela.

## Filtro: `stignore` (cada nó escolhe)

O `.stignore` não sincroniza: cada nó tem o seu. O desktop e o NAS sincronizam a
Biblioteca inteira, sem filtro (o NAS precisa de tudo para repassar ao celular com o PC desligado). O celular
escolhe o que baixa no próprio `.stignore` (Syncthing-Fork: Pasta → Ignorar padrões). `stignore` é a fonte da cópia
do desktop e do NAS, instalada à mão:

    sudo install -m 0644 -o 947 -g 944 /srv/redemoinho/services/nas/syncthing/stignore ~/Apps/syncthing/Biblioteca/.stignore   # NAS
    cp ~/Repos/redemoinho/services/nas/syncthing/stignore ~/Documents/Biblioteca/.stignore                                             # desktop

Regra do Syncthing para quem for filtrar (no celular): **a primeira regra que casa decide**. Para "só `.md`":
`!**/*.md` e depois `*`; não use `!/**/` (vira `!/**/**` e inclui tudo).

## Subir / atualizar (no NAS)

    docker compose -f /srv/redemoinho/services/nas/syncthing/compose.yaml pull
    docker compose -f /srv/redemoinho/services/nas/syncthing/compose.yaml up -d

`/srv/redemoinho` é o clone do repo que o NAS roda: depois de editar `compose.yaml`, commit, push no
repo público e `redemoinho deploy nas` no desktop; confira com `redemoinho deploy nas --check`.

## Configuração aplicada (pela API REST, fora do repo)

Feita, em `/rest/config` (com a chave de API lida de `config.xml`, nunca escrita no repo):
- opções: `listenAddresses` (`tcp://0.0.0.0:22000` no NAS; `tcp://<IP-tailnet>:22000` no desktop), `globalAnnounceEnabled`,
  `localAnnounceEnabled`, `relaysEnabled`, `natEnabled` = falso, `urAccepted` = -1 (sem relatório de uso),
  `autoUpgradeIntervalH` = 0;
- dispositivos: o nó local com o nome (`desktop-nas` / `desktop`) e o outro com endereço fixo;
- pasta `biblioteca` (ver acima), `fsWatcherDelayS` = 2 nos dois lados (sync em ~12 s, medido).

## Carga inicial e o que deu errado

- O desktop começou como *send only* (o NAS começava vazio, sem nada para apagar no PC). O `.stignore` ainda
  não tinha a regra certa, então 344 arquivos que não são `.md` foram para o NAS. Corrigido: o NAS deixou de
  indexá-los, os 344 foram apagados no NAS com `sudo` (só no NAS; o PC nunca apagou nada), e a carga de `.md` foi
  refeita. Depois, o desktop virou *send & receive*.
- Conferido: `.md` nos dois nós = 4621 arquivos, mesmo hash (`sha256sum` do conjunto). No PC, os não-`.md`
  continuam os mesmos (backup em `scratchpad`, só conferência: nada apagado).

## GUI interna

A GUI do NAS tem usuário e senha próprios, guardados no `config.xml` (fora do repo). Desde o 401 ela
não passa pelo Caddy nem pelo Authelia: escuta só em `127.0.0.1:8384` e é acessada por túnel SSH ou
pelo nó da tailnet. Não existe mais `SYNCTHING_GUI_AUTH` no `~admin/.config/caddy/internal-auth.env`.
A sincronização do celular não depende disso: ela usa o protocolo em `tcp:22000`.

Trocar a senha: gerar uma nova e aplicar no Syncthing por `PATCH /rest/config/gui`
(`{"user":"...","password":...}`), com a `X-API-Key` do `config.xml`. O Syncthing do desktop segue sem
senha: escuta só em `127.0.0.1` e não aparece o aviso.

## Pendências

- Pastas além da Biblioteca e do celular entram em outras fatias (Obsidian).

## Checagem

    docker compose -f /srv/redemoinho/services/nas/syncthing/compose.yaml config -q
    bash tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh     # da raiz do repo, no desktop

## Pasta dist (/12/2026)

Os APKs da suíte que vão ao celular: `redemoinho.apk`, gerado
pelo `make apks`, mais o `redemoinho-iconpack.apk` copiado de `brand/dist/android/` no mesmo alvo.
`apps.apk` e `alertas.apk` saíram do build e do `dist/` (o Redemoinho é o único app). Cada
`build.py` grava em `dist/` na raiz do repo (saída relativa ao repo, não ao cwd).
O folder id é `apps` (legado) nos dois nós, com rótulo **Dist**; o caminho do desktop é
`~/Repos/redemoinho/dist` e o do NAS é `/data/dist`. Não troque o id: é ele que liga os nós. O
celular recebe o convite do NAS, que é a ponte; o desktop não tem o celular como device.

| nó | caminho |
|---|---|
| desktop | `~/Repos/redemoinho/dist` |
| NAS | `/data/dist` → `~/Apps/syncthing/dist` (volume no `compose.yaml`) |
| `a17` (celular) | onde o <usuario> aceitar o convite no Syncthing-Fork (o nome local é escolha dele) |

- *Send & receive* nos três. Sem versionamento (nem no NAS). Sem `.stignore`.
- Criada pela API nos dois nós; o celular aceita o convite da pasta `dist` e o <usuario> remove a `Apps` antiga.
- Fora do git (`.gitignore`) e fora do backup (`backup-syncthing.sh` copia a Biblioteca e a config): todo APK sai de novo do `build.py`.

## Variáveis no NAS

 Syncthing: sincronização entre desktop e NAS pela tailnet.

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/redemoinho.yaml`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/syncthing/.env
    echo 'TAILNET_IP_NAS=<IP do NAS na tailnet>' >> ~/.config/syncthing/.env
    echo 'TAILNET_IP_PC=<IP do desktop na tailnet>' >> ~/.config/syncthing/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/syncthing/.env -f /srv/redemoinho/services/nas/syncthing/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
