# android: a porta, e o launcher de verdade

Android é uma **porta** da identidade, não o desktop de referência. O desktop suportado é Sway +
Arch Linux; aqui ficam os apps da suíte e o **launcher da tela inicial**, que é o "launcher" do
pedido, e não o Rofi/Fuzzel do Sway (esse é só o menu de apps, em `../desktop/app-menu.md`).

A configuração do Redemoinho é centralizada no repositório (desktop (`dotfiles/`), NAS
(`hosts/nas/`), VPS (`hosts/vps/`) e serviços (`services/`)), e o celular é uma porta dessa
mesma config. O que é específico do A17 mora em `android/kvaesitso/a17.kvaesitso`, com a receita,
a privacidade e a regra de regravar em `kvaesitso/README.md`.

## Launcher escolhido

O launcher oficial é o **Kvaesitso** (decisão do Fulano Exemplo, 30/11/2026; é o que ele usa no A17).
É FOSS, instala como app normal, lê o formato ADW de pacote de ícones e aceita o filtro
`app.lawnchair.icons.THEMED_ICON` para o modo temático. Não pede root nem Shizuku.

O contrato da tela principal é mínimo e documentado; a config aplicada no A17 é versionada como
snapshot em `kvaesitso/a17.kvaesitso` (não é template de outro aparelho):

- busca no topo;
- favoritos com os três apps da suíte (`apps`, `alertas`, `lauda`);
- o resto vive no app drawer;
- sem widget de terceiro, sem página cheia, sem grade fixa de ícones e sem dock.

No Kvaesitso isso é a tela padrão com a busca, o recurso de **Favorites** do próprio launcher
(que não é widget fechado) e o app drawer. Quem configura escolhe o estilo de relógio vazio e não
adiciona outros widgets.

## O pacote de ícones

`brand/android/iconpack/` é o pacote ADW gerado por `brand/make_android_iconpack.py`:

- `appfilter.xml`: mapa `ComponentInfo{pacote/classe}` → drawable dos três apps da suíte;
- `drawable.xml`: índice dos ícones para a escolha manual (suíte e serviços da casa);
- `iconpack.xml`: metadados e a lista `icon_pack` que os launchers antigos leem;
- `drawables/<id>.xml`: ícone adaptativo com fundo, frente e `<monochrome>`;
- `drawables/<id>_foreground.xml` e `<id>_monochrome.xml`: vetores da frente e da silhueta;
- `AndroidManifest.xml`: o pacote como APK separado, com os filtros de tema e o modo temático.

Cada ícone é adaptativo: fundo navy `#10304b` (token `palette.navy`), frente colorida e camada
`monochrome` branca. O Kvaesitso pinta a camada monocromática com a cor do sistema quando os
ícones temáticos estão ligados. A frente preserva o desenho oficial; o detalhe navy que era
vazado na placa some no monocromático (não existe cor de placa para abrir o vazado).

Fontes: `brand/redemoinho.svg` (Apps), `brand/apps/alertas.svg` (Alertas), `brand/services/own/`
(Visualizador e os placeholders pendentes) e `brand/android/iconpack/sources/lauda.svg`
(transcrição vetorial do ícone do Lauda, sem desenho novo). Os logos oficiais de terceiro de
`brand/services/upstream/` ficam fora do pacote: o conversor de VectorDrawable cobre a grade
navy/moon, não o gradiente/`use` do logo. O **Lawnicons** continua como pacote de apoio para o que
ele cobre; o pacote Redemoinho cobre a suíte e os serviços próprios. Não há fork do Lawnicons.

Os serviços entram como ícones para escolha manual. O mapa automático por `ComponentInfo` de cada
serviço de terceiro fica para outra fatia (adivinhar o `ComponentInfo` seria inventar dado). As
marcas e licenças dos apps de terceiro continuam no `../desktop/NOTICE.md`.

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

`python3 brand/make_theme.py` gera os papéis de parede a partir de
`tokens.wallpaper.variants`:

| variante | tamanho | para quê |
|---|---|---|
| `redemoinho-1080x2400` | 1080×2400 | genérica (retrato 20:9) |
| `redemoinho-1080x2340` | 1080×2340 | A17 (SM-A175F, 1080×2340) |

