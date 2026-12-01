# Menu de apps do Sway (não é o launcher Android)

O nwg-menu é o **menu de aplicativos do desktop** (decisão do arquiteto, 30/11/2026). O Rofi
continua no repo para `drun` avulso. O "launcher" que o Fulano Exemplo quer
suportar é o da **tela inicial do Android**; esse fica em `../android/launchers.md`. Não misturar
os dois: o menu do Sway lê tema de ícones XDG; o launcher Android usa pacote de ícones e a camada
`monochrome` do sistema.

## O contrato do menu do Sway

- Tema de ícones XDG `Redemoinho`, instalado em
  `${XDG_DATA_HOME:-$HOME/.local/share}/icons/Redemoinho/`.
- O menu lê o tema do sistema; o arquivo de tema do menu (`.rasi`/`.ini`/`.css`) só define cor,
  fonte, largura e comportamento, sempre a partir de `brand/tokens.json`.
- Sem root; sem `/usr`; sem pacote do sistema.

Instalar o tema de ícones:

```sh
make -C brand install-icons
```

Conferir:

```sh
ls ~/.local/share/icons/Redemoinho/scalable/apps | head
```

## Candidatos para o menu do Sway

| menu | como consome ícone | como apontar | estado |
|---|---|---|---|
| **nwg-menu** (atual) | tema de ícones do sistema | CSS `menu-start.css` gerado dos tokens | escolhido no ; busca, categorias, fixados e energia |
| **Rofi** | tema de ícones do sistema; `icon-theme` | `rofi -show drun -icon-theme Redemoinho` ou `icon-theme: "Redemoinho";` | `drun` avulso; tema `redemoinho.rasi` |
| **Fuzzel** | XDG; `icon-theme` no `fuzzel.ini` | `icon-theme=Redemoinho` | candidato Wayland puro |
| **Wofi** | GTK/tema do sistema | `icon-theme` no `config` | candidato leve |
| **nwg-launchers** | GTK | tema do sistema | candidato GTK |
| **Waybar** (tray) | tema do sistema | GTK/hicolor | não é menu de apps, mas usa o tema |
| **SwayNC** | GTK | tema do sistema | não é menu de apps |

O menu do Sway está resolvido com o nwg-menu e o resto da lista fica como candidato, sem bloquear a
identidade. A decisão que importa é o **launcher Android** ().

## O que o menu do Sway não faz

- Não pinta SVG por item: nwg-menu/Rofi/Fuzzel mostram o ícone colorido; o `symbolic` do GTK vale
  para os apps, não para a linha do menu.
- Não instala em `/usr/share/icons` nem pede `sudo`.
- Não usa tema de terceiro (Papirus/Breeze) como fonte; o tema é o `Redemoinho`.
- Não define o visual do launcher Android; são pipelines diferentes.
