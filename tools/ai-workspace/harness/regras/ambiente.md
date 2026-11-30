# Ambiente

Detalhe do que o `HARNESS.md` resume na seção **Ambiente**.

## Repositórios e pastas

- O ambiente de trabalho é composto por **repositórios** (código versionado) e **pastas livres**
  (arquivos que não são repositório, como `Documentos`, `Imagens` e `Vídeos`).
- Cada repositório é um repo de código e é organizado pelo workspace. A sessão roda na ferramenta de
  sessão da pessoa; o `ai-workspace` não abre janela.
- Pasta livre não vira repo, não entra na home e não recebe agente: a pessoa navega e age nos arquivos
  pelo mesmo mecanismo dos arquivos de repo, com outra interface. Ainda não está implementada.

## Sistema

- O alvo é **Arch Linux base**. Manjaro, EndeavourOS e qualquer derivado são compatibilidade: o
  projeto não depende de pacote, caminho ou comportamento que só exista neles.
- Nada específico de derivado entra em código, config, script ou teste; dependência nova é de pacote
  do Arch base.
- Cada projeto e cada fatia declara as dependências de sistema (pacotes Arch) num arquivo legível do
  próprio repo, para a instalação e a validação conferirem sem adivinhar.
- O desktop herda a regra: Sway sobre Arch base, sem exigir pacote de derivado.

## Home e sessões

- A **home** é a sessão principal, cliente do workspace. Pode ler e editar qualquer repositório do
  ambiente; o recomendado é trabalhar em cada pasta individualmente, e a home serve para o que cruza
  repos, configuração e navegação.
- Sessão de repo escreve só no próprio repo e em `/tmp`. Para mexer em outro repo, ela manda mensagem
  ao repo irmão; não edita. O repo irmão recebe o pedido e decide na própria sessão.
- O harness vale na home como em qualquer sessão, e a home pode instalar skills. A cópia instalada do
  `HARNESS.md` é somente leitura; a regra muda no canônico, neste repositório.

## Caminho protegido

- O código do workspace é caminho protegido: sessão de repo, home e repo irmão não escrevem nele; só a
  sessão cujo root é o próprio código do workspace escreve. Leitura é permitida.
- A separação entre repositórios é regra de harness. O repositório não é fronteira de segurança a esse
  nível; a trava em código (política, sandbox, usuário de SO) é feature de segurança e entra em degraus.

## Comando administrativo

- Comando administrativo (root, instalação, alteração de sistema) nunca é executado pela sessão por
  conta própria: ela pede fora do painel do agente, mostra o comando inteiro e espera a autorização
  explícita da pessoa.
- A pessoa autoriza e roda na máquina dela; a sessão espera a autorização antes de qualquer execução
  e não executa por caminho indireto. A saída e o código de saída voltam para a sessão.
- O detalhe da categoria administrativa fica em `permissions.md`; aqui vale o princípio: a decisão
  é da pessoa, nunca da sessão.
