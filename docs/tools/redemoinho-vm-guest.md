# Sway no guest do redemoinho vm

Provisionamento reproduzível do desktop Redemoinho **dentro** da VM do
[`redemoinho vm`](redemoinho-vm.md): Sway, Waybar, Ghostty, Rofi, Yazi, Firefox, o tema Luna e
os helpers do desktop. Roda como usuário normal no guest **Arch Linux base**;
Manjaro, EndeavourOS e outros derivados Arch são compatibilidade, não requisito.
No provisionamento, o único passo com root é `sudo pacman`, que a pessoa aprova no
guest. **Nada aqui roda no host** (o `make-repo-tar.sh` roda no host, mas só lê o
repo e grava o tarball).

O tema é o mesmo do host: `brand/tokens.json` (Luna), aplicado por
`apps/brand-generator/desktop/install.sh` e `redemoinho-theme --no-reload`. Nenhum segredo é
copiado: o cofre `dotfiles/secrets.enc.yaml` (e o `sops`) fica no host. O repo entra
no guest pela **pasta shared** da VM (QEMU 9p, tag `hostshare`), como um
`repo.tar.gz` curado; não há clone pela rede nem ISO de seed.

A instalação também é headless: o ISO live é dirigido pelo QMP (`redemoinho vm type` e
`redemoinho vm key`), e o `install-arch.sh` particiona, faz `pacstrap` e chama `poweroff`
sozinho. A janela do `remote-viewer` (`redemoinho vm view`) fica só para depuração.

## Pasta shared: o canal host ↔ guest

Cada VM de disco ganha `<base>/<nome>/shared` no host, do seu usuário, exposta ao
guest em `/mnt/shared` (9p, `mount_tag=hostshare`). É o canal **padrão** host↔guest,
dedicado àquela VM e **descartável**: o guest lê e escreve os mesmos arquivos, então
não ponha segredo ali. `redemoinho vm shared <nome>` imprime o caminho no host; sem nome, usa
a VM no ar. O `install` cria a pasta, o `start` garante, e o `install-arch.sh` grava a
linha do `/etc/fstab` para ela montar em todo boot.

O caminho é sempre o da VM (absoluto, sem vírgula, do usuário). A lib e o helper
recusam caminho relativo, com vírgula, `..` ou que não seja diretório. `live` não
tem pasta de VM e, portanto, não tem shared.

Pastas extras do host não entram por aqui: elas são opt-in no `redemoinho vm` (`--mount
HOST[:TAG[:ro]]`), com uma tag 9p própria e montagem em `/mnt/<tag>`. O host copia
`mount-host.sh` para a shared; no guest, rode **uma vez** `sudo bash
/mnt/shared/mount-host.sh` e o unit `redemoinho-vm-mounts` monta as tags em todo boot. O
`install-arch.sh` já instala esse unit em VMs novas. Detalhes no README do redemoinho vm.

Se esta é a primeira vez com a pasta shared ou com pastas extras, reinstale o helper
e a lib (root), porque `--shared` e `--mount` são argumentos novos:

    cd ~/Repos/redemoinho/tools/desktop/redemoinho-cli/vm
    sudo install -d /usr/local/lib/redemoinho-vm
    sudo install -m 644 redemoinho_vm*.py /usr/local/lib/redemoinho-vm/
    sudo install -m 755 redemoinho-vm-net /usr/local/bin/redemoinho-vm-net

## Decisão: o teste visual é headless

Por decisão do arquiteto, as coisas visuais do desktop (Sway, Waybar,
Rofi, tema, popups) são testadas **no guest do `redemoinho vm`**, de forma headless. O
desktop da pessoa não é ambiente de teste: o fluxo normal não abre janela no host.
O `redemoinho vm` sobe a VM com `--headless` (`-display none`, sem `remote-viewer`) e a
tela é lida com `redemoinho vm screenshot <arquivo.png>`. A janela do `remote-viewer`
(`redemoinho vm view`) é só para instalação e depuração interativa, nunca para o cenário
de teste automático.

