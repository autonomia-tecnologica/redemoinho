# Harness de animação do teach

Contrato para qualquer LLM (ou pessoa) criar o apoio visual de uma aula do Autonomia Tecnológica
com o motor do repositório. Nada aqui depende de uma ferramenta de IA específica: o que a sessão
decidiu ao animar a aula `claude-code-e-so-um-programa` está escrito como regra, com o motivo, para
que outra sessão chegue ao mesmo resultado. Se uma decisão não estiver aqui, ela não é regra:
pergunte à pessoa e acrescente neste arquivo.

O motor é `tools/desktop/redemoinho-cli/teach/post/anim/engine.js`. Quem anima só escreve
`instance/teach/lessons/<aula>/anim/canvas/scenes.js` e `anim/edicao.json`; não mexe no motor para
resolver uma cena (se faltar uma peça, ela entra no motor, com nome e nesta lista).

## 1. O que entra e o que sai

| Arquivo | Quem escreve | O que é |
|---|---|---|
| `<projeto>.kdenlive` | a pessoa (salvo no Kdenlive) | os cortes e os **guias**: cada comentário é um pedido de apoio visual |
| `~/.cache/teach-helper/subtitles/<aula>.words.json` | `redemoinho teach editar` | palavras do whisper com início e fim, no tempo da gravação |
| `anim/canvas/scenes.js` | a sessão | uma `SCENES['nn-nome']` por pedido |
| `anim/edicao.json` | a sessão | `[{"at": segundo da timeline, "clip": "nn-nome", "backdrop": true}]` |
| `anim/clips/<nome>.webm` | `post/anim/render.py` | VP9 `yuva420p`, 1920x1080, 30 fps, fundo transparente |
| `<saida>.mp4` | `post/render_final.py` | o vídeo final: 1080p60, áudio -14 LUFS |

`at` é o segundo **da timeline do projeto** (vinheta de 4 s incluída), não da gravação. `backdrop: true`
põe a câmera desfocada a 30% sobre o fundo da marca durante o clipe (ilustração); sem `backdrop` a
câmera fica nítida (cartão de texto). Clipes não podem se sobrepor: o render recusa.

## 2. Fluxo, do guia ao vídeo

1. **Ler os guias** do `.kdenlive` (`kdenlive:sequenceproperties.guides`, JSON; `pos` em quadros a 60 fps,
   `pos / 60` é o segundo da timeline). Sempre o arquivo que a pessoa salvou por último.
2. **Entender o trecho.** Para cada guia, `post/anim/beats.py` converte fala em timeline:
   ```sh
   python3 post/anim/beats.py <projeto>.kdenlive <aula>.words.json --at <segundo da timeline em quadros/60>   # só converte
   python3 post/anim/beats.py <projeto>.kdenlive <aula>.words.json --from <rec ini> --to <rec fim> palavra ...
   ```
   A saída é o início da cena na timeline e o deslocamento (em segundos) de cada palavra pedida. Esses
   números vão dentro da cena: `seg(t, <deslocamento>, ...)`.
3. **Conferir os fatos** de todo guia que pede checagem, errata ou pesquisa (seção 8) antes de escrever
   uma linha de cartão.
4. **Escrever a cena** (seções 4 a 7) e rodar os quadros de teste:
   ```sh
   python3 post/anim/render.py <aula>/anim --stills folha.png nn-nome:0.5,3,6 outra:2
   ```
   Abrir a folha e olhar de verdade (texto cortado, sobreposição, elemento fora do tempo). Corrigir e repetir.
5. **Renderizar os clipes:** `python3 post/anim/render.py <aula>/anim` (todos) ou com nomes.
6. **Prévia 480p** e conferir quadros nos pontos das animações:
   `python3 post/render_final.py <projeto>.kdenlive edicao.json <saida>.mp4 --clips clips --preview`
7. **Render final** sem `--preview`, e conferir com `ffprobe` (1920x1080, 60 fps, duração igual à do
   projeto) e `ffmpeg -af ebur128` (-14 LUFS, pico abaixo de -1 dBFS) mais uma folha de quadros.

Dependências: pacote Python `playwright`, `chromium` do sistema, `ffmpeg`, `Pillow`. As fontes são
carregadas do repositório (Quicksand e JetBrains Mono, ambas livres), então o resultado não depende
das fontes da máquina.

## 3. Quando animar (e quando não)

- **Menos é mais.** Só entra animação onde a pessoa pediu (guia) ou onde a fala descreve algo que a
  imagem explica melhor que a voz. Vídeo falado com poucas peças fortes vale mais que cobertura
  contínua. Meta nesta aula: 3 ilustrações, 4 cartões e 1 extra em 16 minutos.
