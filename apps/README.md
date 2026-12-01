# apps

Apps com tela, um por pasta. Android: Java puro, sem AndroidX e sem Gradle (`build.py` compila, assina e
confere); o APK sai em `~/Apps/`, que o Syncthing leva ao celular.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

| pasta | APK | o que é |
|---|---|---|
| `apps/` | `apps.apk` | página de aplicações da casa: WebView do front de `hosts/vps/host/apps/` |
| `alertas/` | `alertas.apk` | alertas da casa (ntfy do NAS), com fallback no ntfy.sh |
| `lauda/` | `lauda.apk` | Lauda, editor de escrita minimalista (`.md`/`.txt`), ortografia pt-BR embarcada e LanguageTool do NAS |
| `visualizer/` | `visualizer.apk` | Visualizador musical: lista/download nativos e palco no motor atual numa WebView; biblioteca do NAS por playlist |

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
| visualizador | `visualizer` | `redemoinho://visualizer` |

O app de aplicações é quem navega a suíte: o portal (`hosts/vps/host/apps/`) lista Alertas e
Lauda para admin, e o toque abre o link `redemoinho://<slug>` (só no Android; fora dele os itens
nativos não aparecem). Sem o app instalado, o `apps.apk` mostra um `Toast` curto ("App não
instalado neste aparelho.") em vez de ignorar o link. O contrato é fixo entre o portal e os APKs:
mudar o slug é mudar a pasta.

`apps/tests/test_intents.py` confere os manifestos (o `MAIN`/`LAUNCHER`, o `exported` e o
filtro com scheme e host certos) sem Android SDK.

## Tema ()

Os APKs de aplicações, Alertas e Visualizador consomem o mesmo artefato Android gerado por
`python3 brand/make_theme.py`: `brand/dist/android/Luna.java` e `values/colors.xml` (só o escuro). O
`build.py` de cada app copia para o diretório temporário (e chama o gerador se o artefato faltar);
cor, tipografia, grade e raio não se repetem no código dos apps. O Lauda fica fora.
