# Transições (curtain)

Uma cena OBS `Program`, de baixo para cima: `Tela (DP-2)` (lousa, sempre ligada),
`Câmera` (cena aninhada), `Ink` (cena aninhada com a mesma captura e *color key*
preto, desligada em câmera e desktop) e `Curtain` (fonte de navegador 1920x1080 transparente,
URL `/curtain` definida no start). Só os itens `Câmera` e `Ink` ligam e desligam.

## Uma tabela de cena

Cada cena declara todos os seus efeitos em `teach/scene.py`:

| cena | câmera | tinta | lousa | content da curtain | janela | espera o board |
|---|---|---|---|---|---|---|
| `camera` | cheia | não | desenho | `plain` | lousa volta | sim |
| `draw` | canto | sim | desenho | `plain` | lousa volta | sim |
| `media` | fora | sim | mídia | `plain` | lousa volta | sim |
| `vignette` | cheia | não | desenho | `vignette` | lousa volta | sim |
| `desktop` | desktop | não | desenho | `plain` | lousa sai | não |
| `pause` | fora | sim | desenho | `pause` | nada muda | sim |

O director não escolhe efeito por conta própria: ele lê a tabela. Cena nova entra na tabela,
não num `if` espalhado.

## O evento de transição

`teach/director.py` (thread única) fecha a curtain, troca por baixo e abre. A última
tecla vence; nada enfileira. Fases: OPEN, CLOSING, CLOSED, OPENING.

O board recebe o estado com `version` (o que pintar) e `transition` (o contador que limpa a
tinta). A fila do board é "o mais novo vence": se duas teclas chegam enquanto ele pinta, ele
pula a do meio em vez de atrasar. Toda pintura tem prazo; pintura que estoura não confirma.

## Estado (`/api/state`, `/api/wait`)

Os campos de sempre mais:

- `program`: `{kind: camera|draw|media|vignette|desktop|pause, media}`.
- `scene`: o descriptor da tabela para `program.kind` (camera, ink, board, content, window,
  waits_board). O board não recalcula a cena.
- `mode`: só `draw` ou `media`; `drawing`: a barra de ferramentas pertence ao desenho.
- `version`: sobe quando muda algo que o board pinta (mode, media, transition).
- `transition`: sobe a cada transição que limpa a tinta; a pausa não é transição.
- `recover`: sobe quando o board precisa recarregar a página; o board recarrega ao ver o
  token novo.
- `board_age_ms`: tempo desde o último ack do board, ou `null` se ele nunca falou.
- `curtain`: `{seq, want: closed|open, content: {kind: plain|vignette|pause}, close_ms: 250, open_ms: 350, style: "iris"}`.
  `seq` sobe a cada comando; mudar só o `content` com `want: closed` também sobe.

## Rotas

- `GET /curtain`, `/curtain.js`, `/curtain.css`, `/curtain-core.js`.
- `GET /queue.js`: a fila do board.
- `GET /api/wait?since=V&seq=S`: long poll de até 20 s; volta quando `version != V` ou `curtain.seq != S`.
- `POST /api/ack`: `{"client":"board","version":V}` ou `{"client":"curtain","seq":S,"state":"closed"|"open"}`.
- `/api/scene`, `/api/media/*`, `/api/mode` só definem o alvo e respondem na hora.

## Sequência

1. Alvo novo com a curtain aberta: `want: closed` com o conteúdo do destino (vinheta: `vignette`; pausa: `pause`; resto: `plain`).
   Espera o ack `closed` (no máximo 250 + 250 ms).
2. Fechada, troca por baixo: câmera no layout da tabela, tinta conforme a tabela, board em `draw`
   ou `media`, janela conforme a tabela e a tinta limpa, exceto ao entrar na pausa ou voltar dela
   para a cena anterior. Espera o ack do board da versão nova (máx. 700 ms) mais 100 ms, e pelo
   menos 60 ms opaca. No desktop a lousa sai do monitor capturado (workspace `teach-board`) e não há
   ack a esperar: abre 100 ms depois. Se o alvo mudou nesse tempo, repete a troca sem abrir.
3. Vinheta: fica fechada, toca o morse e arma o prazo (`vignette.seconds`, 4 s); vencido, o alvo vira câmera
   com abertura de 600 ms. Apertar `Ctrl+4` com ela no ar não faz nada.
4. Pausa: fica fechada até a próxima tecla.
5. Demais: `want: open` (350 ms; 600 ms saindo da vinheta para a câmera) e espera o ack `open` (+250 ms).

## Falha do board

Travar não é aceitável e abrir com conteúdo velho também não. Se o ack do board não chega em
700 ms:

1. o director sobe `recover`; o board recarrega a página e recebe o estado de novo;
2. depois de mais 2 s sem ack, a cena segura é `camera` (não depende do board): a curtain abre
   nela, a aula continua e a linha do log marca `board offline`;
3. a próxima tecla volta a tentar o board normalmente.

O ack atrasado de uma versão antiga não abre a curtain; só a versão pedida conta. Apertar a
mesma tecla de novo, quando o board ficou para trás, força a recuperação.

## Logs

`~/.cache/teach-helper/server.log` (transições, recuperação, OBS), `obs.log` (câmera e captura),
`board.log` (Chromium) e `article.log` (artigo). Cada linha do servidor tem data e hora.
`redemoinho teach doctor` confere a cena e, com o OBS aberto, se a câmera está entregando quadros.
