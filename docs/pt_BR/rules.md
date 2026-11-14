# 3. Regras [normativo]

### Segurança

- Toda decisão de segurança da aplicação mora no `rules.md`, e esta seção é o registro delas. Nenhuma decisão de segurança é tomada sem discussão, e nenhuma é decidida fora daqui: as outras seções descrevem operação e detalham o que está registrado abaixo, mas não decidem segurança por conta própria. Se não está registrado aqui, não existe.

- O isolamento é do caminho container. No caminho hospedado o AT é um processo na máquina, sem container nenhum em volta, e isso é declarado — não há promessa de conter o raio de explosão de um comprometimento. O que o caminho hospedado oferece em troca é escutar só o laço local por padrão, e exigir autenticação e TLS para sair dele.

- Decisões vigentes. A linha é a decisão; o detalhe vive onde o link aponta:
  - O AT responde em `127.0.0.1` por padrão, e é isso que este produto recomenda; outro endereço é ajuste da pasta, e o que ele custa é o que a nota de segurança do ambiente avalia — [Acesso e exposição](#acesso-e-exposição).
  - Exposto exige TLS, e TLS só existe com o Caddy: `at-cli webapp` sem a bandeira serve HTTP, e quem sai do laço é o Caddy — [Acesso e exposição](#acesso-e-exposição).
  - O AT tem autenticador próprio, com quatro formas de entrar, todas terminando num ator: Forms local, Basic, credencial de máquina e a identidade afirmada pelo portão — [Interfaces](interfaces.md), [Tabelas](architecture.md#tabelas).
  - A credencial do ator mora hasheada na própria linha dele, com `libsodium`; Basic e Forms são a **mesma** credencial, e o que os separa é o transporte — [Tabelas](architecture.md#tabelas).
  - Nenhum segredo mora no `settings.json`: ele guarda permissão e ajuste, nunca credencial — [Configurações gerais](architecture.md#configurações-gerais).
  - Toda função da API do core é protegida por RBAC; a permissão é `objeto:ação`, o papel é um conjunto de permissões, e credencial de máquina tem papel declarado — [Tabelas](architecture.md#tabelas).
  - **O primeiro admin nasce na primeira subida, numa PÁGINA e no LAÇO.** A pasta sem administrador nenhum sobe, e a página que ela serve é o formulário que cria o primeiro — nome e Chave Principal (16+, uma frase), as mesmas strings de `at-cli admin` (). **"Sem ator nenhum o AT não expõe" continua valendo, e é o que a regra compra**: ela não sobe fora do laço — nem por `--host`, nem atrás do Caddy —, e a rota que escreve sem sessão recusa o pedido que não veio do laço. A população é a que o terminal já servia: quem está na máquina — [Interfaces](interfaces.md), [Acesso e exposição](#acesso-e-exposição).
  - **Rodando do código-fonte o WebApp não pede entrada**; o binário do `dist` sempre pede, mesmo em modo de depuração — e a chave é o artefato, nunca uma bandeira — [Acesso e exposição](#acesso-e-exposição).
  - Papel e permissão são tela do WebApp, e só admin mexe neles — [Interfaces](interfaces.md).
  - **Instalar serviço é do Wizard e só dele** — [Interfaces](interfaces.md).
  - Segredo de máquina se guarda hasheado, com papel; segredo que o AT **usa**, como a credencial de um serviço, se guarda criptografado na tabela `secret` — [O Cofre](architecture.md#o-cofre).
  - Segredo que o AT usa é **selado com a chave do próprio serviço ou propósito**: a chave se deriva da Chave Principal e se recupera só dela, e o que um escopo selou outro não abre — [O Cofre](architecture.md#o-cofre).
  - O AT autentica nos serviços em vez de se aproveitar de estar na mesma máquina: credencial de administração existe onde ela é necessária, e ela conta na postura — [A postura de segurança](#a-postura-de-segurança).
  - Serviço que fala com o AT recebe escopo delimitado — mínimo privilégio: o comprometimento de um serviço alcança a função dele e nada mais — [Caminho container](paths.md#caminho-container).
  - Identidade que chega pelo portão só vale com o segredo do portão: o AT sorteia um segredo por instalação, escreve no Caddyfile que ele mesmo gera, e recusa identidade sem ele — [Instalar provedor de identidade como container](container.md#b-instalar-provedor-de-identidade-como-container-obrigatório).
  - O portão prova a credencial que a linha do ator já carrega: o AT escreve para o provedor de identidade as pessoas da própria pasta, com a derivação que a linha guarda, e os nomes e as derivações ficam dentro da Pasta de Trabalho, que é o que o backup cobre — [Instalar provedor de identidade como container](container.md#b-instalar-provedor-de-identidade-como-container-obrigatório).
  - **Trocar a credencial de uma pessoa é um ato só, sobre a linha e sobre o portão**: a credencial vai para a linha do ator, o `users.yml` é derivado dela, e o provedor sobe de novo para que a derivação nova seja a que ele prova. **O reinício não derruba o segredo, mas derruba as sessões já abertas**: o segredo de sessão é sorteado uma vez e guardado, e é ele que cifra o cookie — mas o registro de quem está logado é a MEMÓRIA do provedor (§7b), e um container recriado zera essa memória, então uma credencial trocada por este ato tira do ar toda sessão aberta, não só a dela — [Instalar provedor de identidade como container](container.md#b-instalar-provedor-de-identidade-como-container-obrigatório).
  - **A notificação é o Web Push do próprio PWA, e não um serviço do ambiente.** O que cumpre o `notifier` (§4) é `at/core/push.py`, dentro do `at-cli` que serve o WebApp: ele sorteia o par VAPID (P-256) na pasta, guarda as inscrições que os navegadores mandam, e cifra cada aviso por `aes128gcm` (RFC 8291) com o JWT `ES256` (RFC 8292) na entrega — [Notificação](container.md#f-notificação-o-web-push-do-pwa-sem-container).
  - **O navegador só recebe a chave PÚBLICA, e nunca um segredo.** A página pede o VAPID público (`/api/push/key`) para se inscrever e devolve a inscrição (`/api/push/subscribe`); o par privado nunca sai da pasta, e a página nunca segura credencial de notificação — a rota que lê os avisos ([`notifier:read`](architecture.md#tabelas)) devolve as mensagens, nunca o que as abriu — [Notificação](container.md#f-notificação-o-web-push-do-pwa-sem-container).
  - **O celular não alcança porta nenhuma além do site.** Ele abre o mesmo `https://<nome>`, instala o PWA e liga as notificações; quem fala com ele daí em diante é o push service do PRÓPRIO navegador. A única porta que sai da máquina continua sendo a `443` — [Notificação](container.md#f-notificação-o-web-push-do-pwa-sem-container).
  - **A entrega é de melhor esforço**: um aviso que não saiu não é exceção que a rodada do relógio tenha de sobreviver por nome, e a inscrição que o push service aposentou (`404`/`410`) é descartada em vez de insistida — [Notificação](container.md#f-notificação-o-web-push-do-pwa-sem-container).
  - **O que o container ENCHE fica fora do alcance do cofre, e é uma decisão com preço dito**: a chave privada da CA local mora em claro no `storage` do Caddy dentro da pasta, porque quem o escreve é o container e a Chave Principal não chega lá dentro — então uma cópia da pasta carrega essa chave, e com ela se emite um certificado que o AT e o celular confiam. O AT não escreve e não sela o que o container encheu, e o único arquivo que ele lê ali é a metade pública da CA. **E é essa mesma chave em claro a exceção declarada do portão do backup**: a varredura barra um segredo em claro, e a CA do Caddy **não tem como ser selada** — o container a lê aberta enquanto está de pé e a reescreve na renovação do certificado —, então o preço é este, dito aqui, e o portão a isenta em vez de bloquear a cópia por um objeto que o AT não pode selar. **A única coisa que o AT FAZ ali é podar o certificado de um nome que ele deixou de servir**: o conjunto de nomes servidos é dele (`names`), e a chave em claro de um nome que ninguém digita não serve a nada — a poda é da subida, e o diretório da CA nunca é tocado — [Caminho container](container.md#a-criar-ambiente-container-obrigatório).
  - **A varredura é também o portão do commit e do push de um repositório git, por hooks que o próprio AT escreve.** `at-cli secret install-hooks` (`core.hooks`) escreve `pre-commit` e `pre-push` no `.git/hooks/` de um repositório — o da Pasta de Trabalho por padrão, ou outro qualquer por `--repo`, para o caso de um repositório que nunca é uma Pasta de Trabalho (§3, Código e delivery) — e cada hook roda `core.scanner.scan()` antes de deixar o commit ou o push passar: um segredo em claro recusa os dois, sem bandeira que desligue o portão. O hook também varre, à parte, a Pasta de Trabalho que o ambiente de quem commita configurar (`AT_ROOT`), quando ela for outra — o produto e a instância, sempre, e nunca por um caminho fixo que este módulo lembre.
  - **A pasta que nasceu antes do selo é MIGRADA na primeira subida depois da troca, e a migração ROTACIONA.** Os valores que o AT sorteia e que estão em claro — o portão e os três do provedor — são re-sorteados e selados, porque um valor que já esteve no disco pode ter sido copiado, e selar o MESMO valor não desfaz uma cópia: quem tinha a cópia antiga fica com um valor morto. Ela não se decide por trocar o binário: é um ATO, e o `up` pede a Chave Principal para ele — sem a Chave Principal, não há migração. **O preço é o da rotação, e ele é dito**: tornar o `encryption` do provedor outro torna ILEGÍVEL tudo o que ele já cifrou; o `session` derruba as sessões abertas, e o `jwt` invalida os tokens já emitidos — [Caminho container](container.md#a-criar-ambiente-container-obrigatório).
  - O Forms fica ligado até o Authelia estar provado funcionando na frente do AT; a virada é um conjunto que comita ou volta atrás — [A virada entre os caminhos](paths.md#a-virada-entre-os-caminhos).
  - Portão caído fecha o AT: ele avisa que o portal de autenticação está indisponível, e a volta ao modo Forms é pelo Wizard ou pela `cli`, os dois locais — [A virada entre os caminhos](paths.md#a-virada-entre-os-caminhos).
  - Toda ação deixa uma linha na tabela `audit`, e a recusa é uma delas — [A auditoria](#a-auditoria).
  - O que se prova se guarda hasheado; o que o AT usa se guarda criptografado — [Tabelas](architecture.md#tabelas).
  - O estado persistente de todo serviço mora na Pasta de Trabalho; serviço cujo estado não couber lá não entra — [Configurações gerais](architecture.md#configurações-gerais).
  - **Nenhuma extensão executa código hoje.** A primeira classe é dado puro, e código é a última opção — [Extensões](extensions.md).
  - O tema do portal de autenticação não é o do AT: ele fica o mais neutro possível, e o `FAQ.md` explica o que está por baixo — [Interfaces](interfaces.md).
  - Autenticador, WebApp e VPN rodam em containers isolados no caminho container — [Caminho container](container.md).
  - A execução é sem privilégio, com elevação só por pedido explícito — [Permissão de acesso](#permissão-de-acesso).
  - Pacotes e imagens são fixados em versão e hashing — [Dependência externa](#dependência-externa).

### Acesso e exposição

- O AT responde em `127.0.0.1`, e esse é o padrão que este produto recomenda e o endereço que ele usa para si. O endereço é um ajuste da instalação — a chave `webapp_host` do `settings.json`, ou o `--host` de uma execução — e **o AT não recusa ouvir fora do laço**. **O motivo de não recusar é que o mesmo endereço significa duas coisas e o app não tem como distingui-las**: o `0.0.0.0` de um container está dentro de uma rede, atrás da borda e do portão (§7b, §7c), e o `0.0.0.0` de uma máquina está numa LAN. Quem responde por um endereço é a rede em volta dele, e é a nota de segurança do ambiente que avalia isso; ouvir fora do laço não é o que este produto recomenda.

- Expor exige autenticação **e** TLS. Como o TLS é do Caddy, e o Caddy é embarcado (§3, Código e delivery), a exposição no caminho hospedado é o que `at-cli webapp` faz por padrão: o Caddy termina o TLS e publica o AT, e o WebApp responde no laço atrás dele. `--no-caddy` é a saída, de volta ao laço em HTTP. No caminho container quem fica na borda é o Caddy em container, pelo isolamento.

- **`--public-port` existe para quando algo de FORA já termina o TLS antes do Caddy embarcado** — o `tailscale serve` da pessoa, tipicamente —, e esse algo faz proxy para um `--port` local que só existe para não disputar com ele a mesma porta. Sem a bandeira, as duas portas são a mesma — todo teste deste repositório e toda verificação local, `at-cli webapp --port 12399` incluído — e nada muda. Dita, é ela (e nunca `--port`) que o portal do Authelia passa a carregar: a pessoa prova a si mesma uma vez, e um redirecionamento que levasse o navegador de volta à porta ONDE O CADDY ESCUTA o levaria para fora do que fechou o TLS de verdade — direto no certificado próprio do Caddy, que o navegador não confia.

- O AT não entrega HSTS, por motivo óbvio: ele serve com certificado próprio, e HSTS transformaria o aviso do navegador em erro sem saída. É o preço de não depender de um domínio público, e de não poder garantir TLS confiável.

- **Rodando do código-fonte o WebApp não pede entrada; o binário do `dist` sempre pede.** É a mesma linha que já separa os dois mundos em `paths.py`: o `at-cli` do `dist/` é dono da pasta onde ele está, e o `python -m at` do checkout é onde foi chamado. Quem responde é o **artefato** — `sys.frozen`, que o empacotador escreve e ninguém digita —, e é por isso que não existe bandeira nem variável de ambiente para isso: as duas viajam, uma na linha de um atalho e outra exportada na frente de um processo, e o release carregaria o interruptor que fecha a própria porta. **"Mesmo com depuração" é consequência e não exceção**: não há modo de execução que desligue a porta por fora.

- O que uma execução a partir do fonte dispensa é a **entrada**, e só ela. A pasta continua a pasta, as tabelas continuam as tabelas, e o `App/settings.json` continua valendo: uma execução do checkout numa pasta que tem admin não passa a ignorar o admin — ele simplesmente não pede que ninguém se prove, e a frase que ele imprime diz isso. Sem ator nenhum a recusa de expor também não se aplica ali, porque ela é sobre uma entrada que não existe.

### O modelo de ameaças

- O AT se protege do que ele pode ver, e diz em voz alta o que ele não pode. A primeira barreira é o autenticador do caminho: o Authelia no caminho container, a credencial de Forms no hospedado.

- A segunda barreira é **implícita e não é do AT**: a proteção do próprio celular. Permitir que uma notificação aprove uma ação é confiar que o navegador e a inscrição do push estão protegidos por um aparelho bloqueado. O AT **não audita o celular** — se tem root, se é emulado, se tem bloqueio de tela —, porque isso é trabalho de banco e o AT não é um banco.

- Guardar a credencial do autenticador num cofre de senhas ou no cofre do navegador é escolha da pessoa, e é perigoso. Está escrito aqui em vez de escondido.

- O mesmo vale para fora: backup da pasta que não existe, máquina sem senha, rede aberta. O AT mede o que ele controla e **declara o que não mede**, em vez de dar uma nota que ele não pode sustentar — [A postura de segurança](#a-postura-de-segurança).

### A auditoria

- Toda ação que entra pelo core vira **uma linha** na tabela `audit`: o que foi alterado (`objeto:ação`), onde (a tabela), quando (o instante), quem (o ator), por qual via, o desfecho, e o **limiar de risco** que valia quando a demanda correu. O "porquê" só existe na recusa, onde ele é o motivo, guardado como chave de `i18n`; fora dela, a linha não finge ter intenção. Custo não entra — o limiar não é o preço da ação, e sim a régua contra a qual ela foi medida; o risco da demanda e o valor que a levantou ficam de fora.

- **Tentativa e recusa são linhas**, com o desfecho dizendo o que aconteceu — é a visão de auditoria de ataques. **Leitura não é linha**: ler não é fazer, e auditar leitura faria o rastro crescer mais rápido do que o uso.

- O audit é **log, não referência**: os ids que ele cita são dado bruto, sem `ref`, e por isso ele nunca impede um `delete` (§4, Tabelas). Ele não guarda valor nenhum, e **nada se deleta dele** — a deletabilidade é declarada no esquema, e o `audit` declara que não aceita.

- Só o papel de admin carrega `audit:read`, e nenhum ator de máquina a tem: um `agente` que pudesse ler as próprias recusas aprenderia onde está a parede e ajustaria a próxima tentativa.

### A postura de segurança

- O ambiente tem uma **nota de segurança**, de `F` a `S`, e ela existe para uma coisa: fazer a pessoa ver o preço do que ela monta e melhorar o ambiente dela. Ela não é um cadeado e não impede nada.

- **A nota é por função, e a do ambiente é o elo mais fraco.** Cada função graduada — o destino da Chave Principal, a exposição, o segundo fator de quem entra, o escopo das credenciais de serviço, o que o próprio AT carrega, os plugins, o limiar de risco — carrega a sua nota, e para o ambiente ser `S` todas precisam estar em `S`. Um ambiente com uma função ruim não pode se dizer bom, e a tela sempre nomeia **quais funções estão impedindo de subir**.

- **A nota mede o que está configurado e o que você declarou, nunca a verdade.** Ninguém verifica se você leu o que um plugin faz. Isso não é defeito: é o único formato possível, e é por isso que a nota se apresenta como "isto é o que o seu ambiente declara", não como "você está seguro".

- **Todo impasse de segurança se resolve oferecendo as opções e deixando a pessoa aceitar a segurança dela.** A nota informa o preço; quem decide é quem vai viver com ele. Autonomia é também saber a segurança que se quer para si.

- O que o AT **não** mede, ele diz: se não há backup da pasta, se a máquina não tem senha, se o celular não tem bloqueio — o AT não sabe, e prefere dizer isso a inventar uma letra.

- **A exposição é graduada por ALCANCE e PORTÃO, e não pelo caminho.** O que a função mede é quem chega — o alcance — e o que espera quem chega — o portão —, e o caminho **não tem nota própria**: hospedado e container recebem a nota do que estiver configurado neles. O mesmo AT no laço local é `S` nos dois, e o mesmo AT atrás do Caddy sem portão é `A` nos dois.

  | nível | nota |
  |---|---|
  | laço local (`127.0.0.1`, nada sai dali) | `S` |
  | rede privada com portão (container): rede do ambiente, Authelia na frente, containers isolados (§7b) | `S` |
  | rede privada com portão (bundle, sem container): TLS do Caddy, Authelia vendorizado no mesmo binário, sem isolamento por container | `A` |
  | rede privada sem portão: fora do laço, TLS do Caddy e Forms, sem segundo fator | `A` |
  | rede pública: alcançável de fora da rede privada | `F` |

- **Rede privada conta como local, e é UM nível só.** Uma rede privada exige NAT ou VPN e é inalcançável de fora, e por isso ela conta como alcance local — nunca como exposição pública. A VPN **não abre um nível próprio**: o que o AT mede é o alcance, não o meio de chegar lá.

- **A nota da exposição depende da DECLARAÇÃO da pessoa**, porque o AT **não mede** NAT, VPN nem firewall: o que ele mede é o que está configurado e o que foi declarado, e é a declaração que sustenta o nível. É a mesma regra das outras funções graduadas, e vale como vale lá: o AT mede o que controla e **declara o que não mede**.

- **Instalar não move a nota.** Pacote do SO, binário solto com `at-cli install`, shim do Windows: o que muda é **como o binário chega**, não **quem o alcança**, e por isso a letra da exposição não muda com a instalação.

### Internacionalização

- Com exceção da porta da raiz, todo documento deste repositório mora na **pasta do seu idioma**, no formato POSIX (`pt_BR`, `en_US`), alinhado ao módulo de `i18n` — não é BCP 47. A porta da raiz é um `README.md` fora das pastas, e não tem texto além do título, dos links para as versões em cada língua, e de uma nota curta em `en_US` dirigida a agentes LLM: que leiam no idioma que serve melhor ao modelo, que na dúvida leiam em inglês, e que a trilha inglesa usa os termos e conceitos do mercado de propósito, para um nome significar a mesma coisa aqui e lá fora.

- Os documentos moram em `docs/`, **uma pasta por idioma**, e cada documento tem o par na pasta do outro idioma, com o mesmo nome. **O nome não repete o idioma que a pasta já diz**, e os nomes são minúsculos — só o `README` fica em maiúsculas, por ser o nome que o mundo já conhece.

- **Os dois idiomas mudam sempre juntos**, e o aval de um commit cobre o par. O `pt_BR` é a língua fonte; onde os dois divergirem, vale o `pt_BR`.

- Um **documento de trabalho** mora na pasta do seu idioma e **sem par**: ele é para o agente, muda todo dia, e traduzir o que muda todo dia é trabalho que ninguém lê.

- Um **gate na suíte** afirma o que essa regra promete: a pasta de cada documento, a existência do par, a mesma estrutura de títulos nos dois, e a ortografia — os dois idiomas passam pelo corretor do repositório, e o que ele ignorar fica numa lista versionada, uma por idioma. Gramática fica com a leitura humana.

- Todo código, incluindo comentários, chaves de objetos, variáveis, métodos e nomes de arquivos serão em Inglês Estadunidense (`en_US`). No geral, os arquivos de código não têm objetivo de serem lidos por usuários finais, apenas auditados por desenvolvedores. Então é mais vantajoso manter a base em inglês para o processamento da LLM. Essa regra vale para o que é versionado no repositório; não vale para os arquivos que o AT gera na Pasta de Trabalho.

- A interface toda segue `i18n`. Nenhuma string é salva diretamente no código, seja backend ou frontend — `cli`, WebApp e Wizard. A fonte da verdade é o módulo de `i18n`, que organiza os textos em grandes blocos, evitando um `pt_BR.json` gigante que a LLM precisa ler o tempo todo. Os blocos são empacotados no binário; o que fica na Pasta de Trabalho é só o idioma ativo, em `App/i18n/active`.

- O texto que a pessoa final lê é escrito por humanos; a LLM só apoia (rascunho da tradução `en_US`, revisão, conferência de chaves), conforme o manifesto. O `pt_BR` é a fonte e o `en_US` é a tradução, e um humano valida os dois. Uma chave ausente no idioma ativo cai na fonte e depois nela mesma, então a lacuna fica visível em vez de silenciosa. A chave é um **id estável**, nunca a frase em inglês: renomear um texto não pode renomear uma chave. E a suíte afirma que as duas línguas carregam exatamente as mesmas chaves, para que uma tradução atrasada seja um teste falhando em vez de uma surpresa.

- Na `cli`, mensagens e ajuda saem sempre pelo `i18n`. Comandos e subcomandos da `cli` existem só na grafia canônica em inglês (`task list`, `backup make`, `lang`), em todo idioma: o texto em volta (ajuda, recusas, mensagens) é interface e sai pelo `i18n`, a palavra de comando não é, por convenção histórica da tecnologia. Não há mapa de palavras por idioma nem opção de escolhê-las no `lang`; uma palavra traduzida (`tarefa listar`) é recusada com o uso, e a chave de mapa de palavras de uma configuração antiga é ignorada sem erro. O vocabulário do Jev é outra coisa e não muda. O completion do shell segue canônico. E `at-cli lang pt_BR --include-app-folders` responde ANTES a pergunta que a troca de idioma faria: as pastas da pessoa são renomeadas na mesma corrida, sem terminal para consultar — a flag é a pessoa dizendo sim, e nada se move sem uma resposta ou uma flag digitada. A resolução do idioma é `$AT_LANG` → `App/i18n/active` → locale do sistema → `en_US`, e toda superfície reporta de onde ele veio.

### Código e delivery

- AT é escrito em Python, e a versão que ele exige mora em `pyproject.toml`, no `requires-python`. Todo seu estilo de código é baseado em `PEP 8`. Ele é entregue em **dois artefatos** — `at-cli`, que é a pasta e o app, e `at-deploy`, que é o §7 —, para Windows, Linux e Mac. Seu versionamento é SemVer, e os dois carregam esse número: é uma release só, que publica os dois arquivos — no Windows eles saem como `at-cli.exe` e `at-deploy.exe`, e no Linux e no macOS como `at-cli` e `at-deploy`. Quem usa o caminho container precisa dos dois; quem fica no hospedado precisa só do `at-cli`. **O do app é `at-cli` e não `at`**, e o item do install logo abaixo diz a razão.

- O `at-cli` carrega o **Caddy** dentro de si. O Caddy é um binário estático único, e no caminho hospedado é ele quem termina TLS e publica o AT; no caminho container ele roda como container, pelo isolamento. Não há variante de release: uma release só, que publica os dois artefatos, e o custo em disco é aceito em troca dessa simplicidade. Como o Caddy vai dentro do `at-cli`, a versão dele é a do artefato — não há pin separado para ele.

- A atualização é substituir os binários, e **`at-deploy update`** é o ato que segue a troca: como o `at-deploy` carrega o manifesto das imagens fixadas, ele re-verifica as imagens dos serviços e re-pina o que estiver defasado, e recria os containers — o pin anda só para frente e nunca para trás. Uma instância à frente do pin do binário **avisa e segue**: não é rebaixada. `at-deploy up` é só a primeira vez — uma pasta que já tem ambiente não sobe de novo por ele, e ele diz que a palavra é `update`. Manter tudo atualizado, e sem falha de segurança, é gestão minha, não do binário.

- **O artefato se põe onde os comandos são encontrados, e o que ele cria é um symlink.** `at-cli install` e `at-deploy install` escrevem um link com o nome do comando — `at-cli`, `at-deploy` — apontando para o artefato dentro da Pasta de Trabalho, e o completion do shell ao lado dele. Nada é buscado e nada é copiado: o binário mora na pasta, a atualização é a troca do arquivo, e o link segue — é por isso que a atualização não pede nada ao install, e é por isso que um link não é estado. A pasta padrão é `~/.local/bin` e `--bin` escolhe outra; a escolha fica registrada em `App/install.json`, para o install seguinte usá-la em vez do padrão e a pessoa não acabar com dois links respondendo pelo mesmo nome. O `uninstall` tira o link e o completion de volta, e nunca o que o AT não pôs.

- **O install roda antes de a Pasta de Trabalho ser confirmada, e não cria nenhuma.** Toda outra palavra é sobre a pasta; esta é sobre o arquivo e onde ele fica, então ela lê a pasta de onde o artefato está e liga para ele. Uma pasta que ainda não é do AT não tem onde do AT guardar o registro, e a pessoa é avisada do que isso custa em vez disso — o `App/` não nasce pela porta de trás.

- **O comando é `at-cli` porque `at` não é um nome livre.** `at` é um comando que uma máquina UNIX pode já responder — o agendador `at`/`atd`, a um pacote de distância na maioria dos sistemas e nos repositórios da distribuição em que isto foi escrito —, e o produto não toma um nome que não é só dele. A marca é AT; a palavra que a máquina responde é uma que ela não tinha. O nome do deploy sempre esteve livre, e é por isso que só o do app carrega o sufixo, e é por isso que o arquivo e o comando são a mesma palavra no Linux e no macOS.

- **O install continua DIZENDO o que encontra.** O nome acima é escolhido, não garantido: uma pasta onde já responde outro comando com o nome do link é coisa real, e o install escreve o link e diz qual pasta ganha, na ordem do `PATH`, em vez de recusar — instalar é um pedido explícito na máquina da própria pessoa, e quem decide é quem vai viver com isso (esta seção, Permissão de acesso).

- **O completion é gerado da árvore de palavras**, então uma palavra que a ajuda oferece é uma palavra que completa. No `bash` ele cai onde o `bash-completion` já procura, sem configuração nenhuma; no `zsh` ele cai na pasta de site-functions da própria pessoa, que não está no `fpath` padrão — e o AT imprime a linha que a põe lá em vez de editar um arquivo de configuração de shell que não é dele. Um shell que o AT não conhece é uma frase, e nada é escrito para ele.

- **No Windows o install ainda não existe**, e é a única plataforma onde esta regra não vale: lá um symlink não é um symlink, então "nada é copiado" seria falso. Ele espera, nomeado no backlog — do mesmo jeito que o backup espera.

- Toda atualização que mude estrutura traz a sua **migration**, e ela roda na primeira subida depois da troca do binário. A pasta sabe até onde já migrou, e esse carimbo mora em `App/` — junto do resto do que o AT escreve —, nunca dentro da declaração publicada. A declaração continua sendo dado puro, que você edita; o que os dois autores assinam fica separado.

- Uma migration **trata o próprio impacto e decide o que fazer com ele**. Nomear uma pasta move um caminho, e o que a pessoa aponta de fora — um vault de outra ferramenta, um script de cópia — é o que quebra depois, quando essa outra coisa for aberta. Por isso o que mexe nas pastas da própria pessoa pergunta antes de mover e diz o que quebra; o que mexe só na pasta do AT não pergunta, porque não há nada fora para quebrar.

- A migration **nunca sobrescreve o que já existe**: ela adiciona o que falta e reporta o que pulou. Numa colisão, quem manda é a sua edição, e o AT avisa em vez de escolher por você — a mesma escolha do pin das imagens. E uma migration publicada **não se edita**: pastas já a rodaram, e correção vira a migration seguinte.

- Os comentários no código explicam apenas o que o código não fala por si: por que aquele trecho é necessário e, quando não for óbvio, o que ele faz. Para histórico, usamos `git`. Não é necessário anotar datas de decisões. Veja, o código deve falar por si só (como o [xadrez fala por si só](https://pt.wikipedia.org/wiki/Controv%C3%A9rsia_Magnus_Carlsen%E2%80%93Hans_Niemann)). Se precisarmos de quilos de comentários, talvez ele não esteja tão bem escrito assim.

- **As pastas que a pessoa abre respondem no idioma dela, e são capitalizadas.** `Tabelas/`, `Biblioteca/`, `Projetos/`, `App/`, `Compartilhado/`, `Harness/` e `Cofre/` em `pt_BR`; `Tables/`, `Library/`, `Projects/`, `App/`, `Shared/`, `Harness/` e `Vault/` em `en_US`. O nome no disco é a **face**; a máquina lê o **nome interno** — `data`, `prose`, `projects`, `app`, `shared`, `harness`, `strongbox` —, declarado num lugar só e resolvido por ele: nome localizado é declaração, nunca um `if` no código que age, e a declaração que uma tabela publica cita o nome interno, nunca a face. As grafias `Arquivos/` e `Files/` são as **aposentadas** de `prose/`: a resolução ainda as aceita, e é por isso que uma pasta que não migrou — ou que recusou o renomeio — não some. Duas pastas são a exceção, e as duas são deliberadas: `App/` não segue o idioma, porque o idioma é registrado dentro dela, e `Harness/` não segue porque o `pt_BR` tomou a palavra inteira — os dois idiomas a escrevem igual.

- **As funções do AT moram numa tabela, `function`.** Cada linha liga uma função interna — `library`, `strongbox`, `code` e `harness` — às pastas em que ela trabalha e diz se está habilitada. A `library` aceita várias pastas; as demais, uma. A pasta é um caminho relativo à Pasta de Trabalho ou absoluto, dentro ou fora do repositório. A tabela nasce semeada com as pastas de hoje (`Biblioteca/`, `Cofre/`, `Harness/`; `code` sem pasta até a pessoa escolher), então uma instância que já existe continua igual. `projects`, `shared`, `app`, `data` e `convert` são estrutura base fixa e ficam fora do mapa; `Arquivos/` é o nome antigo da Biblioteca, não uma função. Desabilitar uma função preserva as pastas e os dados. A `harness` guarda e serve o formato de trabalho com uma LLM (regras gerais, `a lista de pendencias`, papéis, despacho por fatia, commit com linha de autoria) num `README.md` dentro de `Harness/`, com a regra da enquete: toda pergunta da LLM à pessoa é enquete, com pergunta completa e opções. O AT só guarda e serve; quem executa o agente é o cliente. Ligada, o boot cria `Harness/` e o `README.md`; desligada, a pasta não existe. Por ora a tabela é o mapa; a resolução do core ainda lê os nomes de `paths.py`.

- **Trocar o idioma renomeia as pastas, e o rename é oferecido e nunca automático.** O AT diz toda implicação antes de fazer — primeiro o que quebra fora da pasta, porque um vault que outra ferramenta aponta é o que a pessoa não vê quebrar até depois. Quem recusa mantém o nome que tinha: o AT lê toda grafia que já deu a uma pasta, e diz o que isso custa.

- O binário mora na pasta e essa pasta é do binário. Ela é a Pasta de Trabalho. Se você abrir o binário dentro da pasta de `Downloads`, a pasta de `Downloads` é dele. No primeiro carregamento você será avisado de que: "o AT foi aberto na pasta <pasta>. Como não existe um arquivo `App/settings.json` aqui, entende-se que é uma nova Pasta de Trabalho. Confirma que o AT utilize essa pasta? Recomenda-se a utilização de uma pasta vazia, em qualquer local do seu computador. Cancele e mova o arquivo para outra pasta, se não concordar.". Ou algo do gênero.

- O backup da Pasta de Trabalho é a promessa do AT: **a pasta copiada basta para tudo voltar a funcionar**, sem troca de binário no meio. Por isso nada se regenera sozinho — nem o que foi extraído, nem o que foi baixado —, e a única exceção é o que é específico de plataforma: a pasta que muda de sistema operacional re-extrai o que não serve mais. Tudo o que o AT escreve mora em `App/`, numa pasta visível justamente para que ninguém a confunda com lixo: ajustes, idioma ativo, contadores, carimbo de migração, o estado dos plugins, o que foi extraído para rodar, cache e o estado dos serviços.

- O AT **não tem watchdog e não se propõe a ter**. Ele está ciente de que tudo pode ser modificado por fora, e se a pessoa sabe modificar, que modifique: o que ele faz é medir o que encontra e dizer o que isso custa, nunca policiar a pasta.

- Sem terminal para perguntar não há primeira execução: o AT encerra com código `1` em vez de assumir uma pasta. E recusar não cria nada — o AT diz onde mover o binário e sai sem erro, porque recusar não é erro.

### Permissão de acesso

- O AT, por padrão, é arquitetado para ser executado sem permissões de administração (i.e. não usa `root` ou `Administrador`). Contudo, montar o ambiente do §7 inevitavelmente exige elevação em algum momento. Nesses casos a elevação de privilégio acontecerá por um pedido explícito, com a razão à mostra.

- A lista fechada do que exige elevação não se escreve antes da função: ela nasce com a implementação que a pede. Cada item que entrar nela é uma decisão de segurança e passa por esta seção.

- **A lista, até agora: a regra de porta baixa, e só ela — e quem pergunta é o `at-deploy`.** A borda da §7a publica na `443` — no laço, ou no endereço da rede privada quando há uma (§7e) — , e uma máquina que carrega o `net.ipv4.ip_unprivileged_port_start` do kernel — todo Linux carrega — recusa essa ligação a um processo comum. O `at-deploy` pergunta, com a razão e o comando exato à mostra, e o que ele pede é o MAIS ESTREITO que funciona: o piso se move para a porta mais baixa que o ambiente publica, nunca para zero. Vale até o próximo boot, e o próximo boot pergunta de novo — um pedido explícito feito outra vez, não uma permissão lembrada pelas costas da pessoa.

- **O `at-cli` não consegue perguntar, e isso se lê do artefato.** O ambiente do §7 saiu do `at-cli` inteiro e virou o `at-deploy` (): a elevação MUDOU com ele e não se duplica, então o que esta seção promete sobre rodar sem permissão de administração é propriedade do que o arquivo É e não de como ele se comporta. Os dois artefatos dividem o ESTADO da pasta e não uma API, e a ferramenta de deploy é a que o escreve.

### Portabilidade

- O dado é sempre POSIX. `LF` ou `/`. Conversões para Windows apenas para exibição (como na mensagem de boas-vindas da Pasta de Trabalho, acima) ou para as `syscalls`.

### Dependência externa

- Dependência a pacotes e imagens são fixadas em versão e hashing — seja de pacotes, seja de imagens externas.

- O Caddy e o `gitleaks` são as exceções declaradas, e não por descuido: os dois vão embarcados no binário, então quem os pina é o próprio binário, com o SemVer do AT.

- **Vendorizado é pinado por manifesto e puxado no build, não versionado.** Os binários de terceiros (Caddy, `gitleaks`, Authelia e o tarball do corretor) não moram no repositório: em `at/vendor/*/manifest.json` ficam, no controle de versão, o nome, a versão, a URL oficial e o `sha256` de cada arquivo, e `python3 -m release.fetch` baixa cada um para o mesmo lugar e o mesmo nome de sempre, conferindo o hash. Um arquivo que já está lá e bate com o pino não é baixado de novo; um que não bate é apagado e nunca usado. O `release.build` chama essa busca antes de empacotar e falha, dizendo qual arquivo faltou, se algum não veio; o artefato continua embarcando todos, como antes. Um clone precisa rodar `python3 -m release.fetch` antes de rodar ou empacotar, e os testes que leem os bytes reais pulam quando eles não estão lá.

- **O que pode viajar dentro do artefato é uma questão de licença, e a licença viaja junto.** Um terceiro só entra no binário se a licença dele permitir, e o que ela exigir vem com ele — o aviso de `copyright` e o texto. Como o artefato é UM arquivo e não uma pasta, o aviso não fica ao lado: fica dentro, e sai pela palavra `license` de cada artefato (`at-cli license`, `at-deploy license`), que diz o que AQUELE artefato carrega e nunca o que o outro carrega. A licença do produto é a `MIT` (`LICENSE.md`), e é ela que permite embarcar assim; um terceiro cuja licença não o permita fica de fora, e a decisão de embarcar é tomada com o preço em disco dito.

- **A declaração é uma só, e cada texto é o arquivo do próprio fornecedor.** `at/vendor/licenses/manifest.json` diz, por componente, o nome, a versão, o identificador `SPDX`, quais artefatos o carregam e onde o texto mora; nada é declarado à mão em dois lugares, e é dela que o `SBOM` () gera as linhas de licença. O que viaja é o arquivo do fornecedor, nunca uma paráfrase — o `LICENSE` de dentro do tarball do Caddy e o do `gitleaks` são os mesmos que o projeto guarda ao lado —, e o release promete esses avisos: uma build que perca qualquer um deles é recusada.

- **A máquina onde o release é construído também é dependência, e é pinada como uma.** Um binário congelado carrega a máquina que o construiu: as extensões do interpretador viajam com o artefato, e cada uma guarda a versão da biblioteca contra a qual foi ligada — então o piso de glibc do release é propriedade de ONDE ele foi construído, e não do código. O release declara esse piso, é construído na base que a declaração pina, e é recusado quando o artefato precisa de mais do que prometeu.

- **Nada experimental entra**, nem como ferramenta de desenvolvimento: só componente estável. Versão alpha, beta, release candidate e preview ficam de fora, e o que o fornecedor marca como experimental fica de fora junto — a promessa de que o AT não muda sob os seus pés não pode depender de uma superfície que o dono dela avisa que vai mudar.

### Testes

- O interpretador é testado sem LLM, sem rede e sem placa de vídeo, e a régua dele roda como teste: frases que precisam funcionar, frases que precisam ser recusadas e frases ambíguas que precisam ser devolvidas em pergunta.

- O teste de ponta a ponta não é o critério de pronto de cada função — uma função fica pronta pelo que o `a lista de pendencias` (na raiz, fora do git) diz que ela é. Ele é o portão da primeira publicação no GitHub, e dali em diante.