Limites deste ambiente: sem GPU passthrough e sem áudio; com janela há virgl
(`virtio-vga-gl` + SPICE `gl=on`), e no teste headless o Sway roda em software.
A pasta shared padrão é `<base>/<nome>/shared`; pastas extras do host entram
explicitamente por `--mount` (detalhes em “O que é suportado e o que não é”).

## Antes de começar

- A regra polkit do `redemoinho vm` instalada **uma vez** pela pessoa, para o boot da VM
  não pedir senha: o comando de uma linha está em
  [`redemoinho-vm.md`](redemoinho-vm.md), seção “redemoinho vm
  sem prompt de senha”. Sem ela, o fluxo para no prompt do pkexec.
- Uma VM do `redemoinho vm` com Arch Linux base. A VM `eos` que já existe
  (`/CAMINHO/DO/DISCO-DE-MIDIA/VMs/eos`, `redemoinho vm list`) **serve**: é derivada Arch e o
  provisionamento a aceita por compatibilidade. Não altere essa VM; para o alvo
  estrito (Arch base), crie uma VM `arch` (fluxo abaixo), já com a pasta shared.
- O ISO do **Arch Linux base**: use `--from archlinux` (o catálogo baixa e confere o sha256) ou
  um arquivo local com `--iso`. Derivados
  Arch (EndeavourOS, Manjaro) funcionam por compatibilidade, mas não são o alvo.
- KVM no host (`ls -l /dev/kvm`) e o `tools/desktop/redemoinho-cli/vm/` já instalado, como no
  [README do redemoinho vm](redemoinho-vm.md). A pasta shared exige a lib/helper novos
  (`--shared`); veja o comando de reinstalação acima.
- Um usuário no guest (o `install-arch.sh` cria `redemoinho`) com senha para o
  `sudo`; a senha vem do cofre depois do primeiro boot, não do instalador.

## Fluxo no host (criar a VM e preparar a shared)

Se já existir a VM `eos` (`redemoinho vm list`), ela é aceita por compatibilidade e já tem shared: pule
a criação/instalação. Para o alvo Arch Linux base, crie a `arch`:

1. Boot pela ISO do Arch com um disco novo de 30 GB, sem janela:

   ```sh
   redemoinho vm install arch --from archlinux --disk-size 30G --headless
   # ou, com um ISO local: redemoinho vm install arch --iso ~/Downloads/archlinux-*.iso --disk-size 30G --headless
   ```

   O `install` cria `<base>/arch/shared` e sobe a ISO headless; o TTY do live é dirigido pelo QMP
   (`redemoinho vm type`/`redemoinho vm key`). O padrão é 8 GB de RAM e 4 CPUs (`--ram 16G --cpus 8` se quiser).
   A instalação **não** é interativa: o `install-arch.sh` faz tudo e desliga.

2. Gere o tarball curado e copie o instalador para a shared (faça assim que o `install` voltar:
   a VM já está no live, mas ainda não recebeu comando nenhum):

   ```sh
   shared="$(redemoinho vm shared arch)"
   bash tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh --out "$shared/repo.tar.gz"
   cp tools/desktop/redemoinho-cli/vm/guest/install-arch.sh "$shared/"
   ```

   O `make-repo-tar.sh` roda no host, sem root e sem rede; leva só `brand/`, as configs/helpers de
   desktop, `dotfiles/pkg/`, `Makefile`, `README.md` e `tools/desktop/redemoinho-cli/vm/guest/`. Ele recusa
   segredo (inclusive dentro das pastas curadas), `.git`, `.sops.yaml`, venv, cache e arquivo
   acima de 20 MiB. O `repo.tar.gz` final passa de novo pela checagem.

