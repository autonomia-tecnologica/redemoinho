# Isolamento e segurança

Detalhe do que o `HARNESS.md` resume na seção **Permissões e isolamento**. Premissa: filosofia do
ambiente, tópico 4 (`docs/pt_BR/filosofia.md`). A regra operacional é única: o Claude e o OpenCode
implementam a mesma decisão, com a mesma política.

## Harness e segurança

- **Harness é texto; freio determinístico é feature de segurança.** Allowlist, hook, política, sandbox
  e usuário de SO não são harness; são o que faz a regra valer contra a LLM.
- **O adversário é a própria LLM**, intencional ou não. A regra escrita não substitui o freio; o freio
  é que dá a garantia.
- **A separação entre repos é regra de harness na primeira versão.** A LLM pode desobedecer; a trava
  em código entra em degraus, como feature de segurança, sem tirar a autonomia do agente.
- **O código da CLI `redemoinho` é a exceção:** caminho protegido; só a sessão cujo root é o próprio
  código do workspace escreve. Leitura é permitida.

## Padrão fechado

- Tudo negado por padrão. O ambiente declara os repositórios e as pastas livres; o que não está
  declarado não é acessível. Decisão desconhecida ou ambígua falha fechada.
- Quando a caixa de SO existir, a LLM roda com usuário próprio, separado da pessoa, e a allowlist vale
  por usuário, sessão e pasta. Na primeira versão, a caixa é a política de harness. Não existe
  permissão implícita.

## Caixa da sessão

- A sessão escreve no próprio repo, em `/tmp` e na config da máquina (`~/.config`, inclusive
  `config.yaml`); o resto do sistema é leitura, e só quando a forma de uso exigir.
- Exceção estreita: a sessão pode escrever `~/.pendencia-<sessao>.sh`, `~/.pendencia.log` e
  `~/.pendencia.decisoes`, e só esses, para ação pontual que precisa do acesso da pessoa; apaga o
  script depois do "pronto" e da validação. A home não ganha pasta. Detalhe em `pendencias.md`.
- Repo irmão é leitura: a sessão não edita repo irmão, pede por mensagem à sessão dele. Código do
  workspace (`tools/redemoinho-cli/` e a cópia instalada) é protegido: só a sessão com root nele escreve.
- A caixa é imposta pelo SO (usuário, ACL, namespace) quando a plataforma permitir; na primeira
  versão, a caixa é a política de harness (pasta do repo + `/tmp` + `~/.config`), declarada como
  atrito. Windows e ambiente corporativo podem não permitir usuário à parte; ali a política de
  harness continua sendo a caixa disponível.

## Formas de uso

- Permissão é por **forma de uso**, não por comando: ler repo, editar repo, ler git, escrever git,
  rodar teste, rodar build, rede, instalar, administrar, configuração, `/tmp`.
- Cada forma de uso tem a própria allowlist; comandos entram dentro dela, nunca soltos (`git` e
  `python` não são permissão).
- Classificador determinístico: comando desconhecido ou ambíguo cai em `ask`; sem pessoa para
  responder, em `deny`. A mesma ação tem a mesma decisão no Claude e no OpenCode.
- Só entra configuração de harness que dê para centralizar. Configuração que só existe numa ferramenta
  não vira regra do ambiente.

## Auto mode

- `auto` é permitido, mas cada sessão dentro da própria caixa. Ele só dispensa o prompt dentro do que
  a caixa já permite; não amplia capacidade.
- Sem caixa nenhuma, `auto` não é permitido.
- `bypassPermissions` só por escolha da pessoa, com o aviso de segurança; `deny` vale em todo modo.

## Sessões

- Sessão é relativa a um repo; pasta livre não recebe sessão.
- Toda comunicação entre agentes é autorizada pela pessoa no agente que recebe.
- Uma sessão manda pedido a outra; a que recebe executa somente depois da autorização da pessoa.
  Recusa, expiração ou ausência de pessoa não executa nem deixa efeito.
- Repo não edita repo irmão: pede por mensagem, e quem edita é a sessão do irmão.

## Rastro e degraus

- Toda ação deixa rastro: comando, forma de uso, decisão, sessão e pasta.
- Pendência que reduz risco e vira freio em código fica no `a lista de pendencias` sob a categoria fixa
  `Segurança`.
- A modelagem de ameaças é contínua; o que não se mede se declara. A segurança sobe em degraus,
  reversíveis e com teste, sem tirar a autonomia do agente.
