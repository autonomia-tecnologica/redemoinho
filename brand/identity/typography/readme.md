# Tipografia da marca

Duas famílias aparecem na identidade. Uma é histórica e não é redistribuível; a outra é FOSS e é a
família reprodutível da marca.

## Bilmond, a família original da AT

- **Onde:** no logotipo oficial da Autonomia Tecnológica (`../autonomia/source/logo-official.svg`).
- **Pesos vistos:** Regular, Medium e Bold.
- **Licença:** os arquivos completos não foram entregues; não há licença de redistribuição no repo.
- **Como a marca usa:** só em **contornos**. O texto do logotipo é vetor, então a fonte não precisa
  estar instalada no computador de quem abre o SVG.
- **Não faça:** baixar uma cópia da Bilmond, embutir a fonte no repo ou trocar os contornos oficiais
  por texto vivo.

## Quicksand, a família reprodutível

- **Arquivo:** `quicksand-variable.woff2` (variável, peso 300–700).
- **Licença:** SIL Open Font License 1.1, em `quicksand-license.txt`.
- **Origem:** Google Fonts / projeto Quicksand; a mesma família que os títulos do site da AT já usam.
- **Uso na marca:** a palavra `redemoinho` é Quicksand 600, contornada em
  `apps/brand-generator/identity/redemoinho/wordmark.py`. O arquivo da fonte fica aqui só para reproduzir o contorno.
- **Uso em texto:** quando a peça precisa de texto corrido ou título, Quicksand é a família da marca.
  A interface do Redemoinho (desktop, portal, APK) continua com a pilha mono/Google Sans de
  `brand/tokens.json`; a marca não troca a fonte da interface.

## Como a palavra contornada é gerada

`apps/brand-generator/identity/typography/make_wordmark.py` lê a Quicksand variável, instancia o peso 600, desenha cada letra de
`redemoinho`, soma o avanço da fonte e um tracking de −10 unidades (por 1000), e escreve
`apps/brand-generator/identity/redemoinho/wordmark.py` com os caminhos e a caixa de tinta. O módulo gerado é commitado; o logo
não precisa da fonte em tempo de renderização.

```sh
python3 apps/brand-generator/identity/typography/make_wordmark.py
python3 apps/brand-generator/identity/typography/make_wordmark.py --check
```

O script usa `fontTools` (pacote Arch `python-fonttools`), uma dependência de **build** da marca.
Os geradores de logo (`make_logo.py`) usam só a biblioteca padrão; quem só consome os SVG não precisa
do fontTools.

## Por que não usar a mesma fonte nos dois logos

A Bilmond é a fonte oficial da AT, mas não é FOSS e não foi entregue. A Quicksand é a substituta
documentada pelo próprio material da AT e é a única família que o repositório pode versionar. As duas
são geométricas e arredondadas, e a assinatura do Redemoinho foi construída com a mesma lógica de
disco, fita e palavra. A diferença de desenho entre as palavras é assumida: a AT preserva o vetor
oficial, o Redemoinho usa a família reprodutível.