3. No TTY do live (headless), monte o 9p e rode o instalador. Espere o prompt do live
   (`redemoinho vm screenshot` mostra) e digite linha a linha com `redemoinho vm type`, confirmando com
   `redemoinho vm key enter`:

   ```sh
   redemoinho vm type "mkdir -p /mnt/shared"
   redemoinho vm key enter
   redemoinho vm type "mount -t 9p -o trans=virtio,version=9p2000.L hostshare /mnt/shared"
   redemoinho vm key enter
   redemoinho vm type "sh /mnt/shared/install-arch.sh"
   redemoinho vm key enter
   ```

   O `install-arch.sh` (roda como root no live) faz: GPT em `/dev/vda` com 1 MiB de BIOS boot +
   raiz ext4; `pacstrap` de `base`, `linux`, `linux-firmware`, `sudo`, `NetworkManager`, `git` e
   `grub`; `genfstab`; `arch-chroot` para locale `pt_BR.UTF-8`/`en_US.UTF-8`, timezone
   `America/Sao_Paulo`, hostname `redemoinho-test`, `grub-install --target=i386-pc`, usuário
   `redemoinho` no `wheel` com sudo por senha, autologin no `tty1` e `NetworkManager` habilitado;
   grava a linha 9p da shared no `/etc/fstab`; extrai `repo.tar.gz` em `~/Repos/redemoinho`; e
   termina com `poweroff`. O QEMU usa `-no-reboot`, então a VM desliga em vez de reiniciar.
   Acompanhe com `redemoinho vm screenshot ~/shots/install.png` e `redemoinho vm status`; não abra janela.

4. Suba o sistema instalado, headless, com a mesma shared:

   ```sh
   redemoinho vm start arch --headless      # ou: redemoinho vm start eos --headless
   ```

   O guest entra sozinho no `tty1` (autologin) e monta `/mnt/shared` pelo fstab.

## Fluxo no guest (senha + provisionamento)

O console é o `tty1` com autologin; não precisa de `redemoinho vm view`. A conta nasce **sem senha**
(campo vazio, não bloqueada: um `passwd` de usuário não troca conta bloqueada `!`). Defina a senha
do cofre **antes de qualquer `sudo`**, sem imprimir o valor:

```sh
redemoinho vm type "passwd"
redemoinho vm key enter
# Conta sem senha: o passwd não pede a senha atual, vai direto ao "New password:".
sops decrypt --extract '["vm_guest_password"]' dotfiles/secrets.enc.yaml | redemoinho vm type --stdin
redemoinho vm key enter
# "Retype new password:" de novo pelo pipe.
sops decrypt --extract '["vm_guest_password"]' dotfiles/secrets.enc.yaml | redemoinho vm type --stdin
redemoinho vm key enter
```

O `type --stdin` manda o texto pelo pipe, sem argv e sem eco; nada da senha vai para o log. Depois
do `passwd`, rode o provisionamento (o repo já está em `~/Repos/redemoinho`; se não estiver,
extraia antes com `mkdir -p ~/Repos/redemoinho && tar -xzf /mnt/shared/repo.tar.gz -C
~/Repos/redemoinho`):

```sh
redemoinho vm type "cd ~/Repos/redemoinho"
redemoinho vm key enter
redemoinho vm type "bash tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh --autostart"
redemoinho vm key enter
```

Quando o `sudo pacman` pedir a senha, mande de novo pelo pipe e confirme:

```sh
sops decrypt --extract '["vm_guest_password"]' dotfiles/secrets.enc.yaml | redemoinho vm type --stdin
redemoinho vm key enter
```

Acompanhe com `redemoinho vm screenshot`; ao fim, reinicie para o `--autostart` entrar no Sway:

```sh
redemoinho vm stop arch
redemoinho vm start arch --headless
sleep 30
mkdir -p ~/shots
redemoinho vm screenshot ~/shots/sway.png
```

Se o sistema estiver com pacotes antigos, `sudo pacman -Syu` antes (a senha, de novo, pelo pipe).

### Alternativa: clone por git

