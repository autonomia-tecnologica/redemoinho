# apps (portal da VPS)

Página de aplicações da VPN (`apps.<dominio>`) e o mesmo front usado pelo painel Android
(`apps/painel`, aba Apps, numa WebView). Python só com a biblioteca padrão.

## Como funciona

- Quem chega é identificado pelo IP da tailnet: o Caddy da VPS repassa
  `X-VPN-Client-IP`; `bin/node-map.sh` transforma o IP no usuário, e o `apps.json` (gerado por
  `../scripts/render.py`) traz os grupos de cada app.
- `/api/apps` é a única fonte de dado: devolve a lista já filtrada por grupo, em JSON. O front
  em `static/` (`index.html`, `app.js`, `app.css`, `sw.js`, manifest e ícones) é o mesmo para
  todos e monta a página a partir desse JSON.
- `static/icons/` guarda os SVGs da marca (`brand/services/own/` e `brand/services/upstream/`).
  O `/api/apps` deriva o ícone do host do link
  (`https://streaming...` -> `streaming`, `redemoinho://lauda` -> `lauda`), com fallback para o
  `name` do catálogo. Sem SVG, o front mostra a letra.
- `static/icons/ui/` é a cópia byte a byte de `brand/ui/*.svg` (), feita por
  `python3 brand/make_ui_icons.py`; o `--check` confere. São os ícones de interface: a lupa entra
  inline no campo de busca e o `app.js` põe `external-link` (`https://`) ou `chevron-right`
  (`redemoinho://`) no fim de cada linha, decorativos (`aria-hidden`) e pintados pelo `currentColor`.

## Apps da suíte Android ( e 287)

`suite_apps` em `../../vps.yaml` lista os APKs avulsos da suíte: `name` é o slug da pasta em
`apps/` (hoje só `lauda`), `label`/`description` são opcionais e `groups` tem padrão `[admins]`.
O render gera `href: redemoinho://<name>` no `apps.json`; o `app.js` só aceita esses links no
Android (`/Android/i` no user agent), no desktop os itens nativos somem. O `painel` não entra no
`apps.json`: a lista é dos APKs avulsos. O gate segue o do portal: sem login próprio, só os grupos
do `apps.json` (hoje `admins`).

O `apps.apk` e o `alertas.apk` saíram na : o `painel.apk` substitui os dois (a aba Apps
abre este portal e a aba Alertas é nativa). Os dois itens saíram do `apps.json` e do `dist/`.

## Rodar e testar

```sh
python3 app.py --port 8700 --data DIR   # DIR com apps.json e node-map.json
python3 brand/make_ui_icons.py           # atualiza static/icons/ui/ a partir de brand/ui/
pytest hosts/vps/host/apps
```

Os testes cobrem o filtro por grupo, o `/api/apps`, o front (sem HTML cru) e os ícones, inclusive a
paridade byte a byte de `static/icons/ui/*.svg` com `brand/ui/*.svg`, além da lupa inline e do ícone
de destino na linha.
