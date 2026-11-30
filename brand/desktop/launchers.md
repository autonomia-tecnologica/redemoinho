# Launcher: o contrato antes da escolha

O launcher específico ainda não foi escolhido (). Até a escolha, o contrato é o **tema de
ícones XDG**, que qualquer launcher lê; o adaptador do launcher escolhido é uma camada fina por
cima, não a fonte. O alvo é Sway + Arch Linux (Arch puro, EndeavourOS ou Manjaro); GNOME, KDE e
X11 estão fora do suporte — o que existir deles é compatibilidade.

## O contrato

- Tema: `Redemoinho`
- Caminho instalado: `${XDG_DATA_HOME:-$HOME/.local/share}/icons/Redemoinho/`
- Estrutura: `index.theme` + `scalable/apps/<id>.svg`
- Herança: `hicolor`
- Sem root; sem `/usr`; sem pacote do sistema.

Instalar:

```sh
make -C brand install-icons
# ou, sem make:
bash brand/desktop/install.sh
```

Conferir:

```sh
ls ~/.local/share/icons/Redemoinho/scalable/apps | head
gtk-update-icon-cache -f -t ~/.local/share/icons/Redemoinho 2>/dev/null || true
```

## Candidatos

| launcher | como consome ícone | como apontar | estado |
|---|---|---|---|
| **Rofi** (atual) | tema de ícones do sistema; `icon-theme` no `config.rasi` | `rofi -show drun -icon-theme Redemoinho` ou `icon-theme: "Redemoinho";` | funciona; já tem `redemoinho.rasi` |
| **Wofi** | GTK/ícone do sistema | `icon-theme` no `config` | candidato leve |
| **Fuzzel** | XDG; `icon-theme` no `fuzzel.ini` | `icon-theme=Redemoinho` | candidato Wayland puro |
| **nwg-launchers** | GTK | tema do sistema | candidato GTK |
| **Waybar** (tray) | tema de ícones do sistema | configuração do GTK/hicolor | não é launcher de apps, mas usa o tema |
| **SwayNC** | GTK | tema do sistema | não é launcher de apps |
| **GNOME/KDE** | tema de ícones do sistema | Configurações > Aparência | **fora do suporte** (compatibilidade) |
| **Launcher Android** | pacote de ícones adaptativo | pipeline próprio (108, caixa segura menor) | outra fatia; não é XDG |

## Onde dá para mudar só a cor

| lugar | mecanismo | usa o quê |
|---|---|---|
| GTK/apps do desktop | ícone `-symbolic` + `currentColor` | `symbolic/apps/<id>-symbolic.svg` do tema |
| Waybar | glifo de fonte pinta por `color` no CSS | Nerd Font, não SVG |
| Rofi / Wofi / Fuzzel | tema de ícones colorido; não pinta SVG por item | `scalable/apps` |
| Android (launcher) | camada `monochrome` do ícone adaptativo | pacote de ícone do launcher; a escolher |
| Web/PWA | `mask-image` + `background: currentColor` | SVG como máscara |
| Papel de parede / marca | glow e opacidade | SVG da marca |

Ou seja: onde existe o mecanismo nativo (GTK symbolic, Android monochrome, CSS mask), usamos; onde
não existe (Rofi/Fuzzel, que só mostram o ícone colorido), o tema entrega o colorido e não inventa
tinta que o launcher não aplica.

## O que decide

Critérios, em ordem:

1. **FOSS** e Wayland nativo (regra R7/R6);
2. lê tema XDG sem fork;
3. configuração declarativa e versionável (`.rasi`, `.ini`, `.css`);
4. custo baixo de manutenção (não quebra a cada release);
5. teclado primeiro, mouse opcional.

Recomendação provisória: **Rofi** já é o atual e funciona; **Fuzzel** é o candidato natural se o
desktop for 100% Wayland e o Rofi começar a atrapalhar. A decisão é do Fulano Exemplo; o  fecha.

## O que não fazer

- Não embutir hex, fonte ou espaçamento no adaptador: tudo vem de `brand/dist/` e de
  `brand/tokens.json`.
- Não copiar ícone de tema de terceiro (Papirus/Breeze) para "completar" a grade; app sem SVG
  oficial fica de fora.
- Não instalar em `/usr/share/icons` nem pedir `sudo`.
- Não criar um pacote de ícone Android antes de o launcher Android ser escolhido.
