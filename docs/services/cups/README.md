# cups (NAS)

CUPS no NAS (Debian 13, pacote), servindo a <marca-impressora> <modelo-impressora> que está no USB dele para **a rede local**.
É o único serviço deste repo que não roda em container: precisa do USB, e o pacote do Debian resolve
isso.  do `a lista de pendencias`.

Regra dura: **só local, nada na tailnet.** O `cupsd` escuta no loopback e no IP da LAN. Não há painel
web, não há mDNS/Avahi e não há descoberta: o cliente é o **Windows** (rede 100 direto; na 68, por NAT),
que chega por IP (`http://<ip-nas-lan>:631/printers/<modelo-impressora>`). O Linux usa o mesmo IP.

## Arquivos

| No NAS | Fonte no repo | O que é |
|---|---|---|
| `/etc/cups/cupsd.conf` | `etc/cups/cupsd.conf` | fonte de verdade do scheduler: `Listen`, ACLs e políticas |
| `/usr/share/cups/drv/<arquivo-driver>.drv` | `etc/cups/drv/<arquivo-driver>.drv` | modelo <modelo-driver> do brlaser 6.2.8 para o pacote 6.2.7 (ver abaixo) |
| (instalador) | `bin/install.sh` | roda de `/srv/redemoinho`; cria a fila |

A fila **não** é espelhada: o PPD e o estado moram em `/etc/cups` (`printers.conf`, `ppd/`). O
`install.sh` a cria (ou atualiza) a partir da URI e do modelo.

## Instalação

O NAS roda o clone `/srv/redemoinho` (atualizado por `python3 hosts/nas/deploy.py --apply` depois do push no repo público), então o script roda de lá:

    ssh -t nas 'sudo /srv/redemoinho/services/cups/bin/install.sh'

O `install.sh` é idempotente e faz, nesta ordem:

1. `apt-get install` do que faltar: `cups` (2.4.10) e `printer-driver-brlaser` (6.2.7);
2. põe o `nas` no grupo `lpadmin` (o admin é `lpadmin` por SSH);
3. instala os dois arquivos acima; guarda a primeira cópia do Debian do `cupsd.conf` em
   `/etc/cups/cupsd.conf.debian-orig`;
4. `systemctl enable --now` e `restart` de `cups`; desliga o `cups-browsed` (vem com o `cups-filters` e
   criaria filas sozinho) e, se o pacote tiver voltado, deixa o `avahi-daemon` desligado;
5. cria a fila `<modelo-impressora>` (ou atualiza, se já existir) e a deixa como padrão.

A fila:

- URI: `usb://<marca-impressora>/<modelo-impressora>?serial=<serial-impressora>` (a impressora não tem rede);
- modelo: `drv:///<arquivo-driver>.drv/brl1232.ppd`, brlaser no modelo **<modelo-driver>**, o mesmo PPD
  que funcionava no desktop; A4, 600 dpi, simplex;
- compartilhada (`printer-is-shared=true`) para o Windows aceitar a fila por nome;
- descrição `<marca-impressora> <modelo-impressora> (USB no NAS)`, localização `NAS`.

O `printer-driver-brlaser` do Debian 13 é o 6.2.7 e não tem a família <familia-modelo>; o <modelo-driver> entrou no
6.2.8. Por isso o `.drv` local: é o preâmbulo do 6.2.7 (mesmo filtro `rastertobrlaser`) com o bloco do
modelo copiado do 6.2.8. Quando o pacote trouxer o modelo, o `install.sh` apaga o `.drv` local e passa a
usar o do pacote (o `grep` no script faz essa escolha). O PPD herda `Duplex=T` do <modelo-driver>: a <modelo-impressora>
é simplex e a opção não tem efeito, só não a use.

## Cliente: Windows

A fila atende as duas redes: na **rede 100** o PC vai direto; na **68** (Wi-Fi do Deco) vai por **IP, via
NAT**: o NAS vê a origem `<ip-wan-roteador-wifi>` (a WAN do Deco), que está no `Allow <rede-lan>`.
Testar; a rede de convidados do Deco, se isolar os clientes, não funciona. Prova rápida no PowerShell:

    Test-NetConnection <ip-nas-lan> -Port 631

No Windows 10/11:

1. Configurações → Bluetooth e dispositivos → Impressoras e scanners → **Adicionar dispositivo**;
2. **O dispositivo que eu quero não está na lista** → *Adicionar manualmente*;
3. **Selecionar uma impressora compartilhada por nome** e colar
   `http://<ip-nas-lan>:631/printers/<modelo-impressora>`;
