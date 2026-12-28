# redemoinho vm

VMs do QEMU cuja rede sai por um túnel WireGuard do Surfshark, dentro de um netns só dela (kill switch
pelo desenho). Dá para abrir um ISO sem disco (nada persiste) ou instalar um sistema em disco
virtio (qcow2) e iniciá-lo depois, com `--ephemeral` ou snapshot quando o teste não deve sujar o
disco. Cada VM tem a pasta shared padrão; pastas extras do host entram explicitamente por `--mount`
(uma tag 9p cada) e o guest as monta em `/mnt/<tag>`.

O catálogo de imagens e o download ficam com o **quickget** (MIT, release fixada em
[`deps/pins/quickget.txt`](../../deps/pins/quickget.txt), extraído sem root): `redemoinho vm catalog` lista os sistemas,
`fetch` baixa e confere o sha256, e `live <os>` abre o sistema direto, sem criar VM. O motor
(QEMU+netns, kill switch, QMP e shared) continua próprio: o quickemu não tem netns/WireGuard, nem o
QMP fechado de `type`/`click`/`screenshot`, nem a pasta shared por VM como padrão. O quickget é só
catálogo, download e checksum.

## Como funciona

- `redemoinho vm` (sem root): escolhe o servidor Surfshark do país (`REDEMOINHO_VM_COUNTRY`, padrão `br`) pela API
  pública, lê a chave e o endereço do cofre (sops), passa a chave por stdin ao `redemoinho-vm-net` via pkexec.
  O helper roda destacado (`setsid`, saída num log em `$XDG_RUNTIME_DIR/redemoinho-vm/redemoinho-vm.log`): o
  comando espera o socket SPICE, abre o `remote-viewer` também destacado e volta ao terminal. Se o
  helper morrer antes (senha cancelada, erro), mostra o fim do log e sai com erro.
- `redemoinho-vm-net` (root, pkexec): cria o netns `redemoinho-vm` com a interface `wg-redemoinho-vm` (nasce no netns raiz e
  vai para o netns), rota padrão só pelo wg e `/etc/netns/redemoinho-vm/resolv.conf` com o DNS. Espera o
  handshake, depois sobe o QEMU no netns como o usuário que chamou, com KVM. Ao sair, derruba a VM, o
  netns e a interface. Ignora SIGHUP.
- Sem janela presa: fechar o viewer ou o terminal não desliga a VM. Desligar é com `redemoinho vm stop`.
- `--headless` (em `live`, `install` e `start`) sobe o QEMU com `-display none`: nada abre no
  desktop do host, e o lançador não chama `remote-viewer`. O servidor SPICE continua no socket
  (`redemoinho vm view` ainda abre a janela, quando você quiser) e o estado (`vm.name`, `qmp.sock`) é o
  mesmo. Sem `--headless`, a VM usa `virtio-vga-gl` e o SPICE sobe com `gl=on` (GPU virtual com
  virgl); headless fica em `virtio-vga` sem GL, que é o caminho do `screendump` do QMP. O padrão
  não pede flag: toda VM já nasce com o canal `spicevmc` (vdagent), o `qemu-guest-agent` (QGA) e a
  pasta shared.
- O `qemu-guest-agent` fala por um socket unix ao lado do SPICE/QMP:
  `$XDG_RUNTIME_DIR/redemoinho-vm/qga.sock` (derivado da pasta do socket SPICE, não de `/run` fixo). O
  guest precisa apenas dos pacotes (`qemu-guest-agent` e `spice-vdagent`): os units são estáticos
  (sem `[Install]`), então `systemctl enable` não habilita nada — eles sobem quando o device do QEMU
  aparece. O `install-arch.sh` e o `provision-sway.sh` instalam os pacotes; o agente de usuário do
  clipboard é iniciado pela sessão do guest (ver “Vídeo, clipboard e guest tools”).
- `stop` fala com o QEMU pelo QMP (socket unix em `$XDG_RUNTIME_DIR/redemoinho-vm/qmp.sock`): manda
  `system_powerdown` (ACPI) e espera até 60 s. `stop --force` manda `quit`. `screenshot` usa o
  mesmo QMP (`screendump`, lista fechada de comandos na lib).
- `screenshot <arquivo.png>` captura a tela do guest no QMP, recebe PPM do QEMU em
  `$XDG_RUNTIME_DIR/redemoinho-vm/` e converte para PNG com ImageMagick. O `screendump` do QEMU só vale no
  caminho de software: capture com a VM `--headless` (a janela com `gl=on` pode recusar o
  screendump).
