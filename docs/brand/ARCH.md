# ARCH.md: brand

Ficha da camada `brand/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe da marca.

## Responsabilidade

- Gerar tema, ícones, favicon, papel de parede e prévias a partir de `tokens.json` e dos SVG-fonte.
- Ser a montante de todas as superfícies visuais: o que é cor, ícone ou geometria nasce aqui e o
  consumidor só lê o artefato.
- Guardar a fonte vetorial (`redemoinho.svg`, `apps/`, `services/own/`, `services/upstream/`,
  `ui/`) e validá-la pelos
  `make_*.py`; a saída vai para `brand/dist/`, fora do git.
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
| cor e tema | muda `brand/tokens.json` (única fonte); roda `redemoinho theme` ou `make_theme.py` |
| ícone de marca, serviço e interface | edita o SVG em `redemoinho.svg`, `apps/`, `services/` ou `ui/`; roda o validador `make_*.py` |
| papel de parede | `make_wallpaper.py` (desktop) e `make_theme.py` (Android, a partir de `tokens.wallpaper.variants`) |
| tema de ícones XDG e pacote Android | `make_icon_theme.py` e `make_android_iconpack.py`; `--check` compara sem escrever |
| backup exportado do Kvaesitso | `android/kvaesitso_backup.py` é o dono do patch (`iconsPack`/`iconsPackThemed`/`iconsThemed`); o snapshot aplicado é config versionada da porta Android |
| texto ao usuário | `README.md`, `DESIGN.md`, `ICONS.md`, `RULES.md`; nunca no meio de gerador |
| escrita de arquivo | cada `make_*.py` escreve só em `brand/dist/` (ou `--out` declarado) |

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `brand/tokens.json` | `brand/` | a pessoa |
| `brand/dist/` (gerado, fora do git) | `brand/make_*.py` | `redemoinho theme` e os geradores |
| `brand/manifest.json` | `brand/` | a pessoa |
| config do Kvaesitso (`.kvaesitso`) | Kvaesitso, no aparelho | a pessoa no aparelho; o snapshot aplicado é config versionada da porta Android em `android/kvaesitso/a17.kvaesitso`, gerado pelo patch `android/kvaesitso_backup.py` |

## Integração externa

Nenhuma. A marca não chama serviço; os consumidores chamam o gerador ou leem o SVG, e a cópia de
ícones para `hosts/vps/host/apps/static/` é feita por `make_ui_icons.py`.

## Caminhos-chave

| caminho | o que é |
|---|---|
| `tokens.json` | fonte única legível por máquina: paleta, tipografia, grade, movimento |
| `redemoinho.svg` | símbolo; fonte de tudo |
| `apps/`, `services/`, `ui/` | SVG-fonte dos ícones de app, serviço próprio/pendente (`services/own/`), logo oficial (`services/upstream/`) e interface |
| `make_theme.py` | CLI fina do gerador: argumentos, chamada e `sys.exit` |
| `theme/` | pacote do gerador: `core.py` (núcleo), `generate.py` (montagem e `--check`) e um módulo por plataforma |
| `make_icons.py`, `make_services.py`, `make_ui_icons.py` | ícones, grade dos serviços e família de interface |
| `make_wallpaper.py`, `make_icon_theme.py`, `make_android_iconpack.py` | papel de parede, ícones XDG e pacote Android |
| `android/kvaesitso_backup.py` | patch do backup exportado do Kvaesitso (três chaves de `settings.json`) |
| `android/kvaesitso/a17.kvaesitso` | config versionada da porta Android: snapshot do Kvaesitso do A17 (não é estado da máquina nem template) |
| `android/kvaesitso/README.md` | privacidade, restauração e regra de regravar o snapshot |
| `android/README.md`, `android/launchers.md` | contrato do launcher e receita de aplicação no aparelho |
| `dist/` | artefato de runtime, fora do git |
| `tests/` | suítes da camada (`unittest discover -s brand/tests`) |
| `README.md`, `DESIGN.md`, `RULES.md`, `ICONS.md`, `AGENTS.md` | regra e contrato visual |
