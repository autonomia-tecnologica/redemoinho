# desktop: a primeira fatia é Sway + Arch Linux base

A estrutura unificada de ícones (desktop, Android, web) está em `../ICONS.md`. Esta pasta é a
fatia de desktop da identidade. O alvo é **Sway sobre Arch Linux base**. Manjaro, EndeavourOS e
qualquer outro derivado são compatibilidade, não dependência: nada aqui exige pacote, caminho ou
comportamento que só exista neles. GNOME, KDE/Plasma e X11 não são suporte; o que existir deles é
compatibilidade. As dependências de sistema do desktop estão declaradas em
`dotfiles/pkg/arch-base.txt` (pacotes Arch, sem derivado). Ela não substitui `docs/brand/design.md` nem
`brand/tokens.json`; ela diz como o desktop consome os dois. O **launcher Android** é outro assunto,
em `../android/launchers.md`; o menu de apps do Sway está em `app-menu.md`. O contrato do desktop
como IDE no SO, com a superfície e o que fica de fora, está em
[`../../linux-ide.md`](../../linux-ide.md).

## O que tem aqui

| arquivo | o que é |
|---|---|
| `icons.json` | manifesto do tema de ícones XDG: cada app, o ícone próprio ou o SVG oficial, a licença e a origem |
| `install.sh` | instala o tema em `${XDG_DATA_HOME:-$HOME/.local/share}/icons/Redemoinho` (userland) |
| `app-menu.md` | menu de apps do Sway (nwg-menu); não é o launcher Android |
| `NOTICE.md` | marcas e licenças dos logos de terceiros |
| `symbolic/` | símbolos chapados desenhados por nós para apps sem `-symbolic` oficial |
| `upstream/` | logos oficiais versionados quando o pacote não instala o SVG |

O gerador mora em `make_icon_theme.py`; a sequência determinística está no `../Makefile`.

## Tema de ícones XDG

O tema se chama `Redemoinho`. Ele é um tema XDG comum:

```
Redemoinho/
  index.theme
  scalable/apps/
    redemoinho.svg
    firefox.svg
    ...
```

Regras do desenho:

- tela 108 × 108, placa navy `#10304b`, sem canto arredondado (a máscara do sistema ou do
  launcher Android arredonda);
- app próprio: o SVG da marca entra como está (já está na grade 108);
- app de terceiro: o SVG oficial entra centralizado numa caixa de 72, **sem recoloração**;
- só SVG; se o pacote só tiver PNG, o app fica de fora (não rasterizar para "resolver");
- nada de `sudo`: a instalação é toda em `$HOME`.

Por que a caixa é 72: no desktop a placa é quadrada e o tema XDG mostra o ícone inteiro. No
Android a máscara é outra e a caixa será menor (a zona segura de raio 33); isso é a fatia
`../android/`, não este tema.

## Chapado e tintável (symbolic)

Onde a plataforma deixa mudar só a cor, o tema entrega também `symbolic/apps/<id>-symbolic.svg`
com `currentColor`:

- **GTK/desktop:** ícone `-symbolic`; o tema pinta conforme o `color` do widget;
- **Android:** camada `monochrome` do ícone adaptativo (a mesma ideia, no pacote do launcher,
  ver `../android/android.md`);
- **Web/PWA:** `mask-image` + `background: currentColor` (a família de interface já usa isso).

O ícone colorido oficial continua sendo o principal; o chapado é o modo secundário. A origem:

| situação | comportamento |
|---|---|
| app nosso | o gerador tira a placa e troca navy/moon por `currentColor` |
| app de terceiro com `-symbolic.svg` oficial | usa o oficial, recolorido para `currentColor` |
| app de terceiro sem official, com `symbolic_path` | usa o símbolo desenhado por nós em `symbolic/` |
| app de terceiro sem nada | fica só o colorido (`auto`); `derive` tenta silhueta, opt-in |
| `"symbolic": "off"` | não gera chapado |
| `"symbolic": "require"` | falha se não houver oficial nem `symbolic_path` |

`--no-symbolic` desliga a geração inteira. O `symbolic`/`derive` é opt-in porque a silhueta
derivada de um logo cheio pode virar uma mancha; o oficial ou o desenho nosso são melhores.

## De onde vem o logo oficial

O gerador procura, nesta ordem:

1. `--icon-dir` (teste e uso explícito);
2. `$XDG_DATA_HOME/icons/hicolor/scalable/apps`;
3. Flatpak do usuário e do sistema;
4. `hicolor/scalable/apps` de cada `$XDG_DATA_DIRS`;
5. `Adwaita/scalable/apps` como último recurso.

`hicolor` é onde o próprio app instala o logo oficial. Papirus, Breeze e outros temas de terceiros
reescrevem o desenho; por isso não entram na busca. Ler `/usr/share` é permitido; escrever lá não.

O ícone do sistema é local: muda quando o pacote atualiza. Para saída reproduzível, versione o SVG
oficial em `upstream/` e use `"kind": "upstream"` com `"sha256"`; o gerador recusa hash ausente ou
diferente.

## Comandos

Da raiz do repo:

```sh
python3 apps/brand-generator/desktop/make_icon_theme.py                  # gera brand/dist/icon-theme/
python3 apps/brand-generator/desktop/make_icon_theme.py --check          # confere sem escrever
python3 apps/brand-generator/desktop/make_icon_theme.py --strict         # app opcional ausente vira erro
python3 apps/brand-generator/desktop/make_icon_theme.py --only firefox   # só um app
python3 apps/brand-generator/desktop/make_icon_theme.py --no-symbolic    # só o colorido
make -C apps/brand-generator install-icons                       # gera e instala no usuário
```

Saída esperada:

```
Redemoinho: 12 ícones em .../brand/dist/icon-theme/Redemoinho
  redemoinho (own) <- .../brand/redemoinho.svg + symbolic (generated)
  firefox (system) <- /usr/share/icons/hicolor/scalable/apps/firefox.svg + symbolic (source: ...)
  pulado: vlc (não achei SVG oficial: vlc)
```

`--check` é o contrato de CI: falha se o `dist` estiver velho, se faltar arquivo ou se um SVG
gerado tiver mudado.

## Adicionar um app

1. descubra o nome do ícone no `.desktop` (`Icon=`) e confirme que existe um SVG em
   `/usr/share/icons/hicolor/scalable/apps/`;
2. acrescente uma entrada em `icons.json` com `id` = nome do ícone, `names` (variações),
   `license` e `upstream`;
3. rode o gerador e confira o SVG em `brand/dist/icon-theme/Redemoinho/scalable/apps/`;
4. rode `--check` e os testes.

App próprio usa `kind: "own"` e `path` relativo à raiz de `brand/`; ele já está na grade e não é
normalizado.

## O que ainda falta

- aplicar o tema no Sway/Waybar/Rofi (sessão de temas; não nesta rodada);
- decidir o token monoespaçado e regenerar os temas (sessão de temas);
- **launcher Android**: escolher e suportar (`../android/launchers.md`);
- Android: mesma grade, caixa segura menor e pacote de ícone do **launcher Android**;
- migrar os ícones de serviço de terceiros para os logos oficiais.
