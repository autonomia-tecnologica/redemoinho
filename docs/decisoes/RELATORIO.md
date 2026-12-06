# Estado de decisões: relatório

Nós: 1470 · decididos: 1404 · abertos: 66 · com freio em código: 63

## Erros de validação
- nenhum

## Avisos
33 (citação não literal; revisar se vale)

## Mesmo assunto com decisão em mais de um documento (candidatos a conflito)

### acao-perigosa-com-tag-never
- `cam-087` (camada:ansible, hard) Ação que pode tirar o acesso à máquina (bootstrap, tailnet, ssh_lock) exige a tag never; a tag nunca é o opt-in, o opt-in é a instância listar o role. [docs/ansible/ARCH.md:26-26]
- `cam3-005` (camada:ansible, hard) Só bootstrap, tailnet e ssh_lock levam a tag never porque podem tirar o acesso à máquina; nas demais o opt-in é a instância listar o role e a tag só estreita o que roda. [docs/ansible/ansible.md:28-33]
- `cam3-173` (camada:hosts, hard) Só bootstrap, tailnet e ssh_lock levam tag never na VPS; o firewall e o resto rodam no deploy inteiro quando a instância lista o role, e as tags só estreitam. [docs/hosts/vps.md:22-24]
- `doc-030` (seguranca, hard) Tag never é usada só em ação que pode tirar o acesso (bootstrap, tailnet, ssh_lock), para nenhum deploy normal executá-la por engano. [docs/glossario.md:497-503]

### adaptador-de-agente-unico
- `arq-043` (arch, hard) Toda diferença entre agentes (Claude, OpenCode, Codex) passa pelo adaptador tools/redemoinho-cli, não por if espalhado. [ARCH.md:190-194]
- `arq-180` (arch, hard) Codex é o terceiro agente suportado, ao lado de Claude Code e OpenCode, com o mesmo HARNESS, a mesma política e diferença só no adaptador da CLI. [ARCH.md:459-459]
- `cam-053` (camada:tools, hard) Toda diferença entre agentes (Claude Code, OpenCode, Codex) passa pelo adaptador do redemoinho-cli. [docs/tools/ARCH.md:48-49]
- `har-133` (harness, hard) Toda diferença de agente passa pelo adaptador, com contrato e proibições declarados na seção Adaptadores de agente. [docs/harness/arch-format.md:41-41]

### allowlist-so-encolhe
- `arq-082` (arch, hard) Allowlist congela o que já existia e só encolhe, e entrada obsoleta reprova no mesmo commit. [ARCH.md:326-327]
- `doc-001` (outro, hard) Toda exceção do repo mora numa allowlist com motivo, conferida por teste, e a lista só pode encolher. [docs/glossario.md:122-128]
- `doc-060` (outro, hard) Exceções em ruff.toml, .shellcheckrc e MYPY_TARGETS têm motivo ao lado e só encolhem: ao tocar o arquivo, a exceção sai. [docs/development.md:70-71]
- `har-162` (harness, hard) As allowlists são vazias e o teste fixa o conjunto: exceção nova exige edição explícita no teste e linha em `## Dívidas conhecidas`, e a migração que fecha a dívida tira a linha dos dois no mesmo commit. [docs/harness/choke-point.md:55-58]
- `reg-126` (harness, hard) A allowlist é a lista de exceções fixada por teste, como as de tests/arch_rules.py e tests/layer_shape.py, e só encolhe. [docs/harness/regras/glossary.md:57-58]

### alvo-do-sistema
- `cam3-037` (camada:brand, hard) A plataforma do desktop é Sway sobre Arch base; derivados são compatibilidade, e GNOME, KDE e X11 não são alvo, devendo o pedido ir para o backlog. [docs/brand/AGENTS.md:37-43]
- `cam3-082` (camada:brand, hard) O desktop suportado é Sway sobre Arch base, derivados são compatibilidade e GNOME, KDE e X11 não são alvo; Android e web herdam os tokens e o launcher Android não é o nwg-menu. [docs/brand/RULES.md:72-87]
- `doc-109` (arch, hard) O alvo é Arch Linux base com Sway; X11, GNOME e KDE/Plasma não são suporte, e o que existir deles é compatibilidade. [docs/linux-ide.md:100-101]
- `har-025` (harness, hard) O alvo é Arch Linux base; derivado é compatibilidade, não dependência. [docs/harness/HARNESS.md:59-60]
- `reg-007` (harness, hard) O alvo do ambiente é Arch Linux base, e Manjaro, EndeavourOS e outros derivados são só compatibilidade. [docs/harness/regras/ambiente.md:16-17]
- `reg-008` (harness, hard) Nada específico de derivado entra em código, config, script ou teste, e dependência nova é pacote do Arch base. [docs/harness/regras/ambiente.md:18-19]
- `reg-010` (harness, None) O desktop herda a regra do alvo: Sway sobre Arch base, sem exigir pacote de derivado. [docs/harness/regras/ambiente.md:22-22]

### ansible-cfg-e-site-yml
- `cam-085` (camada:ansible, hard) É proibido inventory= ou become=True no ansible.cfg e listar role em roles: ou import_role no site.yml (só include_role no loop sobre redemoinho_features). [docs/ansible/ARCH.md:22-23]
- `cam3-004` (camada:ansible, hard) O site.yml habilita cada feature com set_fact e inclui o role por include_role num loop sobre redemoinho_features; nenhum role entra por roles:. [docs/ansible/ansible.md:24-26]

### arquivo-de-decisoes-do-arquiteto
- `arq-139` (arch, hard) Decisões do arquiteto e regras do harness são estado JSONL anexável, com topic como chave de conflito, log de decision, supersede, revoke e approval com supersedes e validade, resolvedor determinístico e projeção do HARNESS e de trechos do ARCH e README. [ARCH.md:418-418]
- `har-059` (harness, hard) Antes de perguntar, a sessão lê o `Decidido` do item e as decisões do arquiteto no ARCH.md (`## Decisões do arquiteto`), e pergunta só o que não está lá. [docs/harness/HARNESS.md:146-146]
- `har-060` (harness, hard) Decisão nova da pessoa que valha além do item entra no arquivo de decisões na hora. [docs/harness/HARNESS.md:147-147]
- `reg-059` (harness, hard) Decisão da pessoa mora no ARCH.md do repositório, seção Decisões do arquiteto, que é versionada e vale como regra do repositório. [docs/harness/regras/backlog.md:75-77]
- `reg-060` (harness, hard) Fora do ARCH.md fica só atalho: decisions no config.yaml aponta para ele, ou um symlink. [docs/harness/regras/backlog.md:76-77]
- `reg-061` (harness, hard) A decisão ocupa uma linha no formato '- <regra> · <escopo>', com escopo geral ou nome do repositório e sem data. [docs/harness/regras/backlog.md:78-79]
- `reg-062` (harness, hard) Só entra no arquivo decisão da pessoa que valha além do item; o que vale só para o item fica no Decidido dele. [docs/harness/regras/backlog.md:80-80]

### arquivo-do-backlog
- `har-073` (harness, hard) O BACKLOG.md fica na raiz, em pt-BR, é ignorado pelo git e guarda só o que está aberto. [docs/harness/HARNESS.md:170-170]
- `reg-067` (harness, hard) O BACKLOG.md é controle do agente e não é lugar de regra dura, e decisão que não conflita com o ARCH.md nem com o harness é da sessão. [docs/harness/regras/backlog.md:93-94]

### arquivo-env-do-stack
- `doc-031` (seguranca, hard) O .env de stack com segredo fica em ~/.config/<stack>/.env, fora do repo, passado ao Docker por --env-file, sem o segredo no comando nem no log. [docs/glossario.md:529-534]
- `reg-190` (harness, hard) O .env com segredo fica fora do repositório, em ~/.config/<stack>/.env, e entra no compose por --env-file, porque a varredura de segredos lê a pasta crua e um .env ignorado ainda aparece nela. [docs/harness/regras/operacao.md:41-43]

### autonomia-tecnologica
- `doc-005` (outro, hard) Autonomia tecnológica é ter a própria tecnologia sob controle, entender o risco, escolher o que delegar e poder retroceder, com a segurança antes de tudo. [docs/glossario.md:148-155]
- `raiz-005` (manifesto, hard) O projeto respeita o MANIFESTO do Autonomia Tecnológica. [MANIFESTO.md:11-11]
- `raiz-006` (manifesto, None) Autonomia Tecnológica é a teoria de controlar a própria tecnologia sem virar especialista nem entregar controle por conveniência; autonomia é entender o risco, escolher o que delegar (inclusive à IA) e conseguir retroceder, e a segurança vem antes. [MANIFESTO.md:29-29]
- `raiz-007` (manifesto, None) O redemoinho é a prática da teoria do Autonomia Tecnológica, testada na casa do dono, e quem lê um deve entender a ligação com o outro. [MANIFESTO.md:31-31]
- `raiz-008` (readme, None) O README repete que o redemoinho é a prática da teoria do Autonomia Tecnológica, com a ligação descrita no MANIFESTO. [README.md:10-11]

### bloqueio-de-item
- `har-084` (harness, hard) `blocked: decisão X` marca a decisão grande; a sessão pergunta e, respondida, o item volta para ready. [docs/harness/HARNESS.md:188-188]
- `reg-081` (harness, hard) Item bloqueado não é despachado, mesmo em Refinadas. [docs/harness/regras/backlog.md:129-129]
- `reg-082` (harness, hard) Quem despacha confere os ids no arquivo, não só o Depende de do item. [docs/harness/regras/backlog.md:130-130]

### build-android
- `cam-003` (camada:apps, hard) O build Android é feito por build.py (compila, assina, confere), com APKs em dist/ na raiz do repo, em Java puro, sem AndroidX e sem Gradle. [docs/apps/ARCH.md:11-12]
- `cam3-014` (camada:apps, hard) Os apps Android saem em dist/ na raiz do repo, levados ao celular pelo Syncthing, e o app Linux é pacote Python com serviço de usuário e superfície na Waybar e no redemoinho-cli. [docs/apps/apps.md:3-6]

### caixa-da-sessao
- `har-102` (harness, hard) A caixa dá leitura e escrita no próprio repositório, só leitura das pastas XDG da pessoa fora dele, e o código do workspace é read-only. [docs/harness/HARNESS.md:225-225]
- `reg-121` (harness, None) Hoje não há caixa: a política de capacidades foi removida e o agente roda com a conta da pessoa. [docs/harness/regras/glossary.md:43-44]
- `reg-141` (harness, None) Quando a caixa de SO existir, a LLM roda com usuário próprio separado da pessoa e a allowlist vale por usuário, sessão e pasta; na primeira versão a caixa é a política de harness e não existe permissão implícita. [docs/harness/regras/isolamento.md:21-23]
- `reg-142` (harness, hard) Dentro do repositório a sessão lê e escreve qualquer arquivo, mas pergunta antes no que for crítico, e fora do repositório não há acesso salvo leitura das pastas XDG da pessoa. [docs/harness/regras/isolamento.md:27-29]
- `reg-145` (harness, None) A caixa é imposta pelo SO, por usuário, ACL ou namespace, quando a plataforma permitir, e na primeira versão é a política de harness da pasta do repositório, declarada como atrito; Windows e corporativo podem não permitir usuário à parte e ali a política de harness continua sendo a caixa disponível. [docs/harness/regras/isolamento.md:34-37]
- `reg-268` (harness, hard) A sessão age só nesta máquina: repositório, inclusive backlog com os arquivos de sessão, /tmp e ~/.config. [docs/harness/regras/sessoes.md:262-263]

### categorias-do-backlog
- `har-082` (harness, hard) As categorias fixas são Segurança (freio em código), HARNESS.md (regra escrita) e Arquitetura (camadas, dono único, eventos, UI, ciclo de vida e dívida de desenho), com freio em tests/test_architecture.py. [docs/harness/HARNESS.md:185-186]
- `reg-156` (harness, hard) Item do backlog que reduz risco e vira freio em código fica no BACKLOG.md sob a categoria fixa Segurança. [docs/harness/regras/isolamento.md:67-68]

### causa-do-problema
- `reg-272` (harness, hard) Em falha de tarefa, a sessão lê o backlog/sessoes.log e o arquivo saida= da linha de erro antes de diagnosticar, e sem a saída diz que a causa é hipótese. [docs/harness/regras/sessoes.md:272-274]
- `reg-278` (harness, hard) Ao acordar por 20, a sessão lê o arquivo saida= antes de diagnosticar e sem ele diz que a causa é hipótese; tarefa admin ela não reexecuta e o conserto vai para a sessão. [docs/harness/regras/sessoes.md:299-301]
- `svc-155` (camada:tools, None) Cada cliente tem a própria lista de palavras, e o ltex-ls-plus aplica dicionário e regras desligadas localmente mesmo apontando para o servidor. [docs/tools/text-review.md:22-24]

### chave-nunca-no-ambiente
- `har-113` (harness, hard) Chave nunca está nas settings geradas; a settings só aponta para o cofre. [docs/harness/HARNESS.md:244-244]
- `har-176` (harness, hard) O workspace pode gerar e gerenciar as settings do agente, exceto as chaves de API e tokens de provedor, que nunca moram no ambiente e só são apontadas. [docs/harness/ORIGEM.md:134-134]
- `reg-209` (harness, hard) Chave de acesso nunca vive dentro do ambiente: API key, token de provedor e credencial equivalente não moram na pasta de trabalho, em repositório nem nas settings do workspace. [docs/harness/regras/segredos.md:16-20]
- `reg-210` (harness, hard) As settings podem apontar para onde a chave está, um cofre ou canal externo, nunca conter o valor, e a chave entra no processo só na hora de subir o agente, vinda de fora. [docs/harness/regras/segredos.md:17-20]
- `reg-211` (harness, hard) O valor não passa pela sessão, nem por argumento de processo, nem pelo histórico do shell, e a chave que já existe pode ser reescrita pelo mesmo caminho. [docs/harness/regras/segredos.md:21-22]
- `svc-039` (camada:services, hard) A chave master de restauração nunca passa por argv, saída, log ou arquivo claro na pasta de trabalho. [docs/services/backup.md:147-149]

### chave-ssh-da-pessoa
- `arq-017` (arch, hard) A chave de acesso às máquinas é da pessoa; a sessão de IA não tem chave nem acesso remoto. [ARCH.md:65-65]
- `reg-270` (harness, hard) A chave SSH da pessoa tem passphrase e não há ssh-agent, então nunca se usa BatchMode=yes nem teste prévio de SSH que proíba pedir senha, e o git/ssh pede a passphrase no terminal. [docs/harness/regras/sessoes.md:270-271]

### chaves-do-painel
- `cam-007` (camada:apps, hard) O enrollment do painel é feito no desktop por tools/painel-enroll; o app recebe só o certificado emitido, nunca a chave da CA, e as chaves do aparelho ficam no AndroidKeyStore. [docs/apps/ARCH.md:18-21]
- `cam3-027` (camada:apps, hard) O app usa duas chaves ECDSA P-256 no Keystore: painel-gate para o desbloqueio biométrico por operação e painel-device para o certificado mTLS sem biometria; a chave privada nunca sai do Keystore. [docs/apps/painel.md:23-34]
- `sec-054` (seguranca, None) Do mobile para a API do painel, a travessia usa tailnet, certificado X.509, Keystore com biometria, revogação e payload cifrado, com nonce de uso único, ECDH P-256 com HKDF e AES-GCM, TTL de 180 dias. [SECURITY.md:219-219]
- `sec-068` (seguranca, hard) O enrollment do painel tem raiz no desktop: o mobile gera o par no Keystore, manda CSR PKCS#10 com nonce de uso único, o desktop aprova e assina o X.509 com a CA local, e a API só verifica cadeia, validade e revogação; a aprovação do desktop é o segundo fator. [SECURITY.md:337-340]
- `sec-070` (seguranca, hard) O certificado do painel tem TTL de 180 dias, a revogação é feita pelo desktop e a API recusa certificado revogado ou expirado; perda ou troca de aparelho revoga o certificado antes de emitir outro. [SECURITY.md:344-346]

### ci-github-actions
- `doc-045` (outro, hard) A CI instala as três ferramentas de deps/dev.txt, roda make lint primeiro e só depois a matriz de testes, com um make test-<pasta> por suíte. [docs/development.md:21-23]
- `raiz-066` (readme, hard) A CI roda em GitHub Actions (.github/workflows/ci.yml), com a mesma sequência do make test numa matriz por suíte, mais gitleaks. [README.md:110-111]

### cli-nunca-root
- `arq-110` (arch, hard) A CLI redemoinho nunca roda como root: o privilégio fica dentro do Ansible, com become por tarefa, e o deploy pede a senha só aí; admin na sessão é só para pacote ou serviço, e o backlog --check recusa o contrário. [ARCH.md:389-389]
- `reg-241` (harness, hard) Admin true é só para comando que já precisa de root, como pacote e serviço, e a CLI redemoinho nunca roda como root: o privilégio fica dentro do Ansible com become, e o --check recusa a combinação. [docs/harness/regras/sessoes.md:157-158]

### cli-unica
- `arq-175` (arch, hard) Só existe uma CLI, redemoinho, e ela faz tudo do ambiente em linha de comando (harness, tema, menu, backlog e deploy); não existem as CLIs workspace nem ai-workspace, e o código mora em tools/redemoinho-cli/. [ARCH.md:454-454]
- `doc-039` (outro, hard) A CLI redemoinho é um despachante que só roda os nomes listados em commands.json e cuida de harness, ganchos, doctor, backlog e tema. [docs/glossario.md:914-919]

### coacao-fisica-fora-do-modelo
- `raiz-020` (manifesto, hard) Coação física contra o dono não faz parte do modelo de ameaça. [MANIFESTO.md:15-15]
- `sec-004` (seguranca, hard) Coação física contra o dono, como sequestro, tortura ou ameaça para obter senha, fica fora do modelo de ameaça. [SECURITY.md:18-19]

### codigo-do-workspace-protegido
- `har-032` (harness, hard) O código do workspace é protegido: só a sessão com root nele escreve. [docs/harness/HARNESS.md:73-73]
- `har-180` (harness, hard) Código do workspace e repositório irmão continuam read-only, segredo em claro continua proibido, comando administrativo continua decisão da pessoa e comunicação entre sessões exige autorização dela. [docs/harness/ORIGEM.md:140-140]
- `reg-018` (harness, hard) O código do workspace é caminho protegido: nenhuma sessão escreve nele, exceto a sessão cujo root é o próprio código do workspace; leitura é permitida. [docs/harness/regras/ambiente.md:43-44]
- `reg-139` (harness, hard) O código da CLI redemoinho é caminho protegido: só a sessão cujo root é o próprio código do workspace escreve, e leitura é permitida. [docs/harness/regras/isolamento.md:15-16]
- `reg-144` (harness, hard) O código do workspace, tools/redemoinho-cli/ e a cópia instalada, é protegido: só a sessão com root nele escreve. [docs/harness/regras/isolamento.md:32-33]

### codigo-externo-aprovacao
- `doc-042` (outro, hard) Dependência é permitida em qualquer contexto, mas só com a aprovação do dono e a finalidade declarada em deps/. [docs/development.md:6-7]
- `doc-122` (outro, hard) Código externo entra só com aprovação do dono: a sessão propõe o pacote com finalidade, licença, procedência e alternativa sem ele, e só o declara em deps/ depois da resposta. [docs/deps.md:3-7]
- `raiz-028` (manifesto, hard) Código externo é bem-vindo em qualquer linguagem, mas só entra com aprovação do arquiteto, e cada dependência é declarada com sua finalidade. [MANIFESTO.md:18-18]
- `svc-131` (camada:tools, hard) Gerar objeto precisa do build123d via pip, num ambiente isolado fora do repo (~1 GB, sem root), declarado em deps/cad.txt. [docs/tools/model3d.md:81-82]
- `svc-150` (camada:tools, hard) Compor com Presidio, tarja e spaCy é dependência nova e exige aprovação do arquiteto, com pacotes declarados em deps/. [docs/tools/pii-scan.md:199-207]

### codigo-externo-so-com-aprovacao
- `har-015` (harness, hard) Código externo, em qualquer linguagem, só entra com aprovação da pessoa e com a finalidade declarada em deps/. [docs/harness/HARNESS.md:33-34]
- `reg-033` (harness, hard) Código externo só entra com a aprovação da pessoa, e a sessão propõe a dependência como decisão na fila sem instalá-la antes da resposta. [docs/harness/regras/autonomia.md:35-37]

### comando-para-a-pessoa-via-pendencia
- `har-047` (harness, hard) Todo comando que a pessoa precisa rodar (push, acesso remoto, root, o que só ela edita) vai para backlog/sessao-<slug>.json, nunca para o chat colar em outro terminal. [docs/harness/HARNESS.md:111-113]
- `reg-104` (harness, hard) Quando a sessão precisa que a pessoa rode algo no terminal, escreve backlog/sessao-<slug>.json, nunca um comando para colar no chat. [docs/harness/regras/conversa.md:41-44]
- `reg-271` (harness, hard) Push e qualquer comando que a pessoa precisa rodar vão para a fila e não para o chat. [docs/harness/regras/sessoes.md:272-273]

### componente-maduro-antes
- `arq-125` (arch, soft) A interface unificada Linux/Android usa componente maduro antes de Python próprio, e o gerador de tema é declarativo e enxuto, não um script grande feito à mão. [ARCH.md:404-404]
- `har-012` (harness, soft) A autonomia prefere componente maduro a código próprio e mais declarativo (tema, ícone, markdown, config) a menos código; código é bem-vindo quando necessário, com o motivo. [docs/harness/HARNESS.md:27-29]
- `reg-025` (harness, hard) Antes de escrever código, a sessão procura o componente maduro que já resolve o caso: biblioteca, plugin, tema ou comando do sistema. [docs/harness/regras/autonomia.md:16-17]
- `svc-148` (camada:tools, hard) Antes de detector próprio avalia-se ferramenta madura por documentação e código, sem instalar nem rodar contra dado real. [docs/tools/pii-scan.md:100-104]

### config-e-estado
- `arq-055` (arch, None) O ARCH.md lista, por arquivo, o dono do formato e os escritores do estado, e cada ficha de camada repete só os arquivos do próprio domínio. [ARCH.md:237-256]
- `har-135` (harness, hard) A seção Config e estado declara, para cada arquivo, o dono do formato e os escritores. [docs/harness/arch-format.md:44-44]

### conflito-com-secao
- `arq-079` (arch, hard) Pedido novo do arquiteto que conflite com seção existente faz a sessão apontar o conflito e esperar a decisão, sem reescrever a seção por conta própria. [ARCH.md:317-318]
- `reg-063` (harness, hard) Pedido novo do arquiteto que conflite com seção do ARCH.md é avisado antes de executar. [docs/harness/regras/backlog.md:81-81]

### contexto-separado
- `har-004` (harness, hard) O contexto é separado por repositório, por sessão e por ferramenta. [docs/harness/HARNESS.md:9-9]
- `reg-109` (harness, soft) Separar o contexto por repositório, sessão e ferramenta reduz custo e retrabalho, mantém regra e permissão no lugar certo e preserva o foco. [docs/harness/regras/glossary.md:11-12]
- `reg-134` (harness, None) Separar contextos por repositório e por sessão evita confusão, custo e perda de segurança. [docs/harness/regras/glossary.md:78-79]

