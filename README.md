# redemoinho

**Uma rede inteira em uma pasta.**

O redemoinho é a definição de estado de uma rede residencial: máquinas, hardware, regras e lógica,
tudo declarado aqui. A máquina é só o recipiente desse estado. O Ansible aplica a definição (e a CLI
`redemoinho` é o gerenciador), e a pessoa instala só o Arch Linux base: o mínimo do ambiente vem daqui
e o resto é dela. O que ela mudar depois pode se perder na próxima aplicação, e isso é esperado.
A IA ajuda a construir e manter a definição, sem acesso solto ao ambiente: o objetivo é dar segurança,
privacidade e autonomia, e tirar da pessoa o peso de cuidar dos meandros. O redemoinho é a prática
da teoria do Autonomia Tecnológica; a ligação entre as duas está no `MANIFESTO.md`.

Quem decide é a pessoa, e o canal é o `redemoinho backlog`: a IA trabalha e deixa ali uma fila única,
na ordem recomendada, com o que a pessoa precisa decidir, rodar e avaliar. Segurança e arquitetura são
sempre dela; o código é da IA.

As decisões e regras do projeto ficam nos registros JSONL em `docs/decisions/data/`. O `ARCH.md`
explica esse formato e como consultar e atualizar os registros. Os demais documentos em `docs/` são
para leitura humana.

Tudo que define a rede é público aqui, inclusive o código administrativo que usa `sudo`. Só o
dado do dono fica fora: dado pessoal, chave, senha e os valores da casa (IP, usuário, domínio, UUID
de disco), que moram na instância privada (`instance/`). A instância guarda só valor, num arquivo
unificado (`instance/values.yaml`), mais o inventário e o manifesto do NAS; playbook, role, compose,
unit e configuração são públicos e leem o valor de lá, nunca copiado. O mapa descritivo está em
[`docs/architecture.md`](docs/architecture.md); as decisões canônicas estão no
[registro JSONL](docs/decisions/readme.md).

O checkout mora em `~/Repos/redemoinho` e é a pasta primária do ambiente; não existe pasta de
trabalho separada. `~/Repos` guarda só este checkout; os repos e as ferramentas próprias da pessoa ficam em
`instance/repos/` e `instance/tools/`, e os documentos pessoais em `~/Documents/Biblioteca`, nunca aqui. Os
APKs instaláveis saem em `dist/` do próprio repo (gitignored, pasta do Syncthing), não em `~/Apps/`.

## Camadas

Os índices e descrições humanas de cada camada ficam em `docs/`. O mapa descritivo do repo está em
[`docs/architecture.md`](docs/architecture.md); decisões ficam no registro JSONL.

| camada | doc | o que é |
|---|---|---|
| `apps/` | [`docs/apps/apps.md`](docs/apps/apps.md) | apps com tela: um app por pasta, plataforma em subpasta (`android/`, `linux/`) |
| `services/` | [`docs/services/services.md`](docs/services/services.md) | serviços da casa, descritos em `docs/services/` |
| `ansible/` | [`docs/ansible/ansible.md`](docs/ansible/ansible.md) | playbooks e roles; `files/` guarda a config das máquinas e `scripts/` os scripts do host |
| `tools/` | [`docs/tools/tools.md`](docs/tools/tools.md) | ferramentas e scripts avulsos, um assunto por pasta |
| `dotfiles/` | [`docs/dotfiles/dotfiles.md`](docs/dotfiles/dotfiles.md) | o ambiente do desktop; `home/` espelha o `$HOME` |
| `brand/` | [`docs/brand/brand.md`](docs/brand/brand.md) | a marca: identidade da Autonomia Tecnológica e do Redemoinho, símbolo, ícones e os geradores de tema |
| `deps/` | [`docs/deps.md`](docs/deps.md) | dependências por assunto: testes/CI, Python, APK Android e cofre/scan |

## Documentos de base

- `MANIFESTO.md`: a visão do dono, de onde o resto deriva; só ele edita. Em dúvida sobre o porquê
  de uma regra, ele é a referência.
