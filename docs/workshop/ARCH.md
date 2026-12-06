# ARCH.md: workshop

Ficha da camada Oficina, que é só documentação: mora em `docs/workshop/` e não tem pasta de topo.
O contrato do repo (camadas, direção de dependência, decisões do arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe do kit.

## Responsabilidade

- Catálogo do kit recomendado por atividade: especificação mínima, motivo e o que evitar.
- Um arquivo por atividade (`soldering.md` e o que vier), indexado em `docs/workshop/workshop.md`.
- Recomendação técnica, não inventário: a página diz o que comprar e por quê.

## Nível

- Público: hobbista que quer resultado confiável, não bancada profissional.
- Regra de corte: entra o item mais barato que não frustra. O que falha, mente na spec ou quebra no
  uso de bancada sai da lista; o degrau profissional só entra quando a vida útil paga a diferença
  (estação, multímetro), nunca por padrão.
- Cada página declara **piso** (abaixo disso frustra) e **teto** (acima disso não muda o resultado).

## Quantidade

- Três classes: **estoque permanente** (repõe ao acabar: jumper, header, passivo comum, estanho),
  **ferramenta** (compra uma vez: estação, multímetro, breadboard) e **sob demanda** (só quando o
  projeto pede: sensor, módulo, CI, placa).
- A página declara a quantidade do estoque permanente; ferramenta e sob demanda não têm estoque.

## Proibido

- Guardar inventário, nota fiscal, número de série, preço pago ou loja; isso fica em `~/Documents/Biblioteca`, fora do repo.
- Virar tutorial genérico ou cópia de manual: o escopo é a decisão de compra.
- Depender de marca ou modelo; o contrato é a especificação e o modelo é exemplo.
- Guardar segredo ou dado do usuário.

## Donos de efeito

| efeito | como se pede |
|---|---|
| recomendação de ferramenta ou insumo | o arquivo da atividade (`docs/workshop/<atividade>.md`): spec, motivo, evite e faixa de referência |
| inventário, compra, garantia e série | `~/Documents/Biblioteca` (antes `~/Biblioteca`), fora do repo; decisão do arquiteto |
| texto ao usuário | `docs/workshop/workshop.md` e a página da atividade |

## Caminhos-chave

| caminho | o que é |
|---|---|
| `docs/workshop/<atividade>.md` | kit de uma atividade |
| `docs/workshop/workshop.md` | índice das atividades |

## Manutenção

- Atividade nova entra com o mesmo formato: spec, motivo, evite e faixa de referência.
- Recomendação que muda é reescrita no lugar, sem histórico; a data do item registra a revisão.
