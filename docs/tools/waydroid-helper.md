# waydroid-helper

Instala e abre os APKs da suíte Redemoinho no Waydroid do desktop, sem root e sem `sudo`.
O Waydroid roda como o usuário comum; nada aqui pede privilégio no host. O comando é
`redemoinho waydroid-helper`; o script fica em `tools/desktop/redemoinho-cli/waydroid-helper/waydroid-apk.sh`.

## Pré-requisitos

- Waydroid instalado (`/usr/bin/waydroid`) e com a imagem inicializada. A sessão pode estar
  parada: o script inicia com `waydroid session start` em background e espera ficar `RUNNING`.
- Sessão gráfica ativa (Wayland/X11). Waydroid não sobe em TTY pura nem em sessão sem display.
- Os APKs em `dist/` na raiz do repo (padrão, gerados por `make apks`), ou a pasta indicada em
  `APK_DIR`.

## Uso

```sh
redemoinho waydroid-helper status
redemoinho waydroid-helper install --all
redemoinho waydroid-helper install --apk dist/redemoinho.apk
redemoinho waydroid-helper list
redemoinho waydroid-helper launch redemoinho
redemoinho waydroid-helper test
```

- `status`: mostra o estado da sessão. Não inicia nada.
- `install --all`: instala `redemoinho.apk` da `APK_DIR`.
- `install --apk CAMINHO...`: instala os APKs indicados, um ou vários.
- `list`: lista os apps instalados (`waydroid app list`).
- `launch <pacote|slug>`: abre por pacote (`stream.redemoinho.app`) ou por slug (`redemoinho`).
- `test`: instala e abre o app do `packages.json`.

O pacote de cada APK é lido do próprio arquivo com `aapt2 dump badging` (linha
`package: name=`). Sem `aapt2` no `PATH`, o script usa o mapa de reserva
[`packages.json`](../../tools/desktop/redemoinho-cli/waydroid-helper/packages.json), com os pacotes reais dos manifestos:

| slug | pacote |
|---|---|
| `redemoinho` | `stream.redemoinho.app` |

Variáveis: `WAYDROID` (binário), `APK_DIR` (pasta dos APKs), `AAPT2` (binário do aapt2),
`PACKAGES_FILE` (mapa alternativo) e `WAYDROID_TIMEOUT` (segundos esperando a sessão).

Se o `aapt2` do SDK não estiver no `PATH`, aponte o binário na hora de instalar:

```sh
AAPT2=~/.local/opt/android/Sdk/build-tools/35.0.0/aapt2 redemoinho waydroid-helper install --all
```

## O que dá para validar no desktop

- Instalação e atualização por cima da versão anterior.
- Abertura do app e o deep link `redemoinho://redemoinho`.
- Layout, WebView do portal e teclado.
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
waydroid app launch stream.redemoinho.app   # ou: redemoinho waydroid-helper launch redemoinho
```

ou, de dentro do Waydroid, um `am start -a android.intent.action.VIEW -d redemoinho://redemoinho`.
O `waydroid app launch` abre a activity principal, que é o mesmo caminho do atalho da tela inicial;
o filtro `VIEW` do `redemoinho://` não é exercitado por esse comando. Para exercitar o filtro, use o
navegador de dentro do Waydroid.
