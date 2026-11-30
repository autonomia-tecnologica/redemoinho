# Agentes

Detalhe do que o `HARNESS.md` resume na seção **Agentes**. O modo de execução (uma fatia, tudo que
está refinado, worktree) fica em `dispatch.md`; a mecânica do backlog, em `backlog.md`.

## Papéis

- **Refinar** é trabalho de modelo forte, em conversa com a pessoa.
- **Implementar** fatia refinada é trabalho de um subagente de implementação. Ele lê só o item e os
  caminhos de `Caminhos`, faz só o que o item pede, roda a `Validação` e devolve curto: arquivos
  mudados, números reais, dúvidas. Não commita e não fecha a fatia. Se o item for ambíguo, para e
  devolve a pergunta.
- Ao despachar, a descrição da chamada do subagente é `implementador-<id>`, com o id do item (ex.:
  `implementador-61`), para distinguir os workers.
- **Fechar** é da sessão que despachou: confere a validação, tira o item do `a lista de pendencias` e commita.
- Revisão profunda só quando a pessoa pedir, nunca por fatia.

## Comunicação entre sessões

- Uma sessão pode mandar mensagem a outra: a um repo irmão, para pedir informação, análise ou uma
  edição; ou à home, para uma operação do ambiente (criar pasta de repo, atualizar os repos).
- **Repo não edita repo irmão.** Quem edita é a sessão do repo irmão, na própria caixa.
- **Toda comunicação é autorizada pela pessoa no agente que recebe**, inclusive conversa; nada é lido,
  incorporado ou executado sem essa autorização. A home só executa depois da autorização dela.
- A comunicação usa a função padrão da ferramenta de sessão (mensagens e ferramentas nativas), coberta
  pelo harness; não há comando próprio.
- A home não executa pedido de repo; repo não executa pedido da home; cada um só executa o que a
  pessoa aprovou na própria sessão.

## Custo

- Ao fechar uma fatia, se o custo estiver disponível, registrar no corpo do commit os tokens gastos e
  se houve retrabalho.