O `provision-sway.sh` ainda aceita `--repo` (clone já no guest) e `--clone-from` (remote git que o
guest alcance, clone raso). O caminho oficial, porém, é a pasta shared: não depende de a VM
alcançar o NAS pela VPN.

### O que o provisionamento faz

- Confere `/etc/os-release` e exige **Arch Linux base**; derivados Arch
  reconhecidos (`ID_LIKE=arch`, EndeavourOS, Manjaro) são aceitos por
  compatibilidade, sem exigir nada específico deles.
- Instala com `sudo pacman -S --needed --noconfirm`: `sway`, `waybar`, `ghostty`,
  `rofi`, `nwg-menu` (o menu do Sway), `yazi`, `ttf-jetbrains-mono-nerd`,
  `noto-fonts`, `firefox` e o apoio `swaybg`, `swaylock` (botão de bloqueio do
  nwg-menu), `polkit-gnome`, `librsvg`, `imagemagick`, `perl`, `ttf-hack-nerd`,
  `ttf-jetbrains-mono`, `papirus-icon-theme` (tema de ícones `Papirus-Dark` do
  GTK, com os quatro botões do nwg-menu), `python` e `git`; para o item 206,
  também `pavucontrol`
  (GTK3), `qt5-wayland`/`qt6-wayland`, `ark`, `okular` e `kdenlive` (Qt). Essa é
  a parte do guest; o alvo completo do desktop, em pacotes Arch, está em
  `dotfiles/pkg/arch-base.txt`. Também instala as ferramentas padrão de toda VM
  (`spice-vdagent`, `qemu-guest-agent` e `xorg-xset`). Os dois daemons são units
  **estáticos** (sem `[Install]`), então `systemctl enable` não habilita nada:
  `spice-vdagentd` sobe pela regra udev da porta virtio e `qemu-guest-agent` pelo
  device do canal QGA (`org.qemu.guest_agent.0`), ambos criados pelo perfil
  padrão do `redemoinho vm`; o `install-arch.sh` também só instala os pacotes. Já o
  agente **de usuário** `spice-vdagent` (o do clipboard) não tem unit: o launcher
  `redemoinho-sway-guest` o inicia na sessão, sob o XWayland. Não há flag para
  desligar.
- Copia para `~/.config`: `sway`, `waybar`, `ghostty`, `rofi`, `yazi`,
  `gtk-3.0`, `gtk-4.0`, `i3blocks` (a Waybar lê os scripts daqui) e
  `environment.d` (`QT_QPA_PLATFORMTHEME=gtk3`, lido no login do tty).
- Copia para `~/.local/bin` os helpers do desktop (`sway-menu`, `redemoinho-theme`,
  `sway-*`, `waybar-*`, `redemoinho-vm-icon`, `ai-agent`) e instala o
  launcher `redemoinho-sway-guest`.
- Faz os ajustes de guest: output virtual `Virtual-1`, caminho absoluto do
  `waybar-top` e remove `pulseaudio` e `custom/temp` da Waybar (a VM não tem placa
  de áudio nem sensores).
- Gera e aplica o tema Luna: `bash apps/brand-generator/desktop/install.sh`,
  `redemoinho-theme --no-reload` e `python3 apps/brand-generator/desktop/make_wallpaper.py` (o
  `make_theme.py` gera o papel de parede retrato do `tokens.json`; o
  `make_wallpaper.py` gera o 3840×2160 de desktop). O PNG é copiado para
  `~/.local/share/wallpapers/` para o `sway-wallpaper` funcionar mesmo com o
  repo em outro caminho.

Com `--autostart`, acrescenta ao `~/.bash_profile` do guest o bloco que entra no
Sway ao logar no `tty1` (o mesmo da seção “Iniciar o Sway”; rodar de novo não
duplica). Sem a flag, o arquivo **não** é tocado.

`--dry-run` mostra os comandos sem executar; `--skip-packages` e `--skip-theme`
servem para repetir só uma parte.

## Iniciar o Sway

