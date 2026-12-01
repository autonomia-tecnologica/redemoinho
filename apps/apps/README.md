# apps-launcher

App Android (APK) da página de aplicações da casa. É só uma casca: abre `<server_url>` numa
WebView. A tela, a busca, a lista (o JSON de `/api/apps`, filtrado pelo servidor pelo IP da
tailnet) e o cache da última lista são do próprio front web (`hosts/vps/host/apps/static/`),
o mesmo da página. Um front só para web e app; mudou o front, o app pega sem APK novo.

Links para fora do servidor (Streaming, Photos...) abrem no navegador. Sem rede, o service worker
do front serve a tela e o `localStorage` a última lista; sem nada disso (primeira vez, offline), o
app mostra um aviso e tenta de novo ao voltar.

O app responde a `redemoinho://apps` (): a activity é a mesma, com um segundo
`<intent-filter>` `VIEW` + `DEFAULT` + `BROWSABLE` e `<data android:scheme="redemoinho"
android:host="apps"/>`, além do `MAIN`/`LAUNCHER`. Link externo que não tem app para abrir
(`ActivityNotFoundException`, ex.: `https` sem navegador) segue silencioso; um
`redemoinho://<slug>` sem o APK do outro app instalado mostra um `Toast` curto ("App não
instalado neste aparelho.") e fica na página.

Java puro (sem AndroidX), Android 10+ (`minSdk` 29), alvo 34. Build sem Gradle.

## Gerar

    python3 -I build.py

Antes do build, o artefato Android sai de `python3 brand/make_theme.py` (o `build.py` chama o gerador
se `brand/dist/android/` faltar; o `--check` do gerador confere se está atualizado).

Lê `config.json` (URL do servidor, nome, id do pacote, cor e SVG do ícone, saída, SDK, pasta da chave);
`--output` e `--server-url` sobrepõem. A saída padrão é `dist/apps.apk` (relativa à raiz do repo,
não ao cwd), que o Syncthing leva ao celular (pasta Dist, `services/syncthing/README.md`).

Precisa do Android SDK em `sdk_dir` (build-tools e platform do `config.json`), `javac`, Pillow e
`rsvg-convert` (librsvg), como o alertas.

## Chave de assinatura

`keystore_dir` (`~/.config/apps-launcher/`, 0700): `release.keystore` e `keystore.pass`, criados
no primeiro build. Fora da pasta de trabalho e sem backup automático. Sem essa chave, um APK novo
não instala por cima do antigo (tem de desinstalar antes). Sem backup de propósito (Fulano Exemplo, 29/11/2026): a chave é
efêmera; se sumir, o próximo build cria outra e o APK é reinstalado no celular.

## Arquivos

- `android/AndroidManifest.xml`: pacote `apps.launcher` (o id final vem de `package_id`).
- `android/res/values/styles.xml`: tema `AppTheme` (filho de `Theme.DeviceDefault.NoActionBar`, sem barra de ações, tema escuro fixo) com o fundo da janela em `@color/luna_bg`; as cores vêm do artefato gerado, não há `colors.xml` local.
- `android/src/apps/launcher/MainActivity.java`: a WebView (JS e DOM storage ligados, sem acesso a arquivo) e o desvio de links externos; fundo da janela/WebView, barras do sistema e página offline vêm de `Luna` (só o tema escuro, sem flash branco/cinza ao abrir).
- `build.py`: copia `Luna.java` e `values/colors.xml` de `brand/dist/android/` (o dono é `brand/make_theme.py`; o build chama o gerador se o artefato faltar), gera `strings.xml`, o ícone adaptável (a espiral de `brand/redemoinho.svg`, `icon_svg`
  no `config.json`, sem o `rect` de fundo, rasterizada com `rsvg-convert` pelo módulo comum
  `apps/brand_icon.py`, sobre o navy `#10304b`) e `Config.java` (URL), compila,
  assina e confere. O alertas usa o mesmo módulo, com o sino de `brand/apps/alertas.svg`.