- **Extra por iniciativa:** a sessão pode acrescentar uma cena que a pessoa não marcou quando um
  conceito central não tem imagem. Regra: no máximo uma por tema central, no ponto da fala em que o
  termo é definido, e avisar a pessoa na entrega (ela corta se não gostar). Nesta aula: a cena do
  harness, porque o tema do vídeo é o que é um harness.
- **Gesto sem como cortar:** se a pessoa não quer um trecho e cortar perde a fala, cobre-se com uma
  cena sobre o fundo de interlúdio (ver `docs/tools/teach.md`).
- **Sem enfeite.** Se uma cena funciona sem um elemento, o elemento sai.

## 4. Estilo: plano, da marca, sem "cara de IA"

A pessoa pediu para a animação **não ter cara de ferramenta de IA** (roxo neon, brilho, degradê, pílulas
com sombra). Por isso o estilo das aulas novas é o **plano** (`style: 'flat'` na cena):

- **Cores:** só os tokens `B` do motor: fundo `#1a1a1a` (a câmera/fundo da marca já é essa cor), cartão
  `#242424`, elevado `#2e2e2e`, traço `#3f3f46`, texto `#ffffff`, apoio `#a1a1aa`, **violeta da marca
  `#7c3aed`** como única cor de destaque, lilás `#c4b5fd` para realce suave. Verde (`ok`) só para "resposta
  que volta" e LED de servidor; âmbar e vermelho só quando o assunto é alerta.
- **Proibido:** `shadowBlur`/`glow`, `createLinearGradient`/`createRadialGradient`, pílula neon, partículas
  decorativas, câmera tremendo, zoom da cena inteira. (O estilo antigo, de Segurança, continua no motor
  só para os clipes já feitos; não usar em aula nova.)
- **Formas:** retângulo de canto arredondado com traço de 2–3 px, linha fina, círculo simples, setas
  com ponta. Nada de sombra; profundidade vem de sobreposição e de cor, não de efeito.
- **Tipografia:** Quicksand (`font(size, peso)`/`text`) para tudo; **JetBrains Mono** (`mono(size)`) só para
  código, URL e variável de ambiente. Tamanhos mínimos em 1080p: texto de leitura 34 px, rótulo 26–30 px,
  nota/fonte 22–24 px, título da cena 52 px. Abaixo de 22 px ninguém lê no celular.
- **Texto:** frase curta, em português, sem ponto de exclamação, sem gíria da pessoa, sem endereçar quem
  fala ("como você disse" nunca vai para a tela). O nome é "Claude Code" (o whisper escreve "Cloud").
- **Cabeça da cena:** `cabeca(t, 'CHAMADA', 'Título')` no canto superior esquerdo (barra violeta, chamada em
  caixa-alta, título). A chamada é o tema (ex.: HARNESS); o título é a ideia em uma linha.
- **Legenda:** `legenda(t, ini, fim, 'frase')` embaixo, só para reforçar o que a fala acabou de dizer; no
  máximo uma por vez, e some com a fala.
- **Disposição:** margem de 110–150 px; uma ideia por cena; o olho entra pela esquerda e sai pela direita
  (causa à esquerda, efeito à direita).

## 5. Movimento

- **Tudo é função pura de `t`** (segundos desde o começo da cena). Nada de `Math.random`, `Date`, relógio:
  o `render.py` recusa. Variação vem de `rnd(semente)` ou de `Math.sin(t * k)`.
- **Um relógio só:** `seg(t, inicio, duracao, curva)` devolve o progresso (0..1) já com curva.
  `stag(t, i, inicio, passo, duracao, curva)` para listas (o i-ésimo entra `passo` s depois do anterior).
  `vive(t, a, b, fade)` é 1 enquanto a fala está ativa (legendas). `typed(texto, u)` escreve o texto.
- **Curvas (`E`):** entrada de objeto `E.out5` (rápida e assenta); entrada com leve estouro `E.spring`
  (objeto que "cai" ou "assenta": rack na viga, caixa que surge); saída `E.io`; só `E.lin` para fade de
  texto. Sem curva linear em movimento de objeto.
- **Durações:** entrada de elemento 0,5–0,8 s; fade de texto 0,3–0,4 s; saída 0,4–0,6 s; escalonamento de
  lista 0,12–0,3 s por item. Nada abaixo de 0,25 s (parece erro) nem acima de 1,2 s (parece lento).
- **Uma coisa se move por vez** quando a explicação depende dela; o resto fica parado. Loop contínuo
  (pacote de dados indo e voltando) só depois que a estrutura já apareceu, e com período de 2–5 s.
- **Entrada e saída da cena:** o motor faz fade de 0,35 s na entrada e 0,45 s na saída (`style: 'flat'`).
  A cena não precisa desenhar a própria saída.
