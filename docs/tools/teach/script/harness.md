# Harness de roteiro do teach-helper

Este arquivo é para a IA que ajuda a pessoa a preparar uma lesson. Ele não é um
modelo de texto para copiar. É o contrato do que serve e do que não serve.

## A regra que manda em todas

O roteiro é um **markdown curto**, impresso como uma folha A4 **bonita, em fonte sem serifa** (até
2 páginas), para a pessoa focar no conteúdo. Ele não mostra o que fazer em cena e não é o artigo:
é o lembrete do que ele estudou **e de como quer contar**.

O teach é ferramenta, não obrigação: a pessoa pode não querer usar **nada** dele ao vivo e editar
tudo depois, no Kdenlive. O vídeo pode começar pela gravação (e o roteiro vir depois, de memória) ou
começar pelo roteiro (quando o preparo pede mais). O nível de preparo muda; o contrato do texto não.
O `script.md` vale para os dois caminhos: o que for para a edição, e não para a folha, vai em
`> Lembrar:` ou `> Mídias:` e a sessão decide como usar no pós.

Estrutura (só `x` e `x.x` levam número):

```text
# 1. Bloco                         (título igual ao do interlúdio)
## 1.1. Tópico
- Frase técnica curta.
  ELI5: A mesma ideia para uma criança de cinco anos.
> Mídias: anim:exemplo (nota opcional)
> Lembrar: o que é difícil de decorar e não coube na frase
```

- **Bloco (`x`)** e **tópico (`x.x`)** são os únicos numerados. Bullets são lista sem número e **sem
  aninhar**.
- **Todo bullet é uma frase técnica** (para a pessoa lembrar do que estudou); a frase `ELI5:` logo
  abaixo é opcional e só entra em aula complexa (para lembrar como quer passar). Cada bullet é algo que ele desenvolve na hora.
