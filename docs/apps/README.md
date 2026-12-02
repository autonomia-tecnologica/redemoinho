# apps

Apps com tela, um por pasta, com a plataforma em subpasta (`android/`, `linux/`). Android: Java puro,
sem AndroidX e sem Gradle (`build.py` compila, assina e confere); os APKs saem em `dist/` na raiz do
repo (gitignored), que o Syncthing leva ao celular. Linux: pacote Python com entry point próprio,
serviço de usuário e superfície na Waybar mais o `tools/redemoinho-cli`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

| pasta | artefato | o que é |
|---|---|---|
| `apps/` | nenhum (fora do build) | página de aplicações da casa, agora na aba Apps do painel; README curto |
| `alertas/` | nenhum (fora do build) | alertas da casa, agora na aba Alertas do painel; README curto |
| `crossing/` | `firmware/` (Pico W) | teclado e mouse compartilhados com o MacBook por um Pico W que emula HID absoluto; o daemon Linux é fase 2 |
| `lauda/` | `lauda.apk` | Lauda, editor de escrita minimalista (`.md`/`.txt`), ortografia pt-BR embarcada e LanguageTool do NAS |
| `painel/` | `painel.apk` | app único da suíte (Início, Alertas, Apps e OpenCode), gate biométrico e enrollment mTLS |

## Gerar ()

    make apks

Gera `dist/lauda.apk` e `dist/painel.apk` na raiz do repo (a saída relativa do `config.json` é
resolvida contra o repo, não o cwd) e copia o APK do iconpack de
`brand/dist/android/redemoinho-iconpack.apk` para `dist/redemoinho-iconpack.apk`. `apps.apk` e
`alertas.apk` saíram do alvo na ; as pastas ficam só como referência até o deploy do painel.
Os apps leem o SDK do `config.json`; o iconpack usa `ANDROID_SDK`
(`$(HOME)/.local/opt/android/Sdk` por padrão) e as chaves de
`~/.config/redemoinho-iconpack.keystore`/`.pass`. Sem SDK ou chave, o alvo falha antes de gerar.
`dist/` é gitignored e é a pasta do Syncthing (`docs/services/syncthing/README.md`); a `~/Apps` antiga saiu.

## Intents ()

Cada app responde a um deep link próprio: `redemoinho://<slug>`, em que o slug é o nome da pasta.
A activity principal mantém o `MAIN`/`LAUNCHER` (o atalho da tela inicial) e ganha um segundo
`<intent-filter>` com `VIEW` + `DEFAULT` + `BROWSABLE` e `<data android:scheme="redemoinho"
android:host="<slug>"/>`; ela já é `exported="true"` em todos.

| app | slug | deep link |
|---|---|---|
| lauda | `lauda` | `redemoinho://lauda` |
| painel | `painel` | `redemoinho://painel` |

Os deep links `redemoinho://apps` e `redemoinho://alertas` saíram com os APKs na .

O portal (`hosts/vps/host/apps/`) lista o Lauda para admin, e o toque abre
`redemoinho://lauda` (só no Android; fora dele os itens nativos não aparecem). O antigo `apps.apk`
mostrava um `Toast` curto quando o app não estava instalado; hoje quem abre o portal é a WebView do
painel, e link sem app segue para o navegador. O contrato é fixo entre o portal e os APKs: mudar o
slug é mudar a pasta.

`apps/tests/test_intents.py` confere os manifestos (o `MAIN`/`LAUNCHER`, o `exported` e o
filtro com scheme e host certos) sem Android SDK.

## Painel ( e 287)

O `painel.apk` é o app único da suíte: Início e Alertas são nativos e consomem só a API do painel
(); Apps abre o portal de `hosts/vps/host/apps/` e OpenCode abre o front do
`hosts/desktop/`, ambos numa WebView. O desbloqueio passa por `BiometricPrompt` com a chave
`painel-gate` (`setUserAuthenticationRequired(true)`), e o enrollment gera o CSR PKCS#10 no aparelho
e instala o certificado emitido em `tools/painel-enroll/`. Detalhe em
[`painel/README.md`](painel/README.md).

## Tema ()

O Painel consome o artefato Android gerado por `python3 brand/make_theme.py`:
`brand/dist/android/Luna.java` e `values/colors.xml` (só o escuro). O `build.py` copia para o
diretório temporário (e chama o gerador se o artefato faltar); cor, tipografia, grade e raio não se
repetem no código do app. O Lauda fica fora. Os temas do `apps.apk` e do `alertas.apk` saíram com
eles na .
