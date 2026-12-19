# Arquitetura

Entrada do repositório: leia antes de mexer. Resume a arquitetura e a segurança em bullets curtos. O
detalhe fica em `docs/architecture.md` e as regras canônicas em `decisions/data/*.jsonl`. Este
arquivo não é fonte de regra; é o resumo do que importa e o índice do resto.

## O que é

- Uma rede inteira em uma pasta: máquinas, serviços, apps, tema, regras e segurança declarados aqui.
- A máquina é só o recipiente; o Ansible aplica e a CLI `redemoinho` gerencia.
- O que a pessoa mudar à mão pode se perder na próxima aplicação, e isso é esperado.
- A definição é versionada; o dado individual fica em `instance/`.
- A proteção está na chave, não no código.

## Ordem de leitura e fonte de verdade

- `MANIFESTO.md` → `decisions/data/*.jsonl` → `ARCH.md` → `README.md` e `docs/` → código e testes.
- O JSONL é a fonte; Markdown documenta e se corrige a partir dele, nunca o contrário.
- `docs/` é para pessoas; não carrega regra para agente.
- `SECURITY.md` é detalhe opcional: os invariantes de segurança estão aqui.

## Pastas

- `apps/`: app por pasta, plataforma em subpasta (`android/`, `linux/`).
- `services/`: um stack por pasta, `services/<local>/<stack>/`.
- `ansible/`: roles e playbooks que aplicam cada máquina; dados ficam na instância.
- `tools/`: ferramentas avulsas, uma por pasta, incluindo a CLI `redemoinho`.
- `dotfiles/`: ambiente do desktop; `home/` espelha o `$HOME`.
- `brand/`: dado da marca (tokens, ícones, manifesto e markdown); o código executável mora em `apps/brand-generator/`. É a montante das superfícies visuais.
- `decisions/`: estado canônico em JSONL, revisão e arquivo morto; `docs/` é só documentação para pessoas.
- `deps/`: dependências por ecossistema (`arch/`, `python/`, `pins/`).
- `tests/`: freios de arquitetura, decisão, segurança e formato.
- `instance/`: dado individual, fora do git público.
- `docs/`: documentação humana e o mapa detalhado.

## Dependências

- Uma pasta da raiz só usa outra quando isso está declarado; duas pastas nunca dependem uma da outra.
- Arquivos de uma mesma pasta não dependem em círculo. Exceção: import dentro da função, com o motivo
  escrito no arquivo.
- `brand/` é dado e montante; nenhum consumidor escreve nele. O gerador fica em `apps/brand-generator/`.
- `tools/` é folha; não importa `apps/`, `brand/`, `dotfiles/` nem `services/`.
- `apps/` não importa `dotfiles/` nem `tools/`.
- `services/` lê `dotfiles/`, nunca escreve, e não conhece `ansible/`.

## Dono único por efeito

- Cada efeito (texto, arquivo, caminho, chamada externa, persistência, i18n) tem um dono no código.
- O resto pede ao dono; não cria um segundo lugar que produz o mesmo efeito.
- Antes de implementar, rode o grep do efeito e diga qual é o dono.
- Se importar o dono custa caro, conserte o dono, não copie.
- Vale para a IA: pergunta à pessoa, ação com credencial e pedido sem caminho têm dono (Fila, ferramenta
  do projeto e `redemoinho triagem`). Detalhe em `docs/harness/choke-point.md`.

## Segurança

- Segurança vem antes de arquitetura, harness e documentação.
- Segredo nunca em claro, no chat, em argv, em variável de ambiente ou em arquivo do repo.
- Senhas, chaves e tokens: cofre sops na instância, aberto por chave fora do repo.
- `sudo` é normal e é a pessoa que roda; a sessão de IA nunca é root nem acessa servidor.
- Serviço da casa só na tailnet; exceções públicas são Authelia e os endpoints da VPN.
- A IA não tem acesso solto: lê o repo, não lê o cofre e só publica a pedido, por `redemoinho publish`.
- Freio é código: deny por padrão, falha fechada, allowlist que só encolhe.
- Scan de segredo no commit e de PII no push; o achado diz onde, nunca o valor.
- Monitoramento nunca depende de SSH: agente por máquina, central na API do Redemoinho e aviso pelo ntfy.
- Toda ação com efeito mostra o que muda, o risco e como voltar; risco aceito fica registrado.

