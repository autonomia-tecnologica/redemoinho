# Logos oficiais versionados

Use esta pasta só quando o SVG oficial do app **não** estiver instalado em
`/usr/share/icons/hicolor/scalable/apps/` (ou no Flatpak do usuário).

Regra:

1. baixe o SVG do repositório ou do site oficial do projeto;
2. anote a URL, a licença, a versão/commit e o `sha256` na entrada do `../icons.json`;
3. salve como `<id>.svg` aqui (o `id` é o nome do ícone no `.desktop`);
4. no manifesto, use `"kind": "upstream"`, `"path": "desktop/upstream/<id>.svg"` e
   `"sha256": "<64 hex>"`; o gerador recusa `upstream` sem hash ou com hash diferente;
5. não recolora, não redesenhe, não converta PNG para SVG.

O hash se calcula com `sha256sum desktop/upstream/<id>.svg` e entra também no `SHA256SUMS`
desta pasta: o `apps/brand-generator/desktop/make_icon_theme.py --check` confere a soma de todo arquivo versionado e falha
se faltar linha, se a soma não bater ou se aparecer arquivo fora da lista. Regerar depois de
adicionar ou trocar um logo:

```sh
cd brand/desktop/upstream
sha256sum -- *.svg > SHA256SUMS
```

Se a licença não permitir redistribuir o logo, não versione o arquivo: mantenha a entrada
`"kind": "system"` e deixe o app opcional. O tema gerado localmente pode usar o SVG instalado pelo
pacote; o repo não precisa guardar o de terceiro.

O `../NOTICE.md` resume as marcas e licenças; a fonte é o `../icons.json`.
