# brand

A identidade visual do projeto, em duas camadas:

- **`identity/`** é a marca própria: Autonomia Tecnológica (teoria) e Redemoinho (prática). Símbolo,
  assinatura horizontal, favicon, paleta e tipografia. É a fonte única da marca e o primeiro lugar a
  consultar. O índice está em [`identity/readme.md`](identity/readme.md).
- **A raiz e as outras pastas** são o sistema de interface que consome a marca: `tokens.json`
  (paleta, tipografia, grade e papéis do tema Luna), `redemoinho.svg` (ícone de app),
  `theme/` (temas de plataforma), `apps/`, `services/`, `desktop/` e `ui/` (ícones).

O contrato humano da marca e da interface está em:
[`docs/brand/brand.md`](../docs/brand/brand.md) (regra e índice),
[`docs/brand/design.md`](../docs/brand/design.md) (sistema Luna),
[`docs/brand/rules.md`](../docs/brand/rules.md) (regras duras) e
[`docs/brand/icons.md`](../docs/brand/icons.md) (ícones).

## O que muda e o que não muda

- A marca (disco, fita, palavra) mora em `identity/`; o tema da interface mora em `tokens.json`.
- A cor da marca não é a cor da interface: a AT é roxa `#7C3AED`, o Redemoinho é azul `#2563EB`;
  o tema Luna continua com navy/moon/azul de tela.
- Logo de app ou serviço de terceiro não é identidade: fica em `services/upstream/` ou
  `desktop/upstream/`, com licença, origem e checksum.
- Os SVG de `identity/<marca>/svg/` são fonte versionada; `brand/dist/` é saída descartável.

## Comandos

```sh
make -C brand identity          # regera as assinaturas das duas marcas
make -C brand identity-check    # confere contra a fórmula e o vetor oficial
make -C brand generate          # temas, ícones e papel de parede em brand/dist
make -C brand check             # confere dist, assinaturas e testes
make -C brand test              # testes da identidade
```

A palavra do Redemoinho é gerada por `identity/typography/make_wordmark.py` (Quicksand, OFL;
precisa de `python-fonttools`). O logo não depende da fonte em tempo de renderização.
