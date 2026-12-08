# Símbolos chapados desenhados por nós

Quando um app de terceiro não traz um `-symbolic.svg` oficial, a variante chapada pode ser
desenhada aqui. Ela é um **símbolo nosso** (um atalho visual do app), não uma cópia reduzida do
logo oficial: o ícone colorido oficial continua sendo o principal.

## Regra

- arquivo `<id>-symbolic.svg`, em que `<id>` é o mesmo do `icons.json`;
- tema transparente, sem placa e sem fundo cheio;
- só `currentColor` em `fill`/`stroke`; nenhum hex;
- viewBox 16, 24 ou 108, traço/junta redondos quando for traço;
- sem texto, filtro, imagem, script ou referência externa;
- o validador do `apps/brand-generator/desktop/make_icon_theme.py` recusa o que sai da regra.

No manifesto:

```json
{
  "id": "firefox",
  "label": "Firefox",
  "kind": "system",
  "names": ["firefox"],
  "required": false,
  "license": "MPL-2.0",
  "upstream": "https://www.mozilla.org/firefox/",
  "symbolic": "require",
  "symbolic_path": "desktop/symbolic/firefox-symbolic.svg"
}
```

`"symbolic": "require"` faz o build falhar se o arquivo sumir; `"auto"` usa o oficial quando
existe e, se não existir, fica sem chapado. `"derive"` tenta uma silhueta a partir do logo oficial
(opt-in, qualidade variável); prefira desenhar aqui.

O gerador pinta o `currentColor` no consumidor: GTK no desktop, camada monochrome no Android e
`mask` no CSS web.