- [`SECURITY.md`](SECURITY.md): modelo de ameaça, invariantes e o que o gerador recusa; segurança é
  a prioridade.
- [`ARCH.md`](ARCH.md): formato e fluxo das decisões JSONL.
- [`docs/architecture.md`](docs/architecture.md): mapa descritivo do repo.
- [`docs/glossary.md`](docs/glossary.md): glossário em linguagem simples de tudo que o repo usa (ferramentas, máquinas, serviços e conceitos do projeto).
- [`docs/development.md`](docs/development.md): padrão por linguagem, `make lint` e adoção de
  linguagem nova.
- [`docs/dotfiles/pkg/recommended-apps.md`](docs/dotfiles/pkg/recommended-apps.md): lista pública dos apps
  que compõem o desktop e o celular, por categoria e estado.
- [`docs/brand/rules.md`](docs/brand/rules.md), [`docs/brand/icons.md`](docs/brand/icons.md) e
  [`docs/brand/design.md`](docs/brand/design.md): regras duras, estrutura dos ícones e sistema de design.
- [`brand/identity/readme.md`](brand/identity/readme.md): a fonte única da marca própria, com as duas
  identidades, a fórmula do símbolo, a tipografia e os SVG versionados.

## Licença

- Código: [MIT](LICENSE), copyright dos autores do redemoinho.
- Conteúdo (documentação e textos): [CC BY 4.0](LICENSE-CONTENT).
- A marca (símbolo, ícones e nome) é reservada: o uso por terceiro exige autorização e não é coberto pelas duas licenças acima.
- Aviso: quase todo o conteúdo deste repositório é gerado por IA; a revisão é da pessoa, por exceção.

## Segurança

- Segredo nunca entra: `.env` em `~/.config/<stack>/.env`, passado por `--env-file`; o resto no
  `instance/dotfiles/secrets.enc.yaml` (sops). `gitleaks git --redact .` antes de cada push.
- Comando com `sudo` é normal no repo; quem roda é a pessoa, depois de ver o que muda, o risco e
  como voltar. No modo normal, a sessão não executa root nem acessa os servidores; o modo emergencial
  com chave separada está especificado em [`docs/emergency-access.md`](docs/emergency-access.md), mas
  ainda não foi implementado.
- Serviço novo segue o `SECURITY.md`: login pelo Authelia quando ele atende o app, credencial interna
  entre Caddy e app, porta fora da rede só com o que a política exige.

## Git, remote e deploy

- O repo público `https://github.com/org-exemplo/redemoinho.git` é o estado da rede: recebe toda
  a definição, e o push é da pessoa. A instância (`instance/`) é privada, fica fora do git do público
  e guarda só o dado do dono (valores da casa, cofre e dado pessoal), no repo próprio no NAS
  (`redemoinho-instancia.git`). Ninguém empurra o histórico local (com
  `instance/dotfiles/secrets.enc.yaml` e dados reais) para o público.
- Remover tem dois sentidos, e a sessão pergunta qual antes de agir: parar de usar (sai do uso, o
  código fica) ou apagar do repositório (sai do git e do histórico). O que sai da instância não sai
  do público por conta própria, e o que sai do público também considera o remoto.
- Mudança no público considera o local e o remoto juntos: a sessão prepara os dois (GitHub e NAS,
  quando houver) para não divergir, e o push é da pessoa.
- O que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins) mora num repo só,
  `redemoinho-extras`, com o clone de trabalho em `extras/`, fora do git do público (repo aninhado,
  não submodule). Os clones antigos `media/` e `games/` ficam até a migração, que mexe em histórico
  e depende do dono.
- Deploy: `redemoinho deploy <host>` (`nas`, `vps`, `desktop`) é o caminho principal, e
  `redemoinho deploy <host> --check` mostra o que muda antes de aplicar. `ansible/scripts/nas/deploy.py`,
  `ansible/scripts/vps/deploy.sh` e os `deploy_runner.py` são legado até uma fatia própria apagá-los.
