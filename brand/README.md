# brand

Os ícones da rede Redemoinho: o símbolo (espiral) e, depois, os ícones dos serviços (). Esta pasta é a
regra: quem desenha um ícone novo segue o que está aqui.

## Regra (Fulano Exemplo)

- Todo ícone nasce vetorial (SVG), quadrado, com o desenho dentro da zona segura do ícone adaptativo do Android.
- PNG e mipmap saem sempre do SVG, pelo `make_icons.py`; nunca desenhados à parte.

## Grade

Viewbox 108 × 108 (o ícone adaptativo de 108 dp). Feito à mão, só `path` e um `rect` de fundo: sem texto, filtro,
imagem nem script (o script recusa).

| item | valor |
|---|---|
| zona segura | círculo de 66/108 (diâmetro) no centro (54, 54), raio 33. O traço inteiro, com a espessura, fica dentro dele |
| espessura do traço | 7 (em 108): em 16 px dá ~1 px, legível |
| raios | símbolo: dois braços enrolados, cada quarto de volta divide o raio pela razão áurea (27; 16,69; 10,31; 6,37; 3,94). Escolhido pelo Fulano Exemplo (30/11/2026) entre um braço só, duas espirais abertas e este. Em ícone de serviço, não usar raio menor que 4 |
| fundo | quadrado cheio, sem cantos arredondados (o Android e o iOS arredondam). Cor `#10304b` (navy) |
| traço | `#e6f3fa` (moon), `stroke-linecap` e `stroke-linejoin` redondos |
| cores por ícone | só navy e moon. Steel, blue e glow não entram no ícone: ficam na interface (ver Dúvidas) |
| monocromático | só o traço, com fundo transparente; o sistema pinta pelo alfa |

Os ícones de serviço () usam a mesma grade, o mesmo traço e as mesmas duas cores.

## Arquivos

| arquivo | o que é |
|---|---|
| `redemoinho.svg` | o símbolo: fonte de tudo. Editar só aqui |
| `make_icons.py` | gera os PNG, o favicon, as camadas do adaptativo e a prévia; recusa SVG fora da grade |
| `tests/test_make_icons.py` | testes do script (formato, tamanhos, zona segura, recusa de SVG ruim) |

## Como rodar

- Gerar tudo (saída padrão `brand/dist/`, fora do git): `python3 brand/make_icons.py`
- Outra pasta: `python3 brand/make_icons.py --out <pasta>`
- Testes: `python3 -m unittest discover -s brand/tests -p 'test_*.py'`

O script só precisa do `rsvg-convert` (pacote librsvg, já no desktop). Saída: `redemoinho-{16,32,48,180,192,512}.png`,
`favicon.ico` (16, 32, 48) e `favicon-32.png`, `adaptive-{background,foreground,monochrome}.png` (432 px) com o SVG
de cada camada, e `preview-masks.png` (círculo, squircle e quadrado arredondado, mais as miniaturas reais de 16, 32 e 48).

## Dúvidas abertas

- Steel e blue: a sessão decidiu que não entram no ícone (só navy e moon). Confirmar com o Fulano Exemplo antes do 174.
