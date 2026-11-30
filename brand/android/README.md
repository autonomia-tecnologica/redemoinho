# android: a porta, e o launcher de verdade

Android é uma **porta** da identidade, não o desktop de referência. O desktop suportado é Sway +
Arch Linux; aqui ficam os apps da suíte e o **launcher da tela inicial** — que é o "launcher" do
pedido, e não o Rofi/Fuzzel do Sway (esse é só o menu de apps, em `../desktop/app-menu.md`).

## Launcher escolhido

O launcher oficial é o **Kvaesitso** (decisão do Fulano Exemplo, 30/11/2026; é o que ele usa no A17).
É FOSS, instala como app normal, lê o formato ADW de pacote de ícones e aceita o filtro
`app.lawnchair.icons.THEMED_ICON` para o modo temático. Não pede root nem Shizuku.

O contrato da tela principal é mínimo e documentado, não é configuração versionada do Kvaesitso:

- busca no topo;
- favoritos com os três apps da suíte (`apps`, `alertas`, `lauda`);
- o resto vive no app drawer;
- sem widget de terceiro, sem página cheia, sem grade fixa de ícones e sem dock.

No Kvaesitso isso é a tela padrão com a busca, o recurso de **Favorites** do próprio launcher
(que não é widget fechado) e o app drawer. Quem configura escolhe o estilo de relógio vazio e não
adiciona outros widgets.

## O pacote de ícones

`brand/android/iconpack/` é o pacote ADW gerado por `brand/make_android_iconpack.py`:

- `appfilter.xml` — mapa `ComponentInfo{pacote/classe}` → drawable dos três apps da suíte;
- `drawable.xml` — índice dos ícones para a escolha manual (suíte e serviços da casa);
- `iconpack.xml` — metadados e a lista `icon_pack` que os launchers antigos leem;
- `drawables/<id>.xml` — ícone adaptativo com fundo, frente e `<monochrome>`;
- `drawables/<id>_foreground.xml` e `<id>_monochrome.xml` — vetores da frente e da silhueta;
- `AndroidManifest.xml` — o pacote como APK separado, com os filtros de tema e o modo temático.

Cada ícone é adaptativo: fundo navy `#10304b` (token `palette.navy`), frente colorida e camada
`monochrome` branca. O Kvaesitso pinta a camada monocromática com a cor do sistema quando os
ícones temáticos estão ligados. A frente preserva o desenho oficial; o detalhe navy que era
vazado na placa some no monocromático (não existe cor de placa para abrir o vazado).

Fontes: `brand/redemoinho.svg` (Apps), `brand/apps/alertas.svg` (Alertas), os 17 SVGs de
`brand/services/` e `brand/android/iconpack/sources/lauda.svg` (transcrição vetorial do ícone do
Lauda, sem desenho novo). O **Lawnicons** continua como pacote de apoio para o que ele cobre;
o pacote Redemoinho cobre a suíte e os serviços da casa. Não há fork do Lawnicons.

Os serviços entram como ícones para escolha manual. O mapa automático por `ComponentInfo` de cada
serviço de terceiro depende do  (logo oficial e package Android do app); adivinhar o
`ComponentInfo` seria inventar dado. As marcas e licenças dos apps de terceiro continuam no
`../desktop/NOTICE.md`; o pacote Android reusa os mesmos desenhos de serviço do estado atual.

## Comandos

Rodar da raiz do repo:

```sh
python3 brand/make_android_iconpack.py            # gera brand/android/iconpack
python3 brand/make_android_iconpack.py --check    # confere sem escrever
python3 -m unittest brand.tests.test_android_iconpack
make -C brand check                               # identidade inteira, headless
```

O APK é um pacote separado e não é gerado no `--check` (o `dist/` é descartável). O build usa
`aapt2`, `zipalign` e, se houver chave, `apksigner`; não instala nada:

```sh
python3 brand/make_android_iconpack.py --apk --sdk "$ANDROID_SDK_ROOT"
```

Sem `--keystore`, o APK sai sem assinatura (serve para conferir o conteúdo com `unzip -l` e
`aapt2 dump`). Para instalar no aparelho, assine com a chave do usuário, fora do repositório:

```sh
python3 brand/make_android_iconpack.py --apk --sdk "$ANDROID_SDK_ROOT" \
    --keystore "$HOME/.config/redemoinho-iconpack.keystore" \
    --keystore-pass-file "$HOME/.config/redemoinho-iconpack.pass"
```

A chave é userland, fica em `$HOME` e nunca entra no repositório. O APK sai em
`brand/dist/android/redemoinho-iconpack.apk` (fora do git).

## Papel de parede e tema escuro

`python3 brand/make_theme.py` gera `brand/dist/wallpapers/redemoinho-1080x2400.png` a partir de
`tokens.wallpaper.variants`: campo navy-deep, halo em glow e a espiral centralizada. O mesmo
`make_theme.py` gera `brand/dist/android/values{,-night}/colors.xml` para os apps da suíte. Use o
papel de parede do Kvaesitso e o tema escuro do Android; o claro é só compatibilidade.

## Aplicar no aparelho (validação do )

1. instalar o Kvaesitso pelo F-Droid/IzzyOnDroid;
2. instalar o APK assinado do pacote Redemoinho;
3. em **Configurações → Grade e ícones**, escolher o pacote **Redemoinho**;
4. ligar **Ícones temáticos** e conferir que `apps`, `alertas` e `lauda` seguem a cor do sistema;
5. aplicar o papel de parede 1080×2400 e conferir a legibilidade no tema escuro;
6. deixar a tela principal com busca e Favorites; abrir o app drawer para o resto;
7. abrir os três apps da suíte.

Se o Lawnicons também estiver instalado, ele é a base para os apps de terceiro; o pacote
Redemoinho cobre os três apps da suíte.

## O que não entra

- Launcher fechado (Nova, Niagara, Smart Launcher) ou pacote de ícones fechado.
- Root, Shizuku obrigatório, módulo Magisk ou tema de sistema que exija escrever em `/system`.
- KWGT/KLWP ou qualquer widget fechado.
- Recolorir o logo oficial no ícone colorido; a tinta é só na camada `monochrome`.
- Confundir o launcher Android com o menu de apps do Sway.
