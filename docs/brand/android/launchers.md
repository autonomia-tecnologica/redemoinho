# Launcher Android: a escolha ()

O launcher é o da **tela inicial do Android**, não o menu do Sway. A escolha está fechada: o
launcher oficial é o **Kvaesitso** (decisão do Fulano Exemplo, 30/11/2026; é o que ele usa no A17).

## Decisão

**Kvaesitso**, FOSS (GPL-3.0-or-later, F-Droid), instalado como app normal, sem root e sem
Shizuku. Ele lê o pacote ADW (`appfilter.xml`, `drawable.xml`) e aceita o filtro
`app.lawnchair.icons.THEMED_ICON`; com esse filtro o pacote declara suporte a ícones temáticos e
o launcher pinta a camada `monochrome` com a cor do sistema.

O Lawnicons continua como pacote de apoio para os apps de terceiro; o pacote Redemoinho
cobre os três apps da suíte e os serviços da casa. Não há fork do Lawnicons.

## Tela principal mínima

Contrato documentado; o snapshot do A17 é a config versionada da porta Android, em
`kvaesitso/a17.kvaesitso` (não é template):

- busca;
- favoritos com `apps`, `alertas` e `lauda`;
- app drawer para todo o resto;
- sem widget de terceiro, sem página cheia, sem grade fixa de ícones e sem dock.

O Kvaesitso já entrega a busca e o app drawer; os favoritos são o recurso **Favorites** do próprio
launcher. O relógio pode ficar no estilo vazio.

A configuração do Redemoinho é **centralizada no repositório**, como o desktop (`dotfiles/`), o NAS
(`hosts/nas/`), a VPS (`hosts/vps/`) e os serviços (`services/`). O celular é uma porta e entra
na mesma regra: o snapshot do A17 é a config versionada da porta Android, em
`brand/android/kvaesitso/a17.kvaesitso`. Ele se restaura pelo próprio Kvaesitso
(**Configurações → Backup e Restauração → Restauração**), não é template de outro aparelho e não se
edita o ZIP à mão. Quando outro aparelho entrar, ganha o próprio snapshot.

## Contrato

- app FOSS, sem root; instalação normal no aparelho (F-Droid/IzzyOnDroid/Obtainium).
- lê pacote de ícones no formato padrão (`appfilter.xml`, `drawable.xml`, `iconpack.xml`).
- suporta **ícone temático/monocromático** (o chapado que o sistema pinta) ou, no mínimo, ícone
  de pacote colorido.
- não exige launcher fechado, widget fechado, módulo Magisk ou escrita em `/system`.
- consome o papel de parede e o tema escuro da Redemoinho.
- a fonte de verdade continua em `brand/tokens.json` e `docs/brand/ICONS.md`.

## Candidatos (histórico)

| launcher | licença/estado | ícone de pacote | temático/monochrome | situação |
|---|---|---|---|---|
| **Kvaesitso** | GPL-3.0-or-later (F-Droid) | sim | sim (Lawnicons/Arcticons) | **escolhido**; busca global e tela mínima |
| Lawnchair | FOSS | sim | sim, com Lawnicons | não escolhido |
| Neo Launcher | FOSS (confirmar licença) | sim | verificar | não escolhido |
| Shade Launcher | FOSS (confirmar licença) | verificar | verificar | não escolhido |
| Nova / Niagara / Smart | fechado | nenhum | nenhum | fora da regra FOSS |

O **Lawnicons** é um pacote de ícones Apache-2.0, monocromático e de marca, compatível com vários
launchers; ele cobre a maior parte dos apps de terceiro. O pacote Redemoinho entra só para o que
faltar e para os apps nossos.

## Receita reprodutível (snapshot versionado em `kvaesitso/a17.kvaesitso`)

O que mora no repositório é o gerador, o patch e o snapshot já aplicado; a config viva continua no
aparelho. Para repetir o que foi aplicado no A17 em 30/11/2026:

```sh
# pacote de ícones: gerar, assinar e instalar
python3 brand/make_android_iconpack.py --apk --sdk "$ANDROID_SDK_ROOT" \
    --keystore "$HOME/.config/redemoinho-iconpack.keystore" \
    --keystore-pass-file "$HOME/.config/redemoinho-iconpack.pass"
adb install -r brand/dist/android/redemoinho-iconpack.apk

# wallpaper 1080×2340 no aparelho (aplicar pelo picker nativo da Samsung, não Fossify)
python3 brand/make_theme.py
adb push brand/dist/wallpapers/redemoinho-1080x2340.png /sdcard/Pictures/

# backup exportado do Kvaesitso → patch de iconsPack/iconsPackThemed/iconsThemed → importar
adb pull /sdcard/Download/redemoinho.kvaesitso /tmp/redemoinho.kvaesitso
python3 brand/android/kvaesitso_backup.py \
    /tmp/redemoinho.kvaesitso /tmp/redemoinho-patched.kvaesitso
adb push /tmp/redemoinho-patched.kvaesitso /sdcard/Download/
```

No Kvaesitso: **Configurações → Backup e Restauração → Restauração** e escolher o arquivo
corrigido. O patch só mexe em `iconsPack` (`stream.redemoinho.iconpack`), `iconsPackThemed` e
`iconsThemed` (ambos `true`); favoritos, grade, widgets e `meta` passam intactos. `--no-themed`
deixa os ícones coloridos. Falta de `settings.json` ou tentativa de sobrescrever a entrada falha
com mensagem.

O wallpaper é aplicado em **Configurações → Papel de parede e estilo → Papel de parede → Galeria**.
O Fossify Gallery não serve: ele grava crop 4680×2340 e corta a espiral; o picker nativo da
Samsung grava retrato 1080×2340. A paleta de cores do sistema (navy/azul) é escolhida à mão em
**Papel de parede e estilo → Paleta de cores**.

Como parte da config central, o que é versionado é o snapshot
`brand/android/kvaesitso/a17.kvaesitso` (e o patch que o gerou); o APK, a keystore, o `brand/dist/`
e a config de outros aparelhos não entram. Depois de mudar o layout, exporte de novo, rode o patch e
substitua o snapshot, receita em `kvaesitso/README.md`.

## O que testar no aparelho

O pacote e o APK são gerados e conferidos headless; o que falta é a validação visual no A17:

1. aplicar o pacote Redemoinho (e o Lawnicons, se o launcher permitir mais de um) e ver os
   ícones coloridos no tema escuro;
2. ligar "ícones temáticos" e conferir que a cor segue o sistema;
3. abrir os três apps da suíte (`apps`, `alertas`, `lauda`) com o pacote Redemoinho por cima;
4. conferir o papel de parede 1080×2340 e a legibilidade no escuro;
5. deixar a tela principal com busca e Favorites, sem widget de terceiro;
6. desinstalar o launcher e voltar ao padrão sem resíduo.

## O que não fazer

- Usar fonte/ícone de pacote fechado.
- Pedir root ou Shizuku só para aplicar ícone.
- Chamar o menu do Sway de "launcher" neste contexto.
- Tratar o snapshot `a17.kvaesitso` como template de outro aparelho ou editá-lo à mão.
