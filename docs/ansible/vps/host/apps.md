# apps (portal da casa, no NAS)

O código mora em `services/nas/apps/` e o stack `apps` roda no NAS desde o arch-328 (a VPS virou só gateway);
esta página fica aqui pelo índice histórico. Página de aplicações da VPN (`apps.<dominio>`) e o mesmo front usado pelo aplicativo Redemoinho
(`apps/redemoinho`, aba Apps, numa WebView). Python só com a biblioteca padrão.

## Como funciona

- Quem chega já passou pelo Authelia: a rota `apps.` do catálogo é `login: authelia` (admins e guest), o Caddy do
  NAS faz o `forward_auth`, tira as cópias de `Remote-*` do cliente e repassa o `Remote-Groups`. Sem o cabeçalho, a
  lista sai vazia. O `apps.json` (gerado por
  `../../../../../tools/desktop/redemoinho-cli/deploy/vps/render_vps.py` a partir de `ansible/files/desktop/services.yaml` mais
  `extras/media/services.yaml`) traz os grupos de cada app.
- `/api/apps` é a única fonte de dado: devolve a lista já filtrada por grupo, em JSON. O front
  em `static/` (`index.html`, `app.js`, `app.css`, `sw.js`, manifest e ícones) é o mesmo para
  todos e monta a página a partir desse JSON.
- `static/icons/` guarda os SVGs da marca do núcleo (`brand/services/own/` e `brand/services/upstream/`);
  ícones de mídia moram no repo extras (`extras/media/icons/`) e o deploy do NAS os copia para
  `~/Apps/apps/icons/` (servidos em `/icons/<nome>.svg`, só nome em slug, quando o núcleo não tem o mesmo).
  O `/api/apps` deriva o ícone do host do link
  (`https://app...` -> `app`, `redemoinho://redemoinho` -> `redemoinho`), com fallback para o
  `name` do catálogo. Sem SVG, o front mostra a letra. O Bazarr não tem logo oficial vetorial,
  então usa placeholder nosso na grade navy/moon.
- `static/icons/ui/` é a cópia byte a byte de `brand/ui/*.svg`, feita por
  `python3 apps/brand-generator/ui/make_ui_icons.py`; o `--check` confere. São os ícones de interface: a lupa entra
  inline no campo de busca e o `app.js` põe `external-link` (`https://`) ou `chevron-right`
  (`redemoinho://`) no fim de cada linha, decorativos (`aria-hidden`) e pintados pelo `currentColor`.

## Apps da suíte Android

`suite_apps` em `../../vps.yaml` lista os APKs avulsos da suíte: `name` é o slug da pasta em
`apps/` (hoje nenhum), `label`/`description` são opcionais e `groups` tem padrão `[admins]`.
O render gera `href: redemoinho://<name>` no `apps.json`; o `app.js` só aceita esses links no
Android (`/Android/i` no user agent), no desktop os itens nativos somem. O `redemoinho` não entra no
`apps.json`: a lista é dos APKs avulsos. O gate segue o do portal: sem login próprio, só os grupos
do `apps.json` (hoje `admins`).

O `redemoinho.apk` é o único app da suíte (a aba Apps abre este portal e a aba Alertas é nativa).
`apps.apk` e `alertas.apk` saíram do repo, do `apps.json` e do `dist/`.

## Rodar e testar

```sh
python3 app.py --port 8700 --data DIR   # DIR com apps.json e icons/
python3 apps/brand-generator/ui/make_ui_icons.py           # atualiza static/icons/ui/ a partir de brand/ui/
pytest services/nas/apps
```

Os testes cobrem o filtro por grupo, o `/api/apps`, o front (sem HTML cru) e os ícones, inclusive a
paridade byte a byte de `static/icons/ui/*.svg` com `brand/ui/*.svg`, além da lupa inline e do ícone
de destino na linha.