- `click`/`move` mandam `input-send-event` ao `usb-tablet`: o ponteiro absoluto vai para pixel do
  output do guest (padrão `1920x1080`, ou `--output WxH`), convertido para a faixa 0..32767. O
  clique é esquerdo, salvo `--button right|middle`; ele manda posição, down e up em mensagens
  separadas, com ~50 ms entre down e up (clique de duração zero não chega ao Waybar/rofi do guest).
- `key` usa `send-key` com nomes/qcodes de lista fechada (letras, dígitos, Enter, Tab, Esc,
  Backspace, Space, setas, Home/End, F1–F12; Ctrl/Shift/Alt/Super só como modificadores no começo
  do combo). `type` digita texto ASCII imprimível, uma tecla por caractere, sem acento. Os dois
  exigem a VM no ar (é o QMP do `redemoinho vm`); nome ou texto fora do mapa é recusado antes do QMP.
  `type --layout br` usa a tabela ABNT2 do guest; o padrão (`us`) mantém o comportamento antigo.
  `type --stdin` (ou `type -`) lê o texto da entrada padrão direto no pipe, sem passar por argv:
  é o caminho para digitar a senha do guest sem ela aparecer em `ps` nem no log.
- Pasta shared por VM: `<base>/<nome>/shared`, criada pelo `install`, garantida pelo `start` e
  exposta ao guest por `-virtfs` (9p, tag `hostshare`). `redemoinho vm shared <nome>` imprime o caminho
  no host. É o único canal host↔guest; `live` não tem pasta de VM e, portanto, não tem shared.
- Estado da VM no ar: `$XDG_RUNTIME_DIR/redemoinho-vm/vm.name` e `helper.pid`. Só uma VM por vez; um
  segundo boot é recusado.
- Kill switch: túnel caído = `wg-redemoinho-vm` sem rota = VM sem rede. O netns só tem `lo` e `wg-redemoinho-vm`.
- ISO e disco: caminho absoluto, arquivo regular, sem `..`, dono = quem chamou. O QEMU roda como esse
  usuário, então só abre o que ele já podia ler.
- Disco: qcow2 criado pelo lançador (`qemu-img`, como o usuário), ligado como virtio. Boot: ISO e disco
  juntos dão CD primeiro (instalação); só disco, boot pelo disco; só ISO, boot pelo CD.
- Cada VM é uma pasta `<base>/<nome>/` com `disk.qcow2`, `vm.json` (nome e caminho do disco) e
  `shared/` (o canal 9p com o guest). A pasta base fica em `~/.config/redemoinho-vm/config.json`
  (`redemoinho vm path`); sem ela, `~/.local/share/redemoinho-vm/`.
- A VM se desliga com o reboot (`-no-reboot`): depois de instalar, a VM acaba e `redemoinho vm start <nome>`
  sobe o sistema instalado.

## Catálogo e imagens (quickget)

