# apps

Apps com tela, um por pasta, com a plataforma em subpasta (`android/`, `linux/`). Android: Java puro,
sem AndroidX e sem Gradle (`build.py` compila, assina e confere); os APKs saem em `dist/` na raiz do
repo (gitignored), que o Syncthing leva ao celular. Linux: pacote Python com entry point próprio,
serviço de usuário e superfície na Waybar mais o `tools/desktop/redemoinho-cli`.

Contrato da pasta (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](../../ARCH.md).

## Catálogo único

A lista de apps tem uma fonte só: `ansible/files/trusted-device/services.yaml` (núcleo) mais os catálogos
das extensões habilitadas pela instância (hoje `extras/media/services.yaml`), mesclados por
`tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py`. O render gera
`apps.json`; o portal em `services/local-server/apps/` (no NAS, atrás do Authelia, arch-328) serve esse arquivo em `/api/apps`, filtrado pelos grupos do `Remote-Groups`; o site e a
WebView do Redemoinho (aba Apps) leem o mesmo JSON. Não existe lista de apps mantida à mão no site nem no
app, e o `apps.json` filtrado é a única fonte de nome, descrição, link e ícone.

O ícone é resolvido pelo host do link em `static/icons/` (núcleo em `brand/services/`, extensão em
`<pasta-da-extensão>/icons/`); sem SVG, o front cai na letra com cor derivada do nome. O Bazarr não publica
logo oficial vetorial, só PNG, então continua com placeholder nosso na grade navy/moon, sem inventar
licença de terceiro.

O mapa da rede saiu do catálogo: `netmap` não é app, não tem rota `map.<dominio>` e não entra no
`/api/apps`. O código em `services/local-server/netmap/` fica para a tela do Redemoinho.

| pasta | artefato | o que é |
|---|---|---|
| `crossing/` | `firmware/` (CircuitPython, dois ESP32-S3) | teclado e mouse compartilhados com o MacBook por dois ESP32-S3 ligados direto, um no Linux e um no Mac como HID USB; o daemon Linux é fase 2 |
| `redemoinho/` | `redemoinho.apk` | app único da suíte (Início, Alertas e Apps), gate biométrico e enrollment mTLS |

`apps.apk` e `alertas.apk` saíram do repo: o Redemoinho é o app único da suíte Android e cobre as duas
telas. O histórico do git guarda o código antigo; não há pasta de referência.

## Gerar

    make apks

Gera `dist/redemoinho.apk` na raiz do repo (a saída relativa do `config.json` é resolvida contra o repo,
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
| Redemoinho | `redemoinho` | `redemoinho://redemoinho` |

O portal (`services/local-server/apps/`) lista os APKs avulsos de `suite_apps` do `vps.yaml`, hoje vazio.
Quem abre o portal é a WebView do Redemoinho; link sem app segue para o navegador. O contrato é fixo
entre o portal e os APKs: mudar o slug é mudar a pasta.

`tests/apps/shared/test_intents.py` confere os manifestos (o `MAIN`/`LAUNCHER`, o `exported` e o
filtro com scheme e host certos) sem Android SDK.

## Redemoinho

O `redemoinho.apk` é o app único da suíte: Início e Alertas são nativos e consomem só a API do Redemoinho;
Apps abre o portal de `services/local-server/apps/` numa WebView presa ao host configurado. O desbloqueio
passa por `BiometricPrompt` com a chave `redemoinho-gate` (`setUserAuthenticationRequired(true)`), e o
enrollment gera o CSR PKCS#10 no aparelho e instala o certificado emitido pela CA de
`apps/redemoinho/backend/`. A API e a CLI da CA vivem nesse mesmo pacote. Detalhe em [`redemoinho`](redemoinho.md).
O caminho de enrollment, os pré-requisitos de CA, DNS e API e a conferência de cada etapa estão em
[`redemoinho-enrollment`](redemoinho-enrollment.md); os comandos da CA estão em [`redemoinho-pki`](redemoinho-pki.md).

## Tema

O Redemoinho consome o artefato Android gerado por `python3 apps/brand-generator/theme/make_theme.py`:
`brand/dist/android/Luna.java` e `values/colors.xml` (só o escuro). O `build.py` copia para o
diretório temporário (e chama o gerador se o artefato faltar); cor, tipografia, grade e raio não se
repetem no código do app.
