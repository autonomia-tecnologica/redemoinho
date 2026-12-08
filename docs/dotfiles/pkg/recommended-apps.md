# Apps recomendados

Lista pública e declarativa dos apps que compõem o Redemoinho no desktop e no celular. Ela não é
inventário de pacotes: o que está instalado mas não faz parte do ambiente não entra, e o que o
ambiente já usa entra. A escolha de cada app é da sessão, com o motivo registrado aqui; o arquiteto
veta por exceção. A config do micro e o gerenciador de rede apontam para esta lista.

Estados usados nas tabelas:

- `em uso`: o ambiente já assume o app; a config ou o serviço está no repo.
- `em uso, fora do arch-base`: o app roda hoje, mas ainda não entrou no alvo de pacotes
  [`arch-base.txt`](../../../dotfiles/pkg/arch-base.txt).
- `planejado`: depende de item de trabalho aberto.
- `na instância`: saiu do repo público e vive só na instância pessoal.
- `a decidir`: a escolha depende de item aberto; a lista registra o candidato.

## Terminal e shell

| app | papel | estado | motivo |
|---|---|---|---|
| Ghostty | terminal do desktop | em uso | a config e o tema `redemoinho` moram em `home/.config/ghostty/`; toda aba nasce do mesmo config |
| tmux | multiplexador de terminal | em uso, fora do arch-base | o Ghostty não desenha margem porque o tmux já cuida do layout |
| zsh | shell interativo | em uso | `home/.zshrc` com oh-my-zsh e os plugins `git` e `docker` |

## Editor e escrita

| app | papel | estado | motivo |
|---|---|---|---|
| Neovim | editor de código | em uso, fora do arch-base | `home/.config/nvim/init.lua` com o LanguageTool do NAS; os shims `vi` e `vim` apontam para ele |
| micro | editor de texto e escrita | em uso | config com o tema `escrita`, contagem de palavras e o plugin de revisão e impressão |
| Visual Studio Code | editor gráfico | em uso, fora do arch-base | o `env/manifest.yaml` escreve as flags e o `settings.json` dele; o pacote vem do AUR |

## Notas

| app | papel | estado | motivo |
|---|---|---|---|
| Obsidian | notas e base de conhecimento | em uso, fora do arch-base | o cofre da Biblioteca e o plugin que usa o mesmo LanguageTool do Neovim e do VS Code |

## Navegador

| app | papel | estado | motivo |
|---|---|---|---|
| Firefox | navegador do dia a dia | em uso | está no `arch-base.txt`, tem `user.js` e `userChrome.css` com o papel de parede e as cores da marca |
| Chromium | navegador secundário | em uso, fora do arch-base | também é o Chromium headless dos testes de web; o navegador do uso diário é o Firefox |

## E-mail

| app | papel | estado | motivo |
|---|---|---|---|
| Thunderbird | e-mail | em uso, fora do arch-base | janela na workspace própria e atalho na Waybar |

## Arquivos e desktop

| app | papel | estado | motivo |
|---|---|---|---|
| Sway | compositor Wayland | em uso | `home/.config/sway/`, com a grade e as cores do Redemoinho |
| Waybar | barra do desktop | em uso | barra de cima e de baixo, com módulos próprios para discos, caminho e atalhos |
| Rofi | seletor de janelas e comandos | em uso | fallback do `sway-menu` quando o nwg-menu não está no `PATH`; a config fica em `home/.config/rofi/` |
| nwg-menu | menu de aplicativos | em uso | é o menu de apps aberto pelo Super+D e pelo logo da Waybar |
| Yazi | gerenciador de arquivos no terminal | em uso | `yazi` pelo terminal (o `Super+E` agora abre o Dolphin); o plugin `mount` fica na tecla `M` |
| Dolphin | gerenciador de arquivos gráfico | em uso, fora do arch-base | `Super+E` e o botão de arquivos da Waybar; herda o tema Qt (`qt6ct`/Fusion) e os ícones Papirus; miniatura de vídeo pelo `ffmpegthumbs` |
| dunst | notificações | em uso | notificador do `arch-base.txt`, iniciado pelo Sway e com o tema gerado |
| pavucontrol | mixer de áudio | em uso | abre flutuante e centralizado no Sway; o áudio é PipeWire com WirePlumber |
| polkit-gnome | agente de autenticação | em uso | agente do `pkexec` e dos portais da sessão |
| swaybg, swayidle, swaylock | papel de parede, idle e bloqueio | em uso | trio do `arch-base.txt` para a sessão Sway |

