# Calibração dos níveis

Esta página explica como decidir em que nível uma linha fica. É um critério prático, calibrado com o
idealizador em conversa, sem base teórica citada; a leitura de referências sobre o assunto ainda
está por fazer, e ela pode mudar o critério depois.

## Os quatro destinos

1. **Princípio raiz**: um princípio. Vale para o projeto inteiro, sem citar arquivo, ferramenta,
   comando ou número, e continua valendo se amanhã não existir IA.
2. **Regra geral**: mais explícita que o princípio, sem dizer com o quê. Vale para qualquer
   ferramenta ou serviço, sem nomes.
3. **Lei**: define a coisa específica. É uma escolha concreta que poderia ter sido outra, e aqui se
   citam nomes.
4. **Não é decisão**: é como foi feito. Vai para o código, o teste ou a documentação, e sai do estado
   ativo para `archive/` com o motivo e o destino. Se for plano futuro, vai para o backlog.

A orientação de IA tem os mesmos níveis, mas mora à parte, em `harness.jsonl`, e pode ser apagada
sem o projeto mudar. Cada linha precisa sair logicamente da de cima: pai errado é erro grave. Uma
ideia por linha; frase composta de duas ideias vira duas linhas.

## Perguntas de desempate

- Se eu reescrevesse essa parte do zero, ia querer que isso continuasse valendo? Se não, não é
  decisão.
- Diz o que nunca fazer, ou o porquê, coisa que o código não mostra? Se só descreve o que o código
  já faz, não é decisão.

## Exemplos julgados

**Segredos**, o bloco que o idealizador disse que "realmente fez sentido":

| nível | linha |
|---|---|
| princípio raiz | Na dúvida, recusa. |
| regra geral | Segredo nunca aparece em claro: nem no chat, nem em argumento de comando, nem em arquivo. |
| lei | Os segredos ficam num cofre cifrado na instância, aberto por chave que mora fora do repo. |
| não é decisão | O pre-commit roda o gitleaks e bloqueia se a ferramenta faltar. |

**Ações**: "Antes de qualquer ação com efeito, a pessoa vê o que muda, o risco e como voltar, e aceita
ou recusa" é princípio raiz, porque vale para a IA e para as ferramentas. "Exceção a um freio precisa
ser aprovada pela pessoa" fica perto dela; não há diferença de nível a fingir entre as duas. Abaixo,
a lei de IA "a sessão de IA não roda root: pede, mostra o comando inteiro e espera" faz sentido.

**Identidade**: "A identidade vem da credencial, nunca do que quem pede diz de si" é regra geral, e
"Cada aparelho e máquina tem certificado próprio" é lei. O endpoint da API e o nome do certificado
não são decisão.

**Rede**: "Todo serviço é privado por padrão; público é exceção declarada com motivo" (regra geral) >
"Os serviços só pela VPN; públicos, só o login e o necessário para conectar" (lei) > "o DNS aponta para
os IPs da VPN" (não é decisão).

**SVG**: a lista de tags proibidas é código do validador, não decisão.

**Encaixe errado**: "A IA nunca roda sudo nem root. Quem decide quando rodar é a pessoa." junta duas
ideias que não saem uma da outra. Vira uma regra geral ("Usar privilégio de administrador é decisão
da pessoa.") e uma lei de IA abaixo dela.

## Comparar em blocos

Pôr lado a lado um princípio, as regras gerais e as leis abaixo dele é um exercício de calibração,
que acontece em conversa numa sessão com LLM para acertar o nível e o pai de cada linha. Não é um
recurso da ferramenta: `redemoinho decisions review` aprova uma linha de cada vez.
