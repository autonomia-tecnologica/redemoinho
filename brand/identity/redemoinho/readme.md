# Redemoinho

A marca do Redemoinho é uma espiral de dois braços dentro de um disco cheio. A espiral não foi
copiada de um arquivo: ela é uma **espiral de Arquimedes** com parâmetros fixos. `symbol.py` gera as
curvas; os SVG em `svg/` são a prova de que a fórmula reproduz o desenho.

## A fórmula

Na grade de 108 × 108, com centro em `(54, 54)`:

| parâmetro | valor | por quê |
|---|---|---|
| `R_OUTER` | 27 | raio externo do braço |
| `R_INNER` | 7 | raio interno, onde o braço termina |
| `Θ` | 315° = `7π/4` | o braço dá 7/8 de volta |
| braços | 2, defasados 180° | um começa onde o outro está no meio da volta |
| `STROKE` | 7 | espessura do traço na grade 108 |
| pontas e juntas | redondas | o traço termina em cápsula, não em corte |
| amostragem | 315 pontos por braço (1°) | polilinha suave o bastante e leve para o SVG |

Para cada braço `k ∈ {0, 1}` e `θ` de `0` a `Θ`:

```
r(θ) = R_OUTER - (R_OUTER - R_INNER) · θ / Θ
x(θ) = 54 + r(θ) · cos(θ + kπ)
y(θ) = 54 + r(θ) · sin(θ + kπ)
```

O eixo `y` cresce para baixo (coordenada de tela), então a espiral gira no sentido horário. O
primeiro braço começa em `(81, 54)` e termina em `(58,95, 49,05)`; o segundo começa em `(27, 54)` e
termina em `(49,05, 58,95)`. As duas pontas internas ficam a 180° uma da outra, com 14 unidades entre
os centros e 7 de folga entre as bordas do traço; por isso os braços não se tocam.

`symbol.py` expõe `spiral_points`, `spiral_path` e `spiral_paths`; os pontos e os caminhos são
determinísticos, sem dependência de biblioteca gráfica.

## O disco e a escala do logo

O símbolo principal é o mesmo desenho dentro de um disco de raio 54:

```
<circle cx="54" cy="54" r="54" fill="#2563EB"/>
<g transform="translate(54 54) scale(1.2) translate(-54 -54)"> ... </g>
```

O fator `1.2` amplia a espiral em torno do centro para ela ocupar a mesma fração do disco que as
letras ocupam no símbolo da AT. Com ele, o raio externo efetivo é `32,4`, o traço efetivo é `8,4` e a
borda externa fica a `36,6` do centro, sobrando `17,4` de respiro até a borda do disco. A folga
interna efetiva passa a `8,4`, o que mantém os braços separados.

O disco é chapado: `#2563EB` no fundo claro e no escuro. No fundo escuro, só a palavra muda para
`#93C5FD`; o disco continua azul.

## A palavra

A palavra `redemoinho` é Quicksand 600, contornada em `wordmark.py`. Ela não depende da fonte na
hora de renderizar; o arquivo da fonte e a licença ficam em `../typography/`.

| medida | valor |
|---|---|
| tamanho | 60 unidades na grade 108 |
| tracking | −10 unidades de fonte (por 1000) |
| caixa de tinta | `(69.5, -10) a (5622.25, 740)` em unidades de fonte |
| linha de base | `54 + ((740 + (−10)) / 2) · 60/1000 = 75,9` |
| começo da tinta | `108 + 18 = 126` |
| largura total | `108 + 18 + 355,4 + 8 = 467,165` |
| altura | 108 |

O texto é desenhado letra a letra, com o avanço da própria fonte e o tracking fixo. O `d` de cada
letra é o contorno da Quicksand, não uma aproximação desenhada à mão.

## Arquivos

| arquivo | uso |
|---|---|
| `apps/brand-generator/identity/redemoinho/symbol.py` | a fórmula, o disco, o símbolo monocromático e a montagem da assinatura |
| `apps/brand-generator/identity/redemoinho/wordmark.py` | a palavra contornada (gerada por `apps/brand-generator/identity/typography/make_wordmark.py`) |
| `apps/brand-generator/identity/redemoinho/make_logo.py` | escreve os SVG e confere com `--check` |
| `svg/logo-horizontal.svg` | disco azul + palavra azul, fundo claro |
| `svg/logo-horizontal-dark.svg` | disco azul + palavra `#93C5FD`, fundo escuro |
| `svg/symbol.svg` | disco azul com a espiral branca |
| `svg/symbol-mono.svg` | só a espiral azul, sem disco, uma cor |
| `svg/favicon.svg` | o disco, pronto para favicon |
| `svg/icon-square.svg` | placa quadrada 108 com a espiral, o ícone de app |

O ícone de app dos geradores continua sendo `brand/redemoinho.svg` (placa navy `#10304b`, traço moon
`#e6f3fa`). `icon-square.svg` mostra a mesma fórmula na placa; os dois usam os mesmos parâmetros. O
logo azul `#2563EB` é a cor da marca; o tema escuro da interface usa os tokens Luna de `brand/tokens.json`
para contraste em tela, e não troca a cor do logo.

## Como usar

- **Fundo claro:** `logo-horizontal.svg`, com o disco e a palavra em `#2563EB`.
- **Fundo escuro:** `logo-horizontal-dark.svg`, com o disco azul e a palavra `#93C5FD`.
- **Avatar, favicon, marca d'água:** `symbol.svg` ou `favicon.svg`.
- **Uma cor (carimbo, bordado, serigrafia):** `symbol-mono.svg`; em tecido escuro, o traço pode ser
  `#93C5FD` em vez do azul.
- **Ícone de app:** `brand/redemoinho.svg`; a placa é parte do ícone, não do logo.

Respiro mínimo: 1/4 da altura do disco em volta da assinatura. Tamanho mínimo em tela: 16 px para o
símbolo; em impressão, 15 mm para o símbolo e 25 mm para o bordado (traço de ~1 mm e ~1,6 mm).

## O que não fazer

- Não girar, esticar, inclinar ou deformar a espiral.
- Não trocar a espiral por um desenho à mão ou por um ícone de biblioteca.
- Não usar degradê, sombra, brilho ou contorno extra.
- Não trocar o disco por um quadrado no logo principal; o quadrado é o ícone de app.
- Não pintar a espiral de dourado, metálico ou cor de estado.
- Não usar a palavra sem a fonte contornada (o SVG é a fonte; não digite o nome numa fonte qualquer
  para "recriar" a assinatura).

## Comandos

```sh
python3 apps/brand-generator/identity/redemoinho/make_logo.py
python3 apps/brand-generator/identity/redemoinho/make_logo.py --check
python3 -m unittest discover -s tests/brand/identity -p 'test_*.py'
```

O `--check` compara byte a byte; se a fórmula mudou, ele falha até os SVG serem regerados e
revisados.