4. quando perguntar o driver, escolher **Microsoft IPP Class Driver** (não o da <marca-impressora>: é o driver
   genérico do Windows que fala IPP com o CUPS).

O endereço é o IP, não um nome: com URL por nome algumas versões do Windows falham com **erro
0x00002ef3**. Não use a opção de impressora TCP/IP direta: a impressora não tem rede; a URI é IPP
sobre HTTP, servida pelo CUPS do NAS.

Cliente Linux (desktop, notebook), com CUPS instalado:

    lpadmin -p <modelo-impressora> -E -v ipp://<ip-nas-lan>:631/printers/<modelo-impressora> -m everywhere \
      -D "<marca-impressora> <modelo-impressora> (NAS)" -L "NAS" && lpadmin -d <modelo-impressora>

## Segurança

- `cupsd` ouve **só** `127.0.0.1:631`, `<ip-nas-lan>:631` e o socket `/run/cups/cups.sock`. Sem
  `0.0.0.0`, sem IPv6 e sem `Allow <IP-tailnet-VPS>/10`: a 631 não responde pela tailnet nem pelo IPv6 global.
  O `Listen` é o IP literal, nunca o nome, se o DNS do nome falhar, o `cupsd` poderia amarrar no
  curinga da tailnet.
- O IP é fixo no `cupsd.conf`, mas vem por DHCP: a reserva do `<ip-nas-lan>` na <roteador-principal> (rede 100) está
  feita. Se ele mudar, o `cupsd` não abre a porta e a fila quebra.
- `WebInterface No`: não existe painel. `/admin` responde **426** e as páginas (`/printers`, `/jobs`)
  devolvem “Interface web está desabilitada”, o CUPS 2.4 não usa 404, mas nada é administrável por
  HTTP; o `/` só entrega o index estático. O caminho é `lpadmin`/`lpstat` por SSH, como `nas`.
- `Browsing No` + `BrowseLocalProtocols none`: nada de mDNS/DNS-SD. O Avahi não está instalado e o UDP
  5353 não é liberado; não há anúncio para descobrir. Quem imprime precisa saber o endereço.
- O nftables repete a regra (defesa em profundidade): só TCP 631 de `<rede-lan>` na `enp3s0`
  (`hosts/nas/etc/nftables.conf`).

## Diagnóstico

    lpstat -v                              # a URI da fila
    lpstat -a                              # aceitando jobs
    lpstat -o; lpstat -W completed -o      # na fila; concluídos
    curl -s -o /dev/null -w '%{http_code}\n' http://<ip-nas-lan>:631/admin   # 426: painel desabilitado
    ipptool -tv ipp://<ip-nas-lan>:631/printers/<modelo-impressora> get-printer-attributes.test
    nc -zv <ip-nas-lan> 631              # a porta responde na LAN
    nc -z -w2 <IP-tailnet> 631               # tem que FALHAR (tailnet fechada)
    ssh nas 'ss -ltnp | grep 631'          # só 127.0.0.1 e <ip-nas-lan>
    ssh -t nas 'sudo tail -n 50 /var/log/cups/error_log'
    ssh nas 'journalctl -u cups -n 30'
    ssh nas 'lpinfo -m | grep -i brlaser'  # o modelo que o install.sh escolheu

O `ipptool` é o teste que vale: o painel responde “desabilitada”/426 de propósito, não é avaria. Job preso:
`cancel -a <modelo-impressora>` e `cupsenable <modelo-impressora>`. Fila "Unplugged": cabo USB ou impressora desligada;
religue e `cupsenable <modelo-impressora>`.

## Desfazer

    ssh nas 'lpadmin -x <modelo-impressora>'
    ssh -t nas 'sudo systemctl disable --now cups'
    ssh -t nas 'sudo install -m 0644 /etc/cups/cupsd.conf.debian-orig /etc/cups/cupsd.conf'
    ssh -t nas 'sudo rm -f /usr/share/cups/drv/<arquivo-driver>.drv'
    ssh -t nas 'sudo gpasswd -d nas lpadmin'
    # e, se quiser tirar os pacotes: sudo apt-get purge cups printer-driver-brlaser

No desktop: `lpadmin -x <modelo-impressora>`. No nftables, apague a linha da impressora e reinstale
(`docs/hosts/nas/README.md`). A impressora volta a ser só USB de um cliente.
