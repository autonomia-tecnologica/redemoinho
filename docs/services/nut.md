# nut (nobreak por USB)

Um nobreak (APC BX1500BI-BR) protege duas máquinas: o **NAS** (Debian 13, apt) e o **desktop**
(`desktop`, Arch, pacman). O cabo USB vai no NAS, que **manda**; o desktop **lê o nobreak do NAS pela
LAN**. Quando a bateria acaba, o NUT desliga o desktop primeiro e o NAS por último, e o NAS corta o
nobreak. Sem container: precisa do USB.

    nobreak ──USB A-B──► NAS (standalone: driver + upsd + upsmon primary)
                          │  <ip-nas-lan>:3493  (só o desktop alcança, nftables)
                          ▼
                       desktop (netclient: upsmon secondary)

Cada evento (caiu, voltou, bateria baixa, desligando) vira um aviso na central de alertas; ver
[Avisos de energia](#avisos-de-energia).

Regra dura: o `upsd` escuta o loopback e **um** IP da LAN (`--listen`), liberado no firewall só para o
desktop. Nada de NUT na tailnet: ela depende da internet e some no apagão.

## O que precisa estar no nobreak

- **NAS e desktop**, claro.
- **O switch** que liga os dois (e a ONU/Deco só se quiser internet na queda). Se o switch cair, o
  desktop não ouve o NAS: ele só descobre a queda quando o `upsmon` perde o servidor (`NOCOMM`) e,
  por padrão, **não** desliga por isso. É o erro mais fácil de cometer.
- Carga: o NAS puxa 20–40 W e o desktop 80–150 W parado (300+ jogando). Com os dois, a bateria dura
  bem menos que as 2–4 h do NAS sozinho; o desligamento limpo existe justamente por isso.

## Cabo

O nobreak tem a porta **USB-B** (a ponta quadrada, "de impressora") e o NAS, **USB-A**: o cabo é
**USB A-B**, **um só**, no NAS. O desktop não leva cabo: USB é ponto a ponto, e um cabo com duas
saídas não divide o nobreak. O APC costuma trazer o cabo na caixa; usado, confira.

## Arquivos

| Na máquina | Fonte no repo | O que é |
|---|---|---|
| `/etc/nut/nut.conf` | `services/nas/nut/etc/nut/nut.conf.in` | `MODE=standalone` (NAS) ou `netclient` (desktop) |
| `/etc/nut/ups.conf` | `services/nas/nut/etc/nut/ups.conf.in` | o nobreak: `usbhid-ups`, `port = auto`, atrasos de corte e religa (NAS) |
| `/etc/nut/upsd.conf` | `services/nas/nut/etc/nut/upsd.conf.in` | `LISTEN` do loopback e do `--listen` (NAS) |
| `/etc/nut/upsd.users` | `services/nas/nut/etc/nut/upsd.users.in` | usuários `upsmon` (primary) e `secondary` (NAS) |
| `/etc/nut/upsmon.conf` | `services/nas/nut/etc/nut/upsmon.conf.in` | `MONITOR`, desligamento e avisos no syslog e no `wall` |
| `/etc/nut/secondary.pass` | gerado | senha do `secondary`, `0600 root` (só no NAS) |
| `/etc/nut/ntfy.token` | gerado | token do ntfy, só escrita em `alerts*`, `0640 root:nut` (só no NAS) |
| `/usr/local/sbin/redemoinho-nut-notify` | `services/nas/nut/bin/nut-notify.sh` | o `NOTIFYCMD` do `upsmon`: publica o aviso no ntfy (só no NAS) |
| (helper) | `services/nas/nut/bin/ntfy-token.sh` | cria o publicador `nut` no ntfy do NAS e imprime só o token |
| (instalador) | `services/nas/nut/bin/install.sh` | pacote, arquivos, serviços e verificação |

Os arquivos de config ficam `0640 root:nut`. As senhas nascem em `/dev/urandom` no `install.sh`, vivem
só em `/etc/nut` e são reaproveitadas nas reexecuções; não entram no repo, no argv, no ambiente nem
na saída. A do `secondary` chega ao desktop pela **entrada padrão** (o pipe do `ssh`), nunca por
argumento. Ela trafega em claro na LAN (o NUT sem TLS); o papel `secondary` só lê o estado e avisa a
saída, não comanda o nobreak, e o firewall limita a porta a um IP.

## Instalação

O `install.sh` é idempotente. Ordem: NAS primeiro (o desktop precisa da senha que o NAS gera).

**1. Firewall do NAS** (a regra já está em `ansible/files/nas/etc/nftables.conf`, com a rede e o IP do desktop em `/etc/nftables-lan.nft`; aplicar é seu):

    ssh -t nas 'cd /srv/redemoinho && sudo nft -c -f ansible/files/nas/etc/nftables.conf && sudo install -m 0644 -o root -g root ansible/files/nas/etc/nftables.conf /etc/nftables.conf && sudo systemctl restart nftables'

**2. NAS** (cabo USB ligado; o clone `/srv/redemoinho` precisa estar no commit com este stack: push do público
e `redemoinho deploy nas --tags files,firewall`). O `ntfy-token.sh` cria o publicador no ntfy e entrega o token
**pelo pipe** ao instalador, sem o token aparecer no terminal:

    ssh -t nas 'S=/srv/redemoinho/services/nas/nut/bin; $S/ntfy-token.sh | sudo $S/install.sh --name nobreak --desc "APC BX1500BI-BR" --vendorid 051d --listen <ip-nas-lan> --ntfy-token-stdin'

**3. Desktop** (a senha do secondary vai do NAS para a entrada padrão do instalador):

    ssh nas 'sudo cat /etc/nut/secondary.pass' | sudo ~/Repos/redemoinho/services/nas/nut/bin/install.sh --mode netclient --name nobreak --server <ip-nas-lan> --pass-stdin

O standalone: instala o pacote, recarrega a udev, guarda o original em `<arquivo>.orig` (uma vez),
instala os arquivos, sobe `nut-driver@nobreak` (ou a unit `nut-driver` em pacote antigo), `nut-server`
e `nut-monitor`, e pergunta ao `upsd`. O netclient: instala o pacote, grava `nut.conf` e
`upsmon.conf`, desliga o `nut-server` se houver, sobe o `nut-monitor` e pergunta ao `upsd` do NAS. Os
dois **falham alto** se não houver resposta e dizem onde olhar (`lsusb`, `journalctl`,
`nut-scanner -U`, `nc -zv <ip-nas-lan> 3493`); no fim imprimem fabricante, modelo, status e bateria.

## Avisos de energia

O `upsmon` do NAS chama `redemoinho-nut-notify` a cada evento, que publica em `alerts` no ntfy (pelo
loopback do NAS, como o heartbeat). O resto é a central que já existe: o `alerts-daemon` do desktop
lê esse tópico e mostra o `notify-send`, e a aba Alertas do Redemoinho lê o mesmo histórico.

| evento do NUT | aviso | prioridade |
|---|---|---|
| `ONBATT` | Energia caiu (com carga e autonomia) | 4 |
| `ONLINE` | Energia voltou | 3 |
| `LOWBATT` | Bateria do nobreak quase no fim | 5 |
| `FSD`, `SHUTDOWN` | Nobreak desligando as máquinas | 5 |
| `COMMBAD`, `NOCOMM` | Sem contato com o nobreak | 4 |
| `COMMOK` | Contato com o nobreak voltou | 3 |
| `REPLBATT` | Trocar a bateria do nobreak | 3 |

O token é o do usuário `nut` do ntfy, só escrita em `alerts*`; revogar é `ntfy user del nut` (README do
ntfy). Cada `ntfy-token.sh` cria um token novo; os antigos valem até serem removidos. O script nunca
falha o `upsmon`: erro de token ou de rede vai para o syslog (`journalctl -t redemoinho-nut-notify`).

O aviso no desktop **depende do `alerts-daemon`** (`systemctl --user status alerts-daemon`), que lê o
NAS por `ssh -o BatchMode=yes nas`: sem a chave carregada no agente (a `id_ed25519` tem senha), o SSH
sai com 255 e o popup não aparece, embora o aviso chegue ao ntfy e ao Redemoinho. Confira com
`ssh -o BatchMode=yes nas true; echo $?` (0 = ok). Na queda também conta o caminho: o SSH vai pela
tailnet (`<ip-nas-tailnet>`), e ela só segura se a conexão direta pela LAN já estava de pé.

## Conferir

    upsc nobreak@localhost                # no NAS: ups.status OL, battery.charge, battery.runtime
    upsc nobreak@<ip-nas-lan>           # no desktop: o mesmo, pela LAN
    systemctl status nut-server nut-monitor   # NAS; no desktop só o nut-monitor

Teste do aviso sem tirar nada da tomada (publica de verdade "Energia caiu" no ntfy; no NAS):

    sudo -u nut env NOTIFYTYPE=ONBATT UPSNAME=nobreak /usr/local/sbin/redemoinho-nut-notify x

O popup tem que aparecer no desktop e a linha, na aba Alertas do Redemoinho. Se não aparecer, olhe
`journalctl -t redemoinho-nut-notify` no NAS (token ou ntfy) e `journalctl --user -u alerts-daemon`
no desktop (SSH).

Teste real de queda, com as duas máquinas ligadas: tire o nobreak da parede. O `ups.status` vira
`OB` nas duas e o `upsmon` avisa no syslog e no `wall`. Religue antes de chegar em `LB` (bateria
baixa), ou deixe chegar uma vez de propósito para ver a ordem: o desktop desliga, o NAS espera até
60 s (`HOSTSYNC`), desliga e corta o nobreak. Não use `upsmon -c fsd` para testar: ele manda desligar
as máquinas de verdade.

## Desligamento e religa

No `LB` o `upsd` declara FSD; o `upsmon` do desktop (secondary) desliga logo, e o do NAS (primary)
espera os secondary saírem (até `HOSTSYNC`), desliga e, no fim, o gancho do pacote (`nutshutdown`)
manda o nobreak cortar a saída em `offdelay` (30 s) e religar só depois de `ondelay` (180 s) de rede
estável. Sem o corte, as máquinas ficariam alimentadas pela bateria e não subiriam na volta. Para
subirem sozinhas, a BIOS de **cada uma** precisa estar em **Restore AC Power Loss = Power On** (no NAS:
Advanced → APM Configuration).

## Limites

- Escrito e testado sem o nobreak ligado: a suíte cobre a geração dos arquivos
  (`uv run --with pytest pytest tests/services/nas/nut`). A primeira prova real do pacote, das
  units e do driver é a verificação final do `install.sh`; se uma unit tiver nome diferente na versão
  instalada, ela falha ali e o script diz qual.
- O aviso no desktop é o do `alerts-daemon`, não um `notify-send` do próprio NUT: se o daemon ou o
  SSH dele estiverem fora, o popup não sai (o aviso ainda vai ao ntfy, ao Redemoinho, ao syslog e ao
  `wall`). Um vigia local no desktop, por `upsc` na LAN, cobriria isso; não está feito.
- Um nobreak por NAS. Dois nobreaks na mesma máquina pedem `serial` no `ups.conf`.
- Se o NAS cair sem o nobreak (kernel panic, por exemplo), o desktop vê `NOCOMM` e segue ligado.
