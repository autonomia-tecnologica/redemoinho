# Transições (curtain)

Uma cena OBS `Program`, de baixo para cima: `Tela (DP-2)` (lousa, sempre ligada),
`Câmera` (cena aninhada), `Ink` (cena aninhada com a mesma captura e *color key*
preto, desligada em câmera e desktop) e `Curtain` (fonte de navegador 1920x1080 transparente,
URL `/curtain` definida no start). Só os itens `Câmera` e `Ink` ligam e desligam.

O `th_director.py` (thread única) fecha a curtain, troca por baixo e abre. A última
tecla vence; nada enfileira. Fases: OPEN, CLOSING, CLOSED, OPENING.

## Estado (`/api/state`, `/api/wait`)

Os campos de sempre mais:

- `program`: `{kind: camera|draw|media|vignette|desktop|pause, media}`.
- `mode`: só `draw` ou `media`.
- `curtain`: `{seq, want: closed|open, content: {kind: plain|vignette|pause}, close_ms: 250, open_ms: 350, style: "iris"}`.
  `seq` sobe a cada comando; mudar só o `content` com `want: closed` também sobe (crossfade do título).
- `version`: sobe quando muda algo que o board pinta (mode, media, transition).

## Rotas

- `GET /curtain`, `/curtain.js`, `/curtain.css`, `/curtain-core.js`.
- `GET /api/wait?since=V&seq=S`: long poll de até 20 s; volta quando `version != V` ou `curtain.seq != S`.
- `POST /api/ack`: `{"client":"board","version":V}` ou `{"client":"curtain","seq":S,"state":"closed"|"open"}`.
- `/api/scene`, `/api/media/*`, `/api/mode` só definem o alvo e respondem na hora.

## Sequência

1. Alvo novo com a curtain aberta: `want: closed` com o conteúdo do destino (vinheta: `vignette`; pausa: `pause`; resto: `plain`).
   Espera o ack `closed` (no máximo 250 + 250 ms).
2. Fechada, troca por baixo: Câmera no layout do destino (`full` em câmera e vinheta, `corner`, média no canto inferior
   direito, em desenho, `off` em mídia, desktop e pausa; `Ink` ligada só em desenho, mídia e pausa); board em `draw`
   (câmera, vinheta, desenho, desktop, pausa) ou `media`; a tinta é limpa, exceto ao entrar na pausa ou
   voltar dela para a cena anterior. Espera o ack do board da versão nova (máx. 700 ms) mais
   100 ms, e pelo menos 60 ms opaca. No desktop a lousa sai do monitor capturado
   (workspace `teach-board`) e não há ack a esperar: abre 100 ms depois; as outras cenas, menos a
   pausa, a trazem de volta. Se o alvo mudou nesse tempo, repete a troca sem abrir.
3. Vinheta: fica fechada, toca o morse e arma o prazo (`vignette.seconds`, 4 s); vencido, o alvo vira câmera
   com abertura de 600 ms. Apertar `Ctrl+4` com ela no ar não faz nada.
4. Pausa: fica fechada até a próxima tecla.
5. Demais: `want: open` (350 ms; 600 ms saindo da vinheta para a câmera) e espera o ack `open` (+250 ms).

Sem ack dentro do prazo vale o fallback e a linha do `server.log` marca `FALLBACK`. Uma linha por
transição, com os tempos de fechar, ack do board e abrir.
