# apps

Apps com tela, um por pasta, com a plataforma em subpasta (`android/`, `linux/`). Android: Java puro,
sem AndroidX e sem Gradle (`build.py` compila, assina e confere); os APKs saem em `dist/` na raiz do
repo (gitignored), que o Syncthing leva ao celular. Linux: pacote Python com entry point próprio,
serviço de usuário e superfície na Waybar mais o `tools/redemoinho-cli`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

| pasta | artefato | o que é |
|---|---|---|
| `crossing/` | `firmware/` (CircuitPython, dois ESP32-S3) | teclado e mouse compartilhados com o MacBook por dois ESP32-S3 ligados direto, um no Linux e um no Mac como HID USB; o daemon Linux é fase 2 |
| `panel/` | `painel.apk` | app único da suíte (Início, Alertas e Apps), gate biométrico e enrollment mTLS |

`apps.apk` e `alertas.apk` saíram do repo: o painel é o app único da suíte Android e cobre as duas
telas. O histórico do git guarda o código antigo; não há pasta de referência.

## Gerar

    make apks

Gera `dist/painel.apk` na raiz do repo (a saída relativa do `config.json` é resolvida contra o repo,
não o cwd). O app lê o SDK do `config.json` e `ANDROID_SDK` (`$(HOME)/.local/opt/android/Sdk` por
padrão); sem SDK, o alvo falha antes de gerar. `dist/` é gitignored e é a pasta do Syncthing
(`docs/services/syncthing.md`); a `~/Apps` antiga saiu.

## Intents

Cada app responde a um deep link próprio: `redemoinho://<slug>`, em que o slug é o nome da pasta.
A activity principal mantém o `MAIN`/`LAUNCHER` (o atalho da tela inicial) e ganha um segundo
`<intent-filter>` com `VIEW` + `DEFAULT` + `BROWSABLE` e `<data android:scheme="redemoinho"
android:host="<slug>"/>`; ela já é `exported="true"`.

| app | slug | deep link |
|---|---|---|
| painel | `panel` | `redemoinho://panel` |

O portal (`ansible/files/vps/host/apps/`) lista os APKs avulsos de `suite_apps` do `vps.yaml`, hoje vazio.
Quem abre o portal é a WebView do painel; link sem app segue para o navegador. O contrato é fixo
entre o portal e os APKs: mudar o slug é mudar a pasta.

`apps/shared/tests/test_intents.py` confere os manifestos (o `MAIN`/`LAUNCHER`, o `exported` e o
filtro com scheme e host certos) sem Android SDK.

## Painel

O `painel.apk` é o app único da suíte: Início e Alertas são nativos e consomem só a API do painel;
Apps abre o portal de `ansible/files/vps/host/apps/` numa WebView presa ao host configurado. O desbloqueio
passa por `BiometricPrompt` com a chave `painel-gate` (`setUserAuthenticationRequired(true)`), e o
enrollment gera o CSR PKCS#10 no aparelho e instala o certificado emitido em `tools/panel-enroll/`.
Detalhe em [`panel`](panel.md).

## Tema

O painel consome o artefato Android gerado por `python3 brand/theme/make_theme.py`:
`brand/dist/android/Luna.java` e `values/colors.xml` (só o escuro). O `build.py` copia para o
diretório temporário (e chama o gerador se o artefato faltar); cor, tipografia, grade e raio não se
repetem no código do app.
