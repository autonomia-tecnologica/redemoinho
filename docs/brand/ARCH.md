# ARCH.md: brand

Ficha da camada `brand/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe da marca.

## Responsabilidade

- Gerar tema, ícones, favicon, papel de parede e prévias a partir de `tokens.json` e dos SVG-fonte.
- Ser a montante de todas as superfícies visuais: o que é cor, ícone ou geometria nasce aqui e o
  consumidor só lê o artefato.
- Ter só o núcleo da identidade na raiz de `brand/` (`tokens.json`, `manifest.json`, `redemoinho.svg`
  e o `Makefile`); cada gerador, instalador e teste mora na pasta do assunto que ele gera.
- Guardar a fonte vetorial (`redemoinho.svg`, `apps/`, `services/own/`, `services/upstream/`,
  `ui/`) e validá-la pelos
  `make_*.py` (cada um na pasta do que gera); a saída vai para `brand/dist/`, fora do git.
- Guardar a config versionada da **porta Android**: o snapshot do launcher em
  `android/kvaesitso/a17.kvaesitso`, ao lado do desktop (`dotfiles/`), do NAS (`hosts/nas/`) e da
  VPS (`hosts/vps/`). Não é estado da máquina.

## Proibido

- Pintar tela de app ou decidir layout de aplicação.
- Falar com serviço externo (rede, API, banco).
- Ler estado da máquina fora dos caminhos de instalação (`HOME`, `XDG_DATA_DIRS`,
  `ANDROID_SDK_ROOT`).
- Importar `apps/`, `dotfiles/`, `hosts/`, `services/` ou `tools/`; nenhum consumidor escreve em
  `brand/`.

## Donos de efeito

| efeito | como se pede |
|---|---|
| cor e tema | muda `brand/tokens.json` (única fonte); roda `redemoinho theme` ou `theme/make_theme.py` |
| ícone de marca, serviço e interface | edita o SVG em `redemoinho.svg`, `apps/`, `services/` ou `ui/`; roda o validador `make_*.py` |
| papel de parede | `desktop/make_wallpaper.py` (desktop) e `theme/make_theme.py` (Android, a partir de `tokens.wallpaper.variants`) |
| tema de ícones XDG e pacote Android | `desktop/make_icon_theme.py` e `android/make_android_iconpack.py`; `--check` compara sem escrever |
| backup exportado do Kvaesitso | `android/kvaesitso_backup.py` é o dono do patch (`iconsPack`/`iconsPackThemed`/`iconsThemed`); o snapshot aplicado é config versionada da porta Android |
| texto ao usuário | `brand.md`, `DESIGN.md`, `ICONS.md`, `RULES.md`; nunca no meio de gerador |
| escrita de arquivo | cada `make_*.py` escreve só em `brand/dist/` (ou `--out` declarado) |

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `brand/tokens.json` | `brand/` | a pessoa |
| `brand/dist/` (gerado, fora do git) | `brand/*/make_*.py` | `redemoinho theme` e os geradores |
| `brand/manifest.json` | `brand/` | a pessoa |
| config do Kvaesitso (`.kvaesitso`) | Kvaesitso, no aparelho | a pessoa no aparelho; o snapshot aplicado é config versionada da porta Android em `android/kvaesitso/a17.kvaesitso`, gerado pelo patch `android/kvaesitso_backup.py` |

## Integração externa

Nenhuma. A marca não chama serviço; os consumidores chamam o gerador ou leem o SVG, e a cópia de
ícones para `hosts/vps/host/apps/static/` é feita por `ui/make_ui_icons.py`.

## Caminhos-chave

| caminho | o que é |
|---|---|
| `tokens.json` | fonte única legível por máquina: paleta, tipografia, grade, movimento |
| `redemoinho.svg` | símbolo; fonte de tudo |
| `apps/`, `services/`, `ui/` | SVG-fonte dos ícones de app, serviço próprio/pendente (`services/own/`), logo oficial (`services/upstream/`) e interface |
| `theme/make_theme.py` | CLI fina do gerador: argumentos, chamada e `sys.exit` |
| `theme/` | pacote do gerador: `core.py` (núcleo), `generate.py` (montagem e `--check`) e um módulo por plataforma |
| `apps/make_icons.py`, `services/make_services.py`, `ui/make_ui_icons.py` | ícones, grade dos serviços e família de interface |
| `desktop/make_wallpaper.py`, `desktop/make_icon_theme.py`, `android/make_android_iconpack.py` | papel de parede, ícones XDG e pacote Android |
| `android/kvaesitso_backup.py` | patch do backup exportado do Kvaesitso (três chaves de `settings.json`) |
| `android/kvaesitso/a17.kvaesitso` | config versionada da porta Android: snapshot do Kvaesitso do A17 (não é estado da máquina nem template) |
| `docs/brand/android/kvaesitso.md` | privacidade, restauração e regra de regravar o snapshot |
| `docs/brand/android/android.md`, `docs/brand/android/launchers.md` | contrato do launcher e receita de aplicação no aparelho |
| `dist/` | artefato de runtime, fora do git |
| `<pasta>/tests/` | uma suíte por pasta de assunto (`android`, `apps`, `desktop`, `herdr`, `lib`, `services`, `theme`, `ui`); `make -C brand test` roda todas |
| `lib/` | helpers compartilhados: `svg_raster.py` (único ponto do rsvg) e `upstream_checks.py` (soma dos logos de `desktop/upstream/`) |
| `desktop/install_vlc.py`, `herdr/install_herdr.py` | instaladores que mesclam o fragmento gerado no config do VLC e do Herdr |
| `docs/brand/brand.md`, `DESIGN.md`, `RULES.md`, `ICONS.md`, `AGENTS.md` | regra e contrato visual |