- **Datas e pessoas** entram **dentro da frase técnica** quando são curtas ("Bayer e Diaconis
  (1992): ..."). O que não cabe vai numa caixa `> Lembrar:` do mesmo tópico ou bloco.
- **Mídias** nunca se misturam aos bullets. São uma caixa `> Mídias:` que diz quais slides existem
  naquele assunto (`anim:exemplo`, `video:arquivo.mp4`, `img:arquivo.png`), só para lembrar. Não diz
  quando mostrar; a pessoa decide na hora.
- **Fonte da mídia (ABNT).** Toda mídia de terceiro (vídeo, imagem, áudio) leva no rodapé, **fora**
  da caixa do vídeo, a sua referência em ABNT NBR 6023, além do título curto: autor ou veículo,
  título, ano, URL e "Acesso em:". Se o arquivo veio de um vídeo, canal ou página, a referência diz
  de onde foi extraído; "Divulgação" sem autor vira "Divulgação" na falta de autor. A referência
  é curta e cabe em 2–3 linhas (até ~330 caracteres); o compositor (`compose_media.py --title
  --source`) coloca no rodapé.
  **Conferir antes de escrever:** abrir a página/link e ver autor, ano e URL. Fonte não inventada,
  quando não houver, diz "Divulgação" ou "sem identificação". A mesma referência do rodapé entra na
  seção "Citado no vídeo" da descrição do YouTube. O acervo guarda a fonte no `INDEX.md` do pool.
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

## O processo oficial de produção de conteúdo

1. A pessoa escreve o storytelling do jeito dela no `texto.md` da lesson.
2. A IA é assistente de roteiro: preenche os blanks preservando a voz e o tom, faz fact-checking e adiciona referências.
3. A pessoa valida o artigo.
4. O roteiro (`script.md`) é gerado a partir do artigo; a pessoa grava.
5. A IA faz a versão inicial no Kdenlive, a pessoa faz os cortes macro e a IA ajuda na edição encaixando animações enquanto a pessoa acompanha. O render só sai quando a pessoa manda; o fluxo evita fazê-la reabrir o Kdenlive (hot refresh se precisar).

## O que a IA faz e o que não faz

A IA é **assistente de roteiro e de edição**, com a pessoa na direção.

- Preenche os blanks do storytelling mantendo a voz e o tom, e devolve o texto para a pessoa validar.
- Faz fact-checking, aponta erro claro e adiciona referências relevantes.
- Organiza os blocos, corta, aponta buraco, sugere hierarquia e confere se cabe no roteiro.
- Pode rascunhar a frase técnica e a ELI5 de um bullet curto, mas a pessoa decide a fala e o tom.
- Não reescreve por estilo nem muda o tom; não inventa demonstração, número, fonte ou história; se faltar, pergunta.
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
- Formas curvas quando houver desenho.
- A caneta de desenho começa **roxa**. A pessoa troca na hora se quiser.
- **Use a logo e as cores do Autonomia nas animações, nunca na vinheta além do logo.** Onde couber
  marca, use a marca.
- A vinheta e as animações são **web**, não vídeo renderizado.
- **Interlúdio não existe ao vivo.** Ele vive na edição; o `lesson.json` guarda só os títulos
  (`interludes`). Só a vinheta leva a marca (logo e morse).
- Teclas: `Ctrl+1` câmera cheia, `Ctrl+2` desenho com a câmera média no canto, `Ctrl+3` motor de
  mídias (slides à mão, sem câmera), `Ctrl+4` vinheta (sozinha, volta para a câmera), `Ctrl+5` desktop (tela
  inteira, sem câmera), `Ctrl+6` pausa.
  Não existe cena OBS de vinheta: ela é o conteúdo da curtain web (ver `script/transitions.md`).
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
- **ator**: um objeto do stage.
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
    { "id": "exemplo", "label": "exemplo", "preset": "meu-preset", "mode": "procedural", "seed": 20261210 }
  ],
  "assets": ["anim:exemplo"]
}
```

Stage tem dois modos:

- `clip`: animação glTF/GLB por keyframes. Fixa e reproduzível.
- `procedural`: motor com seed e parâmetros. Reproduzível se a seed for fixa;
  variável se a lesson pedir seed nova por take.

Objeto 3D entra como GLB/glTF na pasta da lesson. O motor do palco (player, director,
zfight, loop) mora no teach-helper. O conteúdo da lesson mora na instância, em
`instance/teach/lessons/<slug>/`. Vídeo final não entra no git; o `takes.md` aponta
para `~/Videos/Autonomia Tecnológica/<lesson>/`.

A primeira lesson é `aleatoriedade`.

## Animações

Toda animação é conteúdo da lesson, nunca do repositório público. O motor do palco fica em
`tools/desktop/redemoinho-cli/teach/board/anim/`; o preset, as cenas, os GLBs e os helpers de uma
animação ficam em `anim/` dentro da pasta da lesson, na instância, e são servidos sob `/anim/`.
O `lesson.json` declara o stage e lista `anim:<id>` em `assets`. Animação é determinística, usa
seed e aceita `?t=` para congelar frame, com z-fight conferido por frame.

## Artigo

Cada lesson pode ter um `texto.md` ao lado do roteiro (outro nome em `"article"` no `lesson.json`): o
artigo da aula, em prosa. É ele que o `start` abre ao lado do OBS.

## Publicação e impressão

Cada lesson se publica em **markdown e PDF**: `script.md` e `script.pdf` (roteiro, até 2 páginas) e
`texto.md` e `texto.pdf` (artigo, sem limite), com o mesmo visual (sans serif, roxo do
Autonomia). Para impressora preto e branco, as cores são escuras (texto e linhas em roxo escuro,
cinza equivalente de 40% ou menos); fundos claros são só enfeite e as caixas se distinguem pela borda
(contínua para mídias, tracejada para lembretes) e pelo rótulo, nunca só pela cor.

## Antes de imprimir

```sh
redemoinho teach script check
redemoinho teach script open
```

O `check` confere o formato do roteiro (acima). O `open` gera o PDF (chromium) e abre; `print` só gera.

## Roteiro e artigo são opcionais

Uma lesson nasce com `redemoinho teach new "<title>"` e só precisa do `lesson.json`; a descrição nasce vazia e é opcional (a CLI não gera texto).
As regras deste documento (formato do roteiro, 2 páginas) valem **quando existe um `script.md`**;
um vídeo livre não é obrigado a ter roteiro nem artigo.
