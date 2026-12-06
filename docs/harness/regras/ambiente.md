# Ambiente

Detalhe do que o `HARNESS.md` resume na seção **Ambiente**.

## Repositórios e pastas

- O ambiente de trabalho é composto por **repositórios** (código versionado) e **pastas livres**
  (arquivos que não são repositório, como `Documentos`, `Imagens` e `Vídeos`).
- Cada repositório é um repo de código e é organizado pelo workspace. A sessão roda na ferramenta de
  sessão da pessoa; a CLI `redemoinho` não abre janela.
- Pasta livre não vira repo e não recebe agente: a pessoa navega e age nos arquivos pelo mesmo
  mecanismo dos arquivos de repo, com outra interface. Ainda não está implementada.

## Sistema

- O alvo é **Arch Linux base**. Manjaro, EndeavourOS e qualquer derivado são compatibilidade: o
  projeto não depende de pacote, caminho ou comportamento que só exista neles.
- Nada específico de derivado entra em código, config, script ou teste; dependência nova é de pacote
  do Arch base.
- Cada projeto e cada fatia declara as dependências de sistema (pacotes Arch) num arquivo legível do
  próprio repo, para a instalação e a validação conferirem sem adivinhar.
- O desktop herda a regra: Sway sobre Arch base, sem exigir pacote de derivado.

## Sessões

- A sessão é relativa a um repo e não acessa nada fora dele, salvo leitura das pastas XDG da pessoa
  (Documents, Media e afins). Dentro do repo lê e escreve qualquer arquivo; o que for crítico (config da
  máquina, settings, hooks, segredos) ela pergunta antes.
- O harness vale em qualquer sessão. A cópia instalada do `HARNESS.md` é somente leitura; a regra muda
  no canônico, neste repositório.

## Documentos

- `~/Documentos` é o dado e o conhecimento da pessoa, sincronizado (Syncthing) e versionado à parte
  do repo. A base de conhecimento é `~/Documentos/Biblioteca`: o `README.md` é o mapa dos assuntos,
  lido por demanda (lista, `grep`, abre só o que responde). Não é pasta de projeto e não recebe
  agente.
- Arquivo geral que não tem relação direta com o projeto (nota, imagem, dado) vai para lá, na
  pasta do assunto (o `README.md` da pasta diz o assunto). Em dúvida, a sessão pergunta.
- A regra vale só para o que a pessoa pediu para salvar; a sessão não move nem organiza os Documentos
  por conta própria.

## Caminho protegido

- O código do workspace é caminho protegido: nenhuma sessão escreve nele, exceto a sessão cujo root é
  o próprio código do workspace. Leitura é permitida.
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
