# kvaesitso: snapshot do A17

`a17.kvaesitso` é o backup exportado do **Kvaesitso já aplicado** no Galaxy A17 do <usuario>, em
30/11/2026. Ele é a **config versionada da porta Android** no Redemoinho (ao lado do desktop
(`dotfiles/`), do NAS (`hosts/nas/`), da VPS (`hosts/vps/`) e dos serviços (`services/`)), e um
**snapshot do aparelho**, não um template: serve para restaurar o mesmo launcher, com o mesmo
layout, no mesmo aparelho. Outro aparelho ou outra versão do Kvaesitso pode importar com perdas;
não conte com isso. Quando outro aparelho entrar, ganha o próprio snapshot.

| campo | valor |
|---|---|
| arquivo | `brand/android/kvaesitso/a17.kvaesitso` |
| data da exportação | 30/11/2026 |
| aparelho | Samsung Galaxy A17 (SM-A175F), 1080×2340, Android 16/One UI |
| Kvaesitso | 1.41.0-fdroid (backup `format` 1.9, `schemaVersion` 6) |
| pacote de ícones | `stream.redemoinho.iconpack` (`iconsPackThemed` e `iconsThemed` ligados) |
| sha256 | `feae5fb19f395a1c1f2a1de59d70aa57837577e13e755aa2ad4b83380bd73c03` |

O ZIP tem `meta`, `settings.json`, `favorites.0000`, `widgets2.0000`, `searchactions.0000` e os
arquivos de tema (`colors.0000`, `shapes.0000`, `transparencies.0000`, `typographies.0000`,
`customizations.0000`). Para conferir sem extrair:

```sh
unzip -l brand/android/kvaesitso/a17.kvaesitso
unzip -p brand/android/kvaesitso/a17.kvaesitso settings.json | python3 -m json.tool
sha256sum brand/android/kvaesitso/a17.kvaesitso
```

## Privacidade

O snapshot contém **favoritos, histórico de uso, ações de busca e localização** do aparelho (além
do layout). Por isso ele mora neste repositório **privado** e não deve ser copiado para lugar
público, usado em issue, print ou exemplo. O APK do pacote, a keystore e o `brand/dist/` continuam
fora do git.

## Restaurar

No aparelho, com o snapshot disponível (por `adb push` ou cópia local) em
`/sdcard/Download/a17.kvaesitso`:

1. abrir o Kvaesitso;
2. **Configurações → Backup e Restauração → Restauração**;
3. escolher `a17.kvaesitso` e confirmar.

O Kvaesitso relê `settings.json`, `meta`, favoritos, widgets e temas. Se o pacote de ícones não
estiver instalado, instale antes o APK assinado (ver `android.md`) para os ícones aparecerem.

## Regravar depois de mudar o layout

O snapshot é config versionada, não estado solto: nunca edite o ZIP à mão. O caminho é exportar de
novo, passar pelo patch e substituir o snapshot:

```sh
# 1. exportar no Kvaesitso (Configurações → Backup e Restauração → Backup) e trazer
adb pull /sdcard/Download/redemoinho.kvaesitso /tmp/redemoinho.kvaesitso

# 2. corrigir só as três chaves de ícone
python3 brand/android/kvaesitso_backup.py \
    /tmp/redemoinho.kvaesitso /tmp/redemoinho-patched.kvaesitso

# 3. substituir o snapshot e conferir
cp /tmp/redemoinho-patched.kvaesitso brand/android/kvaesitso/a17.kvaesitso
unzip -p brand/android/kvaesitso/a17.kvaesitso settings.json | python3 -m json.tool
sha256sum brand/android/kvaesitso/a17.kvaesitso
python3 -m unittest brand.tests.test_kvaesitso_snapshot
```

Atualize neste documento a data, a versão do Kvaesitso/aparelho (se mudarem) e o `sha256`. O teste
`brand/android/tests/test_kvaesitso_snapshot.py` cobre a estrutura e as três chaves, sem aparelho nem rede.

## Proibido

- Editar o ZIP à mão (nem `zip -d`, nem rezipar com outra ferramenta): quebra o formato que o
  Kvaesitso espera e some com a rastreabilidade do patch.
- Tratar o snapshot como template de outro aparelho.
- Versionar APK, keystore ou `brand/dist/` junto com ele.