O catálogo é o do [quickget](https://github.com/quickemu-project/quickemu) (MIT): ~95 sistemas,
com releases e edições do projeto. O quickget entra **só** como catálogo, baixador e conferência de
checksum; a release e o sha256 ficam fixados em [`deps/pins/quickget.txt`](../../deps/pins/quickget.txt) e o
`redemoinho vm deps` baixa o pacote do GitHub, confere o sha256 e extrai `quickget` e `quickemu`
(só porque o quickget procura o quickemu ao iniciar) para
`~/.local/share/redemoinho-vm/tools/quickemu-<versão>/`, sem root e sem instalar no sistema.

    redemoinho vm deps                    # instala/atualiza o quickget fixado (sem root)
    redemoinho vm catalog                 # lista os sistemas (estático, sem rede)
    redemoinho vm catalog tails           # releases, edições e archs do Tails
    redemoinho vm fetch tails             # baixa o ISO e imprime o caminho (sha256 conferido)
    redemoinho vm live tails              # baixa (se faltar) e abre o Tails sem disco
    redemoinho vm install arch --from archlinux --disk-size 30G
    redemoinho vm start arch --ephemeral
    redemoinho vm snapshot arch create antes-do-teste
    redemoinho vm snapshot arch list
    redemoinho vm snapshot arch restore antes-do-teste

- `catalog` sem termo lê a parte estática do script quickget, sem rede; com um termo, roda
  `quickget <os>` e mostra releases, edições e archs daquele sistema.
- `fetch` resolve o release (a primeira opção quando você não passa) e baixa em
  `<base>/isos/`, que é o mesmo `redemoinho vm path`, com o nome do projeto. Se a edição for
  obrigatória, o comando lista as opções e pede `--edition`.
- `live <os>` é o atalho: se o argumento não é um arquivo, baixa a imagem do catálogo e sobe sem
  disco. `start <nome>` continua sendo só a VM de disco; se o nome não existir, a mensagem lembra
  de `live` e de `install --from`.
- `--from <os>` no `install` usa a ISO do catálogo (ex.: `--from archlinux`); `--iso` continua
  aceitando um arquivo local. Para o Arch, o fluxo de `install-arch.sh` é o mesmo: a ISO entra como
  CD, o disco virtio é criado e a shared recebe o instalador.
- **Tails:** o quickget 4.9.10 ainda aponta para `tails.boum.org`, que não resolve; o
  `redemoinho vm` usa a API atual (`https://tails.net/install/v2/Tails/amd64/stable/latest.json`),
  escolhe a instalação `type=iso` e confere o sha256. O caminho é o do exemplo acima.
- O download é do seu usuário; o quickget confere o hash publicado. O ISO fica em `<base>/isos/`
  e pode ser apagado quando quiser; a próxima vez baixa de novo.
- O quickget **não** vira motor: o quickemu tem SPICE/9p/webdav, snapshots e `--status-quo`, mas não
  tem o netns com WireGuard e kill switch, nem o QMP fechado de `type`/`click`/`screenshot`, nem a
  shared por VM como padrão. Usar o quickemu dentro do netns seria possível, mas a integração (e a
  responsabilidade) continuaria nossa; por isso ele fica só como dependência do quickget.

### Máquina efêmera e snapshots

- `live <iso|os>` não tem disco: nada persiste.
- `start <nome> --ephemeral` sobe a VM de disco com `-snapshot` do QEMU: o guest lê o disco, mas as
  mudanças vão para um rascunho e somem quando a VM desliga. Serve para testar a VM Arch instalada
  sem sujar o disco.
- `snapshot <nome> create <tag>` / `list` / `restore <tag>` / `delete <tag>` usam o snapshot interno
  do qcow2 (`qemu-img`). A VM precisa estar desligada; o comando recusa com ela no ar.

## Instalação (uma vez, com root)

Precisa de KVM; confira com `ls -l /dev/kvm`.

Pacotes (`wireguard-tools` para o `wg`, `virt-viewer` para o `remote-viewer`,
`imagemagick` para o `redemoinho vm screenshot`, `jq`/`curl`/`libarchive` para o catálogo):

    sudo pacman -S --needed wireguard-tools virt-viewer imagemagick jq curl libarchive

Helper e biblioteca, copiados para o sistema (root-owned). Se mudar um dos dois, rode de novo:

    cd ~/Repos/redemoinho/tools/desktop/redemoinho-cli/vm
    sudo install -d /usr/local/lib/redemoinho-vm
    sudo install -m 644 redemoinho_vm*.py /usr/local/lib/redemoinho-vm/
    sudo install -m 755 redemoinho-vm-net /usr/local/bin/redemoinho-vm-net

O helper novo e a lib nova andam juntos: o helper chama `--iso`/`--disk`/`--shared`/`--mount`/
`--mem`/`--cpus`/`--ephemeral` e a lib monta a linha do QEMU (com `-qmp`, para o `stop`, e os
`-virtfs`, para a pasta shared e as pastas extras) e valida a RAM e as CPUs. Sem reinstalar os dois,
o lançador novo falha (o `--ephemeral` é argumento novo). Esta versão pede reinstalar os dois (os
comandos acima, com root).

O quickget não precisa de root: depois dos pacotes, rode `redemoinho vm deps` uma vez (ou deixe o
primeiro `catalog`/`fetch`/`live` baixar). Ele fica em `~/.local/share/redemoinho-vm/tools/` e a
release/hashes são conferidos contra `deps/pins/quickget.txt`.

Limpeza da versão antiga (depois de instalar a nova):

    sudo rm /usr/local/bin/tails-net
    sudo rm -r /usr/local/lib/tails

O comando é `redemoinho vm` (a CLI aponta para este script; não há link separado em
`~/.local/bin`, e o `harness update` remove o antigo `redemoinho-vm`). O helper `redemoinho-vm-net` é
conferido pela própria linha de comando.

## Uso

    redemoinho vm catalog
    redemoinho vm catalog tails
    redemoinho vm fetch tails
    redemoinho vm live tails
    redemoinho vm live ~/Downloads/algum.iso --ram 4G --cpus 2
    redemoinho vm install arch --from archlinux --disk-size 30G
    redemoinho vm install eos --iso ~/Downloads/eos.iso --disk-size 30G
    redemoinho vm install eos --disk-size 30G --ram 16G --cpus 8
    redemoinho vm install eos --disk-size 30G \
      --mount ~/Repos/larp-amd:larp-amd \
      --mount /CAMINHO/DO/DISCO-DE-MIDIA/Torrents/data:torrents-data:ro
    redemoinho vm start eos
    redemoinho vm start eos --ephemeral
    redemoinho vm snapshot eos create antes-do-teste
    redemoinho vm snapshot eos list
    redemoinho vm start eos --headless
    redemoinho vm start eos --mount ~/Repos/larp-amd:larp-amd   # acrescenta e grava no vm.json
    redemoinho vm shared eos
    redemoinho vm mounts eos
    redemoinho vm mounts eos rm torrents-data
    redemoinho vm screenshot ~/tela-do-guest.png
    redemoinho vm click 960 540
    redemoinho vm click 960 540 --button right
    redemoinho vm move 100 100 --output 1280x720
    redemoinho vm key super+return
    redemoinho vm key ctrl+shift+t
    redemoinho vm type "firefox"
    redemoinho vm type --layout br "http://exemplo/?'\"|~^_"
    sops decrypt --extract '["vm_guest_password"]' instance/dotfiles/secrets.enc.yaml | redemoinho vm type --stdin
    redemoinho vm view
    redemoinho vm stop eos
    redemoinho vm stop --force
    redemoinho vm status
    redemoinho vm list
    redemoinho vm path /CAMINHO/DO/DISCO-DE-MIDIA/VMs
    redemoinho vm path

`live`, `install` e `start` voltam ao terminal assim que a janela abre; a VM segue em segundo
plano. Pode fechar a janela e o terminal sem desligar a VM.

- `view [<nome>]`: reabre a janela da VM que está no ar.
- `screenshot <arquivo.png>`: captura a tela do guest (QMP `screendump` + conversão para PNG) sem
  abrir janela; caminho absoluto ou `~/...`, extensão `.png`, a pasta precisa existir. Use com a
  VM `--headless`: o `screendump` do QEMU é do caminho de software e pode falhar na janela com
  `gl=on`.
- `stop [--force] [<nome>]`: desliga limpo (ACPI) e espera até 60 s. Se a VM não sair (o guest
  ignorou o desligamento), avisa e sugere `--force`, que manda `quit` pelo QMP (corta a VM).
- `status`: mostra a VM no ar, se houver. Só cabe uma VM por vez; um segundo boot é recusado.
  Uma VM subida por uma versão antiga do lançador não aparece aqui (não grava o estado).

- `catalog [termo]`: sem termo, lista os sistemas do quickget (sem rede); com um termo, mostra
  releases, edições e archs daquele sistema.
- `fetch <os> [release] [edition]`: baixa a imagem em `<base>/isos/` (sha256 conferido) e imprime
  o caminho do ISO; não sobe VM.
- `deps`: instala/atualiza o quickget fixado em `deps/pins/quickget.txt`, sem root.
- `live <arquivo.iso|os> [release] [edition] [--ram R] [--cpus N] [--headless]`: ISO local ou
  sistema do catálogo, sem disco (nada persiste). `live tails` baixa e abre o Tails.
- `install <nome> [--iso <arquivo> | --from <os>] [--release R] [--edition E] --disk-size <N>G
  [--ram R] [--cpus N] [--headless]`: cria `<base>/<nome>/` com `disk.qcow2`, `vm.json` e
  `shared/`, e abre a VM com o disco ligado. `--from archlinux` baixa a ISO do Arch e mantém o
  fluxo do `install-arch.sh`. Sem ISO, boot pelo disco (vazio). Nome: `a-z`, `0-9` e hífen, até 32
  caracteres; recusa se a pasta já existir. Em btrfs, aplica `chattr +C` na pasta (sem CoW para
  imagem de VM); em outro sistema de arquivos segue sem erro.
- `start <nome> [--ephemeral] [--headless]`: boot pelo disco da VM, sem ISO. RAM e CPUs vêm do
  `vm.json`. Garante `<base>/<nome>/shared/` (cria se faltar) e a expõe ao guest. `--ephemeral`
  passa `-snapshot` ao QEMU: as mudanças do disco não persistem.
- `snapshot <nome> list|create <tag>|restore <tag>|delete <tag>`: snapshot interno do qcow2 pelo
  `qemu-img`; a VM precisa estar desligada.
- `shared [<nome>]`: imprime no host o caminho `<base>/<nome>/shared` (cria a pasta se faltar).
  Sem nome, usa a VM no ar. É onde você põe arquivos para o guest ler em `/mnt/shared`.
- `--headless`: sem janela local. O provisionamento visual do guest é testado assim
  (`redemoinho-vm-guest.md`): a VM entra no Sway sozinha e a tela sai por `screenshot`.
- `list`: VMs da pasta base (`vm.json` presente), com RAM, CPUs e o estado do disco.
- `path [<dir>]`: sem argumento, mostra a pasta base; com um, grava em
  `~/.config/redemoinho-vm/config.json`.

### Interação sem janela (QMP)

Com a VM no ar (headless ou com janela), `click`, `move`, `key` e `type` falam com o QEMU pelo
mesmo socket QMP do `stop`/`screenshot`, sem tocar no desktop do host:

    redemoinho vm click 960 540                 # clique esquerdo no centro de 1920x1080
    redemoinho vm click 960 540 --button right  # menu de contexto
    redemoinho vm click 100 100 --output 1280x720
    redemoinho vm move 500 300                  # só posiciona o ponteiro
    redemoinho vm key super+return              # abre o Ghostty do guest
    redemoinho vm key ctrl+shift+t              # nova aba no Ghostty/Firefox
    redemoinho vm type "firefox"                # digita no campo em foco
    redemoinho vm key enter

- `X Y` são **pixel do output do guest**, não do desktop do host. O padrão é `1920x1080` (o output
  inicial do Sway no guest); se o guest estiver em outra resolução, passe `--output LxA`. A
  conversão para o eixo absoluto do `usb-tablet` (0..32767) é arredondada, então a última coluna e
  a última linha viram 32767.
- `click` move e clica com o botão esquerdo; `--button right` abre menu de contexto e `middle` é o
  botão do meio. O clique manda posição, down e up em mensagens separadas, com ~50 ms entre down e
  up: clique de duração zero não chega ao Waybar/rofi do guest. `move` não clica e não aceita
  `--button`.
- `key <nome>` aceita um nome da lista fechada: `a`–`z`, `0`–`9`, `enter`/`return`, `tab`, `esc`,
  `backspace`, `space`, `up`/`down`/`left`/`right`, `home`, `end`, `f1`–`f12`. Modificadores
  (`ctrl`, `shift`, `alt`, `super`) vêm no começo, sem repetir, e fecham com uma tecla:
  `ctrl+c`, `shift+tab`, `alt+f4`, `super+return`. Modificador sozinho é recusado.
- `type "texto"` digita ASCII imprimível (0x20–0x7E): letras, dígitos, espaço e pontuação. **Sem
  acento** (á, ç, € etc. são recusados): o guest recebe qcodes, não texto Unicode. Serve para
  comandos no Ghostty, campo de busca do Rofi/Firefox e formulários simples.
- `type --stdin` (ou `type -`) lê o texto da entrada padrão (uma linha; o `\n` final sai). O texto
  não passa por argv: o pipe vai direto para o processo da lib. É o caminho para
  `sops decrypt --extract '["vm_guest_password"]' ... | redemoinho vm type --stdin`; a mensagem de erro
  do texto nem repete o caractere recusado, para a senha não cair no log.
- **Layout:** `type` aceita `--layout us|br` (padrão `us`). `us` vigora no console `tty1` e é o
  comportamento histórico. `--layout br` usa a tabela ABNT2 do Sway do guest (`xkb_layout br`):
  ele põe `/` no qcode `ro`, `'`/`"` no `grave_accent` (tecla do TLDE), `;`/`:` no `slash`, `[`/`{`
  no `bracket_right`, `]`/`}` no `backslash`, `\`/`|` no `less` (LSGT) e `~`/`^`/`` ` `` nas
  teclas mortas (fechadas com espaço). Assim `/ ' " | ~ ^ _` chegam ao Ghostty como o texto.
  Sem `--layout`, nada muda; a tabela `br` é fechada na lib e recusa caractere fora do ASCII.
- Sem VM no ar, os quatro param em “nenhuma VM no ar”; com a VM no ar mas o QMP fora do socket, o
  erro diz que o socket não respondeu. Nada de string arbitrária chega ao QEMU: nome de tecla,
  botão e coordenadas saem de listas fechadas nos módulos `redemoinho_vm_*.py`
  (a entrada é a `redemoinho_vm_lib.py`).

### Pasta shared (o canal host ↔ guest)

Cada VM de disco (`install`/`start`) ganha uma pasta dedicada em `<base>/<nome>/shared`, do seu
usuário no host. O QEMU a expõe com `-virtfs local,path=<pasta>,mount_tag=hostshare,
security_model=mapped-xattr`; no guest ela aparece em `/mnt/shared` (o `install-arch.sh` grava a
linha do `/etc/fstab`). `redemoinho vm shared <nome>` imprime o caminho; sem nome, usa a VM no ar.

- É o canal **padrão** host↔guest. Pastas extras do host são explícitas (`--mount`, abaixo) e
  não mudam este caminho. `live` não tem pasta de VM e não tem shared.
- É **da VM e descartável**: nada do host além do que você colocar ali é visível, e apagar a
  pasta da VM leva junto. Não use para segredo: o guest lê e escreve os mesmos arquivos.
- O caminho é sempre `<base>/<nome>/shared` (absoluto, sem vírgula, do usuário); a shared em si
  não tem flag para outro caminho (pastas extras usam `--mount`). A lib recusa caminho relativo,
  com vírgula, `..` ou que não seja diretório.
- O `security_model=mapped-xattr` grava os donos/xattrs do guest em xattrs do host: a pasta base
  precisa de um sistema de arquivos com xattr (ext4, btrfs, xfs). exFAT/NTFS não servem.
- Na instalação, é por ali que entram `install-arch.sh`, `mount-host.sh` e `repo.tar.gz` (ver
  `redemoinho-vm-guest.md`); depois, serve para trocar arquivos de teste sem rede.

### Pastas extras do host (opt-in)

Quando a VM precisa de uma pasta do host que não é a shared (um repo, um dado de entrada), o
`--mount` abre essa pasta como **outra tag 9p**, sem misturar com a shared:

    redemoinho vm start arch --mount ~/Repos/larp-amd:larp-amd \
                     --mount /CAMINHO/DO/DISCO-DE-MIDIA/Torrents/data:torrents-data:ro
    redemoinho vm mounts arch

- `HOST[:TAG[:ro]]`: `HOST` é caminho absoluto de diretório (sem vírgula, `..` nem `:`); `TAG` é
  o nome da tag 9p e do ponto de montagem no guest (`/mnt/<tag>`); sem `TAG`, o nome da pasta vira
  a tag; `:ro` monta somente leitura. `hostshare` é reservada.
- `install` e `start` aceitam `--mount`; o `start` acrescenta as novas ao `vm.json` e grava, então
  não precisa repetir a cada boot. `redemoinho vm mounts <nome>` mostra origem, tag e `/mnt/<tag>`.
- No guest, a montagem é automática pelo unit `redemoinho-vm-mounts`, instalado **uma vez**:

      sudo bash /mnt/shared/mount-host.sh

  O host copia esse script para a shared no `install`/`start`; o `install-arch.sh` já o instala em
  VMs novas. O unit lê as tags nos devices virtio (`/sys/bus/virtio/devices/*/mount_tag`) e monta
  cada uma em `/mnt/<tag>`; `hostshare` continua em `/mnt/shared` pelo `/etc/fstab`.
- O QEMU roda como o usuário que chamou, então o acesso do guest à pasta extra é o mesmo acesso
  que você tem no host. Cada pasta extra usa `security_model=none` (funciona em sshfs, onde
  `mapped-xattr` não existe); a shared padrão continua em `mapped-xattr`. O helper confere o
  diretório com `setpriv`, como o usuário, porque um sshfs seu pode não ser visível para root.
  Não exponha segredo.
- Para remover uma pasta extra: `redemoinho vm mounts <nome> rm <tag>` (a VM parada); o guest deixa de
  ver a tag no próximo boot.

### Vídeo, clipboard e guest tools (padrão, sem flag)

Toda VM já nasce com o perfil padrão; não há flag por VM para ligar cada peça:

- **Janela:** QEMU com `-device virtio-vga-gl` e `-spice ...,gl=on` (GPU virtual com virgl, quando
  o `remote-viewer`/spice-gtk do host renderiza GL). **Headless:** `virtio-vga` sem `gl=on`, que é
  o caminho do `screendump` do QMP. O `--headless` continua sendo só `-display none`.
- **Clipboard:** o canal `spicevmc` (`com.redhat.spice.0`) já vem no QEMU e o `install-arch.sh` /
  `provision-sway.sh` instalam o `spice-vdagent`. O `spice-vdagentd` é um unit **estático**: sobe
  pela regra udev da porta virtio, não por `systemctl enable`. O agente **de usuário**
  (`spice-vdagent`, o que faz o copy/paste) é X11-only e não tem unit; o launcher
  `redemoinho-sway-guest` do guest o inicia sob o XWayland, esperando o X responder. Resultado:
  copy/paste com o host para clientes X11 (XWayland); a seleção nativa do Sway/Wayland e o
  redimensionamento automático da tela ficam no item 216.
- **Guest tools:** `qemu-guest-agent` instalado; o unit é estático e sobe com o device do canal,
  que o QEMU expõe em `<runtime>/qga.sock` (`virtserialport` `org.qemu.guest_agent.0`). O socket é
  validado como o do SPICE/QMP e apagado junto com eles no início do boot e na limpeza de estado.
- **Resolução:** o overlay do Sway do guest (`guest.conf`) fixa `1920x1080` no output `Virtual-1`;
  o ajuste automático é assunto do item 216, não deste perfil.

RAM e CPUs (`live` e `install`): `--ram` é `<N>G` ou `<N>M` (inteiro, de 1G a 32G);
`--cpus` é inteiro de 1 a 16. Sem eles, 8G e 4 CPUs. O `install` grava os valores
em `vm.json` (`ram_mb` e `cpus`); `start` usa o que está lá. Um `vm.json` antigo, sem
esses campos, sobe com 8G e 4 CPUs.

Um prompt de senha do pkexec por VM, salvo com a regra polkit instalada (uma vez, sem prompt
daí em diante). A regra cobre só `/usr/local/bin/redemoinho-vm-net` para o grupo `wheel`; quem instala é
a pessoa, com a linha de [`ansible/files/trusted-device/README.md`](../ansible/desktop.md) (seção "redemoinho vm sem prompt de senha"). Ela não
dá root: o helper continua exigindo `EUID 0` e roda o QEMU como o usuário que chamou.

Para derrubar um netns que ficou para trás:

    sudo redemoinho-vm-net down

Variáveis: `REDEMOINHO_VM_COUNTRY` (padrão `br`), `REDEMOINHO_VM_DNS` (padrão `162.252.172.57`), `VAULT_FILE`.

## Sway no guest

Para testar o desktop Redemoinho dentro da VM, o provisionamento do guest está em
[`redemoinho-vm-guest.md`](redemoinho-vm-guest.md): instala Sway, Waybar, Ghostty, Rofi, Yazi e
Firefox **no guest** (com `sudo` aprovado lá), copia as configs de desktop e aplica
o mesmo tema Luna de `brand/tokens.json`. Nada disso roda no host; a rede continua
saindo pelo túnel do `redemoinho vm`. O repo entra pela pasta shared da VM (`repo.tar.gz`
montado no 9p), não por clone na rede. O fluxo visual é **headless** (decisão do
do arquiteto): `redemoinho vm start <nome> --headless`, provisionamento com
`--autostart` e a tela sai por `redemoinho vm screenshot <arquivo.png>`; nada abre janela
no desktop da pessoa. O guest não tem GPU passthrough nem áudio; com janela há virgl
(`virtio-vga-gl` + SPICE `gl=on`), e no teste headless o Sway roda em software — os
detalhes e o fluxo completo estão no README do guest.

## Testes

Sem root:

    python3 -I -m unittest discover -s tests/tools/desktop/redemoinho-cli/vm -p 'test_redemoinho_vm*.py' -v
    python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli/vm
    shellcheck -x tools/desktop/redemoinho-cli/vm/redemoinho-vm tools/desktop/redemoinho-cli/vm/redemoinho-vm-net \
      tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh \
      tools/desktop/redemoinho-cli/vm/guest/redemoinho-sway-guest \
      tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh \
      tools/desktop/redemoinho-cli/vm/guest/install-arch.sh \
      tools/desktop/redemoinho-cli/vm/guest/mount-host.sh
    bash -n tools/desktop/redemoinho-cli/vm/redemoinho-vm tools/desktop/redemoinho-cli/vm/redemoinho-vm-net \
      tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh \
      tools/desktop/redemoinho-cli/vm/guest/redemoinho-sway-guest \
      tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh \
      tools/desktop/redemoinho-cli/vm/guest/install-arch.sh \
      tools/desktop/redemoinho-cli/vm/guest/mount-host.sh

## Validação com root

Com a VM ligada, ou só o helper para testar o túnel:

    sudo ip netns exec redemoinho-vm ip -br a
    sudo ip netns exec redemoinho-vm curl -s -m 8 https://ipinfo.io/ip
    sudo ip -n redemoinho-vm link set wg-redemoinho-vm down

O primeiro deve listar só `lo` e `wg-redemoinho-vm`. O segundo dá o IP do Surfshark. Com `wg-redemoinho-vm` derrubado,
o curl falha. Suba de novo com `sudo ip -n redemoinho-vm link set wg-redemoinho-vm up`, ou encerre a VM e rode
`redemoinho vm` outra vez.

## DNS da VM

O slirp do QEMU encaminha o DNS do guest ao servidor do `resolv.conf` que o processo do QEMU vê: o
`/etc/netns/redemoinho-vm/resolv.conf` (bind do `ip netns exec`). O QEMU roda como o usuário, então esse
arquivo tem de ser legível (0644); com o `umask 077` do helper ele nascia 0600 e o guest ficava sem
DNS ("Server Not Found" no Tails, "no internet connection" no EndeavourOS).

## Nome histórico do segredo

O item `tails_wireguard_private_key` no cofre (`instance/dotfiles/secrets.enc.yaml`) mantém o nome antigo: não
foi renomeado e serve à VM genérica. `surfshark_wireguard_addresses` não tem prefixo e segue igual.

## Decisões por padrão

- Netns + `wg` em vez de contêiner de VPN local: o kill switch é o próprio desenho.
- Servidor genérico de menor carga no país, pela API pública.
- Endereço do cofre (`surfshark_wireguard_addresses`); DNS `162.252.172.57`, conferir com o `.conf`.
- Um prompt de pkexec por VM.
- ISO de qualquer lugar que o usuário lê, sem download nem verificação de assinatura.
- Vírgula no caminho do ISO é recusada: o QEMU a leria como separador de opção.
- Disco persistente só com `install` (VM própria, pasta própria); `live` continua sem disco.
- Pasta base em `~/.local/share/redemoinho-vm/` por padrão; `redemoinho vm path` troca (ex.: `/CAMINHO/DO/DISCO-DE-MIDIA/VMs`).
- BIOS (SeaBIOS), sem UEFI; disco virtio, qcow2; RAM e CPUs por VM (`--ram`, `--cpus`), padrão 8G e 4 (4 GB faltava no live do EndeavourOS).
- RAM e CPUs no `vm.json` da VM, não fixos: `start` lê de lá; `live` e `install` aceitam os mesmos flags.
- `--iso` é opcional no `install`: sem ISO, o disco vazio só tenta boot.
- `chattr +C` na pasta da VM, sem erro se o sistema de arquivos não for btrfs.
- A chave vai por stdin ao helper; nunca em argv, arquivo ou tela.
- Comandos voltam ao terminal na janela aberta; helper e viewer em outra sessão (`setsid`), sem
  herdar o TTY. O pkexec pede a senha pelo agente gráfico, então não precisa do terminal.
- Desligamento: ACPI (`system_powerdown`) com 60 s; `--force` é o `quit` do QMP. O socket QMP fica em
  `$XDG_RUNTIME_DIR/redemoinho-vm/qmp.sock`, só do usuário.
- Socket unix com no máximo 107 bytes de caminho (limite do kernel): `XDG_RUNTIME_DIR` curto.
- `--headless` é `-display none` no QEMU, não um modo separado: SPICE, QMP e o estado da VM seguem
  iguais, então o mesmo `view`/`stop` vale para os dois modos; a GPU é `virtio-vga-gl` com
  `gl=on` na janela e `virtio-vga` sem GL no headless.
- Perfil padrão de toda VM, sem flag: pasta shared, canal `spicevmc` + `spice-vdagent`, QGA em
  `<runtime>/qga.sock` e `virtio-vga-gl` quando há janela. Os daemons (`spice-vdagentd`,
  `qemu-guest-agent`) são units estáticos e sobem por udev/device, não por `enable`; o agente de
  usuário do clipboard é iniciado pela sessão do guest sob XWayland. A seleção nativa do Sway e o
  resize Wayland não fazem parte deste item (216).
- Screenshot: `screendump` na lista fechada do QMP (só o argumento `filename`, sem comando
  arbitrário), PPM do QEMU convertido para PNG pelo ImageMagick do host.
- Pasta shared por VM (`<base>/<nome>/shared`) com 9p `-virtfs` e tag `hostshare`: é o canal
  padrão, dedicado e descartável; o `live` não tem. Sem virtiofs: o caminho padrão é sempre o da
  VM, validado na lib e no helper (dono = quem chamou).
- Pastas extras do host são opt-in (`--mount HOST[:TAG[:ro]]`), cada uma como tag 9p própria e
  `security_model=none`; ficam no `vm.json`, o guest as monta em `/mnt/<tag>` pelo unit
  `redemoinho-vm-mounts` instalado uma vez, e o `:ro` fecha a escrita. Não são o default: sem `--mount`,
  a VM só vê a shared.
- `type --stdin` lê a entrada padrão no processo da lib, sem argv: a senha do guest vem do cofre
  por pipe e não aparece em `ps`/log; o erro do `type` não repete o caractere recusado.
- O teste visual do guest (`redemoinho-vm-guest.md`) é headless por decisão do arquiteto: o desktop da
  pessoa não é ambiente de teste.
- Quickget só como catálogo, download e checksum (MIT, release fixada em `deps/pins/quickget.txt`, sem root);
  o motor QEMU+netns, o kill switch, o QMP e a shared continuam próprios. O quickemu entra no pacote
  só porque o quickget o procura ao iniciar; ele não é o motor.
- Tails usa a API `tails.net` no lugar do `tails.boum.org` do quickget 4.9.10 (que não resolve).
- `--ephemeral` é `-snapshot` do QEMU no `start`; `live` já não tem disco.
- Snapshot é o interno do qcow2 (`qemu-img`), com a VM desligada; tag em minúsculas, dígitos e
  `. _ -`, até 32.
