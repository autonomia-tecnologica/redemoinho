# Autonomia Tecnológica

A identidade da Autonomia Tecnológica nasceu na apresentação de 2026, feita pelo irmão do dono. O
PDF e o `.ai` originais não são necessários para usar a marca: o vetor oficial está em
`source/logo-official.svg`, e os arquivos de `svg/` são as variantes chapadas dessa mesma arte.

## O símbolo

O símbolo é um **disco cheio** com uma **fita branca contínua** que desenha as letras **A** e **T**.
A fita do A desce e vira a base do T; a haste do T desce e termina em curva. O desenho é geométrico,
arredondado e sem serifa, na mesma família visual do resto da marca.

Medidas tiradas do vetor oficial (viewBox `0 0 1041.46 294.696`):

| item | valor |
|---|---|
| disco | centro `(147,462, 147,195)`, raio `147,195`, diâmetro `294,39` |
| fita | três caminhos brancos fechados: o A, a barra do T e a curva que liga os dois |
| posição | o disco ocupa a esquerda; a palavra começa em `x ≈ 356,5` |
| monograma | o A tem o ápice arredondado e o vazado triangular; o T tem a barra horizontal e a haste curva |
| ™ | pequeno, no fim de "Tecnológica", em `x ≈ 1004–1041`, `y ≈ 178–198` |

As coordenadas exatas estão nos `d` dos caminhos em `source/logo-official.svg`. O `make_logo.py` não
redesenha nada: ele lê esses caminhos, troca o degradê do disco por uma cor chapada e mantém a fita
branca.

## A palavra

A palavra é **Bilmond** (Regular, Medium e Bold), a família da apresentação. O logotipo oficial é
mantido em **contornos** dentro de `source/logo-official.svg`; os arquivos completos da Bilmond não
foram entregues e não são redistribuíveis. Por isso a marca não depende de instalar a fonte.

O desenho é em duas linhas: "Autonomia" e "Tecnológica™", alinhadas à esquerda, com o símbolo na
altura das duas linhas. A caixa da palavra ocupa a direita do vetor; a distância entre as linhas e o
tamanho de cada letra estão no próprio caminho. Não há fórmula separada para a palavra da AT: o vetor
oficial é a fonte.

Para materiais novos que precisem de uma família reprodutível, use **Quicksand** (OFL), a mesma do
Redemoinho e dos títulos do site. A diferença entre Bilmond e Quicksand está em
`../typography/readme.md`; a assinatura oficial da AT continua sendo a Bilmond contornada.

## As variantes chapadas

| arquivo | fundo | disco | fita | palavra |
|---|---|---|---|---|
| `svg/logo-horizontal.svg` | claro | `#7C3AED` | branca | `#7C3AED` |
| `svg/logo-horizontal-dark.svg` | escuro | `#7C3AED` | branca | `#C4B5FD` |
| `svg/symbol.svg` | qualquer | `#7C3AED` | branca | não tem |
| `svg/favicon.svg` | qualquer | `#7C3AED` | branca | não tem |

O degradê vertical do disco na apresentação antiga (`#7C3AED` no topo, `#4C1D95` na base) foi
substituído por **roxo chapado** na marca principal. O degradê continua existindo apenas como
referência histórica no vetor oficial de `source/`; não é a versão padrão.

Em fundo escuro, a palavra usa `#C4B5FD` para manter contraste; o disco continua `#7C3AED` e a fita
continua branca.

## Arquivos

| arquivo | o que é |
|---|---|
| `source/logo-official.svg` | o vetor oficial, com o degradê e a palavra preta; referência, não usar direto na peça nova |
| `apps/brand-generator/identity/autonomia/make_logo.py` | lê o vetor oficial e escreve as variantes chapadas |
| `apps/brand-generator/identity/autonomia/applications.py` | monta a arte de aplicação (avatar quadrado e wordmark) a partir do vetor oficial |
| `apps/brand-generator/identity/autonomia/make_applications.py` | rasteriza a arte de aplicação em `brand/dist/identity/autonomia/` |
| `svg/logo-horizontal.svg` | assinatura horizontal roxa, fundo claro |
| `svg/logo-horizontal-dark.svg` | assinatura horizontal, palavra clara, fundo escuro |
| `svg/symbol.svg` | só o disco |
| `svg/favicon.svg` | o disco para favicon |

## Aplicações

As artes de aplicação saem do mesmo vetor e são rasterizadas por `apps/brand-generator/identity/autonomia/make_applications.py`; o PNG vai
para `brand/dist/identity/autonomia/`, nunca para o git.

| arquivo | uso |
|---|---|
| `github/avatar-512.png` e `github/avatar-1024.png` | avatar do GitHub, quadrado cheio em Roxo Principal |
| `youtube/avatar-800.png` | avatar do YouTube, mesmo quadrado cheio |
| `substack/wordmark-1344x256.png` | wordmark do Substack, disco chapado e palavra branca em fundo transparente |

O avatar é um quadrado roxo de borda a borda com a fita branca em 450/512 do lado, deslocada 16/512
para baixo. O recorte circular da plataforma fica só roxo, sem canto branco ou transparente, e a
massa branca do A/T fica opticamente centrada. O banner do YouTube ainda não é gerado: a referência
de desenho fica na Biblioteca, e ele entra quando o layout tiver uma regra própria.


## Como usar

- **Fundo claro:** `logo-horizontal.svg`, disco e palavra em `#7C3AED`.
- **Fundo escuro:** `logo-horizontal-dark.svg`, disco `#7C3AED` e palavra `#C4B5FD`.
- **Avatar, favicon, marca d'água:** `symbol.svg`.
- **Impresso em uma cor:** o disco roxo com a fita vazada (o branco é o papel) funciona como uma tinta.
- **Não** recolocar o degradê, a sombra ou o contorno; a marca principal é chapada.

Respiro mínimo: 1/4 da altura do disco em volta da assinatura. Tamanho mínimo em tela: 16 px para o
símbolo; em impressão, 15 mm para o símbolo e 25 mm para o bordado.

## Licença e marca

O código deste repositório é MIT e o conteúdo é CC BY 4.0, mas a marca Autonomia Tecnológica, o
símbolo, a palavra e a identidade visual são reservados ao dono. O uso por terceiro exige
autorização. O vetor oficial é um ativo de marca, não um asset FOSS.

## Comandos

```sh
python3 apps/brand-generator/identity/autonomia/make_logo.py
python3 apps/brand-generator/identity/autonomia/make_logo.py --check
python3 apps/brand-generator/identity/autonomia/make_applications.py
python3 apps/brand-generator/identity/autonomia/make_applications.py --check
python3 -m unittest discover -s tests/brand/identity -p 'test_*.py'
```

Se o vetor oficial for atualizado, troque `source/logo-official.svg`, rode o gerador e confira o
diff dos SVG antes de commitar.