## Sessão de IA e harness

- A forma padrão de estruturar ação e decisão é a **Fila** da sessão no `redemoinho backlog`: decisão,
  comando e diff vão para a Fila, sempre, nunca soltos no chat. O backlog é o banco de tarefas.
- São da pessoa: segurança, estrutura de pastas, comandos da CLI, dependência externa, o irreversível,
  gasto e publicação. O resto da arquitetura a IA decide, registra em uma linha e segue.
- O que nasce novo nasce na instância e só vai a público quando a pessoa avisa; conserto do que ela já
  usa do repo é feito no repo.
- As regras são o conjunto de decisões em `redemoinho decisions`; consulte o estado completo antes
  de trabalhar.
- O `HARNESS.md` não existe mais: o harness instalado guarda só `enforced.yaml` e `source.json`, sem
  texto nem `rules/`, e o install/update removem a cópia antiga. O texto em `docs/harness/` é
  histórico para pessoas, não regra de agente.
- O controle determinístico é o `forced-harness`; texto de harness é inferência, não garantia.
- `forced-harness` é a superfície única de conversa: TUI, ACP e ferramentas agnósticas.
- Ele orquestra backlog, plano e tarefa, e chama Claude, Codex e OpenCode como subagentes.
- O modelo padrão é DeepSeek Flash; modelo maior só para planejamento e a pedido da pessoa.
- Subagente exige item de backlog `ready` com `Sessão:` desta sessão.
- Teste nasce com o código e a IA roda a validação; teste roda headless.
- O contrato entre sessão e pessoa é arquivo e CLI, igual para toda ferramenta.

## Definição e instância

- O repo de definição recebe toda a definição, inclusive o que usa `sudo`.
- `instance/` guarda valor e composição: `redemoinho.yaml` (`values`, `env` e `extensions`), inventário, cofre e manifesto do NAS.
- O que não é definição da rede mora em extensão declarada pela instância.
- O desktop é a única máquina que clona; VPS e NAS recebem artefato do deploy.
- Merge, deploy e acesso remoto são da pessoa; a pedido dela, a IA envia branch e abre PR com
  `redemoinho publish`.

## Aplicativo Redemoinho e Atchi

- Um aplicativo só no celular, o Redemoinho: gestão da rede e assistente pessoal.
- O servidor dele é a API do Redemoinho, em `api.<dominio>`, a API principal da casa.
- A navegação aceita área nova; não depende de uma barra fixa de abas.
- O Atchi é o assistente dentro do aplicativo: um classificador escolhe entre ações pré-definidas e o
  código executa. Sem LLM generativa.
- Jev é o classificador padrão (risco aceito: a frase sai da rede); modelo local é teste posterior.
- Primeira versão, só por texto: lembrete, compromisso, aniversário e alarme que toca no aparelho.
- Depois: voz com transcrição no servidor próprio, modo aprendizado, CLI e web.
- Ainda não está pronto; o código em `tools/desktop/atchi/` é resquício do antigo AT.

## Operação

- Código em inglês; texto para pessoas no idioma delas, com o original em pt-BR.
- Commit termina com `AI Generated`, sem coautoria de ferramenta.
- Arquivo-fonte até 600 linhas; acima disso, quebre em módulos.
- `make lint`, `make test` e `make check` são a validação; a CI roda a mesma sequência.
- Decisão é só o que código ainda não garante; ela entra primeiro no JSONL e o documento deriva dela.
- Decisão nova ou alterada muda o JSONL no mesmo commit; pasta, dono ou dívida que não altera decisão fica no código, teste e doc.
- O projeto é modelo de referência, não produto: não guarda código de transição suave e atualizar
  pode quebrar o uso.

## Detalhe

- `docs/architecture.md`: mapa completo, pastas, donos, eventos, ciclo de vida e dívidas.
- `docs/tools/forced-harness.md`: papel, fronteira e ACP do app de controle determinístico.
- `decisions/readme.md`: formato e fluxo dos registros JSONL.
- `SECURITY.md`: modelo de ameaça e invariantes em detalhe.
