# waydroid-helper

Instala e abre os APKs da suíte Redemoinho no Waydroid do desktop, sem root e sem `sudo`.
O Waydroid roda como o usuário comum; nada aqui pede privilégio no host.

## Pré-requisitos

- Waydroid instalado (`/usr/bin/waydroid`) e com a imagem inicializada. A sessão pode estar
  parada: o script inicia com `waydroid session start` em background e espera ficar `RUNNING`.
- Sessão gráfica ativa (Wayland/X11). Waydroid não sobe em TTY pura nem em sessão sem display.
- Os APKs em `dist/` na raiz do repo (padrão, gerados por `make apks`), ou a pasta indicada em
  `APK_DIR`.

## Uso

```sh
tools/waydroid-helper/waydroid-apk.sh status
tools/waydroid-helper/waydroid-apk.sh install --all
tools/waydroid-helper/waydroid-apk.sh install --apk dist/lauda.apk
tools/waydroid-helper/waydroid-apk.sh list
tools/waydroid-helper/waydroid-apk.sh launch lauda
tools/waydroid-helper/waydroid-apk.sh test
```

- `status`: mostra o estado da sessão. Não inicia nada.
- `install --all`: instala `apps.apk`, `alertas.apk` e `lauda.apk` da `APK_DIR`.
- `install --apk CAMINHO...`: instala os APKs indicados, um ou vários.
- `list`: lista os apps instalados (`waydroid app list`).
- `launch <pacote|slug>`: abre por pacote (`stream.redemoinho.lauda`) ou por slug (`lauda`).
- `test`: instala e abre os três, na ordem do `packages.json`.

O pacote de cada APK é lido do próprio arquivo com `aapt2 dump badging` (linha
`package: name=`). Sem `aapt2` no `PATH`, o script usa o mapa de reserva
[`packages.json`](../../../tools/waydroid-helper/packages.json), com os pacotes reais dos manifestos:

| slug | pacote |
|---|---|
| `apps` | `stream.redemoinho.apps` |
| `alertas` | `stream.redemoinho.alerts` |
| `lauda` | `stream.redemoinho.lauda` |

Variáveis: `WAYDROID` (binário), `APK_DIR` (pasta dos APKs), `AAPT2` (binário do aapt2),
`PACKAGES_FILE` (mapa alternativo) e `WAYDROID_TIMEOUT` (segundos esperando a sessão).

Se o `aapt2` do SDK não estiver no `PATH`, aponte o binário na hora de instalar:

```sh
AAPT2=~/.local/opt/android/Sdk/build-tools/35.0.0/aapt2 tools/waydroid-helper/waydroid-apk.sh install --all
```

## O que dá para validar no desktop

- Instalação e atualização por cima da versão anterior.
- Abertura dos três apps e o deep link interno da suíte: o `apps.apk` abre Alertas e Lauda por
  `redemoinho://<slug>` quando o app está instalado.
- Layout, WebView do portal, editor Lauda, tema claro/escuro e teclado.
- Login do Alertas até a tela da central (o 2FA do Authelia depende do navegador de dentro do
  Waydroid e da ponte `stream.redemoinho.alerts:/oauth2redirect`).
- `waydroid app list` e o nome/rótulo dos pacotes.

## O que só o aparelho valida

- Notificações reais do ntfy, incluindo o serviço em primeiro plano e a permissão
  `POST_NOTIFICATIONS` do Android.
- Recepção do boot (`BootReceiver`) e comportamento depois de reiniciar o celular.
- Consumo de bateria, rede móvel, Wi-Fi e o Syncthing que leva o APK ao celular.
- Toque, gestos, câmera, compartilhamento e o seletor de arquivos do Android real.
- Login completo com Firefox e 2FA no aparelho, se o Waydroid não tiver navegador configurado.

## Limitação do `redemoinho://` no Waydroid

O esquema `redemoinho://` é resolvido **dentro** do Android do Waydroid, não pelo desktop. Abrir o
link no navegador do host não chega ao container. Para testar o deep link:

```sh
waydroid app launch stream.redemoinho.lauda   # ou: ./waydroid-apk.sh launch lauda
```

ou, de dentro do Waydroid, um `am start -a android.intent.action.VIEW -d redemoinho://lauda`.
O `waydroid app launch` abre a activity principal, que é o mesmo caminho do atalho da tela inicial;
o filtro `VIEW` do `redemoinho://` não é exercitado por esse comando. Para exercitar o filtro, use o
navegador de dentro do Waydroid ou o portal WebView do `apps.apk`.