- Depois da migração, o NAS puxa do repo público por deploy key só de leitura
  (`/home/exemplo/.ssh/redemoinho_deploy`, fora do repo), sem bare e sem hook `post-receive`; o legado
  `python3 ansible/scripts/nas/deploy.py --apply`, no desktop, faz o `pull --ff-only` e instala só o que
  difere. A sequência de aplicação e o ponto de volta estão em
  [`docs/ansible/nas.md`](docs/ansible/nas.md).
- Enquanto a migração não é aplicada no NAS, o push ainda vai para o bare `nas:.../redemoinho.git` e
  o hook antigo atualiza `/srv/redemoinho`; depois dela, o bare antigo (com dado pessoal) pode ser
  arquivado.
- A CI roda em GitHub Actions, com o workflow versionado em `.github/workflows/ci.yml`: a mesma
  sequência do `make test`, numa matriz por suíte, mais o `gitleaks`.
- Backup: o NAS copia `~/Apps/git` para o HD (`services/backup/bin/backup-git.sh`), que sobe
  ao B2.
- Conferir o NAS: `redemoinho deploy nas --check` é o caminho principal; enquanto o deploy do NAS
  pelo Ansible não é provado, o legado `python3 ansible/scripts/nas/deploy.py --check` confere (repos, units, drop-ins, symlinks e stacks). O
  `bash ansible/scripts/nas/test-mirror.sh` segue como conferência histórica dos arquivos instalados fora do
  manifesto (`/etc`, `/usr/local`, units do usuário `nas`).

## Desenvolvimento

Na raiz do repo, instale uma vez as dependências de sistema de [`deps/arch.txt`](deps/arch.txt)
(pacotes do Arch Linux base; os demais assuntos estão em [`docs/deps.md`](docs/deps.md)):

```sh
make deps
```

O alvo instala com `pacman` só se já for root; fora disso, imprime o comando e não eleva privilégio.
As ferramentas de lint (`ruff`, `mypy` e `shellcheck`) estão em
[`deps/dev.txt`](deps/dev.txt); `make lint` pula a que faltar. Depois, a mesma sequência que a CI
roda:

```sh
make lint      # ruff + shellcheck + mypy (pula ferramenta ausente)
make test      # todas as suítes (ou make test-<pasta>)
make check     # make secrets + make test
make secrets   # gitleaks no histórico, se o binário existir
make apks      # os APKs da suíte + iconpack em dist/ (SDK e chaves em $HOME)
```

`make -n test` mostra o que rodaria, sem executar. Várias sessões podem trabalhar no repo ao mesmo
tempo desde que mexam em caminhos disjuntos; se duas precisarem do mesmo arquivo, uma combina com a
outra em vez de sobrescrever.

## Parecer da IA sobre o projeto

Este parecer foi escrito por uma IA, medido contra os documentos fundadores (`MANIFESTO.md`, o registro canônico JSONL e este `README.md`), e não pelo olhar de quem desenvolve. A IA que o escreve também ajudou a construir parte do projeto, então não é uma avaliadora neutra; vale o que um teste, um freio ou uma fonte confirmam, não a opinião.

O desenho é coerente com o manifesto no que mais importa: segurança e arquitetura ficam com a pessoa, a definição da rede é pública e a proteção está na chave, e a interação passa por uma fila estruturada em vez de texto solto. Existem freios determinísticos reais (limite de tamanho por arquivo, testes de arquitetura e de metadados, a CLI que nunca roda como root, o scan de segredos), e a divisão de camadas está escrita e testada. O estado atual, porém, ainda não sustenta o que o nome promete. A maior parte do harness é texto que a IA pode ignorar, e poucas regras viraram teste. Os documentos fundadores chegaram a divergir entre si (tom, idioma, escopo de segurança, papéis) sem que nenhum teste pegasse. O Ansible descreve o estado de cada máquina, mas não as relações entre elas, então a rede inteira ainda não é descrita em código, e o modelo de ameaça não está amarrado a essa descrição. A CLI ainda tem estrutura de transição, e o repositório carrega muito trabalho recente que ainda não foi revisado por quem decide. O projeto tem uma base boa e uma direção clara, e está mais perto de uma pasta que descreve a rede do que de uma pasta que a aplica e a confere.
