# Harness de roteiro do teach-helper

Este arquivo é para a IA que ajuda a pessoa a preparar uma lesson. Ele não é um
modelo de texto para copiar. É o contrato do que serve e do que não serve.

## A regra que manda em todas

O roteiro é um **markdown curto**, impresso como uma folha A4 **bonita, em fonte sem serifa** (até
2 páginas), para a pessoa focar no conteúdo. Ele não mostra o que fazer em cena e não é o guia de
estudo: é o lembrete do que ele estudou **e de como quer contar**.

Estrutura (só `x` e `x.x` levam número):

```text
# 1. Bloco                         (título igual ao do interlúdio)
## 1.1. Tópico
- Frase técnica curta.
  ELI5: A mesma ideia para uma criança de cinco anos.
> Mídias: anim:hand (nota opcional)
> Lembrar: o que é difícil de decorar e não coube na frase
```

- **Bloco (`x`)** e **tópico (`x.x`)** são os únicos numerados. Bullets são lista sem número e **sem
  aninhar**.
- **Todo bullet é uma frase técnica** (para a pessoa lembrar do que estudou); a frase `ELI5:` logo
  abaixo é opcional e só entra em aula complexa (para lembrar como quer passar). Cada bullet é algo que ele desenvolve na hora.
- **Datas e pessoas** entram **dentro da frase técnica** quando são curtas ("Bayer e Diaconis
  (1992): ..."). O que não cabe vai numa caixa `> Lembrar:` do mesmo tópico ou bloco.
- **Mídias** nunca se misturam aos bullets. São uma caixa `> Mídias:` que diz quais slides existem
  naquele assunto (`anim:hand`, `video:arquivo.mp4`, `img:arquivo.png`), só para lembrar. Não diz
  quando mostrar; a pessoa decide na hora.
- **Caixas ficam no fim do tópico**, depois dos bullets. A caixa de um bloco inteiro fica logo
  abaixo do `# bloco`.
- O cabeçalho do PDF (título e duração) vem do `lesson.json`; o roteiro não tem título próprio.
- Um bloco cujo título é um interlúdio ganha a etiqueta "interlúdio" no papel.

O `redemoinho teach script check` recusa bullet aninhado, prosa solta, numeração
fora de ordem, bullet depois de caixa, `anim:` que não existe e tópico sem bullets. Avisa de frase
técnica longa (mais de 220 caracteres, a ideia é curta). Na impressão, avisa se passar de 2 páginas.
Se não cabe, **corte**; não diminua a fonte.

## O que entra no roteiro

Entra o que a pessoa quer ter à mão para desenvolver na fala: o recorte do assunto, com a versão
técnica e a versão ELI5 de cada ponto. Números, nomes, datas, listas e exceções são o que mais some
da memória, então vão dentro da frase ou na caixa `Lembrar`. O papel carrega o detalhe; a voz carrega
a aula.

## O que a IA faz e o que não faz

A IA é **parceira de estrutura e de fato**, não ghostwriter.

- Pode organizar os blocos, cortar, apontar buraco, sugerir hierarquia e conferir se cabe.
- Pode revisar datas, nomes, números e definições e sugerir a correção mínima.
- Pode rascunhar a frase técnica e a ELI5 de um bullet curto, mas a pessoa decide a fala e o tom.
- Não escreve o fluxo da aula, não escreve parágrafo, não escreve artigo.
- Não inventa demonstração, número, fonte ou história. Se faltar, pergunta.
- Não acrescenta ideia nova para "enriquecer". O trabalho é cortar e lembrar.
- Não transforma a aula solta em aula engessada para parecer mais segura.

## O formato do vídeo

O vídeo é uma **aula solta**, no espírito de uma aula de faculdade: a pessoa
fala, divaga, usa metáfora, erra e se corrige. Não é um vídeo formatado, com
cada frase validada e cada fonte conferida. O máximo possível é citado de
memória ou no vídeo, mas sem bibliografia e sem prometer rigor que o formato
não tem.

O papel da IA é evitar erro claro: fato trocado, número errado, generalização
perigosa, atribuição falsa. Metáfora e simplificação não são erro.

O foco visual é a fala. Imagem, animação e desenho entram quando mostram algo
complexo melhor do que a fala, principalmente algo que se move. Não são enfeite
de fundo nem muleta para prender atenção.

## Estética

- Dark mode com os tons do Autonomia: fundo quase preto arroxeado, roxo
  `#7C3AED`, lavanda `#C4B5FD`, texto branco. O fundo pode ser um pouco mais
  claro que antes, sem estourar.
- **Cor chapada e luz chapada**, com contraste. Nada de shader cartunesco, toon,
  contorno grosso, halftone ou chiado. Simples e legível.
- Formas curvas quando houver desenho; a carta é uma carta.
- A caneta de desenho começa **roxa**. A pessoa troca na hora se quiser.
- **Use a logo e as cores do Autonomia nas animações, nunca na vinheta além do logo.** A carta tem as costas
  com a logo normal em cima e a mesma logo de cabeça para baixo embaixo, como
  carta de baralho. Onde couber marca, use a marca.
- A vinheta e as animações são **web**, não vídeo renderizado.
- **Interlúdio não existe ao vivo.** Ele vive na edição; o `lesson.json` guarda só os títulos
  (`interludes`). Só a vinheta leva a marca (logo e morse).
- Teclas: `Ctrl+1` câmera cheia, `Ctrl+2` desenho com a câmera média no canto, `Ctrl+3` motor de
  mídias (slides à mão, sem câmera), `Ctrl+4` vinheta (sozinha, volta para a câmera), `Ctrl+5` desktop (tela
  inteira, sem câmera), `Ctrl+6` pausa.
  Não existe cena OBS de vinheta: ela é o conteúdo da curtain web (ver `script/transitions.md`).
- Costas da carta: logo oficial do Autonomia (`assets/at-logo-on-*.png`, `at-symbol-on-*.png`), com
  simetria de 180° (logo de cima e de baixo, símbolos das pontas, tudo o mesmo desenho girado).
- Animação **não leva texto** por padrão: sem título, sem frase, sem legenda.
  Texto em animação só quando a pessoa pedir.

## Palco e direção

As animações são atores num palco 3D. A pessoa é quem dirige; a IA é a
cinematografista: define a câmera inicial e o movimento automático, e a pessoa
aprova ou corrige.

- `Ctrl` + arrastar (mouse ou Wacom) orbita em volta do alvo.
- `Shift` + arrastar move a câmera em linha reta.
- `Espaço` pausa/retoma os atores.
- `Ctrl+0` devolve a câmera ao movimento automático.
- `Ctrl+Backspace` soft reset; `Ctrl+Shift+Backspace` hard reset (abaixo).
- Caneta sem modificador desenha por cima. Tecla sozinha é caneta, nunca
  câmera. Nada de atalho de câmera sem `Ctrl` ou `Shift`.

Tempo e reset (nenhuma animação para; tudo roda em loop infinito):

- O tempo é absoluto (segundos) e só avança; cada ciclo é `floor(t/dur)` e o
  ator recebe `{t, cycle, local}`. A virada de ciclo não tem fade nem corte.
  `?t=` congela normalizado (0..1); `?ts=` congela em segundos.
- **Soft reset** (`Ctrl+Backspace`, `TeachStage.softReset({seconds=1.2})`): as
  poses atuais viajam suave até a formação "home" e um ciclo novo começa em
  `local=0`. Sem fade; câmera e tempo global intocados. O ator precisa expor
  `getPoses/home/applyPoses`; sem isso cai num hard reset curto.
- **Hard reset** (`Ctrl+Shift+Backspace`, `TeachStage.hardReset({fade=0.35})`):
  fade-out, descarta e recria os atores com a mesma seed, `t=0`, câmera
  automática de novo, fade-in.
- `Ctrl+0` só devolve a câmera ao automático (`resetCamera`).
- **Transição** (vinheta, câmera, slide, objeto ou cena): a primeira
  regra do hook é reiniciar a animação e a câmera, e toda transição limpa a
  tinta.
- O movimento automático da câmera só acontece no primeiro passe. Depois ele
  segura a pose final, a menos que a pessoa assuma ou dê `Ctrl+0`.
- Pausar não reseta nada; retomar continua de onde parou.

## Desenho

- A tinta é uma camada independente e pode ser usada em qualquer cena, mas
  toda transição a limpa. Pausa não é transição (ir para a pausa e voltar à
  mesma cena mantém o desenho). `Z` logo após a limpeza recupera.
- O menu de desenho (barra de cores, lápis, borracha) só aparece na cena de
  desenho, `Ctrl+2`. Nas outras cenas a caneta e as teclas de cor/espessura
  continuam valendo, mas sem barra na tela.
- O OBS tem uma única cena `Program`. A camada `Ink` (cena aninhada com a mesma
  captura da lousa e *color key* preto) fica sempre ligada: sobre a lousa é
  identidade, sobre a câmera só a tinta aparece.
- Pausa é a arte `assets/pause.png` na curtain web, não uma cena do OBS.

## Lessons

Uma **lesson** é a unidade de trabalho: o vídeo inteiro, com roteiro, stages,
atores, assets, interlúdios e takes. Todo vídeo do Autonomia é uma lesson. A lesson é
estado; o teach-helper é o player.

- **roteiro**: a folha de memória (blocos, tópicos, bullets técnica + ELI5).
- **stage**: o mundo 3D, a câmera e os atores.
- **ator**: um objeto do stage (carta, baralho, mesa).
- **asset**: imagem, vídeo, GLB, textura ou áudio.
- **take**: uma gravação, com data e seed.
- **interlúdio**: título entre blocos; entra na edição; vive no `lesson.json`, não no roteiro.
- **slide**: item do motor de mídias (`image`, `video` ou `anim`).

Layout:

```text
lessons/aleatoriedade/
  lesson.json
  script.md
  assets/
  stages/
  takes.md
```

O `lesson.json` é a ficha de direção, não uma spec de animação. Ele diz interlúdios,
preset, seed, asset, paleta e câmera. O comportamento fica no player.

```json
{
  "id": "aleatoriedade",
  "title": "Aleatoriedade",
  "script": "script.md",
  "duration": "10 min",
  "seed": 20261210,
  "palette": "autonomia-dark",
  "interludes": ["Aleatoriedade", "Pseudoaleatoriedade"],
  "stages": [
    { "id": "mao", "preset": "cards-hand", "mode": "procedural", "seed": 20261210 },
    { "id": "mesa", "preset": "cards-table", "mode": "procedural", "seed": 20261211 }
  ],
  "assets": ["anim:hand", "anim:table"]
}
```

Stage tem dois modos:

- `clip`: animação glTF/GLB por keyframes. Fixa e reproduzível.
- `procedural`: motor com seed e parâmetros. Reproduzível se a seed for fixa;
  variável se a lesson pedir seed nova por take.

Objeto 3D entra como GLB/glTF. A carta é um `card.glb` com material base; o
preset clona e troca cor e textura. O código base (player, director, zfight,
presets) mora no teach-helper. O conteúdo da lesson mora num repo de material,
por exemplo `material-de-videos`, com `lessons/<slug>/`. Vídeo final não entra
no git; o `takes.md` aponta para `~/Videos/Autonomia Tecnológica/<lesson>/`.

A primeira lesson é `aleatoriedade`.

## Animações

- `anim:hand`: o embaralhar de mão do jeito brasileiro (parente do overhand shuffle): tira um monte
  de tamanho aleatório do fundo e joga em cima ou no meio, dez vezes. É um **exemplo ruim de
  propósito**: mistura devagar e as duas cores continuam em faixas. A lógica é pura e testada em
  `board/anim/engine/core/overhand.js`. O riffle antigo ficou em `presets/cards-riffle.js` (sem uso).
- `anim:table`: as cartas são jogadas na mesa, a mão passa por cima e as espalha,
  elas se misturam, e no fim são juntadas num bloco.
- As duas são 3D, determinísticas, com `?t=` para congelar frame e z-fight
  conferido por frame.

## Guia de estudo e roteiro

Cada lesson tem um `study.md` ao lado do roteiro (`"study"` no `lesson.json`). **Quem manda é o
roteiro; o guia o segue.** A cadeia é:

1. **O roteiro** (`script.md`) define o que vai no vídeo e o tom: cada ponto é uma frase técnica
   curta e uma frase ELI5 (público leigo: uma imagem e uma frase por conceito, sem fórmula).
2. **O guia de estudo** (`study.md`) explica, com rigor, cada ponto do roteiro. É o que a pessoa lê
   **antes** de gravar. É para ele, técnico e completo, sem limite de páginas.

O guia **não é casado pau a pau** com o roteiro: usa os mesmos blocos e os mesmos nomes de tópico, na
mesma ordem, **sem numeração**. O roteiro nunca tem mais do que o guia sustenta; o guia pode ter mais
(o que a pessoa precisa saber para não errar), e isso fica numa seção final **Fora do roteiro**, que
ele pode apagar. Regras do guia:

- Cada tópico do roteiro tem uma seção no guia, com o mesmo nome.
- Datas e pessoas moram **dentro do tópico** a que pertencem, como no roteiro; não há tabela solta.
- Número, data e nome conferidos (conta rodada ou fonte); o que não deu para conferir leva **[confirmar]**.
- Nada de pesquisa só para enfeitar: ponto sem fonte conferida fica com a ideia, sem citar origem.
- No fim, o guia lista o que o roteiro cobre e ele não consegue sustentar, para a pessoa decidir.

## Publicação e impressão

Cada lesson se publica em **markdown e PDF**: `script.md` e `script.pdf` (roteiro, até 2 páginas) e
`study.md` e `study.pdf` (guia de estudo, sem limite), com o mesmo visual (sans serif, roxo do
Autonomia). Para impressora preto e branco, as cores são escuras (texto e linhas em roxo escuro,
cinza equivalente de 40% ou menos); fundos claros são só enfeite e as caixas se distinguem pela borda
(contínua para mídias, tracejada para lembretes) e pelo rótulo, nunca só pela cor.

## Antes de imprimir

```sh
redemoinho teach script check
redemoinho teach script open
```

O `check` confere o formato do roteiro (acima). O `open` gera o PDF (chromium) e abre; `print` só gera.

## Roteiro e guia são opcionais

Uma lesson nasce com `redemoinho teach lesson new "<título>"` e só precisa do `lesson.json`; a descrição nasce vazia e é opcional (a CLI não gera texto).
As regras deste documento (formato do roteiro, 2 páginas, guia que segue o roteiro) valem **quando
existe um `script.md`**; um vídeo livre não é obrigado a ter roteiro nem guia. O guia de estudo
também pode ser escrito depois do vídeo, a partir do que foi dito.
