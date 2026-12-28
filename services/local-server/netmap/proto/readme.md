# Protótipo do mapa isométrico

Prova isolada da projeção e do clique do dashboard de rede descrito em
[`docs/network/isometric.md`](../../../../docs/network/isometric.md). Não é servido por rota, não lê a
rede e não mexe no app Java: gera um HTML estático com SVG inline a partir de uma fixture, sem
JavaScript e sem acesso externo.

## Rodar

```sh
python3 services/local-server/netmap/proto/iso_proto.py          # grava out/isometric.html
python3 -m pytest -q tests/services/local-server/netmap/test_iso_proto.py
```

O `out/isometric.html` é o artefato de demonstração: tem o mapa e, ao tocar um nó, o painel de
detalhe (link + `:target`, sem script). O teste headless confere a matriz, a ordem, a cor e o
hit-test; não abre navegador.

## Arquivos

| caminho | o que é |
|---|---|
| `iso_model.py` | projeção dimétrica 2:1, modelo de nó/aresta e máquina de estado de referência |
| `iso_proto.py` | geometria de tela, hit-test, render SVG/HTML e fixture |
| `out/isometric.html` | demonstração gerada; regenere com o comando acima |
| `../../../../tests/services/local-server/netmap/test_iso_proto.py` | teste headless da projeção, ordem, cor e clique |

## O que ele prova e o que não prova

Prova: a conversão mundo → tela, a inversa no chão, a ordem do longe para o perto, a cor derivada do
estado (tokens de `brand/tokens.json`), a máquina de `expected` + leitura → `state`, o painel de
detalhe e o acerto do clique. As famílias de desenho (`shape`) e o vocabulário de `layer` e
`transport` das arestas vêm de [`docs/network/model.md`](../../../../docs/network/model.md); a
conversão de `role` para `shape` é da API, não deste protótipo.

Não prova: a topologia real (é fixture), a API do Redemoinho (o contrato é alvo, não implementação) e o
desenho final em Canvas, que é validado no aparelho.

A projeção é `sx = ox + (X − Y)·TW/2` e `sy = oy − (X + Y)·TH/2 − Z·ZH`, com `TH = ZH = TW/2`.