Do TTY, depois do provisionamento:

```sh
~/.local/bin/redemoinho-sway-guest
```

O launcher prepara `XDG_RUNTIME_DIR` (com fallback para `~/.run`),
`XDG_CURRENT_DESKTOP=sway`, `MOZ_ENABLE_WAYLAND=1`, Wayland para GTK/Qt, cursor
de software e uma sessão D-Bus se o login não tiver aberto uma; antes do `exec
sway`, deixa um vigia curto que espera o X do XWayland responder (`xset q`, com
timeout de poucos segundos) e sobe o `spice-vdagent` de usuário — o do clipboard
host↔guest. Sem XWayland (config `xwayland disable`) ou sem o binário, o vigia
desiste em silêncio e a sessão segue. No fim, `exec sway`. Para sair,
`Super+D` → “Sair” (ou `swaymsg exit`) e você volta ao TTY; para voltar ao
Sway, rode o mesmo comando de novo.

Para entrar automaticamente no primeiro TTY, rode o provisionamento com
`--autostart` (ou copie o bloco à mão). Sem a flag o script **não** mexe no
`~/.bash_profile`, para não prender você fora do sistema se o Sway falhar:

```sh
if [[ -z ${WAYLAND_DISPLAY:-} && -z ${DISPLAY:-} && "$(tty)" == /dev/tty1 ]]; then
  exec "$HOME/.local/bin/redemoinho-sway-guest"
fi
```

Esse bloco roda no **login** do `tty1`. Para o boot chegar ao Sway sem ninguém
digitar nada (teste 100% headless), o guest precisa de autologin no `tty1`. O
`install-arch.sh` já cria (usuário `redemoinho`); numa VM derivada sem ele, a
configuração é do guest, feita uma vez:

```sh
sudo install -d /etc/systemd/system/getty@tty1.service.d
sudo tee /etc/systemd/system/getty@tty1.service.d/autologin.conf >/dev/null <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin SEU_USUARIO --noclear %I $TERM
EOF
sudo systemctl daemon-reload
```

Troque `SEU_USUARIO` pelo usuário do guest. Sem autologin, cada boot para no
prompt de login do console e o teste headless não anda.

Se preferir um greeter gráfico, instale `greetd` e `tuigreet` no guest e use
`/home/SEU_USUARIO/.local/bin/redemoinho-sway-guest` como comando da sessão. Nem o
provisionamento nem o `install-arch.sh` instalam greetd.

## Interação headless (QMP)

O TTY e o desktop do guest são dirigidos pelo QMP do `redemoinho vm`, sem janela no host:
`click`/`move` vão ao `usb-tablet`, `key` e `type` vão por `send-key`. Use para
instalar (digitar comandos no live), definir a senha e montar cenários de teste.

```sh
redemoinho vm click 960 540                 # clique esquerdo no centro de 1920x1080
redemoinho vm click 960 540 --button right  # menu de contexto
redemoinho vm click 100 100 --output 1280x720
redemoinho vm move 500 300                  # só posiciona o ponteiro
redemoinho vm key super+return              # abre o Ghostty do guest
redemoinho vm key ctrl+shift+t              # nova aba no Ghostty/Firefox
redemoinho vm type "firefox"                # digita no campo em foco
redemoinho vm key enter
```

- `X Y` são **pixel do output do guest** (padrão 1920×1080; `--output WxH`), não
  do desktop do host. A conversão para 0..32767 é arredondada.
- `key <nome>` aceita a lista fechada: `a`–`z`, `0`–`9`, `enter`/`return`, `tab`,
  `esc`, `backspace`, `space`, setas, `home`, `end`, `f1`–`f12`. Modificadores
  (`ctrl`, `shift`, `alt`, `super`) vêm no começo e fecham com uma tecla:
  `ctrl+c`, `shift+tab`, `alt+f4`, `super+return`. Modificador sozinho é recusado.
- `type "texto"` digita ASCII imprimível (0x20–0x7E), **sem acento**: o guest
  recebe qcodes, não Unicode.