Cada uma sai em `brand/dist/wallpapers/<nome>.{svg,png}` (campo navy-deep, halo em glow e a
espiral centralizada). O mesmo `make_theme.py` gera o artefato Android em
`brand/dist/android/` (`Luna.java` e `values/colors.xml`, só o escuro), que os `build.py` do app de
aplicações e do Alertas copiam; cor, escala, grade e raio não se repetem no app.

O papel de parede do A17 é aplicado **à mão**, pelo picker nativo da Samsung, porque o crop do
Fossify Gallery grava 4680×2340 e corta a espiral:

```sh
adb push brand/dist/wallpapers/redemoinho-1080x2340.png /sdcard/Pictures/
```

No aparelho: **Configurações → Papel de parede e estilo → Papel de parede → Galeria**, escolher
`redemoinho-1080x2340.png` e aplicar na tela inicial e na de bloqueio. Não use o Fossify Gallery
para definir o papel de parede. A paleta de cores do sistema (navy/azul) também é passo manual em
**Papel de parede e estilo → Paleta de cores**; não há como fixá-la por `adb` de forma confiável.

## Aplicar o pacote de ícones pelo backup do Kvaesitso

A config do Kvaesitso do A17 é versionada como **snapshot** em
`brand/android/kvaesitso/a17.kvaesitso`; não é template de outro aparelho nem se edita à mão. O
resto do repositório é o patch do backup exportado: o `.kvaesitso` é um ZIP com `settings.json`,
`meta`, `favorites.0000`, `widgets2.0000` e outras entradas, e `brand/android/kvaesitso_backup.py`
altera apenas três chaves de `settings.json`:

- `iconsPack` (nome do pacote; `null` = System);
- `iconsPackThemed` (ícones temáticos do pacote);
- `iconsThemed` (ícones temáticos do launcher).

Receita reprodutível, da raiz do repo:

```sh
# 1. gerar e assinar o pacote (a chave fica em $HOME, fora do git)
python3 brand/make_android_iconpack.py --apk --sdk "$ANDROID_SDK_ROOT" \
    --keystore "$HOME/.config/redemoinho-iconpack.keystore" \
    --keystore-pass-file "$HOME/.config/redemoinho-iconpack.pass"

# 2. instalar no aparelho
adb install -r brand/dist/android/redemoinho-iconpack.apk

# 3. exportar o backup no Kvaesitso (Configurações → Backup e Restauração → Backup) e trazê-lo
adb pull /sdcard/Download/redemoinho.kvaesitso /tmp/redemoinho.kvaesitso

# 4. corrigir só as três chaves (a saída não pode ser o mesmo arquivo)
python3 brand/android/kvaesitso_backup.py \
    /tmp/redemoinho.kvaesitso /tmp/redemoinho-patched.kvaesitso
adb push /tmp/redemoinho-patched.kvaesitso /sdcard/Download/

# 5. importar no Kvaesitso (Configurações → Backup e Restauração → Restauração)
```

O patch preserva favoritos, grade, widgets, `meta` e qualquer entrada desconhecida do ZIP. Para
deixar os ícones coloridos (sem tema do sistema), use `--no-themed`; para outro pacote, use
`--icon-pack <pacote>`. Falta de `settings.json` no ZIP, `settings.json` duplicado ou tentativa de
sobrescrever a entrada terminam com mensagem e código de saída diferente de zero.

O snapshot já aplicado no A17 fica em `brand/android/kvaesitso/a17.kvaesitso`; para restaurar sem
exportar de novo, use **Configurações → Backup e Restauração → Restauração** e escolha esse arquivo.
Privacidade, data, versão, hash e a regra de regravar estão em `kvaesitso/README.md`.

## Aplicar no aparelho (validação do )

1. instalar o Kvaesitso pelo F-Droid/IzzyOnDroid;
2. instalar o APK assinado do pacote Redemoinho;
3. aplicar o backup corrigido (seção acima) ou, à mão, em **Configurações → Grade e ícones**,
   escolher o pacote **Redemoinho**;
4. ligar **Ícones temáticos** e conferir que `apps`, `alertas` e `lauda` seguem a cor do sistema;
5. aplicar o papel de parede 1080×2340 pelo picker nativo da Samsung e conferir a legibilidade no
   tema escuro;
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
