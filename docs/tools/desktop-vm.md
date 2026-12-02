# desktop-vm

VM vitrine do desktop Redemoinho para abrir em Windows/macOS. É demonstração:
não é suporte nativo, não é a máquina da casa e não substitui o `vm-vpn`.

O `build.sh` baixa a cloud image oficial do Arch Linux (x86_64), confere o
SHA-256 do manifesto, cria um overlay qcow2 e um seed ISO de cloud-init. O
cloud-init instala os pacotes de `dotfiles/pkg/arch-base.txt`, extrai um payload
curado de `dotfiles/home` + `brand/` e deixa o console entrar no Sway. O tema é
gerado de `brand/tokens.json` dentro da VM, como no desktop.

Nada roda com root no host: sem `sudo`, sem `mount`, sem serviço residente. O
payload não leva cofre, snapshot de pacotes nem dado da máquina.

## Requisitos

- Host com `bash`, `python3`, `curl`, `tar`, QEMU (`qemu-img` e
  `qemu-system-x86_64`) e `xorriso` (pacote `libisoburn`).
- Acelerador: KVM no Linux, HVF no macOS Intel, WHPX no Windows. Sem ele o
  QEMU cai em TCG, que funciona, mas é lento.
- ~3 GB de disco para começar (overlay de 20 GB, esparso; a imagem base tem
  cerca de 570 MB) e 4 GB de RAM para a VM.
- Rede no guest no primeiro boot: o cloud-init baixa os pacotes do Arch.

Windows: QEMU, MSYS2/Git Bash e xorriso no `PATH`; habilite o Windows Hypervisor
Platform para WHPX. macOS: `brew install qemu xorriso`; em Apple Silicon a
imagem x86_64 roda em TCG (lenta), porque o HVF não acelera convidado de outra
arquitetura.

## Montar

```sh
tools/desktop-vm/build.sh --dry-run          # plano, não escreve nada
tools/desktop-vm/build.sh                    # artefato em ${XDG_DATA_HOME:-$HOME/Apps}/redemoinho-desktop-vm
tools/desktop-vm/build.sh --out ~/Apps/vm    # pasta alternativa, sempre fora do repo
tools/desktop-vm/build.sh --force            # refaz o destino (baixa a base de novo)
```

`--name`, `--image-url`, `--checksum-url`, `--checksum-file` e `--disk-size`
existem para espelho próprio ou teste offline. A pasta gerada é autocontida:
`base.qcow2`, `disk.qcow2`, `seed.iso`, `seed/` e `run.sh`. Copie a pasta
inteira para o host Windows/macOS se montar em outro lugar. `--force` só
substitui uma pasta criada por esta ferramenta (marcador `.desktop-vm-artifact`);
qualquer outra é recusada para não apagar dado da pessoa.

## Abrir

```sh
cd <artefato> && ./run.sh                    # VNC em 127.0.0.1:5901
./run.sh --display gtk                      # janela local, onde o QEMU tiver GTK
./run.sh --display cocoa                    # janela local no macOS
./run.sh --display none                     # sem janela (headless)
./run.sh --accel tcg                        # força TCG
./run.sh --memory 4096 --cpus 2
./run.sh --spice                            # adiciona o servidor SPICE na 5930
```

No Windows/macOS, conecte um cliente VNC (TigerVNC, RealVNC etc.) em
`127.0.0.1:5901`. O padrão não abre janela no host. O usuário `redemoinho` entra
sozinho no console, sem senha e sem `sudo`; o Sway sobe no `tty1`.

## O que a VM tem

- Arch Linux base + Sway, Waybar, Ghostty, Firefox, Rofi, nwg-menu, Yazi e o
  restante de `dotfiles/pkg/arch-base.txt`.
- Configs de `dotfiles/home` ligadas no `$HOME` pelo `link-configs.sh`.
- Tema Luna gerado de `brand/tokens.json`; ícones e papéis de parede de `brand/`.

## O que não tem (limites)

- Não é suporte: o alvo continua Arch Linux base no equipamento de verdade.
- Sem serviço da casa, tailnet, cofre, SSH para o NAS ou acesso ao `$HOME` do
  host. A rede do QEMU é NAT isolada.
- Sem áudio, sem GPU passthrough e sem 3D: o vídeo é VNC em software; vídeo,
  jogos e apps acelerados não são o alvo.
- Sem clipboard completo, sem Waydroid, sem câmera e sem portas USB do host.
- O primeiro boot depende da rede para o `pacman`; sem rede, a VM sobe sem o
  desktop completo.
- Persistência só no `disk.qcow2`. Para voltar ao estado inicial, rode
  `build.sh --force` e descarte a pasta antiga.

## Validação no repo (headless)

```sh
bash -n tools/desktop-vm/build.sh
bash -n tools/desktop-vm/run.sh
python3 -m unittest discover -s tools/desktop-vm/tests
make test-tools/desktop-vm
make test-root
```

A suíte usa `curl`, `qemu-img`, `xorriso` e `qemu-system-x86_64` falsos no
`PATH`: não baixa imagem e não sobe VM.
