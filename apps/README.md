# apps

Apps com tela, um por pasta, com a plataforma em subpasta (`android/`, `linux/`). Android: Java puro,
sem AndroidX e sem Gradle (`build.py` compila, assina e confere); os APKs saem em `dist/` na raiz do
repo (gitignored), que o Syncthing leva ao celular. Linux: pacote Python com entry point próprio,
serviço de usuário e superfície na Waybar mais o `tools/cli`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

| pasta | artefato | o que é |
|---|---|---|
| `apps/` | `apps.apk` | página de aplicações da casa: WebView do front de `hosts/vps/host/apps/` |
| `alertas/` | `alertas.apk` | alertas da casa (ntfy do NAS), com fallback no ntfy.sh |
| `crossing/` | `firmware/` (Pico W) | teclado e mouse compartilhados com o MacBook por um Pico W que emula HID absoluto; o daemon Linux é fase 2 |
| `lauda/` | `lauda.apk` | Lauda, editor de escrita minimalista (`.md`/`.txt`), ortografia pt-BR embarcada e LanguageTool do NAS |
| `painel/` | `painel.apk` | app único da suíte (Início, Alertas, Apps e OpenCode), gate biométrico e enrollment mTLS |

## Gerar ()

    make apks

Gera os quatro APKs em `dist/` na raiz do repo (a saída relativa do `config.json` é resolvida contra
o repo, não o cwd) e copia o APK do iconpack de `brand/dist/android/redemoinho-iconpack.apk` para
`dist/redemoinho-iconpack.apk`. Os apps leem o SDK do `config.json`; o iconpack usa `ANDROID_SDK`
(`$(HOME)/.local/opt/android/Sdk` por padrão) e as chaves de
`~/.config/redemoinho-iconpack.keystore`/`.pass`. Sem SDK ou chave, o alvo falha antes de gerar.
`dist/` é gitignored e é a pasta do Syncthing (`services/syncthing/README.md`); a `~/Apps` antiga saiu.

## Intents ()

Cada app responde a um deep link próprio: `redemoinho://<slug>`, em que o slug é o nome da pasta.
A activity principal mantém o `MAIN`/`LAUNCHER` (o atalho da tela inicial) e ganha um segundo
`<intent-filter>` com `VIEW` + `DEFAULT` + `BROWSABLE` e `<data android:scheme="redemoinho"
android:host="<slug>"/>`; ela já é `exported="true"` em todos.

| app | slug | deep link |
|---|---|---|
| aplicações | `apps` | `redemoinho://apps` |
| alertas | `alertas` | `redemoinho://alertas` |
| lauda | `lauda` | `redemoinho://lauda` |
| painel | `painel` | `redemoinho://painel` |

O app de aplicações é quem navega a suíte: o portal (`hosts/vps/host/apps/`) lista Alertas e
Lauda para admin, e o toque abre o link `redemoinho://<slug>` (só no Android; fora dele os itens
nativos não aparecem). Sem o app instalado, o `apps.apk` mostra um `Toast` curto ("App não
instalado neste aparelho.") em vez de ignorar o link. O contrato é fixo entre o portal e os APKs:
mudar o slug é mudar a pasta.

`apps/tests/test_intents.py` confere os manifestos (o `MAIN`/`LAUNCHER`, o `exported` e o
filtro com scheme e host certos) sem Android SDK.

## Painel ()

O `painel.apk` é o app único da suíte: Início e Alertas são nativos e consomem só a API do painel
(); Apps e OpenCode são WebView dos fronts próprios. O desbloqueio passa por
`BiometricPrompt` com a chave `painel-gate` (`setUserAuthenticationRequired(true)`), e o enrollment
gera o CSR PKCS#10 no aparelho e instala o certificado emitido em `tools/painel-enroll/`. Detalhe
em [`painel/README.md`](painel/README.md).

## Tema ()

Os APKs de aplicações, Alertas e Painel consomem o mesmo artefato Android gerado por
`python3 brand/make_theme.py`: `brand/dist/android/Luna.java` e `values/colors.xml` (só o escuro). O
`build.py` de cada app copia para o diretório temporário (e chama o gerador se o artefato faltar);
cor, tipografia, grade e raio não se repetem no código dos apps. O Lauda fica fora.