- `type --stdin` (ou `type -`) lê o texto do pipe, sem passar por argv. É o
  caminho para a senha do cofre (`vm_guest_password`), que nunca aparece em `ps`
  nem no log; o erro do `type` não repete o caractere recusado. Para mandar uma
  tecla depois, use `redemoinho vm key enter`.
- `type --layout us|br` escolhe a tabela do teclado do guest (padrão `us`). O
  console `tty1`, antes do Sway, é US. No Sway em `xkb_layout br` use
  `--layout br` (ABNT2): `'`/`"` vão para a tecla do TLDE, `/` para o qcode
  `ro`, `;`/`:` para o `slash`, `\`/`|` para o `less` e `~`/`^`/`` ` `` usam as
  teclas mortas, fechadas com espaço. Assim `/ ' " | ~ ^ _` chegam ao Ghostty
  como o texto. Sem `--layout`, o comportamento continua US. A alternativa
  manual, para sessões antigas, é pôr no `~/.config/sway/guest.conf` (o overlay
  do guest, que o provisionamento preserva):

  ```sh
  input "type:keyboard" xkb_layout us
  ```

  O outro caminho é deixar um script em `/mnt/shared` (pasta shared) e executá-lo
  por `cd`/caminho relativo, sem depender de pontuação no `type`.

Sem VM no ar, os quatro param em “nenhuma VM no ar”; com a VM no ar e o QMP fora
do socket, o erro diz que o socket não respondeu.

## Teste headless: cenário visual

Depois da VM provisionada (uma vez) e com a regra polkit instalada:

```sh
redemoinho vm start eos --headless                 # sem janela; o SPICE fica no socket
sleep 30                                    # Sway + Waybar + tema subindo
mkdir -p ~/shots
redemoinho vm screenshot ~/shots/sway.png
redemoinho vm stop eos
```

`redemoinho vm screenshot` captura o console do guest pelo QMP (`screendump`), converte
o PPM do QEMU para PNG com ImageMagick e grava no caminho pedido. Ele vale para a
VM headless e para a que está com janela aberta; o caminho é absoluto (ou
`~/...`), a extensão é `.png` e a pasta precisa existir. Se a tela ainda estiver
no login ou no meio do boot, repita a captura depois de alguns segundos.

**Cenário visual.** Com `click`/`move`/`key`/`type`, monte a cena pelo QMP: abra o
Ghostty (`super+return`), digite no campo do Rofi, clique no logo da Waybar, abra
um popup. Também dá para preparar **dentro** do guest e reiniciar: acrescente ao
`~/.config/sway/guest.conf` (o overlay do guest, que o provisionamento preserva) um
`exec` do app ou de um script seu em `~/.local/bin/`, e capture com `screenshot`.
`redemoinho vm view` continua sendo ferramenta de depuração, não o caminho de teste.

O que o teste **não** cobre: GPU passthrough e áudio. No headless o Sway roda em
software (é o caminho do `screendump`); com janela o default tem virgl, mas o
teste visual continua headless. Nada no fluxo headless abre janela no desktop do
host.

## Atalhos e ajustes do guest

- `Super+Return`: Ghostty; `Super+D`: menu único; `Super+E`: Dolphin no host
  (no guest, rode `yazi` no terminal); `Super+Shift+Q`: fecha a janela.
- O output do QEMU costuma ser `Virtual-1`. Se o Sway reclamar, veja o nome real
  com `swaymsg -t get_outputs` e edite `~/.config/sway/guest.conf` (o arquivo é
  do guest; o repo não é alterado, e uma nova execução do provisionamento o
  preserva).
- Os ícones `custom/vm` e Claude continuam na Waybar (fazem parte do
  visual do host), mas não têm alvo dentro do guest: não há `redemoinho vm` nem os
  agentes instalados ali. O resto da barra funciona.
