# apps

Apps com tela, um por pasta. Android: Java puro, sem AndroidX e sem Gradle (`build.py` compila, assina e
confere); o APK sai em `~/Codes/home/Apps/`, que o Syncthing leva ao celular.

| pasta | APK | o que é |
|---|---|---|
| `apps/` | `apps.apk` | página de aplicações da casa: WebView do front de `hosts/vps/host/apps/` |
| `alertas/` | `alertas.apk` | alertas da casa (ntfy do NAS), com fallback no ntfy.sh |
| `lauda/` | `lauda.apk` | Lauda, editor de escrita minimalista (`.md`/`.txt`), ortografia pt-BR embarcada e LanguageTool do NAS |