## Rede e acesso remoto

| app | papel | estado | motivo |
|---|---|---|---|
| NetworkManager | gerenciador de rede | em uso | gerenciador do desktop, com os plugins de VPN; o perfil com `autoconnect=yes` reconecta depois de uma queda |
| nmtui | escolher rede no terminal | em uso | vem do pacote `networkmanager`; abre pelo clique no módulo `network` da Waybar, com o estado (wifi, cabo, desconectado) no glifo |
| Tailscale | rede privada entre os aparelhos | em uso, fora do arch-base | é a tailnet que liga desktop, NAS, VPS e celular |
| Syncthing | sincronização de arquivos | em uso, fora do arch-base | leva a Biblioteca e a pasta `dist/` dos APKs entre desktop, NAS e celular |

## Segurança

| app | papel | estado | motivo |
|---|---|---|---|
| Bitwarden | cofre de senhas | em uso, fora do arch-base | cliente de linha de comando (`bw`) do Vaultwarden da casa |
| age e sops | cofre de segredos do repo | em uso | cifram `instance/dotfiles/secrets.enc.yaml`; a chave privada do age fica fora do repo |

## Mídia

| app | papel | estado | motivo |
|---|---|---|---|
| VLC | player de mídia | em uso, fora do arch-base | o `redemoinho theme` mescla `brand/dist/vlc/redemoinho.conf` no `vlcrc` |

## Sessão de IA

| app | papel | estado | motivo |
|---|---|---|---|
| Claude Code | agente de IA no terminal | em uso, fora do arch-base | adaptador em `tools/desktop/redemoinho-cli/`; o `claude-settings` só remove `env` e `model` |

## Suíte Android

| app | papel | estado | motivo |
|---|---|---|---|
| painel | app único da suíte: Início, Alertas e Apps | planejado | fala só com a API do painel e usa biometria e enrollment |
| iconpack Redemoinho | pacote de ícones Android | em uso | gerado pela marca e copiado para `dist/` junto com os APKs |
| Waydroid | Android no desktop | em uso, fora do arch-base | `tools/desktop/redemoinho-cli/waydroid-helper` instala e abre o APK da suíte para teste |
| crossing | firmware dos dois ESP32-S3 (CircuitPython) | em uso (firmware, não APK) | teclado e mouse compartilhados com o notebook; o daemon Linux é fase 2 |

## Binários chamados pelo Sway e pela Waybar

Todo binário que aparece em `exec`, `on-click` e `swaybar_command` do Sway e da Waybar tem pacote
declarado em [`ansible/tests/fixtures/desktop_binaries.yml`](../../../ansible/tests/fixtures/desktop_binaries.yml).
O teste `ansible/tests/test_desktop_packages.py` reprova binário sem entrada e pacote fora do
`arch-base.txt`. Os pacotes de apoio das capturas e das notificações (`grim`, `slurp`, `wl-clipboard`,
`libnotify`, `jq`) e do clipboard Wayland (`cliphist`, `wl-clip-persist`) entram no `arch-base.txt`,
junto dos pacotes que o tema referencia (`papirus-icon-theme`,
`qt6ct`, `ttf-hack-nerd`); a seção `tema` da mesma tabela lista onde cada um é usado.

Exceção aberta (a lista da tabela, campo `fora`):

- `thunderbird`: o botão de e-mail da Waybar chama o binário, mas o app está `fora do arch-base`.
  Decisão do arquiteto: entrar no `arch-base.txt` ou sair do botão.

Fora da varredura (pendente): binários chamados pelos scripts de `dotfiles/home/.local/bin/`
e de `dotfiles/home/.config/i3blocks/scripts/`, como `pkill`, `free`, `awk`, `sensors`, `udisksctl`,
`lsblk`, `nwg-menu`, `python3` e `claude`. Ainda não estão mapeados.

## Recomendações futuras e decisões abertas

- App novo entra aqui antes de virar dependência do `arch-base.txt`; app que sair do ambiente sai
  desta lista no mesmo passo.