- **A metáfora move o sentido:** o peso da infraestrutura é a **viga que verga** com os racks em cima e
  **sobe de volta** quando eles vão para a nuvem; não um ícone parado. Pergunte "o que se move prova a
  ideia?" antes de animar.

## 6. Sincronia com a fala

- As batidas seguem as **palavras** do whisper, não a contagem de tempo: um elemento aparece quando a
  palavra que o nomeia é dita (`beats.py` dá o deslocamento). Chegar 0,2–0,4 s **antes** da palavra, nunca depois.
- **Onde a cena começa:** no guia, quando o visual nasce junto com a fala. Se a fala só chega ao que
  será mostrado bem depois do guia, a cena começa **na fala** e o guia fica como está. Nesta aula, o
  guia da DeepSeek (530 s) pedia "claude code apontando para a deepseek", mas o "apontei" é dito 25 s
  depois, entre uma digressão sobre o plano pago; a cena começa em 555,5 s. A decisão é avisada na entrega.
- **Duração:** do começo ao fim do trecho falado que a cena explica, mais 0,5 s de respiro; nunca além
  do que a fala sustenta (ilustração que fica parada sobra). Cartões: 9 s (11 s com muita leitura).
- Tempo **cortado** na edição some da timeline; por isso o mapeamento é sempre fala → timeline, não
  gravação → timeline direto.

## 7. Fundo, câmera e área segura

- `backdrop: true`: a câmera sai de foco (desfocada, dessaturada, 30%) sobre `assets/interlude-at-dark.png`
  (`#1a1a1a` com o símbolo AT grande no canto inferior direito), com fade de 0,6 s. Usar em **ilustração**.
- **Área do símbolo:** a metade inferior direita (a partir de x ≈ 1380, y ≈ 480 em 1920x1080) tem o
  símbolo. Elemento opaco (caixa com `fill`) pode cobri-lo; **texto solto não**: rótulo pequeno vai à
  esquerda ou dentro de uma caixa. (Nota "ilustrativo" ficou ilegível ali e foi para a esquerda.)
- **Cartão de texto:** sem `backdrop`; a câmera continua nítida e a pessoa continua falando. O cartão fica no
  canto inferior esquerdo, não cobre o rosto (a pessoa fica no centro).

## 8. Cartões: checagem de fatos, errata, dados

Texto na tela é afirmação pública. Regras:

1. **Conferir na fonte antes de escrever.** Buscar a fonte primária (documentação oficial, relatório da
   consultoria, página da pesquisa), **abrir a página** e ler o número; resumo de buscador não vale. Registrar
   o que foi verificado e o que não foi.
2. **Só entra o que foi confirmado, com escopo honesto.** Dado global não vira dado do Brasil; pesquisa de
   desenvolvedores não vira pesquisa da população; "cerca de metade" não vira "a maioria".
3. **Fonte na tela**, em uma linha pequena no fim do cartão (órgão, mês/ano, escopo).
4. **Correção de um dito da pessoa** se chama **Checagem de fatos** (fato) ou **Errata** (lapso de fala).
   Nunca humilha: afirma o certo. Tem no máximo 2 linhas + fonte.
5. **Se não achou a fonte**, não inventa: o cartão mostra só o que se confirmou e a entrega diz o que faltou.
6. Citação só entre aspas depois de conferida; número só com a fonte do número.

Fatos conferidos nesta aula (para refazer ou atualizar):

| Cartão | Texto | Fonte aberta |
|---|---|---|
| Nuvem | AWS, Microsoft e Google somam 65% do mercado **global** de nuvem; existem nuvens brasileiras (Locaweb) | Canalys, 2º tri/2025, via Convergência Digital (16/09/2025). **Fatia no Brasil não encontrada** |
| 1943 | Neurônio artificial de McCulloch e Pitts, 1943; perceptron que aprende, fim dos anos 1950 (Rosenblatt) | histórias de redes neurais (várias); a data do perceptron varia (1957, 1958, 1962), por isso "fim dos anos 1950" |
| Errata | Com a máquina desligada nada roda; a pergunta é por que o Claude Code precisa de internet | a própria fala (sem dado externo) |
| Pesquisa | Cerca de metade dos adultos dos EUA não usa chatbots; 90% dos desenvolvedores profissionais usam agentes de código toda semana no trabalho | Pew Research, 17/06/2026; JetBrains, mai–jul/2026. **Não existe pesquisa da população geral sobre agentes**: os dois dados medem públicos diferentes |
| DeepSeek | `ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic`, chave em `ANTHROPIC_AUTH_TOKEN` | documentação oficial da DeepSeek (Anthropic API e Claude Code). Nome de modelo muda entre versões: não aparece na tela |

