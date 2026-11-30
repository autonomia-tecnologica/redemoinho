# Comando administrativo

Detalhe da regra do `HARNESS.md` (seção **Ambiente** e **Permissões e isolamento**). Define a
categoria administrativa e como a sessão lida com ela; não prescreve ferramenta.

## O que é

Comando administrativo é o que muda a máquina fora da caixa da sessão: sistema e configuração global,
instalação e remoção de pacotes, serviços do sistema, contas e grupos, montagens e discos, kernel e
módulos, rede e firewall, relógio e energia. O que só age dentro do repo, de `/tmp` ou da pasta de
trabalho da pessoa não é administrativo.

A classificação é por efeito, não pelo nome do programa: um mesmo efeito pode ser pedido por caminhos
diferentes, e a sessão não escolhe o caminho para escapar da categoria.

## Quem decide

A decisão é da pessoa. A sessão nunca executa comando administrativo por conta própria, nem por
caminho indireto: não embrulha o pedido numa ferramenta de elevação, não pede senha e não monta um
script para furar a espera. Quando o trabalho precisa do comando, a sessão entrega o pedido à pessoa.

## Como pedir

O pedido é feito fora do painel do agente, com o comando inteiro visível. A pessoa lê, autoriza e roda
na máquina dela. A sessão espera a autorização antes de qualquer execução e não trata silêncio como
sim.

A saída e o código de saída voltam para a sessão, para ela continuar o trabalho sem repetir o pedido.

## O freio

O freio determinístico nega a categoria por padrão. A lista concreta de comandos que caem na
categoria é dado de classificação do freio (`security/` e `harness/forcado.yaml`), não regra escrita;
ela pode crescer ou encolher sem reescrever esta página. A regra estável é a categoria, e o `deny`
vale em todo modo de permissão.

## Rastro

Cada pedido deixa rastro do comando, da decisão da pessoa e do resultado, sem segredo e sem despejar
conteúdo sensível. O rastro serve para revisar o que a sessão pediu e o que a pessoa autorizou.
