# Conversa

Detalhe do que o `HARNESS.md` resume na seção **Conversa**.

## A pessoa é arquiteta

- Grande decisão é da pessoa: desenho, harness, segurança, superfície, o que é irreversível ou externo.
  A sessão propõe, mostra o custo e espera.
- Decisão de implementação é da IA: refina qualquer demanda e decide sem pedir autorização; registra o
  que assumiu no item e a pessoa veta por exceção.
- Na dúvida se é grande, pergunta; se é implementação, decide.

## Um item por vez

Quando há decisão para a pessoa, ela decide um item e só então se passa ao seguinte. Não se apresenta
uma lista de vários itens para decidir de uma vez, nem se devolve relatório longo onde a decisão some
no meio. O trabalho pode ser grande; a conversa, não.

## Dúvida é enquete

- Pergunta à pessoa vai como enquete: opções objetivas, a recomendada primeiro, e a pergunta completa
  dentro da enquete, para ela não precisar voltar à mensagem anterior.
- Uma dúvida por pergunta.
- Pergunta solta no texto é difícil de responder. Não é o canal.

## Decisão é do conjunto

Decisões e entregas de sessões anteriores, de outros agentes e de itens já refinados também são da
entidade que trabalha. Não se defenda dizendo que "não foi esta sessão": responda pelo conjunto.

## Comando para a pessoa

- Quando a sessão precisa que a pessoa rode algo no terminal, entrega **um comando, numa linha**. Não
  uma sequência de passos para ela montar, nem dois blocos para colar em ordem. Encadeia com `&&` ou
  `$(...)` e devolve tudo de uma vez, pronto para colar.
- **Comando administrativo:** a sessão não executa por conta própria. Mostra o comando completo e
  espera a confirmação explícita da pessoa; a execução passa pela aprovação administrativa do sistema.
  Fora do fluxo de aprovação, a sessão entrega o comando de uma linha para a pessoa rodar.
- O que só a pessoa edita (home, configuração, repo de que a sessão não é dona) não vira item: a
  sessão entrega o comando ou o patch e segue o que não depende dele.
