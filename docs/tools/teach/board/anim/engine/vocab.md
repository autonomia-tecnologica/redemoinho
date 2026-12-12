# Contrato de receitas (v1) — para o LLM

Você descreve a **intenção** em JSON. A engine garante layout, empilhamento, loop e reset.
Valide com `validate(recipe)` (`core/validate.js`); o que não estiver aqui é rejeitado.

## Vocabulário fechado

| campo | valores |
|---|---|
| actors.*.kind | `deck` |
| formation | `home`, `packets`, `scatter`, `fan`, `row`, `grid`, `spread` |
| beat.do | `deal`, `swirl`, `gather`, `cut`, `riffle`, `settle`, `wait` |
| stagger | `none`, `random`, `rank` (padrão `none`) |
| ease | `linear`, `in`, `out`, `inOut` (padrão `inOut`) |
| camera.shot | `table-top`, `table-34`, `hand-side`, `deck-close` |
| camera.drift | `on`, `off` |
| loop | `perfect`, `continue` |

## Faixas

- `count` 1..104; `dur` 0.3..10 (segundos); `clusters` 3..9 (só em `scatter`); `passes` 1..8 (só em `swirl`).
- **soma das `dur` dos beats == `cycle`** (tolerância 1e-6), senão erro.

## Regras dos beats

- `deal` e `gather` exigem `to`. `to` é um nome (`"home"`) ou `{"formation":"scatter","clusters":7}`.
- `gather` só vai para `home`. `swirl`, `cut`, `riffle`, `settle`, `wait` não aceitam `to`.
- `loop: "perfect"`: o ciclo deve terminar em home (último beat útil é `gather`→home ou `settle`). Se não terminar, o validador anexa um `settle` de 0.3 s, soma ao `cycle` e devolve um aviso.
- `loop: "continue"`: a ordem do ciclo k deriva do fim do ciclo k-1 (a engine cuida).

## Exemplo

```json
{"v":1,"stage":"table","seed":20261211,"cycle":12,
 "actors":{"deck":{"kind":"deck","count":52,"tones":["lavender","purple"],"split":26}},
 "home":{"formation":"home","anchor":[0.6,-0.4],"rotY":0.4},
 "loop":"perfect",
 "beats":[
  {"do":"deal","to":{"formation":"scatter","clusters":7},"dur":3.5,"stagger":"random"},
  {"do":"swirl","passes":3,"dur":4.0},
  {"do":"gather","to":"home","dur":3.0,"stagger":"rank"},
  {"do":"wait","dur":1.5}],
 "camera":{"shot":"table-34","drift":"off"}}
```

## Pode

- Escolher formações, ordem e duração dos beats, stagger, ease, tons (`tones`), `split`, `seed`.
- Posicionar o baralho em casa com `home.anchor` `[x,y]` relativo à mesa e `home.rotY`.
- Escolher a câmera **só** por `shot` nomeado.

## NÃO pode

- Coordenadas de carta/câmera (`x`, `y`, `z`, `pos`, `lookAt`...) — campo desconhecido é erro.
- Alturas, z-order, empilhamento: a engine resolve.
- Fade/opacidade/escala: não existem no vocabulário.
- Nomes novos de formação, ação, ease, shot ou stagger.
- Ciclo que não fecha: loop e reset são da engine.

## Saída do validador

`{ok, errors:[{path,msg}], warnings:[{path,msg}], recipe}` — `path` aponta o campo (ex.: `beats[1].dur`); `recipe` vem normalizada (padrões preenchidos, `to` em forma de objeto) ou `null` se houver erro. Corrija pelos `msg` e revalide.