- A resolução inicial é 1920×1080, fixada no `guest.conf` do Sway. O
  `remote-viewer` pode redimensionar a janela, mas o output do Sway continua no
  tamanho configurado: o `spice-vdagent` é X11-only e não redimensiona Wayland.
  Para conferir, `swaymsg -t get_outputs`; para ajustar à mão no guest,
  `wlr-randr` (resize automático é o item 216, fora deste provisionamento).
- O tema fica em `~/.config/sway/redemoinho-colors.conf`, `~/.config/waybar/style.css`,
  `~/.config/rofi/redemoinho.rasi`, `~/.config/ghostty/themes/redemoinho`,
  `~/.config/gtk-3.0/gtk.css`, `~/.config/gtk-4.0/gtk.css` e
  `~/.config/yazi/theme.toml`. Para reaplicar depois de mudar `brand/tokens.json`:

  ```sh
  cd ~/Repos/redemoinho
  REDEMOINHO_ROOT="$PWD" ~/.local/bin/redemoinho-theme --no-reload
  ```

## O que é suportado e o que não é

**Funciona:** Sway + Waybar + Ghostty + Rofi + Yazi + Firefox em Wayland, tema
Luna e ícones Redemoinho, papel de parede, atalhos do `redemoinho-sway.conf`,
clipboard **dentro** do guest (Ghostty/Firefox usam o clipboard Wayland), sessão
D-Bus, software rendering via `virtio-vga`/Mesa no headless e virgl
(`virtio-vga-gl` + SPICE `gl=on`) quando a VM sobe com janela.

**Não é suportado hoje:**

- **GPU passthrough:** não há VFIO/PCI passthrough. A GPU é virtual: virgl na
  janela e software (llvmpipe/pixman) no headless, que é o caminho do teste
  visual. Sem `gl=on` na janela (host sem GL no spice-gtk), o default cai para
  `virtio-vga` e o Sway segue em software. Jogos, vídeo acelerado e VA-API não
  são o alvo. Se o Sway não subir, tente
  `WLR_RENDERER=pixman ~/.local/bin/redemoinho-sway-guest`.
- **Áudio:** os argumentos do QEMU não criam placa de som (`-audiodev`/HDA).
  Por isso o provisionamento tira o módulo `pulseaudio` da Waybar; as teclas de
  volume chamam `wpctl`, que não tem o que controlar. Sem som no guest. Pelo
  mesmo motivo, `custom/temp` sai da barra: não há sensores no guest.
- **Clipboard entre host e guest no Sway:** o canal `spicevmc`
  (`com.redhat.spice.0`) e o `spice-vdagentd` já vêm ligados em toda VM, mas o
  daemon é estático: sobe pela regra udev da porta virtio, não por `systemctl
  enable`. O agente **de usuário** (`spice-vdagent`), que faz o copy/paste, é
  X11-only e o Sway não lê o autostart XDG; o launcher do guest o inicia sob o
  XWayland. Resultado: o copy/paste com o host funciona para clientes X11
  (XWayland); apps Wayland nativos não passam pela seleção do Sway, e o
  clipboard dentro do guest continua funcionando em Wayland. O bridge Wayland
  (e o resize automático) é o item 216. Sem XWayland — se alguém puser
  `xwayland disable` no config —, o agente não sobe e só resta o clipboard
  interno do guest.
- **Pasta compartilhada genérica:** a padrão é a `<base>/<nome>/shared` da VM,
  montada em `/mnt/shared` (9p, tag `hostshare`). Pastas extras do host são
  opt-in (`--mount HOST[:TAG[:ro]]`, uma tag 9p cada) e o unit `redemoinho-vm-mounts` as
  monta em `/mnt/<tag>`. Não há `virtiofsd`; `live` não tem pasta.
- **NAS pela VPN:** o guest só tem a rota do túnel Surfshark. `nas:` (nome/endereço
  da LAN) pode não resolver ou não rotear; por isso o repo entra pela shared, não
  por clone.
