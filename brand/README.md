# brand

Os ícones da rede Redemoinho: o símbolo (espiral) e, depois, os ícones dos serviços (). Esta pasta é a
regra: quem desenha um ícone novo segue o que está aqui.

## Regra (Fulano Exemplo)

- A identidade do Redemoinho é separada da do organizacao-anterior: nada do site ou da marca do AT entra aqui.
- Todo ícone nasce vetorial (SVG), quadrado, com o desenho dentro da zona segura do ícone adaptativo do Android.
- PNG e mipmap saem sempre do SVG, pelo `make_icons.py`; nunca desenhados à parte.

## Grade

Viewbox 108 × 108 (o ícone adaptativo de 108 dp). Feito à mão, só `path` e um `rect` de fundo: sem texto, filtro,
imagem nem script (o script recusa).

| item | valor |
|---|---|
| zona segura | círculo de 66/108 (diâmetro) no centro (54, 54), raio 33. O traço inteiro, com a espessura, fica dentro dele |
| espessura do traço | 7 (em 108): em 16 px dá ~1 px, legível |
| desenho | símbolo: dois braços em espiral de Arquimedes (raio cai em ritmo constante de 27 a 7 em 7/8 de volta), um girado 180° do outro, enganchados no centro sem se tocar (folga mínima 3,8 entre os traços). Escolhido pelo Fulano Exemplo (30/11/2026) depois de comparar espiral única, espirais abertas, braços encostados, inclinação e ponta entortada: fica o reto. Gerado por amostragem (polilinha), não à mão. Em ícone de serviço, folga mínima de 3 entre traços e raio de curva de pelo menos 4 |
| fundo | quadrado cheio, sem cantos arredondados (o Android e o iOS arredondam). Cor `#10304b` (navy) |
| traço | `#e6f3fa` (moon), `stroke-linecap` e `stroke-linejoin` redondos |
| cores por ícone | só navy e moon. Steel, blue e glow não entram no ícone: ficam na interface (ver Dúvidas) |
| monocromático | só o traço, com fundo transparente; o sistema pinta pelo alfa |

Os ícones de serviço () usam a mesma grade, o mesmo traço e as mesmas duas cores.

## Interface (Luna)

A interface da suíte usa uma fonte, uma paleta e uma grade só: o portal `apps.` (WebView) e o app de
alertas. O Lauda fica fora. A fonte é a do sistema — `system-ui` no WebView, `sans-serif` no Android —,
sem arquivo embarcado: a semelhança com o app de apps vem do peso e do tamanho, não da família.

`tokens.json` é a fonte única. `apps/alertas/.../Theme.java` e
`hosts/vps/host/apps/static/app.css` repetem os valores, e `tests/test_tokens.py` cobra a paridade:
mudou cor, escala ou grade, muda o JSON primeiro e roda os testes.

### Paleta

| uso | claro | escuro |
|---|---|---|
| fundo | `#f3f8fb` | `#08161f` |
| superfície (cartão) | `#ffffff` | `#102a3a` |
| texto | `#0f2230` | `#e6f3fa` |
| texto de apoio | `#546874` | `#94aebf` |
| linha | `#cfdde6` | `#274b60` |
| trilho da barra | `#dbe6ee` | `#1c3b4d` |
| realce / ativo | `#e9f1f6` / `#dcebf4` | `#143344` / `#1b4156` |
| acento (texto e foco) | `#1d5f8a` | `#8fd0f0` |
| botão primário / texto | `#1d5f8a` / `#e6f3fa` | `#1d5f8a` / `#e6f3fa` |
| ok / aviso / ruim | `#15803d` / `#b45309` / `#b91c1c` | `#4ade80` / `#fbbf24` / `#f87171` |

O apoio claro é `#546874` e não o `#5b6f7d` da sugestão: sobre o item ativo `#dcebf4` o primeiro dá
4,8:1 e o segundo ficaria em 4,3:1. Texto e apoio ficam em 4,5:1 ou mais em todas as superfícies, e o
teste cobra isso. O ícone continua só navy e moon; na lista sem ícone próprio, o fallback usa tints Luna
(navy, steel, blue, teal) com a inicial em moon.

### Escala

| papel | tamanho/peso | onde |
|---|---|---|
| base | 16 / 400, entrelinha 1,4 | corpo do portal |
| display | 24 / 600 | título da tela de máquinas |
| section | 14 / 600, caixa alta, tracking 0,08 em | título de seção do portal |
| title | 17 / 500 | nome da máquina, nome do app |
| body | 15 / 400 | apoio e textos corridos |
| label | 12 / 600, caixa alta, tracking 0,08 em | rótulo de métrica |
| caption | 13 / 400 | apoio e "visto há" |
| state | 13 / 500 | estado da máquina |
| metric | 22 / 500 | número da métrica |
| button | 15 / 500 | texto de botão |

### Grade

Espaços 4/8/12/16/20/24/32 dp; raios 12 (botão e campo) e 16 (cartão); barra de 6 dp. No alertas, o
cartão tem borda de 1 dp em `line`; o botão primário é preenchido em `blue` com texto `moon`, o secundário
contornado, altura mínima 48 dp, raio 12, ripple arredondado e sem elevação.

## Arquivos

| arquivo | o que é |
|---|---|
| `redemoinho.svg` | o símbolo: fonte de tudo. Editar só aqui |
| `tokens.json` | paleta Luna, escala, grade e raios da interface; fonte única do portal e do alertas |
| `make_icons.py` | gera os PNG, o favicon, as camadas do adaptativo e a prévia; recusa SVG fora da grade |
| `tests/test_make_icons.py` | testes do script (formato, tamanhos, zona segura, recusa de SVG ruim) |
| `tests/test_tokens.py` | paridade de `tokens.json` com `Theme.java` e `app.css`, contraste e cores do HTML/manifest |

## Como rodar

- Gerar tudo (saída padrão `brand/dist/`, fora do git): `python3 brand/make_icons.py`
- Outra pasta: `python3 brand/make_icons.py --out <pasta>`
- Testes: `python3 -m unittest discover -s brand/tests -p 'test_*.py'`

O script só precisa do `rsvg-convert` (pacote librsvg, já no desktop). Saída: `redemoinho-{16,32,48,180,192,512}.png`,
`favicon.ico` (16, 32, 48) e `favicon-32.png`, `adaptive-{background,foreground,monochrome}.png` (432 px) com o SVG
de cada camada, e `preview-masks.png` (círculo, squircle e quadrado arredondado, mais as miniaturas reais de 16, 32 e 48).

## Dúvidas abertas

- Steel e blue: a sessão decidiu que não entram no ícone (só navy e moon). Confirmar com o Fulano Exemplo antes do 174.