Ilustração com dados inventados é proibida. Quando a cena precisa de proporção sem dado real (preço por
região na Steam), usa barras **sem valor numérico** e a nota "ilustrativo: sem valores reais".

## 9. API do motor (`engine.js`)

Constantes: `W`, `H` (1920, 1080), `B` (cores da marca) e `E` (curvas). Os tamanhos de texto estão na seção 4.

| Função | Para quê |
|---|---|
| `seg(t, a, d, curva)` | progresso 0..1 com curva (o relógio da cena) |
| `stag(t, i, a, passo, d, curva)` | item i de uma lista, em escalonado |
| `vive(t, a, b, fade)` | 1 enquanto a fala está ativa |
| `typed(s, u)` | texto que se escreve |
| `wrap(s, maxW, size, peso)` | quebra de linha por largura |
| `text(s, x, y, size, cor, peso, alinhamento)` / `font` / `mono(size)` | texto |
| `plate(x, y, w, h, {fill, stroke, r, lw})` | caixa plana |
| `arrow(x1, y1, x2, y2, u, cor, lw, ponta)` | seta que cresce |
| `pacote(x1, y1, x2, y2, u, cor, tam)` | pacote que anda entre dois pontos |
| `nuvem(cx, cy, escala, fill, stroke, lw)` | nuvem (silhueta única) |
| `rack(x, y, w, h, t, semente, cor)` | servidor com LEDs que piscam |
| `terminal(x, y, w, h, titulo)` | janela de terminal |
| `cabeca(t, chamada, titulo)` / `legenda(t, ini, fim, frase)` | cabeça e legenda da cena |
| `cartao(...)` | via `SCENES[...] = { style: 'flat', dur, card: [chamada, [linhas], fonte] }` |
| `withA(a, fn)`, `at(x, y, escala, fn)`, `dot`, `ring`, `line`, `rr` | utilitários de desenho |

Uma cena é `SCENES['nn-nome'] = { style: 'flat', dur: <segundos>, draw(t) { ... } }` ou, para cartão,
`{ style: 'flat', dur, card: [...] }`. Nome com número de ordem (`01-...`) para os clipes ordenarem na pasta.

Peças que faltavam e foram **acrescentadas ao motor** nesta aula (por isso existem): curvas `E`, `seg`,
`stag`, `vive`, `typed`, `wrap`, `plate`, `arrow`, `pacote`, `nuvem`, `rack`, `terminal`, `cabeca`,
`legenda`, `cartao`, a fonte mono e o modo `style: 'flat'`. Ainda **não existem** e entram quando uma aula
precisar: gráfico de linha/barras com eixo, mapa, relógio/contagem regressiva, transição entre duas cenas,
destaque (spotlight) sobre trecho de código, ícones (hoje as peças são formas geométricas).

## 10. Checklist antes de entregar

- [ ] Todo guia atendido ou a razão de não atender dita na entrega; extras avisados.
- [ ] Cada fato de cartão conferido **abrindo a fonte**; o que não foi achado, dito.
- [ ] Nenhum `shadowBlur`, gradiente, pílula, valor numérico inventado, endereçamento à pessoa.
- [ ] Texto ≥ 22 px, legível sobre o fundo; nada de texto solto sobre o símbolo AT.
- [ ] `render.py --stills` olhado; nada cortado, sobreposto ou fora da fala.
- [ ] Cena determinística (o render recusa `Math.random` e relógio).
- [ ] Clipes não se sobrepõem em `edicao.json`; `at` em segundos **da timeline**.
- [ ] Prévia 480p conferida em quadros; final com `ffprobe` e LUFS conferidos.
- [ ] `python3 -m pytest tests/tools/desktop/redemoinho-cli/teach` verde (a falha antiga do roteiro de
      `aleatoriedade` é alheia).

## 11. Armadilhas já encontradas

- O projeto salvo pelo Kdenlive escreve `in`/`out` como relógio (`00:00:03.983`); o gerado pelo `editar`,
  como quadros. `render_final.clock_frames` aceita os dois.
- A linha de baixo da viga ficava sobre o rótulo do rack: rótulo vai **acima** do objeto.
- Objeto que "cai" aparecia no topo antes da hora: entrada tem fade próprio além do movimento.
- Cartão com texto de 80 caracteres deixava palavra sozinha na última linha: encurtar o texto antes de
  alargar o cartão; largura do texto 1240 px.
- `wrap` mede com a fonte atual: chamar depois de fixar `font(size, peso)`.
- O guia de uma cena pode estar muito antes da fala que ela ilustra (seção 6).
- Em `--preview` (480p30) os limites de quadro precisam ser pares; o `render_final` já arredonda.