### contrato-agnostico-a-ferramenta
- `arq-203` (arch, hard) O contrato entre sessão e pessoa é agnóstico à ferramenta de sessão: só arquivo (backlog/*.json, log, decisões e BACKLOG.md) e CLI (--check e --wait com código de saída), sem mecanismo de uma ferramenta no contrato. [ARCH.md:482-482]
- `reg-213` (harness, hard) O contrato entre sessão e pessoa é só arquivo e linha de comando, com backlog/*.json, log, decisões, BACKLOG.md escrito pela CLI, --check e --wait, e nada depende de uma ferramenta de sessão. [docs/harness/regras/sessoes.md:11-13]
- `reg-279` (harness, hard) O contrato vale igual para toda ferramenta de sessão, e o texto de regra não cita ferramenta fora da seção Por ferramenta. [docs/harness/regras/sessoes.md:305-306]

### coordenacao-de-sessoes
- `arq-205` (arch, hard) A coordenação entre sessões é pelos arquivos: o BACKLOG.md só muda pela CLI, sob flock e releitura, com id pelo código e reserva Sessão por item, e o log de eventos fica na pasta de sessões do repo. [ARCH.md:484-484]
- `reg-154` (harness, hard) Toda comunicação entre agentes é autorizada pela pessoa no agente que recebe, e a sessão que recebe só executa depois da autorização; recusa, expiração ou ausência de pessoa não executa nem deixa efeito. [docs/harness/regras/isolamento.md:60-62]
- `reg-273` (harness, hard) Dependência entre sessões, como ssh_config e chave_nas antes do push, vai nomeada, com o arquivo de cada uma, na mensagem à pessoa e no próprio arquivo. [docs/harness/regras/sessoes.md:275-276]

### crossing-sem-rede-ip
- `cam-015` (camada:apps, None) O app crossing/ não usa serviço externo: dois ESP32-S3 ligados direto, fora da rede IP. [docs/apps/ARCH.md:51-51]
- `cam3-020` (camada:apps, hard) O link entre os dois dongles é ponto a ponto fora da rede IP, sem porta aberta, Wi-Fi associado, roteador ou VPN, e foi escolhido por segurança. [docs/apps/crossing.md:15-17]

### custo-no-commit
- `har-099` (harness, soft) Registrar tokens e retrabalho no commit quando disponível. [docs/harness/HARNESS.md:219-219]
- `har-110` (harness, soft) O custo entra no corpo do commit quando disponível. [docs/harness/HARNESS.md:238-238]
- `reg-092` (harness, soft) Custo de tokens e retrabalho é registrado no corpo do commit quando disponível. [docs/harness/regras/commits.md:14-14]

### decisao-do-conjunto
- `har-061` (harness, hard) As decisões são tomadas pelo conjunto, não por "não foi esta sessão". [docs/harness/HARNESS.md:148-148]
- `reg-103` (harness, hard) Decisões e entregas de sessões anteriores, de outros agentes e de itens já refinados também são da entidade que trabalha, e a sessão responde pelo conjunto sem se defender com 'não foi esta sessão'. [docs/harness/regras/conversa.md:36-37]

### decisao-pequena-pelo-padrao
- `har-046` (harness, hard) Dúvida menor: a sessão escolhe o padrão recomendado, registra `Decidido (pela sessão, por padrão)` no item ou no commit e segue; a pessoa veta no PR. [docs/harness/HARNESS.md:109-110]
- `reg-068` (harness, soft) Decisão pequena: a sessão escolhe o padrão recomendado e registra no item ou no commit 'Decidido (pela sessão, por padrão): <decisão>, <motivo curto>', e a pessoa veta no PR. [docs/harness/regras/backlog.md:95-96]

### dependencia-declarada-em-deps
- `arq-021` (arch, hard) deps/ tem um arquivo por ecossistema, cada pacote com a finalidade no comentário e só o que o dono aprovou; pacote sem finalidade ou sem aprovação é proibido. [ARCH.md:83-83]
- `arq-105` (arch, soft) Pacote de repositório oficial é o padrão; AUR só quando não houver alternativa oficial, com o motivo registrado no item. [ARCH.md:384-384]
- `doc-123` (outro, hard) Cada pacote tem, na linha de cima, um comentário com a finalidade no arquivo de deps. [docs/deps.md:6-7]
- `reg-034` (harness, hard) Toda dependência aprovada fica declarada em deps/ com a finalidade ao lado, uma linha de comentário por pacote ou grupo, e dependência sem finalidade escrita é dívida. [docs/harness/regras/autonomia.md:38-39]

### dependencias-de-sistema-declaradas
- `har-026` (harness, hard) Cada projeto declara as dependências de sistema (pacotes Arch) num arquivo legível do próprio repositório. [docs/harness/HARNESS.md:59-61]
- `reg-009` (harness, hard) Cada projeto e cada fatia declara as dependências de sistema em pacotes Arch num arquivo legível do próprio repositório. [docs/harness/regras/ambiente.md:20-21]

### deploy-caminho-principal
- `arq-189` (arch, hard) redemoinho deploy <host> (nas, vps e desktop) é o ponto único de deploy do ambiente, casca na CLI sobre Ansible com playbooks públicos e inventário na instância, e substitui o deploy_kit. [ARCH.md:468-468]
- `doc-025` (outro, hard) O Ansible é o motor de deploy com roles genéricos e dados reais na instância; nada roda sozinho, a pessoa escolhe o comando. [docs/glossario.md:405-411]
- `raiz-062` (readme, hard) O caminho principal de deploy é redemoinho deploy <host> (nas, vps, desktop), com --check para ver o que muda antes de aplicar. [README.md:99-101]
- `reg-263` (harness, hard) O deploy é manual e da pessoa: a sessão prepara e a pessoa roda, pela fila. [docs/harness/regras/sessoes.md:250-250]

### deploy-do-nas
- `cam-021` (camada:services, hard) O deploy no NAS é pelo clone /srv/redemoinho com pull --ff-only; o caminho principal é redemoinho deploy nas, sem bare nem hook post-receive. [docs/services/ARCH.md:18-20]
- `cam3-008` (camada:ansible, None) O NAS usa o playbook próprio nas.yml com os roles nas e nas_nut, o manifesto da instância e tags que só estreitam; o firewall só age com nas_firewall_src e o nut só com nas_nut_enabled. [docs/ansible/ansible.md:53-61]
- `cam3-157` (camada:hosts, hard) O padrão do NAS é Ansible com nas.yml e os roles nas e nas_nut, dados no manifesto da instância e variáveis em instance/hosts/nas/ansible; nada é aplicado sozinho. [docs/hosts/nas.md:14-27]
- `doc-032` (outro, hard) A chave SSH de deploy do NAS é só de leitura, fica fora do repo, e o deploy é feito no desktop com python3 hosts/nas/deploy.py --apply. [docs/glossario.md:536-541]

### descartar-sessao
- `arq-206` (arch, hard) Descartar sessão é da pessoa, na tela ou com discard e a palavra digitada no terminal dela: saem o JSON e as saídas, ficam log e decisões, e o --wait de quem esperava sai com 40; a sessão de IA limpa só os próprios arquivos. [ARCH.md:485-485]
- `reg-130` (harness, None) Descartar sessão é a pessoa apagar uma sessão que não faz mais sentido, e log e decisões ficam. [docs/harness/regras/glossary.md:68-68]
- `reg-257` (harness, hard) A pessoa descarta uma sessão que não faz mais sentido pela tela ou com redemoinho backlog discard <sessão>, e o aviso vermelho lista o que sai e só apaga depois de digitar confirmar, ficando o log e as decisões como histórico. [docs/harness/regras/sessoes.md:231-234]
- `reg-258` (harness, hard) A tela separa as sessões em Abertas e Finalizadas, tudo fechado e nada falhou, e em Finalizadas o Del apaga pelo mesmo descarte, mas em sessão aberta ou com falha o Del não apaga e vale o x. [docs/harness/regras/sessoes.md:235-238]
- `reg-259` (harness, hard) Descartar é da pessoa, e sem terminal, como no shell de um agente, o comando recusa. [docs/harness/regras/sessoes.md:239-239]

### desenvolvedor-abaixo-do-ambiente
- `har-010` (harness, hard) O desenvolvedor está abaixo do ambiente de trabalho: quem não pediu para alterá-lo o respeita. [docs/harness/HARNESS.md:25-25]
- `reg-112` (harness, soft) O desenvolvedor está abaixo do ambiente de trabalho, que é a base estável a ser respeitada por quem não pede para alterá-lo, e a autonomia vem com risco assumido, tendo ler o código como contrapartida. [docs/harness/regras/glossary.md:17-19]

### desktop-sem-caddy
- `cam-039` (camada:hosts, hard) O desktop não tem Caddy (decisão do arquiteto); o caddy-sync.sh da pasta é o do NAS. [docs/hosts/ARCH.md:60-60]
- `cam3-135` (camada:hosts, hard) Pela decisão do arquiteto o desktop não roda Caddy: a entrada da rede é o Caddy do NAS e a alternativa cai na VPS. [docs/hosts/desktop.md:3-6]
- `doc-022` (arch, hard) Por decisão do arquiteto, o desktop não roda Caddy; a entrada da rede é o Caddy do NAS. [docs/glossario.md:334-339]

### detalhe-por-camada
- `doc-088` (outro, hard) Tudo que descreve uma camada, host, serviço ou ferramenta mora em docs/; o código e os artefatos continuam na pasta da camada. [docs/index.md:11-13]
- `har-067` (harness, hard) O mínimo é camadas separadas e dono único por efeito, e desenho de tela só na camada de desenho. [docs/harness/HARNESS.md:159-159]
- `raiz-045` (readme, hard) O detalhe de cada camada mora no ARCH.md da própria pasta; o contrato do repo (dependências, eventos, decisões do arquiteto) fica no ARCH.md da raiz. [README.md:37-39]

### direcao-de-dependencia
- `arq-023` (arch, hard) Camada de baixo não importa camada de cima e ciclo entre camadas é proibido; ciclo dentro da mesma camada só com import local e motivo declarado no arquivo. [ARCH.md:96-109]
- `cam-010` (camada:apps, hard) apps/ não importa dotfiles/ nem tools/; o front que o app abre é de hosts/, consumido por URL. [docs/apps/ARCH.md:30-30]
- `cam-024` (camada:services, hard) services/ pode ler dotfiles/ (segredos e pkg/) mas nunca escrever nele, e não conhece nem importa hosts/. [docs/services/ARCH.md:25-25]
- `cam-036` (camada:hosts, hard) hosts/ não importa código de outra camada; a referência é por caminho. [docs/hosts/ARCH.md:26-26]
- `cam-046` (camada:tools, hard) tools/ é folha: não importa apps/, brand/, dotfiles/ nem services/. [docs/tools/ARCH.md:14-14]
- `cam-063` (camada:dotfiles, hard) dotfiles/ não importa apps/; o tema vem de brand/dist/. [docs/dotfiles/ARCH.md:19-19]
- `cam-070` (camada:brand, hard) brand/ é a montante de todas as superfícies visuais: cor, ícone e geometria nascem ali e o consumidor só lê o artefato. [docs/brand/ARCH.md:9-10]
- `cam-075` (camada:brand, hard) brand/ não importa apps/, dotfiles/, hosts/, services/ nem tools/, e nenhum consumidor escreve em brand/. [docs/brand/ARCH.md:26-27]
- `har-139` (harness, hard) A direção permitida é de cima para baixo e a proibida é de baixo para cima, então camada de baixo não importa camada de cima. [docs/harness/arch-format.md:60-61]
- `har-140` (harness, hard) Ciclo entre camadas diferentes é proibido, e ciclo dentro da mesma camada só com import local e motivo declarado; src/ não importa tests/ nem a pasta do harness. [docs/harness/arch-format.md:62-64]

### divisao-arquiteta-ia
- `arq-091` (arch, hard) O dono decide segurança e arquitetura e diz quanto de abstração delega; a IA implementa, testa, pesquisa alternativas e propõe, o dono decide se usa, e código externo só entra com aprovação e finalidade em deps/. [ARCH.md:370-370]
- `doc-004` (outro, hard) O arquiteto decide segurança e arquitetura e define quanto de abstração delega; a IA responde pelo código (implementa, testa, pesquisa e propõe). [docs/glossario.md:138-146]
- `doc-087` (readme, None) Quase todo o conteúdo é gerado por IA; segurança e arquitetura são decididas pela pessoa, e o resto ela revisa por exceção. [docs/index.md:7-9]
- `har-013` (harness, hard) A pessoa é arquiteta: a decisão grande (desenho em ARCH.md, harness, segurança, irreversível ou externo) é dela, e a decisão de implementação é da IA, que decide e segue sem pedir autorização. [docs/harness/HARNESS.md:30-31]
- `reg-031` (harness, hard) A pessoa decide segurança e arquitetura sempre, e diz quanto de abstração aceita deixar para a IA. [docs/harness/regras/autonomia.md:32-32]
- `reg-095` (harness, hard) Grande decisão é da pessoa: desenho, harness, segurança, superfície e o que é irreversível ou externo; a sessão propõe, mostra o custo e espera. [docs/harness/regras/conversa.md:12-13]
- `reg-117` (harness, None) O arquiteto é a pessoa dona do ambiente, decide segurança e arquitetura sempre, diz quanto de abstração delegar e decide se usa o que a IA propõe. [docs/harness/regras/glossary.md:32-34]

### documentos-da-pessoa
- `arq-018` (arch, hard) Documentos pessoais (compras, garantias, notas) ficam em ~/Documentos, fora do repo. [ARCH.md:70-70]
- `arq-115` (arch, hard) Compra de hardware e failover (roteador, 4G, caixa do S24) mora em ~/Documentos, não no backlog. [ARCH.md:394-394]
- `arq-188` (arch, hard) ~/Biblioteca passa a ser ~/Documentos, e o que cada pasta XDG pode receber e como ela conversa com o Redemoinho fica por decidir. [ARCH.md:467-467]
- `har-031` (harness, hard) Arquivo geral sem relação direta com o projeto mora em ~/Documentos, na pasta do assunto, e em dúvida a sessão pergunta; ~/Documentos é dado da pessoa e só recebe o que ela mandou salvar. [docs/harness/HARNESS.md:70-72]
- `har-182` (harness, hard) Nota, imagem e dado sem relação direta com o projeto vão para ~/Documentos na pasta do assunto, não para a raiz do repositório nem para pasta livre, e em dúvida a sessão pergunta em vez de escolher. [docs/harness/ORIGEM.md:141-141]
- `reg-015` (harness, hard) O ~/Documentos é o dado e o conhecimento da pessoa, sincronizado e versionado à parte do repositório, e não recebe agente. [docs/harness/regras/ambiente.md:34-35]
- `reg-016` (harness, soft) Arquivo geral sem relação direta com o projeto vai para o ~/Documentos, na pasta do assunto, e em dúvida a sessão pergunta. [docs/harness/regras/ambiente.md:36-37]
- `reg-017` (harness, hard) A sessão só põe no ~/Documentos o que a pessoa pediu para salvar, e não move nem organiza esses arquivos por conta própria. [docs/harness/regras/ambiente.md:38-39]

### dono-da-prioridade
- `har-080` (harness, hard) Prioridade (P0 a P3) e ordem são da IA, que define, reordena e refina sem perguntar; a pessoa pode priorizar algo por cima e o Decidido dela vence. [docs/harness/HARNESS.md:181-182]
- `reg-050` (harness, hard) Prioridade e ordem são da IA, que define, reordena quando o plano muda e não pergunta prioridade; a regra dos pilares não é ela que muda. [docs/harness/regras/backlog.md:53-54]
- `reg-051` (harness, hard) A pessoa pode priorizar algo por cima, e o Decidido dela vence a prioridade e a ordem da IA. [docs/harness/regras/backlog.md:56-56]

### dono-decide-seguranca-arquitetura
- `doc-003` (arch, hard) Mudança que toca o desenho é decisão da pessoa arquiteta. [docs/glossario.md:132-134]
- `har-014` (harness, hard) Segurança e arquitetura são sempre da pessoa, que diz quanto de abstração delega; a IA responde pelo código e pesquisa alternativas. [docs/harness/HARNESS.md:32-33]
- `raiz-024` (manifesto, hard) O arquiteto decide segurança e arquitetura sempre, sem delegar, e diz em cada assunto quanto de abstração a IA pode assumir. [MANIFESTO.md:17-17]
- `raiz-026` (readme, hard) Quem decide é a pessoa, via redemoinho backlog; segurança e arquitetura são sempre dela e o código é da IA. [README.md:13-15]

### dono-do-backlog
- `arq-063` (arch, hard) O BACKLOG.md é um arquivo local e não versionado, com id global e Próximo id no topo, e entrega concluída sai do arquivo. [ARCH.md:277-279]
- `arq-176` (arch, hard) O BACKLOG.md não é versionado: fica na raiz do checkout, gitignored, e o histórico do que fechou fica no commit da entrega. [ARCH.md:455-455]
- `doc-006` (outro, hard) As sessões só alteram o BACKLOG.md pela CLI redemoinho backlog (add, set, take, release, done), para duas sessões não pisarem uma na outra. [docs/glossario.md:157-166]
- `har-078` (harness, hard) A sessão não edita o BACKLOG.md à mão: usa `redemoinho backlog add|set|take|release|done`, que trava, relê, atribui o id pelo código e reserva por sessão; item com `Sessão:` de outra sessão não se pega. [docs/harness/HARNESS.md:178-179]
- `reg-040` (harness, hard) A sessão não edita o BACKLOG.md à mão: usa redemoinho backlog add, set, take, release e done, e o id vem do Próximo id atribuído pelo código. [docs/harness/regras/backlog.md:29-31]
- `reg-041` (harness, hard) Cada escrita trava o arquivo com flock, relê sob a trava, grava por troca atômica, anota uma linha em backlog.log, e se o arquivo mudou à mão no meio nada é gravado e a sessão roda de novo. [docs/harness/regras/backlog.md:32-34]
- `reg-127` (harness, None) O backlog é o arquivo de tarefas abertas de cada repositório e muda só por redemoinho backlog add, set, take, release e done. [docs/harness/regras/glossary.md:64-64]

### dono-do-cofre-de-segredos
- `arq-016` (arch, hard) Senhas, chaves e tokens das máquinas ficam no cofre cifrado da instância, aberto por chave que mora fora do repo, e tools/secrets grava cifrado. [ARCH.md:62-62]
- `cam-065` (camada:dotfiles, hard) O cofre instance/dotfiles/secrets.enc.yaml (sops + age) é a persistência da camada e nenhum outro arquivo escreve nele. [docs/dotfiles/ARCH.md:30-30]

### dono-unico-por-efeito
- `arq-028` (arch, hard) Cada efeito tem um dono único e o resto pede a ele, com o detalhe de cada dono no ARCH.md da camada. [ARCH.md:111-113]
- `cam-011` (camada:apps, hard) Cada efeito de apps tem dono único: build.py/entry point (build), make_theme.py via android_theme.py (tema), brand_icon.py (ícone), strings.xml ou docs/apps/apps.md (texto), config.json (config). [docs/apps/ARCH.md:34-42]
- `cam-027` (camada:services, hard) Cada efeito de services tem dono único: o doc do stack é o único ponto de chamada externa, compose.yaml configura, .env em ~/.config/<stack>/ guarda o segredo. [docs/services/ARCH.md:34-40]
- `cam-035` (camada:hosts, hard) Cada host declara o que é dele; hosts/ não comanda serviço de outra máquina. [docs/hosts/ARCH.md:25-25]
- `cam-038` (camada:hosts, hard) Donos de efeito de hosts: scripts/ da máquina (escrita), tools/deploy-kit (plano de deploy), services.yaml (catálogo), render.py+gates.py (Caddy da casa), systemd/ (units). [docs/hosts/ARCH.md:34-40]
- `cam-050` (camada:tools, hard) Donos de efeito de tools: jev.py é o único ponto de chamada externa (Jev), redemoinho-cli é dono de config e estado de ai-workspace, request-secret.sh grava o cofre. [docs/tools/ARCH.md:30-35]
- `cam-064` (camada:dotfiles, hard) Donos de efeito de dotfiles: redemoinho theme (tema), link-configs.sh (ponteiros), manifest.yaml + apply-env.py (variável e segredo), pkg-snapshot.sh (pacotes). [docs/dotfiles/ARCH.md:23-29]
- `cam-076` (camada:brand, hard) Donos de efeito de brand: tokens.json (cor, fonte única), SVG validado por make_*.py (ícones), make_wallpaper.py, make_icon_theme.py, kvaesitso_backup.py. [docs/brand/ARCH.md:33-39]
- `cam-089` (camada:ansible, hard) Cada efeito tem role dono: firewall, bootstrap/base/ssh_lock, tailnet, secrets, stacks, checkout, roles desktop_* e vps_host, nas e nas_nut. [docs/ansible/ARCH.md:33-45]
- `cam-100` (camada:workshop, hard) A recomendação de ferramenta ou insumo tem dono único: o arquivo da atividade em docs/workshop/<atividade>.md. [docs/workshop/ARCH.md:38-38]
- `doc-007` (arch, hard) Cada efeito (escrever arquivo, formatar caminho, mostrar texto, chamar serviço externo) tem um único trecho de código que o produz, e o resto pede a ele. [docs/glossario.md:168-175]
- `har-016` (harness, hard) A LLM muda rápido, então o ambiente limita o espalhamento com choke points (dono único por efeito) e com o ARCH.md. [docs/harness/HARNESS.md:35-36]
- `har-141` (harness, hard) Todo efeito tem um dono no código e o resto pede a ele; a pergunta é "quem pode produzir este efeito?", não "este código é igual?". [docs/harness/arch-format.md:68-69]
- `har-142` (harness, hard) O ARCH.md lista ao menos os donos de texto ao usuário, chamada a serviço externo, escrita de arquivo, formatação de caminho, persistência e i18n, com o dono e como se pede a ele. [docs/harness/arch-format.md:68-78]
- `har-143` (harness, hard) Antes de criar um segundo lugar que produz o efeito, altere o dono; cópia só vale como exceção declarada no próprio arquivo, com o motivo. [docs/harness/arch-format.md:78-79]
- `har-152` (harness, hard) A regra de dono único vale junto com o HARNESS.md instalado, que vence em segurança, isolamento e no que ele já declara. [docs/harness/choke-point.md:3-4]
- `har-154` (harness, hard) Se importar o dono custa caro, o dono está no lugar errado: conserte o dono, não copie; cópia só vale como exceção declarada no próprio arquivo, com o motivo. [docs/harness/choke-point.md:13-14]
- `har-181` (harness, hard) A regra de dono único por efeito mora no harness adicional do projeto (choke-point.md), e o HARNESS geral só declara que o projeto pode ter harness próprio, com freio em teste de arquitetura de allowlist que só encolhe. [docs/harness/ORIGEM.md:139-139]
- `reg-113` (harness, hard) Choke point, o dono único por efeito, mantém o efeito no lugar contra o espalhamento da mudança, e o ARCH.md dá o mapa das camadas para revisar. [docs/harness/regras/glossary.md:20-21]
- `reg-125` (harness, None) O choke point é o único ponto que desenha, chama tmux, escreve arquivo ou formata caminho, e o resto pede a ele. [docs/harness/regras/glossary.md:54-56]

### duvida-e-decisao-na-pendencia
- `har-044` (harness, hard) Pergunta grande vira decisão na fila, com opções objetivas, a recomendada primeiro e uma dúvida por decisão. [docs/harness/HARNESS.md:105-106]
- `har-056` (harness, hard) A interação com a pessoa passa sempre por `redemoinho backlog`: pergunta, escolha e confirmação não usam a enquete nem o questionário da ferramenta de IA, só a fila. [docs/harness/HARNESS.md:137-138]
- `har-057` (harness, hard) Precisar de resposta já é a razão de ir para a fila, então a sessão não pergunta no chat se deve levar algo para lá nem pede resposta por enquete; escreve a decisão e segue com o que não depende dela. [docs/harness/HARNESS.md:139-141]
- `reg-099` (harness, hard) Pergunta à pessoa vira decisão em backlog com opções objetivas, a recomendada primeiro, a pergunta completa e a consequência, e o chat leva só uma linha apontando a tela. [docs/harness/regras/conversa.md:26-27]
- `reg-101` (harness, hard) A sessão não pergunta no chat se deve levar algo para a fila, porque precisar de resposta já é o motivo. [docs/harness/regras/conversa.md:30-30]
- `reg-267` (harness, hard) Pergunta à pessoa é decisão da fila, e a sessão não pergunta no chat se deve levar algo para a sessão. [docs/harness/regras/sessoes.md:260-261]

### entrada-dos-agentes
- `doc-009` (harness, hard) Arquivo de entry point exigido por ferramenta (como CLAUDE.md) não tem regra própria: só aponta para o HARNESS.md, para não haver duas fontes que divergem. [docs/glossario.md:185-191]
- `raiz-080` (harness, hard) Agentes (Claude Code, OpenCode e Codex) leem primeiro o README.md da raiz e depois seguem o HARNESS.md instalado em ~/.local/share/ai-workspace/harness/; AGENTS.md só direciona e não carrega regra. [AGENTS.md:3-9]

### espaco-antes-de-download
- `har-121` (harness, hard) Conferir espaço antes de download, e dado pesado fica no disco de dados. [docs/harness/HARNESS.md:262-262]
- `reg-178` (harness, hard) Antes de baixar algo grande, a sessão confere o espaço livre, e download, build, cache grande e dado pesado vão para o disco de dados, não para o do sistema, que é pequeno. [docs/harness/regras/operacao.md:9-10]

### espacos-de-repos
- `arq-204` (arch, hard) O núcleo e cada repo próprio ficam em instance/repos/<nome>/; o backlog é o BACKLOG.md de cada repo, a sessão de outro repo mora em backlog/repos/<nome>/ do núcleo e o multiplexador é ponto de extensão, não dependência. [ARCH.md:483-483]
- `reg-128` (harness, None) O espaço é um repositório próprio na tela redemoinho backlog, o núcleo ou instance/repos/<nome>, com backlog e sessões dele. [docs/harness/regras/glossary.md:65-66]
- `reg-221` (harness, hard) Cada repositório próprio é um espaço com backlog e sessões, o núcleo e cada repo em instance/repos/<nome>/, e só repositório próprio entra: pasta real sem link, da pessoa, checkout git, direto em instance/repos/. [docs/harness/regras/sessoes.md:52-55]
- `reg-222` (harness, hard) Clone de terceiro mora fora de instance/repos e nunca é lido, para que texto alheio não chegue à sessão como se fosse tarefa. [docs/harness/regras/sessoes.md:54-55]
- `reg-225` (harness, soft) O primeiro nível da tela mostra só repositório com tarefa aberta ou sessão não finalizada, esconde o repositório sem nada dizendo quantos estão ocultos, e a/--all mostra todos pela função única backlog_view.merits_attention. [docs/harness/regras/sessoes.md:63-67]

### estado-do-item
- `har-092` (harness, hard) Trabalho entregue por subagente vai para o `Estado` do item (branch, validação, o que falta) antes de encerrar a sessão. [docs/harness/HARNESS.md:205-205]
- `reg-086` (harness, None) O campo Estado do item fica vazio até haver entrega. [docs/harness/regras/backlog.md:142-142]

### estrutura-fixa-da-camada
- `arq-194` (arch, hard) A estrutura por camada é fixa e imposta pelo freio LayerShape: raiz só com pastas de assunto, hosts só desktop, nas e vps, apps com plataforma android/ ou linux/, shared em apps/shared/, um stack por pasta e uma ferramenta por pasta com testes próprios. [ARCH.md:473-473]
- `cam-002` (camada:apps, hard) A raiz de apps/ só tem pastas, nunca arquivo solto; código e teste compartilhados moram em apps/shared/. [docs/apps/ARCH.md:9-10]
- `cam-019` (camada:services, hard) A raiz de services/ só tem pastas, um stack por pasta, nunca arquivo solto. [docs/services/ARCH.md:15-16]
- `cam-032` (camada:hosts, hard) hosts/ só tem desktop, nas e vps; biblioteca não mora aqui (o motor de deploy legado vive em tools/deploy-kit/). [docs/hosts/ARCH.md:17-18]
- `cam-045` (camada:tools, hard) A raiz de tools/ só tem pastas, uma por assunto, nunca arquivo solto. [docs/tools/ARCH.md:12-13]
- `doc-065` (outro, None) As camadas (apps, services, hosts, tools, dotfiles, brand, ansible) têm dono, regra escrita e testes que travam o desenho. [docs/avaliacao-rede-em-pasta.md:15-16]
- `har-136` (harness, hard) Cada camada tem uma tabela com as colunas camada, pasta/arquivos, responsabilidade e proibido. [docs/harness/arch-format.md:48-51]
- `har-137` (harness, hard) Toda pasta e todo módulo de código aparecem em uma camada, com a responsabilidade (o que a camada pode produzir) e o proibido (o que ela não pode). [docs/harness/arch-format.md:53-54]

### evento-sinal-acorda
- `har-131` (harness, hard) A seção Eventos descreve evento, emissor, transporte, consumidor e dono, e o sinal só acorda enquanto o estado vem por releitura; sem barramento ou processo residente, a seção diz isso e lista as leituras sob demanda. [docs/harness/arch-format.md:37-38]
- `reg-274` (harness, hard) Ao escrever uma sessão, a sessão roda redemoinho backlog --wait <sessão> e é acordada quando ele termina, com qualquer ferramenta rodando em segundo plano ou em primeiro plano com --timeout rearmando no 30 e lendo o código de saída. [docs/harness/regras/sessoes.md:280-282]
- `reg-275` (harness, None) O --wait não executa nada: lê a pasta da sessão a cada segundo, para no primeiro evento e imprime uma linha com a sessão e o motivo, e a resposta gravada e a tarefa que falha acordam a sessão na hora. [docs/harness/regras/sessoes.md:282-285]
- `reg-277` (harness, hard) A sessão trata o aviso e rearma o --wait enquanto houver sessão aberta, e resposta que chega com tarefa ainda travada por after não vale e a sessão avisa. [docs/harness/regras/sessoes.md:297-298]

### falha-aceita
- `har-017` (harness, hard) Falha é aceita, e a resposta é corrigir, não tirar a liberdade da pessoa. [docs/harness/HARNESS.md:37-37]
- `reg-114` (harness, soft) Falha é aceita: o ambiente não tira a liberdade da pessoa para evitar erro, e o erro se corrige com rastro, revisão e uma regra melhor. [docs/harness/regras/glossary.md:22-23]

### falha-fechado
- `reg-140` (harness, hard) Tudo é negado por padrão, o que não está declarado não é acessível, e decisão desconhecida ou ambígua falha fechada. [docs/harness/regras/isolamento.md:20-20]
- `reg-200` (harness, hard) O freio determinístico nega a categoria por padrão, e a lista concreta de comandos é dado de classificação do freio em security/ e enforced.yaml, não regra escrita, podendo crescer ou encolher sem reescrever a página. [docs/harness/regras/permissions.md:32-35]
- `reg-201` (harness, hard) A regra estável é a categoria administrativa, e o deny vale em todo modo de permissão. [docs/harness/regras/permissions.md:34-35]
- `sec-022` (seguranca, hard) SVG inválido, app sem ícone oficial ou campo faltando no manifesto é recusado, pulado com aviso ou erro, nunca aceito 'do jeito que dá'; --strict transforma opcional ausente em erro. [SECURITY.md:92-94]

### fila-unica-da-sessao
- `arq-002` (arch, hard) A interação do arquiteto com a sessão passa por uma fila única em redemoinho backlog, com decisões, comandos e diffs a avaliar, nunca soltos no chat. [ARCH.md:8-10]
- `arq-094` (arch, hard) A sessão é uma fila única de decisões, comandos e revisões de diff no mesmo lugar, com schema 3, ordem recomendada e o porquê de cada posição; a tela ordena pelas ligações, recusa ciclo e monta o diff no código. [ARCH.md:373-373]
- `reg-212` (harness, hard) A fila da sessão é a interface formal com a pessoa: decisão, comando, diff e risco nunca vão soltos no chat, vão para a sessão estruturada, e o chat leva só uma linha apontando redemoinho backlog. [docs/harness/regras/sessoes.md:7-10]
- `reg-214` (harness, hard) A sessão é uma fila única de decisões, comandos e revisões de diff no mesmo lugar, já na ordem recomendada, e a tela respeita as ligações requires, needs e after, só movendo um item para depois do que ele espera. [docs/harness/regras/sessoes.md:14-17]
- `reg-233` (harness, hard) A fila fica na ordem que a sessão recomenda, todo item tem kind decision, command ou review e pode ter why, e os ids são únicos na fila inteira. [docs/harness/regras/sessoes.md:117-119]
- `reg-234` (harness, hard) A tela mantém a ordem escrita e só move um item para depois do que ele espera por requires, needs ou after, e ciclo entre qualquer uma das três ligações recusa o arquivo; --check mostra a ordem final. [docs/harness/regras/sessoes.md:120-122]
- `reg-251` (harness, hard) Sem resposta para toda decisão e revisão, a sessão não fecha. [docs/harness/regras/sessoes.md:209-210]

### firewall-reversor
- `cam-091` (camada:ansible, hard) O firewall valida com nft -c -f, tem reversor de 120 s e confirmação por conexão nova. [docs/ansible/ARCH.md:33-33]
- `cam3-006` (camada:ansible, hard) O firewall aplica o nftables depois de nft -c -f, arma um reversor de 120 s, exige uma conexão nova e só então cancela o reversor e grava a regra para o boot. [docs/ansible/ansible.md:42-46]
- `dec-012` (arch, None) O deploy inteiro aplica firewall e NUT quando a instância os lista, e o firewall tem reversor automático. [docs/DECISIONS.md:69-70]
- `doc-029` (seguranca, hard) Mudança que pode derrubar o acesso tem reversão automática; no firewall a regra volta ao estado anterior em 120 s se a pessoa não confirmar a conexão nova. [docs/glossario.md:460-466]

### formato-da-pendencia
- `doc-015` (harness, hard) A sessão de IA escreve backlog/sessao-<slug>.json como dado, com fila de decisões, comandos e revisões de diff; a pessoa roda os comandos e a sessão não executa nada disso. [docs/glossario.md:248-257]
- `har-049` (harness, hard) A sessão pontual vira um arquivo JSON em backlog/ (pasta 0700 criada sob demanda, arquivo 0600) com resumo, feito e uma fila única de decisões, comandos e revisões de diff, validado por `redemoinho backlog --check`, com log em backlog/sessoes.log e decisões em backlog/decisoes; nunca em /tmp e a home não recebe nada. [docs/harness/HARNESS.md:114-121]
- `har-050` (harness, hard) A sessão nunca executa os comandos da própria fila. [docs/harness/HARNESS.md:120-121]

### formato-de-log
- `arq-158` (arch, hard) Log de script tem formato único (timestamp ISO-8601 UTC, nível, script e mensagem), com erro e aviso no stderr e o resto no stdout, sem cor fora de TTY e com helper compartilhado em vez de echo solto. [ARCH.md:437-437]
- `reg-217` (harness, hard) O log é único ao lado do arquivo da sessão, backlog/sessoes.log, com a sessão em cada linha, e as decisões ficam em backlog/decisoes. [docs/harness/regras/sessoes.md:39-40]
- `reg-244` (harness, hard) Cada tarefa anexa em backlog/sessoes.log uma linha com timestamp ISO-8601 UTC, nível, sessão, tarefa, mensagem e exit=N. [docs/harness/regras/sessoes.md:166-167]
- `reg-245` (harness, hard) Na falha, a linha é error com saida=<arquivo> e a saída inteira fica em backlog/saida-<sessão>-<tarefa>.txt em 0600, porque pode ter dado da casa, e sai junto com o arquivo da sessão; rodar de novo com sucesso apaga o arquivo da falha antiga. [docs/harness/regras/sessoes.md:169-174]

### formato-do-item-do-backlog
- `arq-067` (arch, hard) O item segue o formato 2, com Tipo, Pilar, Tamanho, Sessão, Épico e Rótulos somados aos campos anteriores, e sem data. [ARCH.md:290-292]
- `har-077` (harness, hard) No formato 2, Descrição, Categoria, Tipo, Pilar e Prioridade são obrigatórios, e Tamanho, Sessão, Épico, Rótulos, Caminhos, Depende de, Aceite, Validação e Suposições são opcionais, sem data. [docs/harness/HARNESS.md:175-177]
- `har-168` (harness, hard) O formato do item tem título no cabeçalho, `- Descrição: <uma linha>` e `- Categoria:` obrigatória, e `redemoinho backlog check` reprova a falta. [docs/harness/harness.md:58-59]
- `reg-035` (harness, None) O BACKLOG.md declara no topo o Formato 2 e o Próximo id, e cada item tem título em pt-BR no formato 'N. Título curto'. [docs/harness/regras/backlog.md:8-9]
- `reg-036` (harness, hard) Todo item do formato 2 leva Descrição, Categoria, Tipo, Pilar e Prioridade obrigatórios. [docs/harness/regras/backlog.md:9-15]

### fronteira-publica-vps
- `cam-029` (camada:services, hard) A VPS é a única máquina pública (Headscale, Authelia, Caddy); serviços da casa atendem pelo Caddy do NAS na tailnet, ponto a ponto, sem passar pela VPS e sem tailscale serve/funnel. [docs/services/ARCH.md:53-56]
- `cam-043` (camada:hosts, None) A VPS pública (vpn., auth., apps.) roda Headscale, Authelia e Caddy e é aplicada por scripts/deploy.sh via SSH. [docs/hosts/ARCH.md:59-59]
- `cam3-175` (camada:hosts, hard) A VPS atende só vpn., auth. e apps. e é dona do estado-alvo da VPS (stack, policy, pessoas, deploy, firewall e units); nada é aplicado sozinho e o IP público nunca entra no repo. [docs/hosts/vps.md:31-32]
- `sec-046` (seguranca, None) A gateway é a única superfície pública, com 80/443, 3478/udp e 41641/udp abertos sob Caddy de rotas fixas, Headscale, rate limit, fail2ban, atualização automática e nftables com drop; a exposição continua necessária e não há WAF dedicado. [SECURITY.md:211-211]

### harness-copia-instalada
- `doc-012` (harness, None) A fonte do HARNESS.md mora em docs/harness/ e o texto é copiado para fora do repo. [docs/glossario.md:224-230]
- `raiz-081` (harness, hard) A fonte do harness está em docs/harness/, mas a cópia instalada é a que vale. [AGENTS.md:8-8]

### harness-enxuto
- `har-001` (harness, soft) O HARNESS.md é uma lista enxuta de tópicos, curta de propósito para gastar menos token em toda sessão; a descrição e o histórico ficam em regras/ e os bloqueios em enforced.yaml. [docs/harness/HARNESS.md:3-5]
- `reg-111` (harness, soft) O HARNESS.md é enxuto porque entra em toda sessão e custa token, e o detalhe fica em regras/ e só é lido quando o gatilho pede. [docs/harness/regras/glossary.md:15-16]

### harness-fonte-unica
- `har-005` (harness, hard) O HARNESS.md é a única fonte de regra, e CLAUDE.md e a configuração do OpenCode apenas apontam para ele. [docs/harness/HARNESS.md:10-10]
- `har-023` (harness, hard) O CLAUDE.md, global e de repositório, aponta só para este arquivo, sem regra própria. [docs/harness/HARNESS.md:52-52]
- `reg-002` (harness, None) O agent-rules.md é só um mapa: não carrega regra e não se sobrepõe ao HARNESS.md. [docs/harness/regras/agent-rules.md:7-7]

### harness-instalado-so-leitura
- `arq-044` (arch, hard) A sessão não escreve na cópia instalada do harness; entrega o comando de uma linha que leva o harness do repo à cópia instalada. [ARCH.md:190-194]
- `cam-049` (camada:tools, hard) A sessão nunca escreve na cópia instalada do harness; entrega o comando de uma linha e a pessoa aplica. [docs/tools/ARCH.md:24-24]
- `har-006` (harness, hard) A cópia instalada do HARNESS.md é somente leitura. [docs/harness/HARNESS.md:11-11]
- `reg-014` (harness, hard) A cópia instalada do HARNESS.md é somente leitura e a regra muda no canônico, neste repositório. [docs/harness/regras/ambiente.md:29-30]

### harness-texto-vs-freio
- `doc-010` (harness, hard) Freio é mecanismo em código que faz a regra valer; texto pode ser ignorado, freio não. [docs/glossario.md:209-214]
- `doc-086` (readme, soft) O repo é documentação e código de um ambiente; o HARNESS.md é texto para orientar a LLM, não política que ela aplica sozinha, e quem estuda o repo deve ajustá-lo ao próprio ambiente. [docs/index.md:3-9]
- `har-018` (harness, hard) Há dois vocabulários: harness de inferência é texto que a LLM pode ignorar, e harness determinístico é hook, política, allowlist, enforced.yaml e sandbox, que é o que força. [docs/harness/HARNESS.md:38-39]
- `raiz-048` (readme, None) O HARNESS.md é texto que orienta a LLM, não política aplicada sozinha; o repo é documentação e código, e nada ali é automático. [README.md:17-23]
- `reg-110` (harness, hard) O freio é código porque a LLM pode ignorar texto, intencional ou não, e a garantia vem do mecanismo determinístico, não da recomendação. [docs/harness/regras/glossary.md:13-14]
- `reg-115` (harness, hard) Há dois vocabulários: o harness de inferência é texto e pode ser ignorado, e o determinístico é código e força, e tratar recomendação como garantia é o erro que o glossário separa. [docs/harness/regras/glossary.md:24-25]
- `reg-124` (harness, None) O harness determinístico é o freio em código, feito de hook, allowlist, enforced.yaml, sandbox e usuário de SO quando houver, e o adversário é a própria LLM. [docs/harness/regras/glossary.md:51-52]
- `reg-136` (harness, hard) Allowlist, hook, política, sandbox e usuário de SO não são harness, são o freio determinístico que faz a regra valer contra a LLM. [docs/harness/regras/isolamento.md:9-10]

### harness-vale-em-toda-sessao
- `har-163` (harness, hard) O texto que entra em toda sessão é o HARNESS.md instalado, e esta pasta é a fonte dele versionada com o repositório; não existe harness de repositório à parte, a regra é uma só. [docs/harness/harness.md:3-5]
- `reg-013` (harness, hard) O harness vale em qualquer sessão. [docs/harness/regras/ambiente.md:29-30]

### i18n-pt-br-unico
- `arq-058` (arch, hard) i18n está planejado e não ativo: o texto ao usuário é separado da lógica e chaveado, mas só pt-BR é gerado agora e nenhuma superfície lê outro locale. [ARCH.md:263-266]
- `arq-156` (arch, hard) i18n está planejado e não ativo: o texto ao usuário é separado e chaveado, só pt-BR é gerado agora e as traduções entram depois, geradas por IA, sem tocar a lógica. [ARCH.md:435-435]
- `cam-016` (camada:apps, hard) O texto ao usuário dos apps mora em strings.xml (Android) e docs/apps/apps.md (Linux), e não nasce na lógica. [docs/apps/ARCH.md:39-39]
- `cam-028` (camada:services, hard) Em services não há i18n: pt-BR único, com o texto em docs/services/<stack>.md. [docs/services/ARCH.md:41-41]
- `cam-056` (camada:tools, soft) O texto ao usuário das ferramentas mora em docs/tools/tools.md e no doc de cada ferramenta. [docs/tools/ARCH.md:35-35]
- `cam-066` (camada:dotfiles, hard) Em dotfiles não há i18n: pt-BR único, com texto em docs/dotfiles/dotfiles.md. [docs/dotfiles/ARCH.md:32-32]
- `cam-079` (camada:brand, soft) O texto ao usuário da marca mora em brand.md, DESIGN.md, ICONS.md e RULES.md, nunca no meio de gerador. [docs/brand/ARCH.md:38-38]
- `doc-090` (outro, hard) O texto ao usuário é separado da lógica; hoje só pt-BR é gerado, e traduções entram depois geradas por IA sem tocar a lógica. [docs/index.md:82-83]

### ia-responde-pelo-codigo
- `raiz-027` (manifesto, hard) A IA responde pelo código: implementa, testa, pesquisa bibliotecas e alternativas e propõe, e o arquiteto decide se usa. [MANIFESTO.md:18-18]
- `reg-032` (harness, hard) A IA responde pelo código: implementa, testa, pesquisa bibliotecas e alternativas e propõe, e a pessoa decide se usa. [docs/harness/regras/autonomia.md:33-34]
- `reg-096` (harness, hard) Decisão de implementação é da IA, que refina qualquer demanda e decide sem pedir autorização, registra o que assumiu no item e a pessoa veta por exceção. [docs/harness/regras/conversa.md:14-15]

### ia-sem-acesso-solto
- `raiz-029` (readme, hard) A IA ajuda a construir e manter a definição sem acesso solto ao ambiente, para dar segurança, privacidade e autonomia. [README.md:9-11]
- `sec-007` (seguranca, hard) A sessão de IA não lê os itens do mapa de chaves; o cofre e as chaves do dono ficam fora do alcance dela. [SECURITY.md:36-38]

### idioma-da-cli
- `arq-059` (arch, hard) Na CLI, comando, subcomando e flag ficam em inglês, e todo texto exibido é pt-BR vindo do i18n, inclusive a tela de backlog e o conteúdo escrito para a pessoa. [ARCH.md:267-270]
- `arq-197` (arch, hard) Na CLI, comando, subcomando e flag ficam em inglês, todo texto exibido é pt-BR pelo i18n, o comando de sessões e tarefas se chama redemoinho backlog, e o retrofit dos textos fixos é item de backlog. [ARCH.md:476-476]
- `dec-025` (arch, hard) A CLI redemoinho é inteira em inglês (comandos, subcomandos, ajuda, mensagens e erros), exceto a tela redemoinho backlog, que fica em português por ser interface da pessoa. [docs/DECISIONS.md:127-137]
- `dec-026` (arch, None) O dono já definiu a CLI em inglês, e traduzir subcomandos fica para uma revisão futura; por enquanto tudo permanece em inglês. [docs/DECISIONS.md:132-133]
- `dec-027` (arch, None) A ajuda da CLI deixa de estar em português, enquanto a tela de sessões e o texto escrito para o dono continuam em português. [docs/DECISIONS.md:138-139]

### idioma-da-documentacao
- `har-173` (harness, hard) O texto de regra é em pt-BR, o idioma da pessoa, e nome de arquivo é em inglês quando faz sentido. [docs/harness/ORIGEM.md:131-131]
- `raiz-036` (manifesto, hard) Tudo voltado a humanos (interfaces, textos, documentação, mensagens, logs) é em português brasileiro. [MANIFESTO.md:24-24]

### idioma-do-codigo
- `arq-057` (arch, hard) Código é em inglês (pastas, arquivos, identificadores e comentários) e texto para gente e docs é em pt-BR; comentário em inglês vale para código novo e para o arquivo tocado. [ARCH.md:258-262]
- `arq-177` (arch, hard) Comentário de código é em inglês no código novo e no arquivo tocado, e o retrofit dos comentários em pt-BR acontece ao tocar cada arquivo. [ARCH.md:456-456]
- `cam3-091` (camada:brand, hard) Pasta, arquivo, identificador e slug são em inglês e README, comentário e texto de tela em pt-BR, sem i18n nesta fase. [docs/brand/RULES.md:154-159]
- `har-062` (harness, hard) O código é em inglês, e o texto ao usuário passa por i18n, com pt-BR como principal. [docs/harness/HARNESS.md:152-152]
- `har-126` (harness, hard) O ARCH.md é escrito na língua do repositório e declara a língua do código: inglês por padrão, outra língua só como exceção declarada com o motivo. [docs/harness/arch-format.md:9-11]
- `har-171` (harness, hard) Em repositório de código, inglês (en-US) vale para identificadores, nomes de arquivo e pasta, comentários, logs, documentação, nomes de teste e mensagens de commit; a pasta principal da pessoa não é repositório de código. [docs/harness/ORIGEM.md:129-129]
- `raiz-037` (manifesto, hard) O código é em inglês: nomes, comentários e identificadores. [MANIFESTO.md:24-24]
- `svc-109` (camada:tools, hard) Pastas e nomes de arquivo em inglês em todos os níveis; texto e comentário podem ser em português. [docs/tools/tools.md:11-11]

### imagem-com-tag-exata
- `cam-020` (camada:services, hard) Imagem de container sempre com tag exata (nunca latest nem só o major; digest só além da tag); sem imagem oficial, Dockerfile com versão fixa. [docs/services/ARCH.md:17-17]
- `cam-088` (camada:ansible, hard) Imagem de container sem tag exata é proibida também em ansible/. [docs/ansible/ARCH.md:27-27]
- `cam3-010` (camada:ansible, hard) O role stacks não instala imagem sem tag exata; o compose do repo fixa as tags e o freio é o teste test_images_pinned. [docs/ansible/ansible.md:76-77]
- `doc-033` (camada:services, hard) Cada stack em services/ tem compose.yaml, e a imagem precisa ter tag exata de versão. [docs/glossario.md:641-647]
- `reg-191` (harness, hard) A imagem sempre leva tag exata de versão, nunca latest, release nem tag só de major, e digest é bem-vindo além da tag, nunca no lugar dela. [docs/harness/regras/operacao.md:44-46]
- `reg-192` (harness, soft) Tag com incompatibilidade conhecida é testada antes de fixar. [docs/harness/regras/operacao.md:47-47]
- `svc-009` (camada:services, hard) A imagem do Caddy usa tag fixa (2.11.9-cf0.2.4), nunca latest. [docs/services/caddy.md:41-42]
- `svc-017` (camada:services, hard) O AdGuard usa a imagem adguard/adguardhome:v1.0.0, com tag exata. [docs/services/adguard.md:3-4]
- `svc-021` (camada:services, hard) O Vaultwarden usa a imagem oficial com tag fixa (vaultwarden/server:1.37.5), sem Dockerfile. [docs/services/vaultwarden.md:3-4]
- `svc-044` (camada:services, hard) O Beszel usa tags exatas (hub e agente 0.21.2, docker-socket-proxy v0.5.0). [docs/services/beszel.md:3-5]
- `svc-069` (camada:services, hard) O ntfy usa a imagem binwiederhier/ntfy:v2.38.3, com tag fixa e sem Dockerfile. [docs/services/ntfy.md:4-6]
- `svc-079` (camada:services, hard) O Radicale usa a imagem infra/radicale:3.9.2 com o pacote radicale==3.9.2 fixado. [docs/services/radicale.md:7-8]
- `svc-097` (camada:services, hard) O Uptime Kuma usa louislam/uptime-kuma:2.5.12, a 3.0 ainda é beta. [docs/services/uptime-kuma.md:3-5]

### infra-por-stack
- `har-123` (harness, hard) A infra é versionada por stack, o .env fica em ~/.config e a imagem usa tag exata de versão. [docs/harness/HARNESS.md:264-264]
- `reg-188` (harness, hard) A definição de infra, como um compose, fica em pasta própria por stack e versionada, sem arquivo de definição solto fora do repositório. [docs/harness/regras/operacao.md:37-38]

### instancia-privada
- `arq-048` (arch, hard) A instância fica fora do git do público e tem repo próprio no NAS, guardando só dado do dono; config de tema e de app é pública. [ARCH.md:213-216]
- `doc-013` (arch, hard) Valores reais, inventário, cofre de segredos e dados pessoais ficam em instance/, fora do repo público, que traz só a definição da rede. [docs/glossario.md:232-238]
- `doc-066` (outro, None) O público está separado do pessoal: valor real só na instance/, segredo só no cofre sops e histórico público reescrito sem dado pessoal. [docs/avaliacao-rede-em-pasta.md:17-18]
- `raiz-023` (readme, hard) A instância (instance/) é privada, fica fora do git do público e guarda só dado do dono, em repo próprio no NAS (redemoinho-instancia.git); ninguém empurra o histórico local para o público. [README.md:85-89]
- `sec-016` (seguranca, hard) Conteúdo pessoal, como as frases da lista de falsos positivos do corretor de texto, mora na instância (instance/dotfiles/home/.config/nvim/ltex/) e o teste reprova esse conteúdo na árvore pública de dotfiles/. [SECURITY.md:66-69]

### interacao-estruturada
- `arq-202` (arch, hard) redemoinho backlog é a tela única da pessoa e o comando de toda sessão: repos próprios, depois o menu do repo (Sessões e Tarefas, sempre o início) e depois a sessão ou tarefa, porque coisa importante se perde em texto longo de IA. [ARCH.md:481-481]
- `har-007` (harness, hard) O redemoinho backlog é o canal da pessoa com a sessão, agnóstico à ferramenta e feito só de arquivo e CLI: tudo que ela precisa decidir, rodar ou avaliar chega numa fila única, na ordem recomendada, e é ali que ela responde. [docs/harness/HARNESS.md:15-18]
- `har-008` (harness, hard) Coisa importante se perde em texto longo de IA, então a pessoa escreve texto aberto e a IA responde pelo canal estruturado, deixando o chat curto com só uma linha apontando para a tela. [docs/harness/HARNESS.md:19-21]
- `raiz-032` (manifesto, hard) A interação com a IA precisa ser estruturada: o dono manda texto aberto, mas decisões, comandos e diffs para avaliar chegam pela fila do redemoinho backlog. [MANIFESTO.md:22-22]
- `raiz-033` (readme, hard) O canal de decisão é o redemoinho backlog: a IA deixa uma fila única, na ordem recomendada, com o que a pessoa precisa decidir, rodar e avaliar. [README.md:13-15]
- `reg-266` (harness, hard) A pessoa responde sempre pela fila, e a sessão não usa a enquete nem o questionário da própria ferramenta de IA. [docs/harness/regras/sessoes.md:258-259]

### job-longo-com-limite-de-memoria
- `har-122` (harness, hard) Serviço é de usuário, e job longo roda com `systemd-run --user -p MemoryMax=...`. [docs/harness/HARNESS.md:263-263]
- `reg-181` (harness, hard) Job longo roda com limite de memória por systemd-run --user -p MemoryMax=..., não com nohup ou setsid, porque sem swap o OOM pode matar o cgroup do terminal inteiro. [docs/harness/regras/operacao.md:14-15]

### layout-checkout
- `cam3-112` (camada:dotfiles, hard) A pasta dotfiles/ é versionada no repo redemoinho e espelha o $HOME em home/ sem nome de usuário no caminho, para um clone novo não ficar amarrado ao nome. [docs/dotfiles/dotfiles.md:11-27]
- `raiz-043` (readme, hard) O checkout mora em ~/Repos/redemoinho e é a pasta primária; não há pasta de trabalho separada, ~/Repos guarda só ele, repos e scripts próprios ficam em instance/repos e instance/scripts, documentos pessoais em ~/Documentos. [README.md:30-33]
- `svc-108` (camada:tools, hard) Código versionado fica no repo; script pessoal em instance/scripts/; serviço em services/, app em apps/, coisa de uma máquina em hosts/. [docs/tools/tools.md:8-10]

### legado-em-dissolucao
- `arq-020` (arch, None) hosts/ e services/ são legado em dissolução: config de máquina ou stack vira role genérico em ansible/ e o valor real vai para a instância. [ARCH.md:88-94]
- `doc-037` (outro, None) O deploy-kit é legado e sai do repo depois que o Ansible provar nas máquinas. [docs/glossario.md:826-832]
- `doc-043` (outro, hard) O padrão vale para código novo e para o que for tocado; o legado que ainda não passa entra em dívidas conhecidas do ARCH.md e sai no retrofit, não numa reforma única. [docs/development.md:7-9]

### licenca-codigo-conteudo
- `arq-109` (arch, hard) A licença é MIT para o código e CC BY 4.0 para o conteúdo; a marca é reservada ao dono e o uso por terceiro exige autorização. [ARCH.md:388-388]
- `raiz-053` (readme, hard) O código é MIT e o conteúdo (documentação e textos) é CC BY 4.0. [README.md:68-69]

### licenca-da-marca
- `cam3-094` (camada:brand, hard) O código é MIT, o conteúdo é CC BY 4.0 e a marca (símbolo, ícones e nome Redemoinho) é reservada ao dono, exigindo autorização para uso por terceiro. [docs/brand/RULES.md:177-185]
- `sec-021` (seguranca, hard) A marca continua do dono e o repositório não a relicencia. [SECURITY.md:89-90]

### licenca-e-procedencia
- `cam3-083` (camada:brand, hard) Dependência, app, fonte e artefato são FOSS e cada logo de terceiro declara licença e origem, sem app fechado, fonte paga ou asset sem procedência. [docs/brand/RULES.md:89-97]
- `reg-027` (harness, hard) Componente entra pinado, com licença e procedência, e ser maduro não dispensa a conferência. [docs/harness/regras/autonomia.md:19-19]

### linux-sem-janela
- `cam-004` (camada:apps, hard) O app Linux é pacote Python como serviço de usuário, com superfície só na Waybar e no comando do redemoinho-cli, sem janela própria. [docs/apps/ARCH.md:13-14]
- `har-028` (harness, hard) A sessão roda na ferramenta de sessão da pessoa, e a CLI redemoinho não abre janela, exceto `redemoinho 3d`, que a pessoa roda para abrir o GLB no navegador dela. [docs/harness/HARNESS.md:64-65]

### login-padrao-authelia
- `arq-130` (arch, hard) O Authelia é o login padrão do catálogo: serviço sem login usa forward_auth, exceção oidc/app/none é explícita com motivo no note, e app interno usa credencial interna gerada. [ARCH.md:409-409]
- `cam-025` (camada:services, hard) Todo serviço com rota usa Authelia (forward_auth); a exceção (oidc, app, none) é explícita no services.yaml com o motivo no note. [docs/services/ARCH.md:27-28]
- `cam3-141` (camada:hosts, hard) No catálogo, login ausente é authelia por forward_auth; as exceções explícitas são Photos com OIDC, Vaultwarden no próprio app, LanguageTool sem login e Books, Streaming e Radicale com regra one_factor. [docs/hosts/desktop.md:105-120]
- `sec-038` (seguranca, hard) O login continua no Authelia mesmo quando um serviço usa tema ou injeção de CSS. [SECURITY.md:160-161]

### make-deps-sem-elevar
- `doc-035` (outro, hard) make deps lê deps/arch.txt e roda pacman -S --needed só quando já é root; fora disso imprime o comando. [docs/glossario.md:753-759]
- `doc-124` (outro, hard) make deps lê só arch.txt e instala com pacman -S --needed; os outros arquivos são usados quando a tarefa pede aquilo (lint, APK, cofre/scan). [docs/deps.md:9-11]
- `raiz-068` (readme, hard) make deps instala com pacman só se já for root; fora disso imprime o comando e não eleva privilégio. [README.md:128-128]

### manifesto-edicao
- `arq-099` (arch, hard) O MANIFESTO.md é commitado pelo dono, sozinho; o repo o cita só em texto, sem link, e ele consta na MARKDOWN_ALLOWLIST. [ARCH.md:378-378]
- `doc-014` (manifesto, hard) Só o dono edita o MANIFESTO.md, e o repo o cita em texto, sem link. [docs/glossario.md:240-246]
- `raiz-003` (manifesto, hard) Só o dono edita o MANIFESTO. [README.md:53-54]

### manifesto-pessoal-mesclado
- `cam-068` (camada:dotfiles, None) O manifesto pessoal de variáveis vive em instance/dotfiles/env/manifest.yaml e é mesclado pelo apply-env.py ao público. [docs/dotfiles/ARCH.md:58-58]
- `cam3-114` (camada:dotfiles, hard) O manifest público traz só os alvos do ambiente e o da instância traz os alvos pessoais; o apply-env.py mescla por id, a instância vence em id repetido e sem instância só o público roda. [docs/dotfiles/dotfiles.md:99-110]

### manutencao-sem-historico
- `cam-101` (camada:workshop, hard) Recomendação que muda é reescrita no lugar, sem histórico; a data do item registra a revisão. [docs/workshop/ARCH.md:51-52]
- `har-149` (harness, hard) Mudou camada, dono ou dívida, o ARCH.md muda no mesmo commit do código. [docs/harness/arch-format.md:102-102]
- `har-150` (harness, hard) A migração que fecha uma dívida tira a linha do ARCH.md e a linha da allowlist do teste no mesmo commit. [docs/harness/arch-format.md:103-103]

### mapa-de-segredos
- `reg-205` (harness, None) Quando o repositório tem mapa de segredos, ele mora no SECURITY.md dele. [docs/harness/regras/segredos.md:7-7]
- `sec-005` (seguranca, None) O SECURITY.md mantém um mapa do que só o dono sabe ou tem, onde fica e o que acontece se perder, marcando como 'a definir pelo dono' o que ainda não está definido. [SECURITY.md:21-34]

### medidas-em-mm-bloco-unico
- `reg-159` (harness, hard) A pessoa passa as medidas no que o paquímetro der, em polegada ou cm, e a sessão converte e trabalha em mm no script falando com ela só em cm. [docs/harness/regras/modelo-3d.md:10-11]
- `reg-160` (harness, hard) A sessão calcula o que a pessoa não mediu, diz o que supôs e marca como estimado no script e na resposta. [docs/harness/regras/modelo-3d.md:12-12]
- `svc-125` (camada:tools, hard) As medidas ficam num bloco só no topo, em mm, com o que dá para calcular derivado e medida estimada marcada '# estimated'. [docs/tools/model3d.md:20-21]

### mensagem-de-commit
- `har-108` (harness, hard) A última linha da mensagem de commit é `AI Generated`. [docs/harness/HARNESS.md:236-236]
- `reg-087` (harness, hard) A última linha da mensagem de commit é AI Generated, sem coautoria de ferramenta e sem rastro de ferramenta no texto. [docs/harness/regras/commits.md:5-6]

### minimo-do-desktop
- `har-068` (harness, hard) A superfície principal (Herdr, desktop, launcher Android) mostra busca, estado e o essencial; o resto vive em plugin, menu, comando ou app drawer, sem painel, widget ou grade de ícones fixa, e o mínimo é escolha da pessoa. [docs/harness/HARNESS.md:160-162]
- `raiz-017` (readme, hard) A pessoa instala só o Arch Linux base; o mínimo do ambiente vem do repo e o resto é dela. [README.md:7-8]

### modelo-3d-build123d
- `har-114` (harness, hard) Objeto 3D a pedido da pessoa é modelo em build123d, com medidas em mm num bloco no topo e Z para cima, uma peça por objeto com nome, cor, material e grupo obrigatórios, exportado em GLB pelo ajudante de exportação do repositório e visto com `redemoinho 3d`. [docs/harness/HARNESS.md:248-251]
- `reg-158` (harness, hard) O ajudante de exportação é tools/model3d/export.py do repositório, com named e export_glb. [docs/harness/regras/modelo-3d.md:8-8]
- `reg-176` (harness, None) build123d é pip em ambiente isolado, deps/cad.txt, porque a regra de pacote oficial é de pacman, não de pip. [docs/harness/regras/modelo-3d.md:52-52]

### modo-de-permissao
- `har-103` (harness, hard) A sessão principal roda em acceptEdits; o modo auto só existe dentro da caixa, e sem caixa não é usado. [docs/harness/HARNESS.md:226-226]
- `har-104` (harness, hard) bypassPermissions só é usado por escolha da pessoa, e deny vale em todo modo. [docs/harness/HARNESS.md:227-227]
- `har-177` (harness, hard) O perfil novo abre em acceptEdits e a troca de perfil também, com auto só no perfil Claude; permissão é de um comando concreto, nunca de um guarda-chuva como Bash ou o interpretador inteiro. [docs/harness/ORIGEM.md:137-137]
- `reg-150` (harness, soft) O modo auto é permitido dentro da própria caixa e só dispensa o prompt no que ela já permite, sem ampliar capacidade. [docs/harness/regras/isolamento.md:52-53]
- `reg-151` (harness, hard) Sem caixa nenhuma, o modo auto não é permitido. [docs/harness/regras/isolamento.md:54-54]
- `reg-152` (harness, hard) O bypassPermissions só existe por escolha da pessoa, com aviso de segurança, e o deny vale em todo modo. [docs/harness/regras/isolamento.md:55-55]

### motivo-da-autonomia
- `har-011` (harness, hard) A autonomia é exercida com risco assumido: a sessão lê o código ou, se não for ler, sabe o risco que está assumindo. [docs/harness/HARNESS.md:26-26]
- `reg-022` (harness, hard) Segurança vem antes da autonomia, porque autonomia sem segurança é só exposição. [docs/harness/regras/autonomia.md:7-8]
- `reg-023` (harness, soft) Autonomia é a pessoa entender o risco, escolher o que delegar e conseguir retroceder, sem depender de código que só a IA sabe manter. [docs/harness/regras/autonomia.md:7-9]

### mudanca-publico-local-remoto
- `arq-168` (arch, hard) Mudança no repo público considera o remoto: local e remoto (GitHub e NAS) não divergem, a sessão prepara os dois e o push é do dono. [ARCH.md:447-447]
- `raiz-058` (readme, hard) Mudança no público considera local e remoto juntos (GitHub e NAS), a sessão prepara os dois e o push é da pessoa. [README.md:93-94]

### nunca-encher-tmp
- `arq-101` (arch, hard) É proibido encher o /tmp: venv, download, render, build e saída pesada vão para o disco de dados com a pasta no despacho, e o scratchpad pequeno é apagado por quem criou. [ARCH.md:380-380]
- `reg-107` (harness, hard) A sessão nunca usa /tmp para isso, porque é público, e a home não recebe nada. [docs/harness/regras/conversa.md:51-51]
- `reg-218` (harness, hard) Nunca /tmp, porque é público e quem invadisse a máquina poderia injetar uma sessão. [docs/harness/regras/sessoes.md:41-42]

### opt-in-obrigatorio
- `arq-198` (arch, hard) O opt-in de um role é a instância listá-lo em redemoinho_features ou preencher a variável própria; tag só estreita, e never fica só nas ações que podem tirar o acesso à máquina (bootstrap, tailnet e ssh_lock da VPS). [ARCH.md:477-477]
- `cam-082` (camada:ansible, hard) O repo não roda nada em máquina sem a instância declarar a marca, a lista de features e as variáveis obrigatórias; o role preflight falha, nunca em silêncio. [docs/ansible/ARCH.md:9-11]
- `cam3-002` (camada:ansible, hard) O repo não roda nada sem a instância declarar a marca da instância, a lista de features do host e as variáveis obrigatórias de cada feature; o preflight falha se faltar. [docs/ansible/ansible.md:10-18]
- `dec-010` (arch, hard) Um role roda no deploy quando a instância o lista, e a tag só estreita a execução; a tag never fica reservada a bootstrap, tailnet e ssh_lock. [docs/DECISIONS.md:62-63]
- `dec-011` (arch, None) O dono quer que redemoinho deploy <máquina> aplique a definição declarada sem lembrar de tags, mas ações que podem fazer perder o acesso continuam exigindo a tag. [docs/DECISIONS.md:65-67]
- `doc-027` (outro, hard) Nada roda numa máquina enquanto a instância não pedir; o preflight falha se faltar marca ou lista de roles, e tag não é opt-in. [docs/glossario.md:436-442]
- `doc-067` (outro, None) O Ansible tem um molde seguro: nada roda sem a instância pedir, ação perigosa só com tag explícita e firewall da VPS com volta automática em 120 s. [docs/avaliacao-rede-em-pasta.md:19-20]

### ordem-do-backlog
- `arq-120` (arch, hard) Refinadas é dividida em P0 a P3 com item na ordem de ataque, A refinar traz Prioridade em cada item, Outros fica fora do despacho e Categoria continua sendo o freio. [ARCH.md:399-399]
- `reg-049` (harness, hard) Dentro de P0 a ordem segue o pilar, e item que toca mais de um pilar fica na posição do pilar mais alto; dentro do mesmo pilar vale a ordem de ataque da IA. [docs/harness/regras/backlog.md:50-52]
- `reg-052` (harness, hard) A ordem é estável: P0 antes de P1, P2 e P3, e dentro da mesma prioridade vale a ordem atual, por impacto e posição no arquivo. [docs/harness/regras/backlog.md:57-58]

### painel-app-unico
- `arq-131` (arch, hard) O painel é o app único da suíte Android e substitui apps e alertas; o lauda segue APK próprio e o visualizer saiu para a instância. [ARCH.md:410-410]
- `cam-006` (camada:apps, hard) O painel/ é o app único da suíte (Início e Alertas nativos; Apps e OpenCode em WebView) e substitui apps.apk e alertas.apk. [docs/apps/ARCH.md:16-18]
- `cam3-017` (camada:apps, hard) O painel.apk é o app único da suíte: Início e Alertas são nativos e consomem só a API do painel, enquanto Apps e OpenCode abrem os fronts de hosts/ em WebView. [docs/apps/apps.md:52-59]
- `cam3-025` (camada:apps, hard) O painel é um APK com quatro abas (Início, Alertas, Apps e OpenCode), gate biométrico e enrollment; o app nativo só fala com a API do painel e cada WebView fica presa ao host configurado. [docs/apps/painel.md:3-15]
- `doc-038` (camada:apps, None) O painel é o app Android único da suíte, com quatro abas e bloqueio biométrico, e o celular se cadastra na API por certificado. [docs/glossario.md:877-883]

### painel-mtls-e-authelia
- `cam-014` (camada:apps, None) O painel fala com a API da VPS por mTLS com certificado do tools/painel-enroll, e as abas Apps e OpenCode abrem fronts de hosts/ em WebView com login Authelia na mesma sessão de cookie. [docs/apps/ARCH.md:50-50]
- `cam3-026` (camada:apps, None) Nas WebViews, o portal identifica pela tailnet, o OpenCode redireciona ao Authelia, o Basic é injetado pelo Caddy e o aparelho não guarda a senha; a sessão é o cookie do CookieManager. [docs/apps/painel.md:17-21]
- `sec-067` (seguranca, hard) A API do painel é uma fronteira nova com um endpoint só: o mobile fala com ela na gateway atrás da tailnet e não fala direto com Beszel, ntfy, portal ou Caddy de serviço; a API agrega e devolve o mínimo. [SECURITY.md:331-336]

### papeis-do-ambiente
- `har-172` (harness, None) A LLM executa, o workspace organiza (backlog, painel e repositórios) e este ambiente regra; o mecanismo não mora aqui. [docs/harness/ORIGEM.md:130-130]
- `sec-042` (seguranca, None) O ambiente usa os papéis do ARCH.md: admin e guest para gente; desktop, mobile e nas para equipamento; gateway e nas para servidor, com desktop como estação principal, mobile como Android da casa, nas como servidor local e gateway como VPS pública. [SECURITY.md:174-177]

### pasta-existe-antes-de-criar
- `har-120` (harness, hard) Antes de criar uma pasta, verificar se ela já existe. [docs/harness/HARNESS.md:261-261]
- `reg-177` (harness, hard) Antes de criar pasta, a sessão vê se já existe uma no disco de destino e usa a que está lá. [docs/harness/regras/operacao.md:7-8]

### pasta-livre-sem-agente
- `har-029` (harness, hard) Pasta livre, que não é repositório, não recebe agente. [docs/harness/HARNESS.md:66-66]
- `reg-004` (harness, hard) Pasta livre não vira repositório e não recebe agente. [docs/harness/regras/ambiente.md:11-12]

### peca-com-nome-material-grupo
- `reg-162` (harness, hard) Toda peça sai com nome em palavras da pessoa, material obrigatório e, se ajudar, descrição curta, e o viewer mostra os três ao abrir o item. [docs/harness/regras/modelo-3d.md:18-19]
- `reg-163` (harness, hard) O grupo é obrigatório e agrupa por função, não por forma, como Caixa, Celular, Hub e fio e Junções, e o que fixa uma coisa na outra é peça modelada, não detalhe suposto. [docs/harness/regras/modelo-3d.md:20-22]
- `reg-164` (harness, hard) O material é em palavras simples, e o que a sessão supôs diz suposto no próprio material e na descrição e vira pergunta para a pessoa. [docs/harness/regras/modelo-3d.md:23-24]
- `reg-165` (harness, hard) O nome da peça não leva ponto, barra, dois-pontos nem colchete, porque o carregador do GLB os remove. [docs/harness/regras/modelo-3d.md:25-25]
- `reg-173` (harness, soft) Peça nomeada e colorida deixa a pessoa ligar e desligar cada parte do conjunto. [docs/harness/regras/modelo-3d.md:48-48]
- `svc-126` (camada:tools, hard) Cada peça de um objeto tem nome, material obrigatório, grupo e cor; grupo é a pasta da lista e fita/parafuso/pino vão em 'Junções'. [docs/tools/model3d.md:24-28]

### pergunta-so-caso-grande
- `har-038` (harness, hard) A autonomia é o padrão: a sessão decide e segue. [docs/harness/HARNESS.md:90-90]
- `har-043` (harness, hard) A sessão pergunta à pessoa só no caso grande (segurança, o que toca ARCH.md ou quebra o harness, ou irreversível/externo como push e apagar dado); fora disso segue sozinha. [docs/harness/HARNESS.md:102-104]
- `reg-065` (harness, hard) Pela divisão arquiteta × IA, a decisão grande é da pessoa e a implementação é da IA. [docs/harness/regras/backlog.md:90-90]
- `reg-066` (harness, hard) Grande, que vira pergunta à pessoa como decisão na fila, é segurança, o que toca o ARCH.md ou quebra o harness, e o irreversível ou externo, como push, apagar dado e ação em repositório alheio. [docs/harness/regras/backlog.md:91-92]
- `reg-097` (harness, hard) Na dúvida se é grande, a sessão pergunta; se é implementação, decide. [docs/harness/regras/conversa.md:16-16]

### permissao-por-forma-de-uso
- `har-101` (harness, hard) A permissão é concedida por forma de uso, nunca por comando solto. [docs/harness/HARNESS.md:224-224]
- `reg-132` (harness, None) A permissão é por forma de uso, a capacidade e nunca o comando solto, e cada forma tem a própria allowlist, de modo que git ou python soltos não são permissão. [docs/harness/regras/glossary.md:73-75]
- `reg-146` (harness, hard) A permissão é por forma de uso, não por comando: ler repo, editar repo, ler git, escrever git, rodar teste, rodar build, rede, instalar, administrar, configuração e /tmp. [docs/harness/regras/isolamento.md:41-42]
- `reg-147` (harness, hard) Cada forma de uso tem a própria allowlist, e comandos entram dentro dela, nunca soltos, porque git e python não são permissão. [docs/harness/regras/isolamento.md:43-44]

### piso-e-teto
- `cam-096` (camada:workshop, hard) Cada página declara piso (abaixo frustra) e teto (acima não muda o resultado). [docs/workshop/ARCH.md:18-18]
- `cam3-181` (camada:workshop, hard) Cada item tem piso, abaixo do qual frustra, e teto, acima do qual não muda o resultado, declarados. [docs/workshop/workshop.md:19-19]

### politica-unica-de-permissoes
- `har-100` (harness, hard) A política é única para Claude e OpenCode, negada por padrão e falha fechada. [docs/harness/HARNESS.md:223-223]
- `reg-131` (harness, None) A política é a política central de capacidades, um motor e dois adaptadores, Claude e OpenCode, negada por padrão, com permissão por forma de uso e a mesma decisão nos dois. [docs/harness/regras/glossary.md:71-72]
- `reg-148` (harness, hard) Comando desconhecido ou ambíguo cai em ask, sem pessoa para responder cai em deny, e a mesma ação tem a mesma decisão no Claude e no OpenCode. [docs/harness/regras/isolamento.md:45-46]
- `reg-149` (harness, hard) Só entra configuração de harness que dê para centralizar, e configuração que só existe numa ferramenta não vira regra do ambiente. [docs/harness/regras/isolamento.md:47-48]

### publico-e-chave-kerckhoffs
- `arq-013` (arch, hard) A proteção está na chave e não no código: o sistema segue seguro mesmo com a definição pública, a segurança vem do que só o dono sabe ou tem, e coação física fica fora do modelo de ameaça. [ARCH.md:47-52]
- `arq-196` (arch, hard) A proteção está na chave e não no código (Kerckhoffs): a definição da rede é pública, inclusive o código administrativo, a segurança depende só do que o dono sabe ou tem, coação física fica fora e o dono assume o risco da exposição. [ARCH.md:475-475]
- `dec-004` (arch, hard) A segurança depende apenas do que o dono sabe ou tem (chaves, senhas, frases-senha), e coação física contra o dono fica fora do modelo de ameaça. [docs/DECISIONS.md:33-36]
- `dec-005` (arch, None) Se o sistema só fosse seguro enquanto o código é secreto, publicar a rede o enfraqueceria; seguro com o código aberto (Kerckhoffs), publicar é possível. [docs/DECISIONS.md:38-40]
- `doc-016` (seguranca, hard) O sistema segue seguro com a definição pública porque a proteção está nas chaves, senhas e frases-senha fora do repo; coação física fica fora do modelo de ameaça. [docs/glossario.md:259-266]
- `raiz-018` (manifesto, hard) Como a definição é toda pública, inclusive o que exige administrador, a proteção está na chave e não em esconder o código (princípio de Kerckhoffs). [MANIFESTO.md:15-15]
- `raiz-021` (readme, hard) Tudo que define a rede é público, inclusive o código administrativo com sudo; só o dado do dono (pessoal, chave, senha, valores da casa) fica fora, na instância privada instance/. [README.md:25-28]
- `sec-002` (seguranca, hard) A definição da rede é pública, inclusive o código que usa sudo, e o sistema tem de continuar seguro mesmo que o adversário leia tudo; o que protege é a chave, não o sigilo do código. [SECURITY.md:14-19]

### push-e-recreacao-do-remoto-e-da-pessoa
- `reg-262` (harness, hard) GitHub é a CLI gh por HTTPS com o login da pessoa, e a sessão não faz push, deploy nem ação remota por conta própria, nem por gh. [docs/harness/regras/sessoes.md:248-249]
- `reg-269` (harness, hard) Antes de escrever o arquivo da sessão de push, a sessão roda git remote -v: o núcleo redemoinho vai para o GitHub por gh/HTTPS e a instância para um remoto próprio no NAS por SSH, e o remoto não se presume. [docs/harness/regras/sessoes.md:267-269]
- `svc-152` (camada:tools, hard) O ensaio de reescrita não empurra nem apaga o repo antigo: push e recriação do remoto são da pessoa. [docs/tools/pii-scan.md:257-258]

### quatro-pilares
- `arq-065` (arch, hard) P0 é o item que toca um dos quatro pilares (segurança, arquitetura, harness, documentação) e, dentro de P0, a ordem segue o pilar mais alto. [ARCH.md:283-284]
- `arq-093` (arch, hard) Os quatro pilares são prioridade permanente, nesta ordem: segurança, arquitetura, harness e documentação; item que toca um deles é P0 na posição do pilar mais alto. [ARCH.md:372-372]
- `doc-017` (manifesto, hard) A prioridade permanente é segurança, arquitetura, harness e documentação, nessa ordem; item que toca um deles é P0. [docs/glossario.md:268-273]
- `har-081` (harness, hard) Os quatro pilares, nessa ordem, são segurança, arquitetura, harness e documentação; item que toca um deles é P0 e vem antes, na ordem do pilar mais alto. [docs/harness/HARNESS.md:183-184]
- `reg-046` (harness, hard) Os quatro pilares do trabalho, em ordem permanente, são segurança, arquitetura, harness e documentação, e o resto vem sempre depois. [docs/harness/regras/backlog.md:45-46]

### quem-executa-comando-admin
- `doc-008` (seguranca, hard) A sessão nunca executa comando administrativo por conta própria, nem por caminho indireto: mostra o comando inteiro e espera a autorização da pessoa. [docs/glossario.md:177-183]
- `har-033` (harness, hard) Comando administrativo ou privilegiado é decisão da pessoa: a sessão pede fora do painel do agente, mostra o comando inteiro e espera a autorização antes de qualquer execução, e nunca executa por conta própria nem por caminho indireto. [docs/harness/HARNESS.md:74-77]
- `har-106` (harness, hard) A categoria administrativa é negada por padrão, e a lista concreta de comandos é dado do freio, não regra. [docs/harness/HARNESS.md:230-231]
- `reg-020` (harness, hard) Comando administrativo nunca é executado pela sessão por conta própria: ela pede fora do painel do agente, mostra o comando inteiro e espera a autorização explícita da pessoa. [docs/harness/regras/ambiente.md:50-52]
- `reg-021` (harness, hard) A pessoa autoriza e roda o comando na máquina dela; a sessão espera a autorização, não executa por caminho indireto, e recebe de volta a saída e o código de saída. [docs/harness/regras/ambiente.md:53-54]
- `reg-105` (harness, hard) Comando administrativo a sessão não executa: pede fora do painel do agente, mostra o comando completo e espera a autorização explícita da pessoa, que autoriza e roda. [docs/harness/regras/conversa.md:45-47]
- `reg-123` (harness, hard) A decisão do comando administrativo é da pessoa, e a sessão pede fora do painel, mostra o comando inteiro, espera a autorização e nunca executa por conta própria nem por caminho indireto. [docs/harness/regras/glossary.md:46-48]
- `reg-182` (harness, hard) Comando administrativo a sessão pede fora do painel do agente, mostra o comando completo e espera a autorização explícita da pessoa, nunca executando por conta própria. [docs/harness/regras/operacao.md:16-18]
- `reg-196` (harness, hard) A decisão é da pessoa, e a sessão nunca executa comando administrativo por conta própria nem por caminho indireto: não embrulha o pedido em ferramenta de elevação, não pede senha e não monta script para furar a espera. [docs/harness/regras/permissions.md:18-20]
- `reg-197` (harness, hard) Quando o trabalho precisa do comando, a sessão entrega o pedido à pessoa. [docs/harness/regras/permissions.md:20-20]
- `reg-198` (harness, hard) O pedido é feito fora do painel do agente com o comando inteiro visível, a pessoa lê, autoriza e roda na máquina dela, e a sessão espera a autorização sem tratar silêncio como sim. [docs/harness/regras/permissions.md:24-26]
- `reg-199` (harness, None) A saída e o código de saída voltam para a sessão, para ela continuar o trabalho sem repetir o pedido. [docs/harness/regras/permissions.md:28-28]

### quem-prepara-nao-executa
- `har-155` (harness, hard) Quem prepara não executa: o adaptador devolve a linha de comando e o ambiente, e quem sobe o agente é a ferramenta de sessão externa. [docs/harness/choke-point.md:15-16]
- `reg-226` (harness, hard) Quando uma ação precisa do acesso da pessoa, como root, remoto ou externo, a sessão não executa: escreve backlog/sessao-<slug>.json e para. [docs/harness/regras/sessoes.md:71-72]
- `reg-227` (harness, hard) O gatilho é a pessoa pedir para salvar as sessões ou a sessão ter decisão ou comando para ela, e a sessão nunca executa os comandos do arquivo. [docs/harness/regras/sessoes.md:73-74]

### quem-roda-sudo
- `arq-009` (arch, hard) Sudo é normal e a pessoa decide quando rodar; a sessão de IA nunca executa sudo ou root nem acessa a máquina solta. [ARCH.md:36-38]
- `arq-096` (arch, hard) A sessão nunca usa root, nem para ler log, porque o log do Caddy já é root:nas 0640 e o usuário nas lê sem root. [ARCH.md:375-375]
- `cam-060` (camada:dotfiles, hard) O código ou a sessão não elevam privilégio por conta própria: comando com sudo pode existir, mas quem aplica é a pessoa depois de ver o que muda, o risco e a volta. [docs/dotfiles/ARCH.md:15-16]
- `cam-090` (camada:ansible, hard) Ações perigosas do desktop (desktop_login, desktop_system) só rodam com a instância listando o role e --tags explícita; desktop_packages usa root só por tarefa com become: true. [docs/ansible/ARCH.md:39-42]
- `dec-007` (arch, hard) Comando com sudo pode morar no repositório, mas a IA nunca executa sudo nem acessa as máquinas por conta própria: quem roda é a pessoa, sabendo o risco. [docs/DECISIONS.md:47-50]
- `dec-008` (arch, None) Administrar a máquina faz parte de defini-la; o que importa é apresentar o risco e deixar a pessoa escolher o momento de aplicar, sem dar à IA acesso solto. [docs/DECISIONS.md:52-54]
- `dec-009` (arch, None) Toda aplicação de comando administrativo exige a presença da pessoa. [docs/DECISIONS.md:56-56]
- `sec-014` (seguranca, hard) Identidade e desktop instalam e rodam em $HOME, sem sudo, pkexec, doas, unit de sistema ou escrita em /etc e /usr; ler /usr/share é permitido, escrever não. [SECURITY.md:60-62]
- `sec-036` (seguranca, hard) Se a operação do instalador exigir root, ela não é identidade: o instalador para e manda para a infra. [SECURITY.md:153-153]
- `sec-050` (seguranca, None) Do container para o host, o grupo docker é equivalente a root e não há user namespace remap, mesmo com bind em loopback, firewall das bridges e socket :ro. [SECURITY.md:215-215]
- `sec-051` (seguranca, None) Do usuário do desktop para root, o sudoers estreito do nas está pendente de aplicar e, até lá, o nas tem NOPASSWD amplo, com polkit só para o helper de VM. [SECURITY.md:216-216]

### questionario-unico-do-refinamento
- `har-089` (harness, hard) No refinamento com decisão grande, as perguntas vão num questionário único de abertura (até 4, a recomendada primeiro) e o item sai com Suposições; "salva sem refinar" vale a qualquer momento, sem enquete. [docs/harness/HARNESS.md:198-200]
- `reg-054` (harness, hard) No questionário do refinamento entra só o que a pessoa sabe e a sessão não sabe, fato do domínio e não escolha de desenho; escolha que a sessão pode tomar vai para Suposições. [docs/harness/regras/backlog.md:63-64]
- `reg-055` (harness, hard) O refinamento abre com um conjunto só de até 4 perguntas na fila, cada uma com opções objetivas e a recomendada primeiro. [docs/harness/regras/backlog.md:65-66]
- `reg-056` (harness, hard) O questionário nunca é gotejado: nenhuma pergunta depois da abertura, nem em lote posterior. [docs/harness/regras/backlog.md:67-67]
- `reg-057` (harness, soft) Com mais de 4 fatos, as 4 de maior custo de errar vão para a fila e o resto vai para Suposições com o padrão recomendado. [docs/harness/regras/backlog.md:68-69]

### rastro-de-acao
- `har-107` (harness, hard) Toda ação deixa rastro, e lacuna de freio em código vai para a categoria Segurança. [docs/harness/HARNESS.md:232-232]
- `reg-155` (harness, hard) Toda ação deixa rastro de comando, forma de uso, decisão, sessão e pasta. [docs/harness/regras/isolamento.md:66-66]
- `reg-202` (harness, hard) Cada pedido deixa rastro do comando, da decisão da pessoa e do resultado, sem segredo e sem despejar conteúdo sensível. [docs/harness/regras/permissions.md:39-40]

### recomendacao-nao-inventario
- `cam-094` (camada:workshop, hard) A Oficina é recomendação técnica, não inventário: diz o que comprar e por quê. [docs/workshop/ARCH.md:10-10]
- `cam3-178` (camada:workshop, hard) A Oficina é kit recomendado por atividade e não inventário; o que já existe, onde foi comprado, o preço pago e a garantia ficam na ~/Biblioteca. [docs/workshop/workshop.md:3-4]

### recomendacao-pautada-nos-fundadores
- `har-055` (harness, hard) A recomendação é sempre pautada pelos documentos fundadores (MANIFESTO, ARCH e README): a sessão só marca algo como recomendado quando diz qual deles sustenta, e sem base a decisão sai sem recomendada e a sessão diz que não há. [docs/harness/HARNESS.md:133-136]
- `reg-100` (harness, hard) A recomendada traz basis com o documento fundador e o trecho que a sustentam, e sem isso o redemoinho backlog --check avisa. [docs/harness/regras/conversa.md:28-29]
- `reg-265` (harness, hard) A recomendada exige basis com o documento fundador, MANIFESTO, ARCH ou README, e o trecho que a sustenta, e sem isso a decisão não traz recomendada, com o --check avisando até as sessões abertas migrarem e depois passando a recusar. [docs/harness/regras/sessoes.md:255-257]

### rede-em-uma-pasta
- `doc-064` (outro, None) O projeto está no caminho certo, mas hoje é uma pasta que descreve a rede e só parte dela aplica a rede. [docs/avaliacao-rede-em-pasta.md:10-11]
- `raiz-011` (manifesto, hard) O projeto é uma rede em uma pasta: todas as definições da rede (travas de segurança, configs de SO, ferramentas, apps, regras de IA, firmwares, identidade visual) ficam aqui, sem dados pessoais, chaves ou senhas. [MANIFESTO.md:15-15]
- `raiz-012` (readme, hard) A descrição oficial do projeto é 'Uma rede inteira em uma pasta': o redemoinho é a definição de estado de uma rede residencial e a máquina é só o recipiente. [README.md:3-8]

### redemoinho-3d
- `arq-201` (arch, hard) redemoinho 3d <arquivo.glb> é exceção declarada a 'a CLI não sobe servidor nem abre janela': sobe servidor HTTP só em 127.0.0.1, somente leitura, serve o visualizador, os tokens e o GLB nomeado, e abre o navegador até a pessoa interromper. [ARCH.md:480-480]
- `reg-161` (harness, hard) A sessão gera o GLB, e a pessoa roda redemoinho 3d <arquivo.glb> para ver e corrigir; a correção muda um número ou posição do bloco de medidas, regenera e a tela recarrega. [docs/harness/regras/modelo-3d.md:13-14]
- `reg-172` (harness, hard) O GLB é o contrato, porque qualquer visualizador abre, e o viewer do repositório mostra peça por peça com cor, wireframe, corte e medida sem a pessoa aprender um programa de modelagem. [docs/harness/regras/modelo-3d.md:46-47]
- `reg-175` (harness, hard) O servidor do viewer é só da pessoa: 127.0.0.1, somente leitura e um arquivo, exceção declarada no ARCH.md da CLI. [docs/harness/regras/modelo-3d.md:50-51]

### refinamento-em-lote
- `har-088` (harness, hard) Refinar não pede autorização: a sessão refina qualquer demanda, nova ou de A refinar, quando precisar, decidindo a implementação pelo padrão numa rodada só, e A refinar termina vazia salvo item com decisão grande. [docs/harness/HARNESS.md:195-197]
- `reg-073` (harness, hard) O refinamento vale para tudo de A refinar numa rodada só. [docs/harness/regras/backlog.md:108-108]
- `reg-074` (harness, hard) Cada item refinado sai com Caminhos, Depende de, Aceite, Validação e Suposições, decidindo pelo padrão. [docs/harness/regras/backlog.md:109-109]
- `reg-075` (harness, hard) Só o item com decisão grande fica em A refinar, com Falta decidir e as perguntas no questionário único da abertura. [docs/harness/regras/backlog.md:110-111]

### registro-da-decisao-no-item
- `har-091` (harness, hard) A decisão da pessoa vai para o `Decidido` do item na hora em que ela responde, antes da próxima pergunta, nunca em lote no fim; item com Decidido não é perguntado de novo. [docs/harness/HARNESS.md:203-204]
- `reg-058` (harness, hard) A resposta da pessoa vai para o Decidido do item antes do próximo passo, e o item não espera a resposta para ser salvo com o que se sabe. [docs/harness/regras/backlog.md:70-71]
- `reg-250` (harness, hard) A sessão lê o arquivo de decisões e registra no ARCH.md, no arquivo de decisões ou no backlog, conforme o caso. [docs/harness/regras/sessoes.md:196-197]

### regra-de-corte-do-kit
- `cam-095` (camada:workshop, hard) Entra o item mais barato que não frustra; o que falha, mente na spec ou quebra sai, e o degrau profissional só entra quando a vida útil paga a diferença. [docs/workshop/ARCH.md:14-17]
- `cam3-179` (camada:workshop, hard) O nível é hobbista sério: o item mais barato que não frustra, nem o mais barato nem o de bancada profissional. [docs/workshop/workshop.md:16-17]

### regra-geral-sobe
- `har-022` (harness, hard) Regra geral sobe para o HARNESS.md, e o repositório que a contrariar diz o motivo. [docs/harness/HARNESS.md:51-51]
- `reg-085` (harness, hard) Regra que virou regra mora no harness, não no item. [docs/harness/regras/backlog.md:138-138]

### remover-dois-sentidos
- `arq-054` (arch, hard) Remover tem dois sentidos e a sessão pergunta qual antes de agir: parar de usar, com o código ficando, ou apagar do repositório, saindo do git e do histórico. [ARCH.md:234-235]
- `arq-169` (arch, hard) Remover tem dois sentidos e a sessão pergunta qual antes de agir: parar de usar, com o código ficando, ou apagar do repositório, saindo do git e do histórico. [ARCH.md:448-448]
- `raiz-057` (readme, hard) Remover tem dois sentidos (parar de usar ou apagar do repositório e do histórico), e a sessão pergunta qual antes de agir; o que sai de um lado considera também o outro. [README.md:90-92]

### repo-extras
- `arq-051` (arch, hard) O que é útil mas não é definição da rede mora num repo só, redemoinho-extras, com clone em extras/ como repo aninhado, não submodule; a migração é irreversível e depende do dono. [ARCH.md:224-227]
- `arq-097` (arch, hard) Um repo de extras só, redemoinho-extras, guarda o útil que não é definição da rede; o clone fica em extras/, repo aninhado fora do git do público, e mover mídia, jogos e Lauda é irreversível e depende do dono. [ARCH.md:376-376]
- `cam3-012` (camada:ansible, hard) O que é útil mas não define a rede mora no repo redemoinho-extras clonado em extras/; até a migração os clones media/ e games/ continuam e o roles_path os inclui, valendo para eles a mesma regra de defaults desligados. [docs/ansible/ansible.md:112-118]
- `dec-013` (arch, hard) Em vez de um repositório por assunto, existe um único redemoinho-extras para o que é útil mas não define a rede. [docs/DECISIONS.md:74-77]
- `dec-014` (arch, None) Um repositório para cada coisa não compensa, e conteúdo sem relevância para a rede, como o Lauda, não justifica repo próprio. [docs/DECISIONS.md:79-80]
- `doc-018` (outro, None) O redemoinho-extras guarda o que é útil mas não é definição da rede, clonado em extras/ fora do git do repo público. [docs/glossario.md:275-281]
- `raiz-060` (readme, hard) O que é útil mas não é definição da rede (mídia, jogos, Lauda) mora no repo redemoinho-extras, clonado em extras/ fora do git do público, como repo aninhado e não submodule. [README.md:95-98]
- `svc-112` (camada:tools, None) As ferramentas pessoais que saíram do núcleo moram no repo de extras e em instance/tools/. [docs/tools/tools.md:30-31]

### repo-proprio-autoriza-sessao
- `har-058` (harness, hard) Os repositórios próprios em instance/repos/ são projetos da pessoa: o pedido dela autoriza a sessão a trabalhar ali (ler, editar, testar, preparar), e o que for remoto ou só ela roda (push, deploy, acesso externo) vai para a fila. [docs/harness/HARNESS.md:142-145]
- `reg-264` (harness, hard) Os repositórios próprios em instance/repos são projetos da pessoa, que o ambiente só envolve com suas regras e pontos de controle; pedido dela sobre um deles autoriza a sessão a trabalhar nele seguindo as regras do próprio repo, e o que sai da máquina ou precisa do acesso dela vira comando da fila. [docs/harness/regras/sessoes.md:251-254]

### repo-publico-recebe-definicao
- `arq-047` (arch, hard) O repo público recebe toda definição da rede, inclusive script administrativo; o que muda de casa vira variável lida da instância. [ARCH.md:209-212]
- `dec-001` (arch, hard) Todo o estado da rede, inclusive o código administrativo com sudo, fica no repositório público; só o dado do dono (pessoal, chaves, senhas e valores da casa) fica fora. [docs/DECISIONS.md:20-23]
- `dec-002` (arch, None) Publicar só o código que aplica parte da rede descreveria a rede pela metade, e o dono quer um lugar único onde a definição e o código que a aplica estejam juntos. [docs/DECISIONS.md:25-27]
- `dec-003` (arch, None) Quem lê o repositório vê como a rede é montada, mas os valores e as chaves ficam fora dele. [docs/DECISIONS.md:29-29]
- `dec-022` (arch, hard) Cloud-init, bootstrap da VPS e playbooks por máquina ficam no ansible/ público, enquanto nome do provedor, domínio, IP, credencial, inventário e host_vars ficam na instância. [docs/DECISIONS.md:115-118]
- `dec-023` (arch, None) A lógica faz parte da definição da rede, e o que identifica a instalação é só o valor (provedor, domínio, IP, credencial). [docs/DECISIONS.md:120-121]
- `dec-024` (arch, None) O repositório mostra como a VPS é preparada, sem revelar qual provedor nem as credenciais. [docs/DECISIONS.md:123-123]
- `doc-019` (seguranca, hard) O repo público recebe toda a definição, inclusive o código administrativo com sudo, e nunca dado do dono; o push é da pessoa e o histórico local nunca é enviado. [docs/glossario.md:291-297]
- `raiz-059` (readme, hard) O repo público no GitHub é o estado da rede e recebe toda a definição, com push feito pela pessoa. [README.md:85-87]

### reprodutibilidade-do-ambiente
- `cam-058` (camada:dotfiles, hard) O ambiente é reproduzido por clone, decrypt, apply (link-configs.sh e apply-env.py); home/ espelha o $HOME. [docs/dotfiles/ARCH.md:9-10]
- `cam3-111` (camada:dotfiles, hard) A dotfiles é dona do ambiente de sistema da máquina e o reproduz a partir de uma pasta no ciclo clone, decrypt e apply. [docs/dotfiles/dotfiles.md:3-4]

### resposta-aberta-na-decisao
- `arq-136` (arch, hard) Toda decisão de múltipla escolha na sessão oferece também resposta aberta, e a sessão trata o texto digitado como a decisão. [ARCH.md:415-415]
- `reg-248` (harness, hard) Toda decisão com opções aceita também resposta aberta de até 20000 caracteres, que vale como decisão e ganha a coluna aberta no registro, sem mudar a decisão que já é texto livre. [docs/harness/regras/sessoes.md:185-188]

### revisao-continua-de-seguranca
- `reg-157` (harness, soft) A modelagem de ameaças é contínua, o que não se mede se declara, e a segurança sobe em degraus reversíveis e com teste sem tirar a autonomia do agente. [docs/harness/regras/isolamento.md:69-70]
- `sec-026` (seguranca, hard) A segurança é revisada continuamente: test_security.py e o fuzzer do SVG rodam no make check, o CI roda make -C brand check e gitleaks, e a política é revista quando muda o modelo de ameaça, o gerador ou o instalador. [SECURITY.md:107-109]

### revisao-por-excecao
- `har-041` (harness, hard) No modo padrão a IA implementa com pouca assistência, decide a implementação, escreve código e testes, roda a validação e commita; no despacho, o subagente entrega e a sessão que despachou commita, e a pessoa revisa por PR ou exceção. [docs/harness/HARNESS.md:98-100]
- `raiz-049` (readme, soft) Quase todo o conteúdo é gerado por IA; segurança e arquitetura são decididas pela pessoa e o resto ela revisa por exceção. [README.md:22-23]
- `reg-237` (harness, soft) Só vale revisão de diff relevante, como segurança, arquitetura, o que muda a máquina ou o que a pessoa pediu para ver, e não de toda mudança. [docs/harness/regras/sessoes.md:140-141]
- `reg-238` (harness, hard) A revisão tem opções fixas aprovar e pedir mudança, a resposta vai para decisoes como a de uma decisão, e o diff é montado pelo código da tela a partir de paths e ref, com git só de leitura e sem comando de diff no arquivo. [docs/harness/regras/sessoes.md:136-141]

### risco-apresentado
- `arq-010` (arch, hard) Toda ação com efeito mostra antes de aplicar o que muda, o risco e como voltar, e a pessoa aceita ou recusa. [ARCH.md:38-40]
- `har-040` (harness, hard) Decisão grande chega à pessoa em duas linhas, o que muda para ela e qual o risco, com a recomendação primeiro; o risco é sempre apresentado e quem decide aceita ou recusa. [docs/harness/HARNESS.md:95-97]
- `har-053` (harness, hard) A resposta ao arquiteto não despeja decisão, comando nem risco no meio do texto: isso vai para a sessão estruturada e o chat leva uma linha apontando para o `redemoinho backlog`; decisão com risco de segurança vira sempre decision(risk="seguranca"), com consequência e recomendação. [docs/harness/HARNESS.md:127-129]
- `raiz-009` (manifesto, hard) O projeto visa forte apelo para segurança: risco se entende e se aceita, ninguém é obrigado a nada, mas o risco precisa ser apresentado. [MANIFESTO.md:13-13]
- `reg-215` (harness, hard) Toda decisão com risco de segurança vira decision(..., risk="seguranca") com a consequência e a recomendação, e a sessão as põe cedo na fila salvo quando dependem de um comando antes. [docs/harness/regras/sessoes.md:30-32]
- `sec-013` (seguranca, hard) Nenhuma mudança entra se enfraquecer uma invariante; a exceção é risco aceito, e só o dono aceita depois de ver o que muda, a chance e a volta, com o aceite registrado no ARCH.md. [SECURITY.md:58-58]

### roles-genericos
- `cam-083` (camada:ansible, hard) Roles são genéricos: variáveis no lugar de provedor, IP, domínio e usuário; todo role vem com <role>_enabled: false e <role>_required_vars. [docs/ansible/ARCH.md:12-14]
- `cam3-011` (camada:ansible, hard) Novo role nasce em ansible/roles com defaults desligado, required vars, um bloco guardado por when enabled, become quando precisar de root e nunca com nome de provedor, IP, domínio ou usuário real. [docs/ansible/ansible.md:79-87]

### saida-em-dist
- `cam-072` (camada:brand, hard) A saída dos geradores vai para brand/dist/, fora do git, e a fonte vetorial é validada pelos make_*.py. [docs/brand/ARCH.md:13-15]
- `cam3-050` (camada:brand, None) tokens.json e redemoinho.svg são a fonte; o artefato gerado fica em brand/dist/ e o que for adotado de vez entra no dotfiles/ ou por item próprio, sempre a partir dos tokens. [docs/brand/brand.md:184-188]
- `cam3-088` (camada:brand, hard) tokens.json e redemoinho.svg são a fonte, o que é gerado mora em brand/dist/ fora do git e o consumidor não edita cópia adotada à mão. [docs/brand/RULES.md:132-137]
- `doc-054` (outro, hard) Arquivo gerado em dist/ ou brand/dist/ não é fonte e não entra no lint. [docs/development.md:39-40]

### saude-do-codigo-gerado
- `har-019` (harness, hard) SAST, DAST e SCA não bastam para código gerado por IA quando ninguém lê o PR; o ambiente exige harness determinístico, choke points e revisão. [docs/harness/HARNESS.md:42-43]
- `reg-116` (harness, hard) SAST, DAST e SCA não bastam para código gerado por IA quando ninguém lê o PR, e o ambiente exige harness determinístico, choke points e revisão. [docs/harness/regras/glossary.md:26-28]

### scan-de-segredos-no-commit
- `doc-011` (seguranca, hard) O gancho .githooks/pre-commit passa gitleaks no que vai ser commitado e bloqueia o commit se achar segredo ou se a ferramenta faltar; é ligado por make hooks. [docs/glossario.md:216-222]
- `har-109` (harness, hard) Há scan de segredos antes de todo commit, e o achado diz onde, nunca o valor. [docs/harness/HARNESS.md:237-237]
- `reg-088` (harness, hard) O scan de segredos roda antes de todo commit, da raiz do repositório, e só se commita com o scan limpo. [docs/harness/regras/commits.md:7-8]
- `reg-089` (harness, hard) O scan vale para cada commit, inclusive o de fechar a sessão, e lê os arquivos como estão, sem respeitar .gitignore, e a história do git. [docs/harness/regras/commits.md:7-9]
- `reg-090` (harness, hard) Em achado do scan, a sessão diz onde, com regra, arquivo e linha, nunca o valor, e não abre o arquivo para conferir. [docs/harness/regras/commits.md:10-11]
- `reg-091` (harness, None) Achado em arquivo que o git ignora não viaja no commit, mas segredo em claro continua fora da pasta de trabalho. [docs/harness/regras/commits.md:12-13]
- `svc-147` (camada:tools, hard) O make secrets roda o gitleaks e depois o make pii com --strict na raiz; os dois rodam sempre e o alvo falha se qualquer um achar. [docs/tools/pii-scan.md:85-87]

### script-pessoal-na-instancia
- `cam-047` (camada:tools, hard) Script ou pasta solta de uso pessoal mora em instance/scripts/, privada e fora do git público; tools/ guarda só script reutilizável do repo. [docs/tools/ARCH.md:15-16]
- `svc-107` (camada:tools, hard) Antes de escrever script novo procura-se um que já faça isso em tools/; script que pode servir de novo fica em tools/, não em /tmp. [docs/tools/tools.md:3-4]

### segredo-fora-da-pasta-de-trabalho
- `har-111` (harness, hard) Segredo em claro fora da pasta de trabalho fica cifrado no repositório ou em config do usuário. [docs/harness/HARNESS.md:242-242]
- `reg-206` (harness, hard) Segredo em claro não mora na pasta de trabalho nem ignorado pelo git, e vai para um de dois lugares: cifrado dentro do repositório, como com sops, ou em claro fora dele, em diretório de configuração do usuário. [docs/harness/regras/segredos.md:9-11]
- `svc-116` (camada:tools, hard) Não se redireciona bw list items para arquivo, que seria o cofre inteiro em claro. [docs/tools/bitwarden-helper.md:33-33]

### segredo-no-ansible
- `cam-086` (camada:ansible, hard) Segredo não vai em argv, variável de ambiente de tarefa ou saída; tarefa com segredo exige no_log: true; ansible-vault é proibido porque o cofre é sops+age. [docs/ansible/ARCH.md:24-25]
- `cam3-009` (camada:ansible, hard) O segredo vem do cofre sops+age por lookup no controlador e é gravado 0400 ou 0600; nunca vai em argv nem em ambiente de tarefa, toda tarefa com segredo usa no_log e ansible-vault é proibido. [docs/ansible/ansible.md:63-77]

### segredo-nunca-em-claro
- `cam-061` (camada:dotfiles, hard) Segredo nunca é gravado em claro; o cofre é sempre cifrado. [docs/dotfiles/ARCH.md:17-17]
- `cam3-024` (camada:apps, hard) PMK e LMK são chave e ficam no settings.toml do cartão ou na instância, nunca no repo; sem as duas o link é claro e qualquer ESP32 próximo injeta tecla. [docs/apps/crossing.md:66-75]
- `doc-021` (seguranca, hard) Valor pode aparecer em claro na instância; segredo é cifrado com sops e age e nunca entra no repo, em argumento de comando ou em log. [docs/glossario.md:307-313]
- `har-112` (harness, hard) Segredo nunca aparece no chat, em argv, em variável de ambiente ou em arquivo claro. [docs/harness/HARNESS.md:243-243]

### segredos-fora-do-repo
- `cam3-116` (camada:dotfiles, hard) O cofre sops+age mora na instância e nunca no repo público, e a chave privada do age fica em ~/.config/sops/age/keys.txt fora de todo repositório e nunca viaja. [docs/dotfiles/dotfiles.md:64-71]
- `dec-006` (arch, None) Quem obtiver uma chave abre o que ela protege; por isso o SECURITY.md lista onde cada chave fica e o que acontece se ela se perder. [docs/DECISIONS.md:42-43]
- `raiz-019` (manifesto, hard) O que só o dono sabe ou tem (chaves, senhas, frases-senha) fica fora do repositório, e o dono precisa saber onde cada uma está. [MANIFESTO.md:15-15]
- `raiz-022` (readme, hard) Segredo nunca entra no repo: .env em ~/.config/<stack>/.env passado por --env-file, o resto em instance/dotfiles/secrets.enc.yaml (sops), com gitleaks antes de cada push. [README.md:75-76]
- `sec-006` (seguranca, hard) Nenhum item do mapa de chaves (chave age, SSH, senha do sudo, LUKS, CA, Vaultwarden, B2 e contas de provedor) entra no repositório, nem cifrado, exceto o cofre sops, que só abre com a chave privada. [SECURITY.md:36-38]
- `sec-015` (seguranca, hard) A identidade não guarda .env, chave, token, keystore, senha nem dado da casa; segredo de máquina mora no cofre da instância em instance/dotfiles/secrets.enc.yaml, com sops e age. [SECURITY.md:64-65]
- `svc-008` (camada:services, hard) Os tokens do Caddy (DNS-01 e senhas internas) ficam em arquivos 0600 em ~/.config/caddy, fora do repo e nunca em argv. [docs/services/caddy.md:25-26]
- `svc-073` (camada:services, hard) O token que o Caddy injeta fica em ~nas/.config/caddy/internal-auth.env 0600, fora do repo. [docs/services/ntfy.md:21-22]

### seguranca-prioridade
- `raiz-010` (readme, hard) Segurança é a prioridade, e o SECURITY.md traz modelo de ameaça, invariantes e o que o gerador recusa. [README.md:55-56]
- `sec-001` (seguranca, hard) Segurança é a prioridade do Redemoinho: quando estética, prazo ou conveniência conflitarem com segurança, a segurança ganha. [SECURITY.md:3-5]

### sem-conta-humana-no-app
- `cam-026` (camada:services, hard) Entre Caddy e app não há conta humana: a credencial interna é aleatória, gerada no servidor e injetada pelo Caddy. [docs/services/ARCH.md:29-30]
- `svc-072` (camada:services, hard) Na frente do ntfy o login é o do Authelia; o Caddy injeta um Bearer token do usuário interno caddy, e não existe conta humana. [docs/services/ntfy.md:18-24]
- `svc-094` (camada:services, hard) A GUI do Syncthing tem usuário caddy com senha aleatória que ninguém digita; o Caddy injeta a credencial depois do Authelia. [docs/services/syncthing.md:94-99]

### sem-credencial-remota
- `har-124` (harness, hard) Não há chave SSH de agente nem credencial remota; o GitHub é `gh` por HTTPS com o login da pessoa, e o deploy é manual. [docs/harness/HARNESS.md:265-266]
- `reg-261` (harness, hard) A sessão não tem key SSH de agente nem credencial remota. [docs/harness/regras/sessoes.md:247-247]

### sem-injecao-de-shell
- `reg-239` (harness, hard) No comando, argv é uma lista sem shell, e para pipe ou && usa-se sh -c. [docs/harness/regras/sessoes.md:142-143]
- `sec-023` (seguranca, hard) Scripts usam lista de argumentos, -- e aspas, sem eval, shell=True ou concatenar entrada em comando; o instalador recusa destino fora de $HOME, inclusive via symlink. [SECURITY.md:96-98]

### sem-integracao-externa
- `cam-078` (camada:brand, hard) A marca não chama serviço externo; consumidores chamam o gerador ou leem o SVG. [docs/brand/ARCH.md:52-52]
- `har-159` (harness, hard) Nenhum módulo abre socket, servidor ou API de controle própria. [docs/harness/choke-point.md:42-42]
- `har-160` (harness, hard) Sem o Herdr instalado, todos os subcomandos de redemoinho continuam funcionando. [docs/harness/choke-point.md:43-43]

### sem-rede
- `cam-067` (camada:dotfiles, hard) dotfiles/ não faz nenhuma chamada de rede; a chave de cifra do cofre fica fora do repo. [docs/dotfiles/ARCH.md:47-48]
- `sec-018` (seguranca, hard) Gerar tema, ícone ou instalador não baixa nada: sem curl, wget, urllib, requests, socket nem atualização automática; logo de terceiro vem do pacote instalado ou de arquivo versionado com origem e licença no manifesto. [SECURITY.md:78-81]

### sessao-alheia-nao-encerra
- `har-034` (harness, hard) A sessão não encerra sessões que não criou. [docs/harness/HARNESS.md:78-78]
- `reg-254` (harness, hard) Ao encerrar o trabalho, a sessão apaga o arquivo concluído ou diz numa linha que o deixou aberto e por quê, e não apaga o arquivo de outra sessão de IA. [docs/harness/regras/sessoes.md:218-219]

### sessao-como-dado
- `arq-095` (arch, hard) A sessão é dado e não script: gera um JSON com textos e dependências, e a lógica de validação, travas, log, respostas e execução fica no código da tela; a tela nunca roda script. [ARCH.md:374-374]
- `reg-230` (harness, hard) A sessão é dado e não código: um JSON em backlog/sessao-<slug>.json, em que a sessão só preenche textos e dependências e a lógica fica no código da tela em src/session_core.py, que nunca roda script. [docs/harness/regras/sessoes.md:80-83]
- `reg-231` (harness, hard) Arquivo .sh antigo aparece como problema e não é executado, e campo desconhecido ou erro de formato recusa o arquivo inteiro dizendo onde está o erro. [docs/harness/regras/sessoes.md:82-83]

### sessao-concluida-apagada
- `har-052` (harness, hard) Antes de escrever sessão nova a sessão apaga os próprios arquivos terminados; ao encerrar apaga o concluído ou diz numa linha por que ficou aberta, e descartar sessão alheia é da pessoa (discard, e o --wait de quem esperava sai com 40). [docs/harness/HARNESS.md:124-126]
- `reg-243` (harness, hard) O arquivo da sessão é dado da pessoa, e a sessão não o apaga antes do aviso de tudo fechado pelo --wait. [docs/harness/regras/sessoes.md:162-162]
- `reg-246` (harness, hard) Depois do aviso de tudo fechado, a sessão lê o log e valida o que rodou sem presumir sucesso, e ao apagar o sessao-<slug>.json apaga também os saida-<sessão>-*.txt. [docs/harness/regras/sessoes.md:178-179]
- `reg-252` (harness, hard) A sessão apaga o backlog/sessao-<slug>.json depois da validação, o log fica como histórico e a pessoa manda limpar quando quiser. [docs/harness/regras/sessoes.md:211-212]
- `reg-253` (harness, hard) Antes de escrever uma sessão nova, a sessão confere os próprios arquivos abertos e apaga as suas que já terminaram, com os saida-<sessão>-*.txt. [docs/harness/regras/sessoes.md:216-217]

### sessao-de-outro-repo
- `arq-178` (arch, hard) Sessão de outro repo mora em backlog/repos/<nome>/ do núcleo, e Tipo e Pilar continuam obrigatórios no item do backlog. [ARCH.md:457-457]
- `reg-223` (harness, hard) O backlog de cada repo é o BACKLOG.md da raiz dele, gitignorado, e a pasta de sessões de outro repo é backlog/repos/<nome>/ dentro do checkout do núcleo, para não criar pasta privada dentro de outro repo nem arriscar commit dela. [docs/harness/regras/sessoes.md:56-58]
- `reg-224` (harness, hard) A sessão descobre onde escrever com redemoinho backlog --repo <nome> dir, que cria a pasta 0700 se faltar e imprime os dois caminhos; sem --repo o comando vale para o repo da pasta atual ou o núcleo. [docs/harness/regras/sessoes.md:59-62]

### sessao-em-arquivo
- `arq-174` (arch, hard) Sessão que precisa do acesso da pessoa é arquivo em backlog/ na raiz do checkout, com log e decisões ao lado, gitignored, modo 0700 e criado sob demanda; a tela recusa arquivo alheio, gravável por outros ou com symlink, e o /tmp não é usado. [ARCH.md:453-453]
- `reg-106` (harness, hard) A ação pontual com acesso da pessoa vai para backlog/sessao-<slug>.json na raiz do checkout, gitignorada e 0700, com título e sessão, e a sessão para. [docs/harness/regras/conversa.md:48-51]
- `reg-143` (harness, hard) A ação pontual que precisa do acesso da pessoa vai para backlog/sessao-<slug>.json na raiz do checkout, com log e decisões ao lado, pasta 0700 gitignorada, nunca /tmp, e a home não recebe nada. [docs/harness/regras/isolamento.md:30-31]
- `reg-216` (harness, hard) A home é da pessoa e não recebe nada: a sessão é um arquivo backlog/sessao-<slug>.json na raiz do checkout, arquivo presente significa sessão aberta, e a sessão apaga quando termina. [docs/harness/regras/sessoes.md:36-38]
- `reg-219` (harness, hard) A pasta backlog/ é gitignorada, criada sob demanda com mkdir -m 0700, e o arquivo, o log e as decisões têm modo 0600, com o arquivo temporário saindo na validação. [docs/harness/regras/sessoes.md:41-44]

### sessao-na-ferramenta
- `arq-041` (arch, hard) A sessão roda na ferramenta da pessoa (Claude Code, OpenCode ou Codex) e nunca abre janela; a CLI prepara arquivos e a ferramenta externa é dona do id, da retomada e do fim da sessão. [ARCH.md:179-188]
- `reg-006` (harness, hard) A sessão roda na ferramenta de sessão da pessoa, e a CLI redemoinho não abre janela. [docs/harness/regras/ambiente.md:9-10]

### sessao-nao-abre-visualizador
- `reg-174` (harness, hard) A sessão não abre navegador no desktop da pessoa, pela regra de teste headless, e quem abre é ela. [docs/harness/regras/modelo-3d.md:49-49]
- `svc-130` (camada:tools, hard) A IA confere pelo spec sem navegador e não roda redemoinho 3d no desktop; quem abre o visualizador é a pessoa. [docs/tools/model3d.md:48-48]

### sessao-relativa-ao-repo
- `har-030` (harness, hard) A sessão não acessa nada fora do repositório, salvo leitura das pastas XDG da pessoa; dentro do repositório lê e escreve qualquer arquivo, mas pergunta antes do que for crítico (config da máquina, settings, hooks, segredos). [docs/harness/HARNESS.md:67-69]
- `har-179` (harness, hard) Não existe sessão de home: a sessão de repositório escreve no próprio repositório, em /tmp e na config da máquina (~/.config, inclusive config.yaml), e o resto do sistema é leitura. [docs/harness/ORIGEM.md:140-140]
- `reg-011` (harness, hard) A sessão é relativa a um repositório e não acessa nada fora dele, salvo leitura das pastas XDG da pessoa. [docs/harness/regras/ambiente.md:26-28]
- `reg-120` (harness, None) A sessão é uma instância de agente com papel e raiz, relativa a um repositório. [docs/harness/regras/glossary.md:42-42]
- `reg-153` (harness, hard) Sessão é relativa a um repositório, e pasta livre não recebe sessão. [docs/harness/regras/isolamento.md:59-59]

### sessao-sem-privilegio
- `doc-020` (seguranca, hard) Cada sessão de IA tem contexto próprio e não ganha privilégio; o que exige root é pedido à pessoa, nunca feito pela sessão. [docs/glossario.md:299-305]
- `reg-229` (harness, hard) A sessão não põe segredo no script, não eleva privilégio e não esconde rede. [docs/harness/regras/sessoes.md:76-76]

### sessoes-paralelas
- `har-105` (harness, hard) A coordenação entre sessões é pelos arquivos, com reserva no BACKLOG.md (`redemoinho backlog take`) e a sessão de cada uma; a mensagem direta entre sessões, quando a ferramenta tem, é complemento. [docs/harness/HARNESS.md:228-229]
- `raiz-070` (readme, soft) Várias sessões podem trabalhar ao mesmo tempo em caminhos disjuntos; se duas precisarem do mesmo arquivo, combinam entre si em vez de sobrescrever. [README.md:141-143]

### so-a-pessoa-edita-nao-vira-item
- `har-048` (harness, hard) O que só a pessoa edita (repositório de que a sessão não é dona, cofre de segredos) não vira item: a sessão escreve o arquivo da sessão e segue. [docs/harness/HARNESS.md:112-113]
- `reg-076` (harness, hard) Repositório que a sessão não é dona e o cofre de segredos não viram item de backlog. [docs/harness/regras/backlog.md:115-115]
- `reg-077` (harness, hard) Nesses casos a sessão entrega o comando ou patch num arquivo de sessão e segue o que não depende dele. [docs/harness/regras/backlog.md:116-117]
- `reg-108` (harness, hard) O que só a pessoa edita, como repositório de que a sessão não é dona e cofre de segredos, não vira item: a sessão entrega o comando ou patch e segue o que não depende dele. [docs/harness/regras/conversa.md:52-53]

### spec-como-teste
- `reg-170` (harness, hard) Medida nova da pessoa entra no spec primeiro, e se o modelo reprova a sessão conserta o modelo, não o spec. [docs/harness/regras/modelo-3d.md:41-41]
- `svc-127` (camada:tools, hard) Todo objeto tem um spec.json e export_glb o roda antes de gravar: sem spec que passa não há GLB. [docs/tools/model3d.md:44-46]

### spec-do-objeto-3d
- `har-115` (harness, hard) Todo objeto tem um spec em JSON (medidas da pessoa, folgas e o que pode se penetrar) e o modelo roda em cima dele; sem spec que passa não há GLB. [docs/harness/HARNESS.md:252-253]
- `har-116` (harness, hard) Peças não se sobrepõem nem dividem plano, porque z-fighting é colocação errada e o conserto é geometria; encosto sem folga é declarado no spec, e tinta e afins são acabamento por face, não peça solta. [docs/harness/HARNESS.md:253-255]
- `har-117` (harness, hard) A sessão nunca abre o visualizador nem o navegador por conta própria. [docs/harness/HARNESS.md:255-256]
- `har-118` (harness, hard) Medida que não veio da pessoa vai marcada como estimada no spec. [docs/harness/HARNESS.md:256-256]
- `reg-168` (harness, hard) O spec JSON do objeto é o teste: tamanho de cada peça e do conjunto, região permitida, distâncias e folgas, e os pares que se penetram de propósito. [docs/harness/regras/modelo-3d.md:37-38]
- `reg-171` (harness, hard) No spec, source é measured para o que a pessoa mediu e estimated para o que a sessão supôs. [docs/harness/regras/modelo-3d.md:42-42]

### srv-redemoinho-no-nas
- `cam-037` (camada:hosts, hard) Não se edita /srv/redemoinho no NAS à mão: deploy.py --apply só avança com pull --ff-only e para se houver mudança local. [docs/hosts/ARCH.md:27-28]
- `cam3-167` (camada:hosts, hard) /srv/redemoinho é clone do repo público por SSH com deploy key só de leitura; o deploy do dia a dia faz pull ff-only e o bare antigo não alimenta mais produção depois da migração. [docs/hosts/nas.md:413-437]

### status-do-item
- `har-083` (harness, hard) O item tem status explícito ready, blocked ou done, e só ready é despachado. [docs/harness/HARNESS.md:187-187]
- `reg-069` (harness, hard) O Status do item é ready, blocked ou done, e só ready despacha. [docs/harness/regras/backlog.md:100-100]
- `reg-070` (harness, hard) Item que depende de decisão grande fica blocked: decisão X, com a decisão escrita na fila, e volta para ready quando ela é respondida. [docs/harness/regras/backlog.md:101-102]
- `reg-071` (harness, hard) Done é transitório: o item sai do BACKLOG.md na hora de fechar com redemoinho backlog done N. [docs/harness/regras/backlog.md:103-103]
- `reg-072` (harness, None) Em andamento não é status: é a reserva Sessão do take, que a tela mostra como em andamento. [docs/harness/regras/backlog.md:104-104]

### tela-principal-minima
- `cam3-061` (camada:brand, hard) A tela principal mostra busca, estado e o essencial, com o resto em plugin, menu, comando ou app drawer; painel sob demanda não vira tela principal. [docs/brand/DESIGN.md:187-205]
- `cam3-093` (camada:brand, hard) A superfície principal (Herdr, desktop e launcher Android) mostra busca, estado e o essencial, sem painel, widget ou grade de ícones fixa, e o mínimo é escolha da pessoa. [docs/brand/RULES.md:167-175]
- `reg-183` (harness, hard) A superfície principal mostra o mínimo: Herdr, desktop e launcher Android exibem busca, estado e o essencial. [docs/harness/regras/operacao.md:24-25]
- `reg-184` (harness, hard) O resto vive fora da tela principal, em plugin, menu, comando ou app drawer, sem painel, widget nem grade de ícones fixa. [docs/harness/regras/operacao.md:26-27]
- `reg-185` (harness, hard) O mínimo da tela principal é escolha da pessoa, e o que não é escolha dela não ocupa a tela. [docs/harness/regras/operacao.md:28-29]
- `reg-186` (harness, hard) A regra é da tela principal e não do painel sob demanda: painel, popup e plugin abrem quando pedidos e podem mostrar o que a tela principal não mostra. [docs/harness/regras/operacao.md:30-31]
- `reg-187` (harness, None) O estado no Herdr é discreto: a superfície pode mostrá-lo desde que não vire painel nem dispute espaço com a busca e o essencial. [docs/harness/regras/operacao.md:32-33]

### tema-escuro-unico
- `arq-122` (arch, hard) O Redemoinho só suporta tema escuro no desktop, portal, apps e visualizador: o gerador não emite variante clara e essas superfícies não aplicam claro, com o Lauda como única exceção. [ARCH.md:401-401]
- `cam3-036` (camada:brand, hard) Só há tema escuro no desktop, no portal e nos apps. [docs/brand/AGENTS.md:28-30]
- `cam3-052` (camada:brand, hard) A superfície é navy escuro e não há variante clara de identidade em tela; papel e tecido claro usam o bloco print dos tokens. [docs/brand/DESIGN.md:13-14]
- `cam3-080` (camada:brand, hard) A superfície é o navy escuro e desktop, portal e apps não têm tema claro. [docs/brand/RULES.md:53-60]

### tema-fonte-unica
- `arq-036` (arch, hard) Tema tem uma fonte em brand/tokens.json e um gerador; nenhuma superfície ganha estilo próprio fora do artefato gerado, e valor fixo em CSS ou config de app é dívida. [ARCH.md:154-155]
- `arq-119` (arch, hard) Tema tem uma fonte em tokens.json e um gerador; superfície visual só consome artefato gerado, e app instalado pelo repo precisa ser GTK3/GTK4, Qt via qt6ct ou terminal. [ARCH.md:398-398]
- `doc-102` (camada:brand, hard) O tema é um só, gerado de brand/tokens.json; cada superfície consome o artefato gerado, sem estilo próprio. [docs/linux-ide.md:76-78]

### tema-so-aplicado
- `cam-059` (camada:dotfiles, hard) dotfiles/ aplica o que saiu de brand/dist/ e não gera tema. [docs/dotfiles/ARCH.md:11-11]
- `cam3-123` (camada:dotfiles, hard) O redemoinho theme gera brand/dist/ a partir dos tokens e aplica Sway, Waybar, Rofi, nwg-menu, Ghostty, GTK e KDE, com backup do que não é symlink e o Firefox opcional. [docs/dotfiles/dotfiles.md:201-213]
- `svc-124` (camada:tools, hard) Cores e fonte do visualizador vêm de brand/dist/web/tokens.css; o viewer não tem valor de cor próprio. [docs/tools/model3d.md:16-16]

### teste-headless
- `arq-116` (arch, hard) Coisas visuais são testadas no guest Arch mais Sway, headless; o desktop da pessoa não é ambiente de teste. [ARCH.md:395-395]
- `doc-040` (outro, hard) O web-test abre página em Chromium headless isolado com perfil temporário e nunca usa o navegador, perfil, cache ou chaveiro pessoal. [docs/glossario.md:942-947]
- `doc-057` (outro, hard) Teste roda headless: sem janela, som, notificação ou navegador visível. [docs/development.md:63-63]
- `har-065` (harness, hard) Teste roda headless: não abre janela, diálogo, som, notificação nem navegador visível no desktop da pessoa, e web usa Chromium headless. [docs/harness/HARNESS.md:156-157]

### threat-model-rede-so-no-fetch
- `cam-051` (camada:tools, hard) tools/threat-model baixa o STIX do ATT&CK só no fetch e só pelas URLs fixadas em deps/mitre-attack.txt; o resto não usa rede. [docs/tools/ARCH.md:51-52]
- `svc-168` (camada:tools, hard) O fetch é o único passo com rede e abre só as URLs fixadas em deps/mitre-attack.txt; hash divergente é descartado ou recusado. [docs/tools/threat-model.md:53-58]

### tom-de-escrita
- `arq-004` (arch, hard) A sessão fala com o arquiteto no tom do MANIFESTO: técnico, transparente, direto e orientador. [ARCH.md:14-16]
- `arq-103` (arch, hard) O tom do MANIFESTO vale para documentação, comentários e UI: orientar é explicar o termo ou linkar o glossário, sem metáfora, slogan ou marketing, e a frase oficial do projeto é a exceção. [ARCH.md:382-382]
- `har-009` (harness, hard) O tom é técnico, transparente, direto e orientador, em português brasileiro padrão e sem travessões em excesso; texto para pessoas é em pt-BR e código, nomes e comentários são em inglês. [docs/harness/HARNESS.md:22-24]
- `har-039` (harness, hard) A pessoa arquiteta não é tratada como leiga: o que importa vem primeiro, sem despejar detalhe, e orientar é explicar o termo ou apontar o glossário; o perfil de quem desenvolve fica em instance/README.md. [docs/harness/HARNESS.md:91-94]
- `raiz-034` (manifesto, hard) O tom é técnico, transparente, direto e orientador, sem excesso de travessões e na forma padrão do português brasileiro. [MANIFESTO.md:24-24]
- `raiz-035` (manifesto, soft) Na dúvida, escrever sem definir gênero (pessoa em vez de homem ou mulher). [MANIFESTO.md:24-24]
- `reg-093` (harness, hard) O tom é o do MANIFESTO, técnico, transparente, direto e orientador, e a sessão não simplifica o conteúdo para a pessoa arquiteta. [docs/harness/regras/conversa.md:7-8]
- `reg-094` (harness, soft) A sessão orienta explicando o termo ou linkando o glossário quando ele não for óbvio. [docs/harness/regras/conversa.md:7-8]

### z-fighting-conserto-na-geometria
- `reg-167` (harness, hard) Encosto sem folga é declarado em allow_contact no spec com motivo, e face contra face no mesmo sentido continua sendo z-fighting. [docs/harness/regras/modelo-3d.md:32-33]
- `reg-169` (harness, hard) Interferência e plano coplanar sempre reprovam, e peça que encosta face contra face pisca no visualizador, exigindo folga de pelo menos 0,1 mm ou penetração declarada em allow_overlap. [docs/harness/regras/modelo-3d.md:39-40]
- `svc-129` (camada:tools, hard) Coplanaridade (z-fighting) é colocação errada e o conserto é na geometria (folga de 0,1 mm ou penetração declarada), nunca no visualizador. [docs/tools/model3d.md:72-73]

## Contradições apontadas pelos extratores

- `arq-032` [ARCH.md:125-125]: A seção Backlog (linha 293) e o HARNESS.md dizem que só a CLI `redemoinho backlog` escreve no BACKLOG.md; aqui a sessão principal é a escritora do id.
- `arq-069` [ARCH.md:296-300]: O cabeçalho e a seção Decisões do arquiteto apresentam o documento como decisão do arquiteto, mas esta dívida declara que Camadas e Dono único ainda não têm esse aval.
- `arq-071` [ARCH.md:302-302]: O HARNESS.md já manda arquivo geral para `~/Documentos`; esta dívida diz que a regra XDG ainda não foi decidida.
- `arq-077` [ARCH.md:312-313]: A seção Dívidas conhecidas tem coluna 'motivo' com justificativa histórica, contra a regra de documento fechado sem histórico.
- `arq-096` [ARCH.md:375-375]: A decisão da linha 389 admite `admin` na sessão para comando de pacote ou serviço, o que contradiz o 'nunca usa root' desta linha.
- `arq-105` [ARCH.md:384-384]: A tabela Camadas (linha 83) proíbe 'pacote de AUR' sem exceção, enquanto esta decisão admite AUR com motivo registrado.
- `arq-107` [ARCH.md:386-386]: A decisão 418 move decisões do arquiteto e regras do harness para estado JSONL anexável, sem conciliar com 'mora neste ARCH.md'.
- `arq-110` [ARCH.md:389-389]: A linha 375 diz que a sessão nunca usa root, nem para ler log; esta decisão admite `admin` na sessão para pacote ou serviço.
- `arq-112` [ARCH.md:391-391]: A linha 454 diz que a CLI 'faz tudo' (tema, deploy) e a 468 põe deploy como casca na CLI; esta decisão manda tema e deploy para fora do pacote como extensões.
- `arq-118` [ARCH.md:397-397]: O HARNESS.md lista só `## Refinadas` e `## A refinar` como seções do backlog; esta decisão acrescenta `## Outros` sem o harness refletir.
- `arq-121` [ARCH.md:400-400]: O ARCH.md da raiz ainda tem 486 linhas e concentra todo o contrato; a divisão prometida não foi aplicada a ele.
- `arq-138` [ARCH.md:417-417]: O SECURITY.md é citado como o lugar do modelo (linha 205), mas esta decisão manda guardar a modelagem como YAML e deixar só o Markdown que ensina a LLM; a seção do SECURITY não está reconciliada.
- `arq-141` [ARCH.md:420-420]: O HARNESS.md e as seções Backlog deste ARCH (279, 293, 455, 483) ainda definem o `BACKLOG.md` na raiz como fonte, com `Próximo id` e escrita pela CLI; esta decisão o rebaixa a exportação.
- `arq-150` [ARCH.md:429-429]: Diz que `services/` e `hosts/` ficam no público como template, mas a decisão 474 e a seção Camadas os tratam como legado em dissolução; o estado-alvo não os inclui.
- `arq-159` [ARCH.md:438-438]: O HARNESS.md é a fonte do mapeamento de modelos e não cita 'Claude Fable'; esta linha duplica a política de modelos fora do harness.
- `arq-160` [ARCH.md:439-439]: O MANIFESTO fala em 'sem travessões em excesso'; esta decisão proíbe o travessão por completo, regra mais estrita que a fonte.
- `arq-174` [ARCH.md:453-453]: O HARNESS.md exige arquivo 0600 e pasta 0700; esta decisão só declara modo 0700, sem o modo do arquivo.
- `arq-175` [ARCH.md:454-454]: O diretório de config e estado continua `~/.config/ai-workspace/` (127, 247), embora a decisão diga que a CLI `ai-workspace` não existe; o nome não foi renomeado.
- `arq-176` [ARCH.md:455-455]: A decisão 420 troca a fonte do backlog por JSONL e rebaixa o `BACKLOG.md` a exportação; esta linha ainda o trata como armazenamento vivo.
- `arq-180` [ARCH.md:459-459]: O HARNESS.md instalado declara Claude Code e OpenCode, sem citar Codex; o terceiro agente ainda não está refletido no harness.
- `arq-186` [ARCH.md:465-465]: O HARNESS.md limita a leitura fora do repo às pastas XDG da pessoa; esta decisão abre `/mnt/Data/Codes` em leitura, fora da caixa declarada no harness.
- `arq-188` [ARCH.md:467-467]: O HARNESS.md já manda arquivo geral para `~/Documentos`, e a dívida da linha 302 diz que a regra XDG não está decidida; as duas fontes divergem sobre o estado da decisão.
- `arq-195` [ARCH.md:474-474]: `frameworks/` é pasta de topo citada aqui mas não aparece na tabela Camadas, e o freio LayoutTaxonomy exige pasta de topo classificada; a taxonomia e o próprio freio não fecham.
- `arq-204` [ARCH.md:483-483]: Diz que 'o backlog é o `BACKLOG.md` de cada repo', mas a decisão 420 troca a fonte por JSONL e rebaixa o `BACKLOG.md` a exportação.
- `arq-205` [ARCH.md:484-484]: A decisão 420 troca o armazenamento para JSONL, então o arquivo coordenado deixa de ser o `BACKLOG.md`; esta linha não foi atualizada.
- `cam-008` [docs/apps/ARCH.md:22-23]: Texto cita 'apps/' e 'alertas/' como fora do build, mas a raiz diz um app por pasta; ambíguo e sem data de remoção.
- `cam-010` [docs/apps/ARCH.md:30-30]: Coerente com o ARCH raiz (apps não importa dotfiles nem tools); a ficha acrescenta que o front vem de hosts/, que a raiz não menciona.
- `cam-017` [docs/services/ARCH.md:5-7]: Decidido também na raiz (linhas 89-91), mas a ficha ainda descreve a camada como viva, com donos de efeito que duplicam roles de ansible/ (ex.: stacks).
- `cam-022` [docs/services/ARCH.md:19-19]: O ARCH de hosts ainda lista deploy.py como dono do efeito 'escrita de arquivo na máquina' no NAS, apesar de legado.
- `cam-024` [docs/services/ARCH.md:25-25]: Tensão: a ficha de dotfiles lista services/backup como escritor do cofre instance/dotfiles/secrets.enc.yaml; e a camada roda 'na máquina declarada em hosts/' enquanto proíbe conhecê-lo.
- `cam-029` [docs/services/ARCH.md:53-56]: O ARCH de hosts diz que o Caddy da casa (NAS) é gerado por hosts/desktop/scripts/render.py enquanto o desktop é 'sem Caddy'.
- `cam-032` [docs/hosts/ARCH.md:17-18]: Empurra o motor de deploy para tools/deploy-kit, que hosts usa; o ARCH raiz diz que hosts/ não importa código de outra camada.
- `cam-033` [docs/hosts/ARCH.md:19-20]: O ARCH de brand diz que make_ui_icons.py escreve em hosts/vps/host/apps/static/, mas também que make_*.py escrevem só em brand/dist/; fluxo descrito com donos diferentes.
- `cam-036` [docs/hosts/ARCH.md:26-26]: Tensão: tools/deploy-kit é o motor de deploy usado por hosts/ (linhas 35 e 74), o que parece depender de tools/ a partir de hosts/.
- `cam-038` [docs/hosts/ARCH.md:34-40]: Dono de 'escrita de arquivo no NAS' é deploy.py, que a mesma ficha chama de legado; o ARCH de ansible dá o mesmo efeito aos roles nas, vps_host e checkout.
- `cam-039` [docs/hosts/ARCH.md:60-60]: hosts/desktop/scripts/render.py e gates.py são donos do Caddy da casa (NAS) e o desktop mantém Caddy legado; um desktop 'sem Caddy' ainda hospeda o gerador.
- `cam-046` [docs/tools/ARCH.md:14-14]: tools/desktop-vm lê dotfiles/ e brand/ 'como dado' e o redemoinho theme gera brand/dist e copia para dotfiles; o limite entre ler dado e importar é só por texto.
- `cam-050` [docs/tools/ARCH.md:30-35]: tools/threat-model baixa o ATT&CK pela rede (linhas 51-52), o que tensiona 'o Jev é o único serviço externo'.
- `cam-052` [docs/tools/ARCH.md:50-50]: A ficha de dotfiles diz que 'nenhum outro arquivo escreve' no cofre, mas lista tools/secrets e services/backup como escritores.
- `cam-055` [docs/tools/ARCH.md:33-33]: docs/workshop/ARCH.md diz que o inventário fica em ~/Documentos (antes ~/Biblioteca), e o ARCH raiz usa ~/Documentos.
- `cam-059` [docs/dotfiles/ARCH.md:11-11]: A ficha lista 'tema aplicado' como responsabilidade de dotfiles/, mas o dono é tools/.../theme_cmd.py (linha 62), fora da camada.
- `cam-060` [docs/dotfiles/ARCH.md:15-16]: O ARCH de ansible descreve roles com become: true por tarefa (desktop_packages, desktop_login), aceito se a pessoa dispara o deploy.
- `cam-065` [docs/dotfiles/ARCH.md:30-30]: A tabela Config e estado (linha 39) lista como escritores a pessoa, tools/secrets/* e services/backup, e a raiz proíbe services/ de escrever em dotfiles/.
- `cam-073` [docs/brand/ARCH.md:16-18]: Config de dispositivo dentro da camada de marca; a raiz descreve brand/ só como gerador de tema, ícones e prévias.
- `cam-075` [docs/brand/ARCH.md:26-27]: brand/ também escreve fora de dist (copia ícones em hosts/vps/host/apps/static/).
- `cam-077` [docs/brand/ARCH.md:39-39]: Integração externa (53) diz que ui/make_ui_icons.py copia ícones para hosts/vps/host/apps/static/, fora de dist.
- `cam-087` [docs/ansible/ARCH.md:26-26]: Os roles firewall e desktop_firewall podem cortar acesso mas são declarados sem never (linhas 33 e 40), justificados por reversor de 120 s.
- `cam-089` [docs/ansible/ARCH.md:33-45]: Os efeitos vps_host (Caddyfile) e nas (repos, units) hoje também são de hosts/ (render.py, deploy.py) e stacks de services/; dono duplo durante a dissolução.
- `cam-090` [docs/ansible/ARCH.md:39-42]: dotfiles proíbe 'o código elevar privilégio por conta própria'; aqui o código usa become: true, aceito porque a pessoa dispara o deploy.
- `cam-092` [docs/ansible/ARCH.md:26-42]: Linha 26 exige never para ação que tira acesso; linhas 33 e 40-42 usam outros freios.
- `cam-099` [docs/workshop/ARCH.md:39-39]: O ARCH de tools ainda cita 'Biblioteca/ declarada' como domínio de escrita; o rename não chegou lá.
- `cam3-084` [docs/brand/RULES.md:92-98]: Contradiz o README, que declara o código sob MIT com arquivo LICENSE; este texto diz que o LICENSE ainda não existe.
- `cam3-094` [docs/brand/RULES.md:177-185]: Contradiz o README, que diz que a marca ainda não tem regra de licença e fica em aberto; aqui ela já é reservada ao dono.
- `cam3-130` [docs/hosts/deploy.md:38-39]: O próprio deploy.md diz que o role desktop_packages instala os faltantes com pacman -S --needed como root, contrariando a regra de que o plano não instala.
- `cam3-136` [docs/hosts/desktop.md:5-6]: O próprio texto diz que o estado do Caddy diverge entre este doc e o glossário, e que não foi verificado no host.
- `cam3-152` [docs/hosts/desktop.md:578-611]: O ansible.md diz que não há become fora do pacman -S, mas a tabela daqui mostra firewall, login e system como root por tarefa.
- `cam3-178` [docs/workshop/workshop.md:3-4]: O harness manda arquivo geral sem relação com o projeto para ~/Documentos, enquanto a Oficina aponta ~/Biblioteca.
- `dec-010` [docs/DECISIONS.md:62-63]: A restrição de never a três roles tensiona com o critério de que toda ação capaz de cortar o acesso leva never: firewall e desktop_login/desktop_system não usam never e se apoiam em reversor e --tags, como o docs/ansible/ARCH.md registra.
- `dec-015` [docs/DECISIONS.md:82-83]: O README trata a mesma migração como questão aberta, sem data nem decisão; aqui ela aparece como risco aceito, não como decidida.
- `dec-016` [docs/DECISIONS.md:87-91]: O motivo diz que o dono não quer uma regra rígida que proíba outras cores, mas a decisão restringe vermelho, verde e âmbar a cor de estado e proíbe decoração; não fica claro se outras cores fora do estado seguem permitidas.
- `dec-019` [docs/DECISIONS.md:102-105]: A decisão põe 'dados' dentro da pasta redemoinho, enquanto o MANIFESTO e a decisão 1 mantêm dado pessoal fora do repositório; talvez 'dados' seja a instância privada, mas o texto não distingue.
- `dec-025` [docs/DECISIONS.md:127-137]: O MANIFESTO manda que tudo voltado a humanos seja em português brasileiro, e a ajuda da CLI é texto humano; a exceção cobre só a tela de sessões, não a ajuda.
- `doc-026` [docs/glossario.md:421-427]: A avaliação diz que o deploy.yaml do desktop declara bem mais do que o Ansible aplica, o que contraria a afirmação de que ele só declara o que o Ansible tem.
- `doc-031` [docs/glossario.md:529-534]: Tensiona a regra de segredo nunca em variável de ambiente: o Docker recebe esse segredo como ambiente do contêiner.
- `doc-032` [docs/glossario.md:536-541]: O glossário descreve o runner antigo como o deploy do NAS, enquanto a avaliação e o verbete deploy tratam o Ansible como motor principal e o runner como legado.
- `doc-068` [docs/avaliacao-rede-em-pasta.md:25-29]: Contraria o glossário, que afirma que o deploy.yaml declara só o que tem dono no Ansible.
- `doc-071` [docs/avaliacao-rede-em-pasta.md:35-36]: O MANIFESTO põe firmware de dispositivos eletrônicos na pasta, e o ARCH.md diz só "firmware do que nós construímos".
- `doc-074` [docs/avaliacao-rede-em-pasta.md:48-48]: O índice de docs também lista workshop/ com ficha de arquitetura, mas a avaliação diz que a pasta não existe.
- `har-030` [docs/harness/HARNESS.md:67-69]: ORIGEM.md D13 (linha 140) e regras/ambiente.md liberam a sessão a escrever em /tmp e ~/.config; aqui o acesso fora do repositório é só leitura das pastas XDG.
- `har-045` [docs/harness/HARNESS.md:107-108]: As linhas 137-141 mandam pergunta, escolha e confirmação sempre por redemoinho backlog, sem enquete nem questionário; aqui a enquete com recomendada é tratada como canal válido.
- `har-049` [docs/harness/HARNESS.md:114-121]: regras/conversa.md e o nó reg-046 falam em pending/pendencia-<sessao>.json; aqui o arquivo é backlog/sessao-<slug>.json e o log é backlog/sessoes.log.
- `har-055` [docs/harness/HARNESS.md:133-136]: As linhas 95-97 mandam a recomendação sempre primeiro; aqui ela só existe se um documento fundador a sustentar, então decisão sem base sai sem recomendada.
- `har-067` [docs/harness/HARNESS.md:159-159]: ORIGEM.md D12 (linha 139) mantém o dono único no harness adicional do projeto, não no HARNESS geral; aqui a seção Código exige a regra no texto geral.
- `har-081` [docs/harness/HARNESS.md:183-184]: regras/backlog.md 47-49 diz que tocar um pilar de passagem não basta para P0; aqui 'item que toca um deles é P0'.
- `har-100` [docs/harness/HARNESS.md:223-223]: O enforced.yaml (F14) declara que o OpenCode não tem sandbox, hook de gate nem deny por caminho de freio; a política única vale para as denies, não para o mecanismo.
- `har-112` [docs/harness/HARNESS.md:243-243]: A linha 242 permite segredo em claro em config do usuário, fora da pasta de trabalho; aqui 'nunca em arquivo claro' é absoluto.
- `har-177` [docs/harness/ORIGEM.md:137-137]: D10 fala em salvar e reaplicar o último modo por perfil; aqui a troca abre sempre em acceptEdits, e D13/HARNESS 226 falam em auto só dentro da caixa, não por perfil.
- `har-179` [docs/harness/ORIGEM.md:140-140]: As linhas 67-69 do HARNESS.md restringem o acesso fora do repositório à leitura das pastas XDG; esta decisão libera escrita em /tmp e ~/.config.
- `har-181` [docs/harness/ORIGEM.md:139-139]: HARNESS.md 159 agora exige camadas separadas e dono único por efeito no texto geral, contra D12, que mantém a regra fora do HARNESS geral.
- `raiz-038` [MANIFESTO.md:24-24]: O próprio MANIFESTO usa itálico só em alguns termos (_firmwares_, _harness_, _Kerckhoffs_) e deixa 'redemoinho backlog', 'sudo' etc. sem itálico; a regra é por padrão, sem lista de exceções.
- `raiz-047` [README.md:149-149]: Tensiona com 'rede em uma pasta' (MANIFESTO item 3, README linha 3), que afirma a rede inteira definida aqui; o próprio parecer admite que ainda não é.
- `raiz-050` [README.md:149-149]: Tensiona com 'prioridade segurança/arquitetura' do MANIFESTO item 6, que exige freio, e com a revisão só por exceção.
- `reg-047` [docs/harness/regras/backlog.md:47-49]: Tensiona o HARNESS.md, que diz que item que toca um dos pilares é P0, sem a ressalva de que tocar de passagem não basta.
- `reg-121` [docs/harness/regras/glossary.md:43-44]: Contradiz isolamento.md e o HARNESS.md, que tratam a caixa como a política de harness da primeira versão e falam em usuário de SO próprio; aqui a política foi removida e não há caixa.
- `reg-131` [docs/harness/regras/glossary.md:71-72]: Tensiona o verbete Caixa do próprio glossário, que diz que a política de capacidades foi removida e o agente roda com a conta da pessoa.
- `reg-141` [docs/harness/regras/isolamento.md:21-23]: Tensiona o glossário, que afirma que hoje não há caixa e a política de capacidades foi removida.
- `reg-268` [docs/harness/regras/sessoes.md:262-263]: Tensiona isolamento.md e ambiente.md, que dizem que fora do repositório não há acesso salvo leitura das pastas XDG; aqui a sessão age em /tmp e ~/.config, e o próprio sessoes.md proíbe usar /tmp para sessão.
- `sec-007` [SECURITY.md:36-38]: O próprio modelo admite em E-14 que o mesmo usuário que roda o agente lê as chaves da CA no desktop, o que tensiona a promessa de que a sessão de IA não as lê.
- `sec-014` [SECURITY.md:60-62]: O ARCH de ansible usa become: true em desktop_packages e desktop_login, elevando privilégio no desktop que esta invariante diz sem sudo.
- `sec-021` [SECURITY.md:89-90]: O README deixa a licença da marca em aberto; aqui a marca é declarada do dono e fora de relicença.
- `sec-048` [SECURITY.md:213-213]: A regra login-padrao-authelia trata o Authelia como padrão obrigatório; aqui ele concentra todo o acesso e vira risco de ponto único.
- `sec-049` [SECURITY.md:214-214]: Tensiona login-padrao-authelia: Streaming e CUPS ficam acessíveis na LAN sem passar pelo Authelia.
- `sec-053` [SECURITY.md:218-218]: O harness (chave-nunca-no-ambiente e regras/segredos.md) diz que chave nunca vive em variável de ambiente; aqui env_file e LoadCredential são aceitos no runtime.
- `sec-067` [SECURITY.md:331-336]: docs/apps descreve abas em WebView com login Authelia na mesma sessão de cookie, enquanto aqui a API é mTLS com certificado de dispositivo.
- `svc-006` [docs/services/caddy.md:11-12]: docs/hosts/ARCH.md decide 'desktop sem Caddy', mas aqui o desktop ainda roda o Caddy legado da rota opencode. (item 393)
- `svc-068` [docs/services/netmap.md:75-77]: O mesmo doc (linha 24 e 31-50) trata app/index.html como página versionada e confere divergência contra o git; aqui ele fica fora do git (.gitignore).
- `svc-078` [docs/services/ntfy.md:148-151]: caddy.md descreve o caddy-sync.timer rodando os gates a cada 2 min, mas aqui o caddy-sync.service falha com 203/EXEC e o Caddy do NAS foi aplicado à mão.
- `svc-095` [docs/services/syncthing.md:132-134]: O título 'Pasta dist (/12/2026)' carrega uma data em documento versionado, o que o HARNESS.md proíbe para metadado de tempo.
- `svc-131` [docs/tools/model3d.md:81-82]: harness/regras/autonomia.md exige aprovação formal e dependência declarada em deps/; aqui o build123d entra por pip sem citar essa aprovação (reg-023 já marcou a tensão).

## Abertas prontas para decidir (pai decidido ou sem pai)

- `arq-071` (arch) O que cada pasta XDG da home pode receber e como ela conversa com o Redemoinho não está decidido, e até lá a sessão não grava nada na home. [ARCH.md:302-302]
- `arq-072` (arch) Os tipos de entidade da rede e os nomes deles não estão decididos; roteador, modem e KVM ainda não têm definição no repo, o role nas não é renomeado e nenhum nome é inventado. [ARCH.md:303-303]
- `cam-008` (camada:apps) Quando o painel for implantado, o que acontece com o código de apps/ e alertas/, hoje fora do build e do dist/ e mantido só como referência? [docs/apps/ARCH.md:22-23]
- `cam-017` (camada:services) services/ é legado em dissolução: cada stack vira role genérico em ansible/ e o valor real vai para a instância; a migração está pendente. [docs/services/ARCH.md:5-7]
- `cam-030` (camada:hosts) hosts/ é legado em dissolução: config de máquina vira role genérico em ansible/ e o valor real vai para a instância; os deploys antigos (deploy.py, deploy.sh, deploy_runner.py) ficam até uma fatia própria apagá-los. [docs/hosts/ARCH.md:5-9]
- `cam-054` (camada:tools) tools/deploy-kit é motor de deploy legado que o Ansible substitui e 'sai do repo depois', sem prazo. [docs/tools/ARCH.md:66-66]
- `cam-055` (camada:tools) A ficha cita uma 'Biblioteca/ declarada' como domínio de escrita das ferramentas, mas o nome parece superado por ~/Documentos; falta definir qual vale. [docs/tools/ARCH.md:33-33]
- `cam-080` (camada:brand) A pasta brand/services/own guarda ícones de serviço 'próprio/pendente', sem dizer o que falta para deixar de ser pendente. [docs/brand/ARCH.md:61-61]
- `cam-092` (camada:ansible) A regra 'ação perigosa leva never' e a prática de desktop_login, desktop_system e firewall sem never (usando --tags e instância) não estão reconciliadas num único critério. [docs/ansible/ARCH.md:26-42]
- `cam3-033` (camada:apps) A API do painel ainda não expõe métricas por máquina, cursor do histórico nem heartbeat de central sem sinal, e cada endpoint entra como item próprio só com teste. [docs/apps/painel.md:100-112]
- `cam3-066` (camada:brand) A customização futura prevê trocar acento e fonte mexendo só em tokens.json, ficando fora o símbolo, o fundo escuro e as regras da página; nada disso está implementado. [docs/brand/DESIGN.md:463-473]
- `cam3-074` (camada:brand) Permanecem abertos a validação do pacote Kvaesitso no aparelho, os dois placeholders de serviço sem logo oficial, o emulador Windows/macOS futuro e o fuzzing e os checksums do parser e dos logos. [docs/brand/ICONS.md:93-101]
- `cam3-095` (camada:brand) O token monoespaçado da UI e a regeneração ficam para a sessão de temas. [docs/brand/RULES.md:187-189]
- `cam3-096` (camada:brand) Subtitles e LanguageTool não publicam logo oficial vetorial e seguem com placeholder nosso até existir SVG com licença clara. [docs/brand/RULES.md:190-191]
- `cam3-097` (camada:brand) Um desktop Redemoinho emulável fora do Arch é item futuro e não suporte nativo. [docs/brand/RULES.md:194-195]
- `cam3-133` (camada:hosts) A API do painel que consome o plano é item separado, aplicar na VPS continua manual pelo deploy.sh e o runner novo não substitui firewall, segredos nem bootstrap.sh. [docs/hosts/deploy.md:80-84]
- `cam3-136` (camada:hosts) O Caddy do desktop ainda existe só para a rota opencode., o dono dessa rota está aberto no item 393 e o estado ligado ou desligado diverge entre os docs, sem verificação no host. [docs/hosts/desktop.md:5-6]
- `cam3-140` (camada:hosts) A VL805 está no grupo IOMMU 15 com 10 dispositivos, não sozinha; ACS no BIOS, outro slot ou pcie_acs_override são possibilidades, e o override é risco de segurança decidido pelo arquiteto. [docs/hosts/desktop.md:75-79]
- `cam3-149` (camada:hosts) O NAS ainda não alcança o desktop mesmo com UDP 41641 liberado; suspeita-se da ACL da tailnet aplicada pelo tailscaled, não confirmado, e desktop para NAS segue ok. [docs/hosts/desktop.md:404-409]
- `cam3-151` (camada:hosts) Sem o grupo input o gamer não recebe teclado e mouse físicos; para jogar localmente a escolha é adicioná-lo ao grupo input e aceitar que ele lê o teclado do user enquanto logado. [docs/hosts/desktop.md:517-527]
- `cam3-154` (camada:hosts) A suposição do item era o playbook criar o usuário gamer, mas criar usuário é decisão da pessoa; o role só confere e falha com mensagem, e falta decidir. [docs/hosts/desktop.md:635-639]
- `cam3-168` (camada:hosts) A migração do NAS para puxar do repo público por deploy key depende do main público sanitizado; o checkout local é pré-rewrite e não empurra para o público, e arquivar o bare antigo é decisão do dono. [docs/hosts/nas.md:439-494]
- `cam3-169` (camada:hosts) O arr só faz hardlink quando download e mídia estão no mesmo filesystem; hoje o Torrent-client baixa no NVMe e a mídia está no HDD, então o esperado é cópia e mover a raiz ou aceitar a cópia é decisão do dono. [docs/hosts/nas.md:523-584]
- `cam3-171` (camada:hosts) O deploy.sh, o deploy_runner.py e o deploy.yaml da VPS são legado substituídos pelo ansible/ e ficam no repo até o Ansible provar na VPS, quando uma fatia própria os apaga. [docs/hosts/vps.md:3-5]
- `cam3-177` (camada:hosts) O render.py não tem opção de omitir o bloco tests da policy, o Headscale pode recusar a policy antes dos usuários existirem e os IPs da tailnet seguem literais em compose, nftables e vps.yaml. [docs/hosts/vps.md:56-59]
- `dec-028` (arch) Falta definir quais tipos de entidade a rede tem e como se chamam (ponto de partida, servidor interno, gateway público, roteador, modem, KVM, celular) antes de renomear o role nas. [docs/DECISIONS.md:148-164]
- `dec-029` (arch) Falta o dono confirmar o que é o arquivo único de configuração e se ele substitui os vários arquivos por máquina, com redemoinho set como forma de editar. [docs/DECISIONS.md:166-181]
- `dec-030` (arch) Falta decidir se a CLI gerencia as pastas do Syncthing (incluir e remover) ou se o acesso fica no shell, com a IA só escrevendo e conferindo o comando. [docs/DECISIONS.md:183-191]
- `doc-069` (outro) O desktop ainda não é uma distro: pacotes de ícone, cursor, fonte e menu dependem da lista pessoal da instância, e falta provar que Arch base mais playbook resulta em desktop completo. [docs/avaliacao-rede-em-pasta.md:30-32]
- `doc-070` (outro) Os valores da máquina estão em mais de um lugar, e falta um comando para mudá-los sem editar YAML. [docs/avaliacao-rede-em-pasta.md:33-34]
- `doc-071` (outro) Firmware e aparelhos (roteador, KVM, nobreak, impressora) estão no MANIFESTO e ainda não estão no repo. [docs/avaliacao-rede-em-pasta.md:35-36]
- `doc-078` (seguranca) Falta decidir o caminho de volta da VPS antes de aplicar nela: console do provedor testado, 22 pública com chave e IP de casa ou um segundo servidor de tailnet. [docs/avaliacao-rede-em-pasta.md:128-129]
- `doc-085` (outro) Segue em aberto o modelo do Ctrl+Alt+setas como corredor entre workspaces. [docs/avaliacao-rede-em-pasta.md:135-136]
- `doc-114` (outro) Atalho do Sway, módulo da Waybar, item do nwg-menu e comando de terminal declaram a mesma ação em lugares diferentes, e falta um contrato único de nome e comando sem criar daemon. [docs/linux-ide.md:222-224]
- `doc-115` (outro) Não há regra documentada de abrir um caminho no editor, no navegador ou no terminal que valha para yazi, menu e terminal ao mesmo tempo. [docs/linux-ide.md:225-226]
- `doc-116` (outro) Seleção, caminho e saída de comando passam por clipboard e pipe, mas não há contrato escrito de como uma superfície entrega texto para outra. [docs/linux-ide.md:227-228]
- `doc-117` (outro) A ideia de comando como texto nomeado que executa, de Oberon, não tem equivalente no ambiente. [docs/linux-ide.md:229-230]
- `doc-118` (outro) O tema recarrega Sway e Waybar, mas menu, yazi e editor não têm ciclo declarado de aplicar e conferir. [docs/linux-ide.md:231-232]
- `doc-119` (outro) A regra de workspace existe, mas não há manifesto de projeto que diga quais pastas, comandos e superfícies cada tarefa usa. [docs/linux-ide.md:233-234]
- `doc-120` (outro) A Waybar mostra estado, mas não há uma leitura única por comando do que está rodando e do que está quebrado. [docs/linux-ide.md:235-236]
- `doc-121` (outro) O freio cobre tema e links, mas não cobre a combinação de atalho, menu e abertura de arquivo; a validação visual continua no guest. [docs/linux-ide.md:237-238]
- `har-178` (harness) Enquanto não houver caixa de SO, a política de isolamento do harness é atrito declarado, não garantia. [docs/harness/ORIGEM.md:138-138]
- `raiz-025` (manifesto) Os níveis dentro de segurança e arquitetura são subjetivos e recortes conceituais mais claros podem entrar depois, ainda não definidos. [MANIFESTO.md:17-17]
- `raiz-046` (readme) services/ e hosts/ são legado em dissolução que virará role em ansible/; o fim da migração e o prazo não estão definidos. [README.md:44-45]
- `raiz-047` (readme) O Ansible descreve o estado de cada máquina mas não as relações entre elas, então a rede inteira ainda não é descrita em código e o modelo de ameaça não está amarrado a essa descrição. [README.md:149-149]
- `raiz-050` (readme) A maior parte do harness é texto que a IA pode ignorar e poucas regras viraram teste; não está decidido quais regras viram freio determinístico. [README.md:149-149]
- `raiz-051` (readme) Os documentos fundadores chegaram a divergir entre si (tom, idioma, escopo de segurança, papéis) sem teste que pegasse; falta um freio de consistência entre eles. [README.md:149-149]
- `raiz-052` (readme) A CLI redemoinho ainda tem estrutura de transição e o trabalho recente não foi revisado por quem decide; o fim da transição não está definido. [README.md:149-149]
- `raiz-054` (readme) A marca (símbolo e ícones) ainda não tem regra de licença e não é coberta por MIT nem CC BY 4.0. [README.md:70-70]
- `raiz-061` (readme) Os clones antigos media/ e games/ ficam até a migração para extras, que mexe em histórico e depende do dono; não há data nem decisão. [README.md:97-98]
- `raiz-063` (readme) hosts/nas/deploy.py, hosts/vps/scripts/deploy.sh e os deploy_runner.py são legado até uma fatia própria apagá-los; a fatia não está definida. [README.md:100-101]
- `raiz-064` (readme) A migração do NAS para puxar do repo público por deploy key só de leitura (sem bare e sem hook post-receive) ainda não foi aplicada; enquanto isso o push vai ao bare antigo, que depois pode ser arquivado. [README.md:102-109]
- `raiz-065` (readme) O deploy do NAS pelo Ansible ainda não está provado; até lá o legado deploy.py --check confere o NAS, e test-espelho.sh segue como conferência histórica. [README.md:114-117]
- `reg-005` (harness) Resta implementar a navegação e a ação da pessoa nas pastas livres pelo mesmo mecanismo dos arquivos de repositório. [docs/harness/regras/ambiente.md:11-12]
- `sec-009` (seguranca) A recuperação ou a cópia de várias chaves ainda não está definida pelo dono: a cópia da chave age, a política de recuperação da CA dos aparelhos, a recuperação do TOTP do Vaultwarden e o registro dos acessos de provedor. [SECURITY.md:26-34]
- `sec-075` (seguranca) A migração para criptografia híbrida ML-KEM e ML-DSA fica adiada até protocolos e bibliotecas amadurecerem, com o plano de inventariar primitivas, preferir TLS híbrido, manter age e X25519 até haver variante híbrida, ensaiar em VM antes da VPS e reavaliar a cada release. [SECURITY.md:355-360]
- `svc-006` (camada:services) O dono novo da rota opencode. do Caddy legado do desktop segue em aberto e nada foi desligado. [docs/services/caddy.md:11-12]
- `svc-015` (camada:services) A lista de telemetria Tizen do bloqueio de TV Samsung ainda precisa ser validada na TV. [docs/services/adguard.md:11-12]
- `svc-077` (camada:services) A regra two_factor do ntfy. e a policy de portas estão no repo mas ainda não foram implantadas na VPS; sem isso a URL pública responde 403. [docs/services/ntfy.md:144-146]
- `svc-078` (camada:services) O caddy-sync.service do usuário nas falha com 203/EXEC porque a cópia do script no NAS está sem bit de execução; corrigir o modo é decisão do <usuario>. [docs/services/ntfy.md:148-151]
- `svc-096` (camada:services) Pastas além da Biblioteca e o S24 entram em outras fatias (Obsidian). [docs/services/syncthing.md:108-110]
- `svc-164` (camada:tools) Não existe ngram publicado para português, então languageModel não traz ganho ao pt-BR, e o dbDriver do código aberto não foi confirmado sem a edição paga. [docs/tools/text-review.md:55-61]

## Regras duras só em texto (sem freio em código)

994 regras duras sem `enforced_by`.