- **USB passthrough:** o QEMU só expõe o tablet USB virtual, não dispositivos
  físicos do host.
- **X11/XWayland:** o desktop é Wayland; apps X11 puros não são instalados por
  padrão.
- **Suspender/hibernar e resize automático de tela:** não fazem parte deste
  provisionamento.

## Pasta shared no dia a dia

O `redemoinho vm` monta `<base>/<nome>/shared` no guest em `/mnt/shared` (9p, tag
`hostshare`). No host, pegue o caminho com `redemoinho vm shared arch` e jogue arquivos
ali; no guest, eles aparecem em `/mnt/shared`. Também funciona ao contrário: o que
o guest gravar na pasta aparece no host. É dedicada à VM e descartável — não é um
diretório do host montado no guest, e sim uma pasta por VM. Não ponha segredo: o
guest lê os mesmos arquivos. O `provision-sway.sh` continua aceitando `--repo` e
`--clone-from`, mas o caminho oficial é a shared.

## Testes (no host, sem root)

```sh
bash -n tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh
bash -n tools/desktop/redemoinho-cli/vm/guest/redemoinho-sway-guest
bash -n tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh
bash -n tools/desktop/redemoinho-cli/vm/guest/install-arch.sh
python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli/vm
shellcheck -x tools/desktop/redemoinho-cli/vm/guest/*.sh \
  tools/desktop/redemoinho-cli/vm/guest/redemoinho-sway-guest   # se estiver instalado
```

O teste `tests/tools/desktop/redemoinho-cli/vm/test_provision_sway.py` confere sintaxe, `set -euo pipefail`, a
lista de pacotes (sem `systemctl enable` dos units estáticos), a recusa de
`/etc/os-release` não-Arch e a aceitação de Arch base e de derivado (arquivo
simulado por `REDEMOINHO_OS_RELEASE`), além de que o script não carrega caminho
de segredo. Também cobre o launcher: com um XWayland simulado o
`spice-vdagent` sobe com `DISPLAY=:0`, sem o binário a sessão segue e entra no
`sway`, e o launcher não força nem desliga o XWayland. Cobre ainda o
`--autostart`: sem a flag o `~/.bash_profile` não é criado, com a flag o bloco do
`tty1` aparece e rodar duas vezes não duplica. `tests/tools/desktop/redemoinho-cli/vm/test_guest_install.py`
cobre o `install-arch.sh` (particionamento, pacstrap, grub, identidade, fstab 9p,
sem `eval`/segredo, e sem `systemctl enable` dos units estáticos) e o
`make-repo-tar.sh` (tarball curado, recusa de segredo dentro das pastas e de
arquivo acima de 20 MiB).

Os testes do host (sem root) incluem `tests/tools/desktop/redemoinho-cli/vm/test_redemoinho_vm_cli.py` (ajuda,
`--headless`, `screenshot`, `type --stdin`, pasta shared criada no `install`/`start`)
e `tests/tools/desktop/redemoinho-cli/vm/test_polkit_rule.py` (a regra cobre só `/usr/local/bin/redemoinho-vm-net` para
o grupo `wheel`).

## Limitações conhecidas do provisionamento

- Ele copia as configs por cima das do guest. Se você editar
  `~/.config/sway/redemoinho-sway.conf` no guest e rodar de novo, a cópia do repo
  vence; edite o repo ou use `~/.config/sway/guest.conf` para overrides.
- O Sway do guest habilita XWayland no modo padrão (lazy), mas os apps do desktop
  são Wayland. O `spice-vdagent` (X11-only) é iniciado pelo launcher sob o
  XWayland, então copy/paste host↔guest vale para clientes X11; para apps
  Wayland nativos e para o resize automático ele não serve — bridge Wayland é o
  item 216.
- O visual assume Noto Sans, Hack Nerd Font e JetBrains Mono; os pacotes de
  fonte entram no provisionamento, mas sem eles o Pango/Waybar caem para outra
  fonte.
