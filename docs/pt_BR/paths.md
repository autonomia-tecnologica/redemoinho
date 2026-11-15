# 6. Os dois caminhos de uso [normativo]

- Existem dois caminhos, e os dois são suportados. Eles diferem no que garantem, e a diferença é declarada aqui para que ninguém decida com informação errada.

### Caminho hospedado

- É o AT e a pasta. O binário é aberto na Pasta de Trabalho, o `at-cli webapp run --port N` sobe o WebApp, o Wizard abre quando não há parâmetro, e a `cli` faz o resto. Não há container nenhum, e a pessoa não precisa de Podman nem de nada além do binário.

- **Não há isolamento**, e o AT não promete nenhum neste caminho: um comprometimento do WebApp é um comprometimento de processo na sua máquina, com acesso ao que o seu usuário tem. Em troca, o AT escuta só o laço local por padrão.

- `at-cli webapp run --port N` escuta em `127.0.0.1:N`, sem sorteio, sem TLS e sem proxy: o AT não instala nem sobe nenhum deles. Sair do laço é da infraestrutura da instância — um proxy com TLS e identidade na frente, como um Caddy com forward-auth, por exemplo, é da instância, e não do AT. O que o AT faz do lado dele é recusar a identidade que chega sem o segredo do portão (§7b).

- As integrações (§7) podem existir sem container: quem instala o serviço por conta e aponta o AT para ele usa o serviço, com a ciência de que o estado daquele serviço não é mais assunto do AT — e, portanto, que o backup da pasta não o cobre. A aprovação de uma demanda arriscada, aqui, acontece na própria máquina; a notificação, essa não é um serviço do §7 — ela é o Web Push do próprio PWA (§7f).

- **A exposição é da instância, e o AT a recebe com identidade.** O que o caminho hospedado **não** tem é o isolamento por container — e é essa falta de isolamento, e não a ausência de portão, que o segura em `A` e não em `S` ([A postura de segurança](rules.md#a-postura-de-segurança)). O isolamento por container continua sendo só do §7.

- **Os binários de terceiros não estão no clone.** O `gitleaks` e o tarball do corretor ficam fixados por `manifest.json` (nome, versão, URL oficial, `sha256`) e puxados por `python3 -m release.fetch`, que o clone precisa rodar antes de rodar ou empacotar o AT ([Dependência externa](rules.md#dependência-externa)).

- **O corretor só existe onde o tarball dele foi montado.** O `spelling-checker` (LanguageTool com JRE mínimo, processo do AT; §7d) hoje viaja só para Linux x64. Em Windows e macOS ele fica **indisponível**: o AT sobe normalmente, diz uma linha, e quem pergunta ao corretor recebe "indisponível".

### Caminho container

- É o **`at-deploy`** montando o container do WebApp em imagem fixada (§7). Aqui existe isolamento, e ele existe por um motivo específico: **conter o raio de explosão do WebApp**. Um comprometimento dele alcança o que o container alcança, e nada mais. O corretor ortográfico não entra nessa conta: é um processo que o AT sobe nos dois caminhos, sem container (§7d).

- Serviço que precisa falar com o AT — e não o AT com ele — tem o escopo delimitado: credencial com papel declarado, e só o que aquele papel permite. Mínimo privilégio, aplicado.

- O caminho container é onde o WebApp roda isolado, atrás do proxy da instância, que é quem prova a identidade de quem chega (§7b).

- **Quem monta o ambiente é um segundo artefato, e quem serve a pasta continua sendo o `at-cli`.** O `at-deploy` é uma `cli`, como o `at-cli`, e a sequência de montagem é `container up`, `status`, `update` e `down`. Os dois arquivos são necessários neste caminho, e o `at-cli` serve a pasta com a ferramenta de deploy ausente: é ele que lê o segredo do portão (`AT_GATE_FILE` ou `App/gate`) e recusa a identidade de fora quando não tem como conferi-la.
