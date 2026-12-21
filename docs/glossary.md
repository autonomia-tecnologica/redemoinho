# Glossário do Redemoinho

Índice remissivo de tudo que este repo usa: conceitos do projeto, máquinas, deploy, serviços, desktop
e ferramentas. Cada verbete diz o que é, para que serve aqui e onde mora no repo. Os caminhos são
relativos à raiz do repo, salvo quando aparece `docs/` ou `../`.

Para quem não é da área: quase tudo aqui é código, arquivo de configuração ou serviço que roda em uma
das máquinas. Os verbetes são curtos de propósito; o link "Aprofundar" leva ao doc que tem o detalhe.

## Índice

- [AdGuard Home](#adguard-home)
- [age](#age)
- [Allowlist](#allowlist)
- [Android](#android)
- [Ansible](#ansible)
- [APK](#apk)
- [Arch Linux](#arch-linux)
- [ARCH.md](#archmd)
- [Arquiteto](#arquiteto)
- [Arquivo .env](#arquivo-env)
- [atchi](#atchi)
- [AUR](#aur)
- [Authelia](#authelia)
- [Autonomia Tecnológica](#autonomia-tecnológica)
- [Backblaze B2](#backblaze-b2)
- [Backlog](#backlog)
- [Backup](#backup)
- [Beszel](#beszel)
- [bitwarden-helper](#bitwarden-helper)
- [Caddy](#caddy)
- [Chave de deploy](#chave-de-deploy)
- [Choke point](#choke-point)
- [Claude Code](#claude-code)
- [Cloud-init](#cloud-init)
- [Comando administrativo](#comando-administrativo)
- [CUPS](#cups)
- [deploy](#deploy)
- [deploy.yaml](#deployyaml)
- [Desktop (máquina)](#desktop-máquina)
- [Desktop VM](#desktop-vm)
- [Docker e Compose](#docker-e-compose)
- [Dotfiles](#dotfiles)
- [Entry point](#entry-point)
- [Fatia](#fatia)
- [Fila de sessões](#fila-de-sessões)
- [Flatpak](#flatpak)
- [Freio](#freio)
- [Gancho](#gancho)
- [Git](#git)
- [git filter-repo](#git-filter-repo)
- [GitHub Actions](#github-actions)
- [gitleaks](#gitleaks)
- [Harness](#harness)
- [Headscale](#headscale)
- [Instância](#instância)
- [Inventário](#inventário)
- [Serviço de mídia](#serviço-de-mídia)
- [LAN](#lan)
- [LanguageTool](#languagetool)
- [LUKS](#luks)
- [Make](#make)
- [MANIFESTO.md](#manifestomd)
- [Mapa da rede](#mapa-da-rede)
- [Modelo de ameaça](#modelo-de-ameaça)
- [mypy](#mypy)
- [NAS](#nas)
- [nftables](#nftables)
- [ntfy](#ntfy)
- [NUT](#nut)
- [Opt-in](#opt-in)
- [Pacman](#pacman)
- [Redemoinho (aplicativo)](#redemoinho-aplicativo)
- [redemoinho-enroll](#redemoinho-enroll)
- [Pedido de segredo](#pedido-de-segredo)
- [Sessão](#sessão)
- [pii-scan](#pii-scan)
- [Playbook](#playbook)
- [Preflight](#preflight)
- [Princípio de Kerckhoffs](#princípio-de-kerckhoffs)
- [Provedor de DNS](#provedor-de-dns)
- [pytest e unittest](#pytest-e-unittest)
- [Python](#python)
- [Quatro pilares](#quatro-pilares)
- [Radicale](#radicale)
- [redemoinho CLI](#redemoinho-cli)
- [Redis](#redis)
- [Repo de extras](#repo-de-extras)
- [Repo público](#repo-público)
- [Reversor](#reversor)
- [Revisão de diff](#revisão-de-diff)
- [Role](#role)
- [ruff](#ruff)
- [Sessão](#sessão)
- [shellcheck](#shellcheck)
- [sops](#sops)
- [SSH](#ssh)
- [ssh_lock](#ssh_lock)
- [Sway](#sway)
- [Syncthing](#syncthing)
- [Systemd](#systemd)
- [Tag](#tag)
- [Tag never](#tag-never)
- [Tailscale e tailnet](#tailscale-e-tailnet)
- [Tema e ícones](#tema-e-ícones)
- [Timer](#timer)
- [Unit](#unit)
- [Uptime Kuma](#uptime-kuma)
- [Valor e segredo](#valor-e-segredo)
- [Vaultwarden](#vaultwarden)
- [VPS](#vps)
- [Waybar](#waybar)
- [Waydroid](#waydroid)
- [web-helper](#web-helper)
- [WireGuard](#wireguard)

## Conceitos do projeto

### Allowlist

Lista de exceções escrita num arquivo e conferida por teste. Cada entrada traz o motivo, e a lista só
pode encolher: exceção nova precisa ser declarada e revisada. Exemplo: as listas em
`tests/arch_rules.py`, que dizem quais caminhos fixos de máquina são permitidos e por quê.

Aprofundar: [`harness/rules/glossary.md`](harness/rules/glossary.md).

### ARCH.md

Arquivo na raiz que explica o formato e o fluxo das decisões em JSONL. As decisões canônicas ficam
em `decisions/data/`; o mapa descritivo para pessoas fica em `docs/architecture.md`.

Aprofundar: [`../ARCH.md`](../ARCH.md), [`architecture.md`](architecture.md) e
[`decisions/readme.md`](../decisions/readme.md).

### Arquiteto

A pessoa que usa e é idealizadora do Redemoinho. Decide segurança e arquitetura, sempre, e diz em cada assunto
quanto de abstração aceita deixar para a IA; a IA responde pelo código (implementa, testa, pesquisa e
propõe) e o arquiteto decide se usa. Decisões, comandos e diffs chegam a ele pela fila do
`redemoinho backlog`.

Aprofundar: `MANIFESTO.md` (itens 4, 5 e 7), [`architecture.md`](architecture.md) e o estado canônico em
[`decisions/readme.md`](../decisions/readme.md).

### Autonomia Tecnológica

A teoria de que o Redemoinho é a prática: uma pessoa pode ter a própria tecnologia sob controle,
sabendo onde estão os dados dela, quem tem a chave, o que roda nas máquinas e por quê, sem virar
especialista em tudo. Autonomia não é fazer tudo sozinho: é entender o risco, escolher o que delegar
(inclusive para uma IA) e conseguir retroceder. A segurança vem antes.

Aprofundar: `MANIFESTO.md`, seção "Autonomia Tecnológica".

### Backlog

Arquivo com as tarefas abertas do repo, dividido em fatias (entregas pequenas e fechadas). Mora em
`backlog/backlog.jsonl`; cada item diz o escopo, o critério de aceite e a validação, mais tipo, pilar,
prioridade, tamanho e qual sessão está com ele (a reserva), como num quadro de tarefas, mas num arquivo
só. A pessoa vê as tarefas na tela `redemoinho backlog`, e as sessões só mudam o arquivo por ela
(`add`, `set`, `take`, `release`, `done`), para duas sessões não pisarem uma na outra. Quem fecha uma
fatia é a sessão que a despachou, depois de conferir o resultado.

Aprofundar: [`harness/rules/backlog.md`](harness/rules/backlog.md).

### Choke point

Regra de organização: cada efeito (escrever um arquivo, formatar um caminho, mostrar um texto ao
usuário, chamar um serviço externo) tem um único trecho de código que o produz, e o resto pede a ele.
Assim uma mudança fica num lugar só e não se espalha. Na CLI `redemoinho`, por exemplo, o texto ao
usuário sai só de `tools/desktop/redemoinho-cli/redemoinho_cli/base/i18n.py`.

Aprofundar: [`harness/choke-point.md`](harness/choke-point.md).

### Comando administrativo

Comando que muda a máquina por fora do repo: instalar pacote, mexer em serviço, usuário, rede ou
montagem de disco. A sessão mostra o comando inteiro e espera a autorização da pessoa; ela nunca
executa esse tipo de comando por conta própria, nem por caminho indireto.

Aprofundar: [`harness/rules/glossary.md`](harness/rules/glossary.md).

### Entry point

Arquivo que existe porque uma ferramenta o exige, como o `CLAUDE.md` do Claude Code, e que só aponta
para o `AGENTS.md` e o `ARCH.md` do repositório. Ele não tem regra própria: a regra fica nas decisões
em JSONL, para não haver duas fontes que divergem.

Aprofundar: [`harness/readme.md`](harness/readme.md).

### Fatia

Uma entrega pequena do backlog, com escopo, caminhos, critério de aceite e validação escritos no
próprio item. "Refinada" quer dizer que o item já está fechado o bastante para ser implementado sem
perguntas. É a unidade que um agente de implementação recebe de cada vez.

Aprofundar: [`harness/rules/backlog.md`](harness/rules/backlog.md).

### Fila de sessões

A pessoa chama de **Fila**: no `redemoinho backlog` é a aba `queue` da sessão, distinta do backlog (o
banco de tarefas). A forma da sessão: uma lista só, com decisões, comandos e revisões de diff, já na
ordem que a sessão recomenda. Cada item diz o que foi feito, como ver e por que a opinião da pessoa importa;
o item em que ela pode agir aparece como "agora". A tela nunca põe um item antes do que ele espera.

Aprofundar: [`harness/rules/sessions.md`](harness/rules/sessions.md).

### Freio

Mecanismo em código que faz uma regra valer, em vez de depender de a IA lembrar o texto. Exemplos no
repo: os testes de arquitetura, o gancho de segredos e a allowlist. Texto pode ser ignorado; freio não.

Aprofundar: [`harness/rules/glossary.md`](harness/rules/glossary.md).

### Gancho

Programa que o sistema roda sozinho em um momento definido, como antes de cada commit. O gancho
`.githooks/pre-commit` passa o `gitleaks` no que vai ser commitado e bloqueia o commit se achar segredo
ou se a ferramenta faltar. Ele é ligado por `make hooks`.

Aprofundar: [`development.md`](development.md).

### Harness

Conjunto de regras que orienta a IA nas sessões. A fonte canônica são as decisões em JSONL; o harness
instalado guarda só a política (`enforced.yaml` e `source.json`), sem texto de regras. Há dois tipos:
o de inferência, que é só texto e pode ser ignorado, e o determinístico, que é código e força a regra.

Aprofundar: [`harness/readme.md`](harness/readme.md).

### Instância

Parte privada do ambiente: valores reais (nomes de máquina, IPs, domínios), inventário, cofre de
segredos e dados pessoais. Fica em `instance/`, fora do repo público; o repo público traz toda a
definição da rede, que lê os valores dessa instância.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### MANIFESTO.md

O texto do idealizador na raiz do repo, a pedra fundamental de onde derivam o `ARCH.md`, o `README.md` e o
resto da documentação. Só o idealizador edita; o repo o cita em texto, sem link. Em dúvida sobre o porquê de
uma regra, ele é a referência.

Aprofundar: [`architecture.md`](architecture.md), seção "Princípio" (cadeia de custódia).

### Sessão

Arquivo JSON que a sessão de IA escreve para a pessoa quando a ação exige acesso que ela não tem, como
um push ou um comando de root: `backlog/sessao-<slug>.json` (pasta privada na raiz do repo), com textos
e uma fila de decisões, comandos e revisões de diff (dado, sem código). A tela da pessoa
(`redemoinho backlog`) roda cada comando, e a sessão de IA não executa nada disso sozinha. Cada repo
próprio tem as suas; a pessoa pode descartar uma sessão que não faz mais sentido, e a tela mostra há
quanto tempo cada uma está parada.

Aprofundar: [`harness/rules/sessions.md`](harness/rules/sessions.md).

### Princípio de Kerckhoffs

O sistema continua seguro mesmo que todos saibam como ele funciona, desde que ninguém tenha a chave.
Como a definição da rede é pública, inclusive o código administrativo, a proteção do Redemoinho está
nas chaves, senhas e frases-senha que só o idealizador sabe ou tem, fora do repo. Coação física contra o idealizador
fica fora do modelo de ameaça.

Aprofundar: [`../SECURITY.md`](../SECURITY.md), seção "A proteção está na chave".

### Quatro pilares

A ordem permanente de prioridade do trabalho, definida no `MANIFESTO.md` (item 6): segurança,
arquitetura, harness e documentação, nessa ordem. Dentro da mesma
prioridade, o item do pilar mais alto vem antes.

Aprofundar: [`harness/rules/backlog.md`](harness/rules/backlog.md).

### Repo de extras

O `redemoinho-extras`: um repo só para o que é útil mas não é a definição da rede (mídia, jogos, o app
de escrita Lauda e afins). O clone de trabalho fica em `extras/`, dentro do checkout e fora do git do
repo público. Os clones antigos `media/` e `games/` ficam até a migração, que depende do idealizador.

Aprofundar: [`architecture.md`](architecture.md), seção "Instância e público".

### Revisão de diff

Item da fila de sessões em que a pessoa lê uma mudança de código (o diff) e responde "aprovar" ou
"pedir mudança". Só entra o que é relevante (segurança, arquitetura, o que muda a máquina). A tela mostra
o diff com o git, só lendo; um comando pode esperar a aprovação para rodar.

Aprofundar: [`harness/rules/sessions.md`](harness/rules/sessions.md).

### Repo público

Versão do repositório que vai ao GitHub. É o estado da rede: recebe toda a definição, inclusive o
código administrativo com `sudo`, e nunca o dado individual (dado pessoal, chave, senha e os valores da
casa, que ficam na instância). O push é da pessoa, e o histórico local nunca é enviado para ele.

Aprofundar: [`../README.md`](../README.md), seção "Git, remote e deploy".

### Sessão

Uma execução de agente de IA (no caso, o Claude Code) trabalhando num repositório com um papel
definido. Cada sessão tem o próprio contexto e não ganha privilégio: o que exige root é pedido à
pessoa, nunca feito pela sessão.

Aprofundar: [`harness/rules/glossary.md`](harness/rules/glossary.md).

### Valor e segredo

Valor é configuração que pode aparecer em claro na instância (nome de máquina, IP, domínio). Segredo é
o que dá acesso (senha, token, chave): fica cifrado com `sops` e `age`, e nunca entra no repo, em
argumento de comando ou em log. A separação existe para que o repo público nunca carregue um segredo.

Aprofundar: [`../SECURITY.md`](../SECURITY.md).

## Máquinas e rede

### Cloud-init

Mecanismo que o provedor da VPS usa para preparar a máquina na primeira vez, com um script de
inicialização. No repo ele mora em `ansible/files/vps/cloud-init/` e, entre outros comandos, cria o usuário
administrador da VPS. A lógica é pública; só o nome do provedor, o domínio, o IP e a credencial ficam
na instância.

Aprofundar: [`ansible/vps.md`](ansible/vps.md).

### Provedor de DNS

Serviço de DNS (o que transforma um nome, como `*.dominio`, em endereço IP). Qual é o provedor é valor da
instância (`DNS_PROVIDER`). Os registros são cadastrados à mão no painel dele, sem proxy, e apontam para
o IP da tailnet do NAS ou para o IP público da VPS, conforme o caso.

Aprofundar: [`ansible/desktop.md`](ansible/desktop.md).

### Desktop (máquina)

O computador principal da pessoa, com Arch Linux e Sway. Ele é o nó `tag:homedesktop` da tailnet e tem
pela decisão do arquiteto, não roda Caddy: a entrada da rede é o Caddy do NAS. O tooling do Caddy do NAS fica em `ansible/files/desktop/`.

Aprofundar: [`ansible/desktop.md`](ansible/desktop.md).

### Headscale

Servidor de controle da tailnet, compatível com o Tailscale, que roda na VPS. Ele é quem autoriza cada
aparelho a entrar na rede privada da casa. Mora na VPS, declarado em `ansible/files/vps/`.

Aprofundar: [`ansible/vps.md`](ansible/vps.md).

### LAN

Rede local da casa: os aparelhos conectados no mesmo roteador. Alguns serviços (como a impressora pelo
CUPS e o DNS do AdGuard) respondem na LAN, e o firewall deixa passar só o que está declarado.

Aprofundar: [`services/cups.md`](services/cups.md).

### NAS

Servidor de armazenamento da casa, sempre ligado, que roda a maioria dos serviços (Vaultwarden,
Syncthing, Radicale, backup e outros). Os dados ficam nos discos dele, e o desktop e os celulares
conversam com ele pela tailnet. Ele fica em `ansible/files/nas/`.

Aprofundar: [`ansible/nas.md`](ansible/nas.md).

### nftables

Firewall do Linux: a lista de regras que decide quais portas aceitam conexão de fora da máquina. No
repo, a configuração mora em `ansible/files/nas/etc/nftables.conf` e no role `firewall` do Ansible, e antes de
aplicar ela é conferida com `nft -c`.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### SSH

Acesso remoto seguro às máquinas, por terminal. No deploy, a conexão é reaproveitada (`ControlMaster`):
a primeira abre o canal e as seguintes usam o mesmo por 10 minutos, o que evita abrir várias conexões.
A trava de acesso da VPS é o role `ssh_lock`.

Aprofundar: [`ansible/vps.md`](ansible/vps.md).

### Tailscale e tailnet

Tailscale é a rede privada que liga os aparelhos da casa como se estivessem na mesma sala, mesmo fora
de casa. A tailnet é essa rede, e cada máquina entra com uma etiqueta (`tag:homenas`, `tag:homedesktop`)
que define o que ela pode acessar. Os serviços de admin só respondem para quem está nela.

Aprofundar: [`ansible/desktop.md`](ansible/desktop.md).

### VPS

Servidor pago na internet, com IP público, que hospeda a parte da casa que precisa estar fora dela: o
Headscale, o Authelia (login), o Caddy de entrada e o launcher de apps. Ela não carrega o tráfego dos
serviços, que vai direto entre o aparelho e o nó dono. Fica em `ansible/files/vps/`.

Aprofundar: [`ansible/vps.md`](ansible/vps.md).

### WireGuard

Protocolo de VPN usado para túneis entre máquinas. No repo aparece nos scripts de geração e importação
de chave (`tools/desktop/redemoinho-cli/secrets/generate-wireguard-key.sh` e `import-wireguard-conf.sh`); as chaves reais ficam
na instância, nunca no repo.

Aprofundar: [`../tools/desktop/redemoinho-cli/secrets/generate-wireguard-key.sh`](../tools/desktop/redemoinho-cli/secrets/generate-wireguard-key.sh).

## Automação e deploy

### Ansible

Ferramenta que aplica a configuração numa máquina a partir de arquivos de texto: diz "esta máquina deve
ter este pacote, este serviço, este arquivo". Aqui ela é o motor de deploy, com roles genéricos em
`ansible/` e os dados reais na instância. Nada roda sozinho: a pessoa escolhe o comando.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md) e [Ansible](https://docs.ansible.com/).

### deploy

Comando que aplica o estado declarado numa máquina. O `redemoinho deploy` chama o Ansible com
`--check` (só mostra o que difere, sem mudar nada) ou aplica. Assim dá para ver o que vai mudar antes de aplicar.

Aprofundar: [`ansible/deploy.md`](ansible/deploy.md).

### deploy.yaml

Arquivo que descreve o que uma máquina deve ter (repos, units, stacks, links). Cada host tem o seu. No
NAS há um modelo (`ansible/files/nas/deploy.example.yaml`) e o real fica na instância. Ele declara só
o que tem dono no Ansible, e não contém comando.

Aprofundar: [`ansible/deploy.md`](ansible/deploy.md).

### Inventário

Lista das máquinas que o Ansible atinge, com o endereço de cada uma e as variáveis de cada grupo. No
Redemoinho o inventário real fica na instância, e o repo público não guarda nenhum endereço de máquina.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Opt-in

Regra de que nada roda numa máquina enquanto a instância não pedir. Para o Ansible agir, a instância
precisa declarar a marca da instância e a lista de roles (`redemoinho_features`), e o role `preflight`
falha se faltar algo. Tag não é opt-in: quem decide é a instância.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Playbook

Arquivo do Ansible que diz quais roles rodam em quais máquinas, e em que ordem. Aqui ficam
`ansible/playbooks/site.yml` e `nas.yml`; eles incluem os roles pela lista de features da instância,
não por uma lista fixa.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Preflight

Primeiro passo de qualquer deploy: o role `preflight` confere se a instância declarou tudo que falta,
como marca, lista de roles e variáveis obrigatórias, e falha se algo estiver faltando. Ele mostra só o
nome da variável, nunca o valor.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Reversor

Mecanismo de segurança para mudança que pode derrubar o acesso: no firewall, por exemplo, a regra volta
sozinha ao estado anterior depois de 120 segundos, se a pessoa não confirmar que a conexão nova
funciona. Assim um erro de regra não deixa a máquina inacessível.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Role

Pacote de tarefas do Ansible sobre um assunto (firewall, base, nas, desktop_firewall e outros). Cada
role traz `<role>_enabled: false` por padrão, e só roda se a instância listar o role. Os roles ficam em
`ansible/roles/`.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### ssh_lock

Role que trava o acesso SSH da VPS. Como pode tirar o acesso à máquina, ele leva a tag `never` e exige
o caminho de recuperação (`vps_recovery_path`) antes de rodar.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Systemd

Gerenciador de serviços do Linux: sobe, para e agenda programas, e registra a saída deles. No repo,
quase todo serviço ou rotina é uma unit do systemd, instalada pelo Ansible ou pelo deploy.

Aprofundar: [systemd.io](https://systemd.io/).

### Tag

Etiqueta que o Ansible usa para rodar só uma parte da configuração, como `--tags firewall`. Tag estreita
o que roda; ela não decide o que é ativado. Quem ativa um role é a instância.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Tag never

Tag especial que faz o Ansible pular a tarefa a não ser que ela seja pedida pelo nome. É usada só em
ações que podem tirar o acesso à máquina (`bootstrap`, `tailnet`, `ssh_lock`), para que nenhum deploy
normal as execute por engano.

Aprofundar: [`ansible/ansible.md`](ansible/ansible.md).

### Timer

Agendador do systemd, que dispara uma unit em horário ou intervalo. Exemplo: a unit `nas-backup` roda
todo dia às 03:30 por meio de um timer.

Aprofundar: [`services/backup.md`](services/backup.md).

### Unit

Arquivo que descreve um serviço ou uma tarefa para o systemd (o que roda, quando e como reinicia). Fica
em `ansible/files/<máquina>/systemd/` e é instalado no lugar certo pelo deploy.

Aprofundar: [systemd.io](https://systemd.io/).

## Segredos e segurança

### age

Ferramenta de cifra de arquivos: com uma chave `age` você cifra um arquivo, e só quem tem a chave
privada o decifra. Aqui ela é a chave que o `sops` usa para proteger o cofre de segredos da instância.
A chave privada nunca entra no repo.

Aprofundar: [age](https://github.com/FiloSottile/age) e [`../SECURITY.md`](../SECURITY.md).

### Arquivo .env

Arquivo de variáveis com segredo de um stack (`~/.config/<stack>/.env`), passado ao Docker por
`--env-file`. Ele fica fora do repo, e o segredo não aparece no comando nem no log.

Aprofundar: [`../README.md`](../README.md), seção "Segurança".

### Clone do NAS

O `/srv/redemoinho` é um clone HTTPS do repo público. Como o repo é público, não usa chave de
deploy; o deploy do dia a dia é `redemoinho deploy nas`.

Aprofundar: [`ansible/nas.md`](ansible/nas.md).

### git filter-repo

Ferramenta que reescreve o histórico do Git, apagando arquivos ou trocando trechos em todos os commits.
É usada para montar o histórico público, removendo pastas pessoais e dados como domínio, e-mails e IPs
da casa. Não faz parte do dia a dia do repo.

Aprofundar: [git-filter-repo](https://github.com/newren/git-filter-repo) e [`architecture.md`](architecture.md).

### gitleaks

Ferramenta que procura segredos (chaves, tokens, senhas) no código e no histórico do Git. Roda no gancho
de pré-commit (`.githooks/pre-commit`), no alvo `make secrets` e na CI, e bloqueia o commit se achar algo.
O `pii-scan` roda no mesmo gancho e no `make secrets` para CPF/CNPJ e artefato de sops; `make pii` é a
auditoria estrita. O `.gitleaksignore` lista só fixtures de teste conhecidas.

Aprofundar: [gitleaks](https://github.com/gitleaks/gitleaks) e [`development.md`](development.md).

### LUKS

Criptografia de disco do Linux. No NAS, o NVMe protegido com LUKS2 é um plano; os discos atuais ainda não
são cifrados. O doc do NAS diz o que está cifrado hoje e o que falta.

Aprofundar: [`ansible/nas.md`](ansible/nas.md).

### Modelo de ameaça

Documento que lista o que o ambiente protege, de quem, e as regras que nunca podem falhar (por exemplo,
nenhum segredo no repo). Ele traz uma tabela numerada de riscos e é o texto de segurança de referência.

Aprofundar: [`../SECURITY.md`](../SECURITY.md).

### pii-scan

Ferramenta que varre repos Git atrás de dado pessoal e aponta o arquivo e a linha, sem mostrar o valor
achado. Os padrões de busca ficam fora do repo, em `~/.config/pii-scan/patterns.json`.

Aprofundar: [`tools/pii-scan.md`](tools/pii-scan.md).

### sops

Ferramenta que cifra arquivos de configuração (YAML, JSON) campo a campo, mantendo as chaves visíveis.
No repo, o cofre de segredos da instância (`secrets.enc.yaml`) é cifrado com sops e age; o
`SECURITY.md` descreve como o segredo chega ao serviço em execução.

Aprofundar: [sops](https://github.com/getsops/sops) e [`../SECURITY.md`](../SECURITY.md).

## Serviços

### AdGuard Home

DNS da casa com bloqueio de anúncio e de telemetria de TV. Roda no NAS, responde na porta 53 só para a
LAN e a tailnet, e o firewall barra o resto. O stack está em `services/nas/adguard/`.

Aprofundar: [`services/adguard.md`](services/adguard.md).

### Authelia

Porta de login: antes de um serviço de admin abrir, o Authelia pede usuário e senha (um fator, sem 2FA; sec-207). Roda no
NAS (a VPS só repassa o `auth.` público, arch-328), e o Caddy consulta a ele (`forward_auth`) antes de repassar o pedido. A configuração mora em
`services/nas/authelia/`.

Aprofundar: [`ansible/vps.md`](ansible/vps.md).

### Backblaze B2

Serviço de armazenamento na nuvem, usado como cópia de backup fora de casa. O NAS copia o Git para o HD,
e o HD sobe para o B2. A chave do B2 é segredo e fica na instância.

Aprofundar: [`services/backup.md`](services/backup.md).

### Backup

Cópia de segurança dos dados. O stack `services/nas/backup/` tem a unit `nas-backup` (timer às 03:30) que
copia Radicale, Vaultwarden e o Git para o HD, guardando os 30 arquivos mais novos de cada um.

Aprofundar: [`services/backup.md`](services/backup.md).

### Beszel

Painel de métricas (uso de CPU, disco e memória) com alerta de limite. Roda no NAS como hub e agente,
acessível só pelo admin na tailnet, atrás do Authelia.

Aprofundar: [`services/beszel.md`](services/beszel.md).

### Caddy

Servidor web e proxy reverso: recebe o pedido de `nome.dominio`, confere o login e o gate de IP admin,
e repassa para o serviço certo. A entrada da rede é o do NAS (alternativa: a VPS); o compose é `services/nas/caddy/`, e os hosts são declarados em
`ansible/files/desktop/services.yaml`.

Aprofundar: [`services/caddy.md`](services/caddy.md).

### CUPS

Sistema de impressão do Linux. Roda no NAS, com a impressora ligada ao USB dele, e só responde na LAN,
sem exposição na tailnet. O cliente é o Windows, que chega pelo IP do NAS.

Aprofundar: [`services/cups.md`](services/cups.md).

### Docker e Compose

Docker roda serviços em contêineres, que são pacotes isolados com tudo que o serviço precisa. Compose é
o arquivo (`compose.yaml`) que diz quais contêineres subir e como. Cada stack em `services/` tem o seu, e
a imagem precisa ter tag exata (por exemplo `vaultwarden/server:1.37.5`).

Aprofundar: [Docker](https://docs.docker.com/) e [`services/services.md`](services/services.md).

### Serviço de mídia

Aplicação de mídia (streaming, livros, fotos e afins) mora no repo `redemoinho-extras`, em
`extras/media/`, e não no núcleo. O catálogo extra entra no render com `--extra-catalog`.

Aprofundar: `extras/media/README.md`, no clone aninhado do `redemoinho-extras`.

### LanguageTool

Corretor gramatical de texto, usado pelo editor (LTeX no Neovim e VS Code). Roda no NAS, com endpoint em
`languagetool.<dominio>`; sem a tailnet, só a lista pessoal de correção funciona.

Aprofundar: [`services/languagetool.md`](services/languagetool.md).

### Mapa da rede

Página estática que lista nós, serviços e portas da casa, lendo os YAMLs do repo. Não tem estado em
tempo real: é um retrato do que está declarado. Saiu da rota e do catálogo; o mapa vira tela do
Redemoinho.

Aprofundar: [`services/netmap.md`](services/netmap.md).

### ntfy

Serviço de notificação push por HTTP: um programa publica uma mensagem e o celular a recebe. Roda no
NAS, só para admin na tailnet, e é o canal de aviso ao celular.

Aprofundar: [`services/ntfy.md`](services/ntfy.md).

### NUT

Network UPS Tools: programa que conversa com o nobreak (UPS) e avisa o sistema quando a luz acaba, para
que ele desligue sem perder dado. Roda no NAS pelo role `nas_nut`, que vem desligado por padrão
(`nas_nut_enabled: false`).

Aprofundar: [`ansible/nas.md`](ansible/nas.md).

### Radicale

Servidor de agenda, contatos e tarefas (CalDAV e CardDAV). Roda no NAS em contêiner, escuta só no
loopback e é acessado pelo Caddy com login do Authelia. Os alertas ficam no app de cada celular.

Aprofundar: [`services/radicale.md`](services/radicale.md).

### Redis

Banco de dados em memória, usado na VPS como "Redis da sessão". A senha dele é gerada pelo comando `gen`
do `cloud-init/bootstrap.sh` e fica em arquivo de configuração, não no repo.

Aprofundar: [`ansible/vps.md`](ansible/vps.md).

### Syncthing

Programa que sincroniza pastas entre máquinas, sem nuvem. No repo ele é o nó central da pasta
`Biblioteca/`, rodando no NAS, e a configuração com chave de API fica fora do repo.

Aprofundar: [`services/syncthing.md`](services/syncthing.md).

### Uptime Kuma

Painel de "está de pé": checa se os serviços respondem e registra o histórico. Roda no NAS, só para
admin na tailnet, e recebe por push os resultados do vigia (containers, disco de backup e SMART).

Aprofundar: [`services/uptime-kuma.md`](services/uptime-kuma.md).

### Vaultwarden

Cofre de senhas compatível com o Bitwarden, rodando no NAS. Os dados são um banco SQLite, copiados todo
dia para o HD pelo stack `backup`, e o acesso é só de admin na tailnet.

Aprofundar: [`services/vaultwarden.md`](services/vaultwarden.md).

## Desktop

### Arch Linux

Distribuição Linux que é o alvo do desktop: a instalação base mínima, e o resto vem do repo. O
`deps/arch/core.txt` lista os pacotes de sistema necessários, e o `make deps` os instala quando a pessoa
tem permissão de root.

Aprofundar: [Arch Linux](https://wiki.archlinux.org/).

### AUR

Repositório comunitário de pacotes do Arch (Arch User Repository). Alguns pacotes do desktop vêm dele; o
`bin/pkg-snapshot.sh` registra os que foram instalados à mão, em `pkglist-aur.txt`, na instância.

Aprofundar: [`dotfiles/dotfiles.md`](dotfiles/dotfiles.md).

### Dotfiles

Arquivos de configuração do desktop (Sway, Waybar, Neovim, Rofi, Yazi, i3blocks e outros). Ficam em
`dotfiles/home/`, que espelha a pasta pessoal, e são aplicados com link ou cópia para o lugar certo.

Aprofundar: [`dotfiles/dotfiles.md`](dotfiles/dotfiles.md).

### Flatpak

Forma de instalar aplicativos isolados do sistema. O desktop do Redemoinho não o usa no playbook: apps
Flatpak ficam de fora de propósito, e a pessoa instala por conta própria. No repo, eles aparecem só como
exceção, como o cliente de torrent.

Aprofundar: [`ansible/desktop.md`](ansible/desktop.md) e [Flatpak](https://flatpak.org/).

### Pacman

Gerenciador de pacotes do Arch: instala, atualiza e remove programas. O `deps/arch/core.txt` lista o que o
repo precisa, e o `make deps` roda `pacman -S --needed` só quando já é root; fora disso, imprime o
comando.

Aprofundar: [`deps.md`](deps.md).

### Sway

Gerenciador de janelas do Wayland, compatível com o i3. É o centro do desktop: organiza as janelas, os
atalhos e a barra. A configuração mora em `dotfiles/home/.config/sway/`.

Aprofundar: [Sway](https://swaywm.org/) e [`linux-ide.md`](linux-ide.md).

### Tema e ícones

Conjunto visual da marca (símbolo, ícones de serviço e tema de cores) usado no desktop, na web e no
Android. As regras ficam em `docs/brand/rules.md`, e os geradores de tema em `apps/brand-generator/theme/`.

Aprofundar: [`brand/brand.md`](brand/brand.md) e [`brand/design.md`](brand/design.md).

### Waybar

Barra de status do Sway. A configuração mora em `dotfiles/home/.config/waybar/`, e o repo tem teste de
binário para ela junto com o do Sway.

Aprofundar: [Waybar](https://github.com/Alexays/Waybar) e [`linux-ide.md`](linux-ide.md).

## Ferramentas de desenvolvimento

### Android

Sistema do celular da pessoa. Os apps do repo (como o Redemoinho) são feitos para ele, e o build exige o
Android SDK, instalado fora do repo, em `~/.local/opt/android/Sdk`.

Aprofundar: [Android](https://developer.android.com/) e [`deps.md`](deps.md).

### APK

Arquivo de instalação de app Android. O repo gera os APKs da suíte com `make apks` e os deixa em `dist/`,
pasta ignorada pelo git e sincronizada pelo Syncthing.

Aprofundar: [`apps/apps.md`](apps/apps.md).

### atchi

Proposta de assistente pessoal do Redemoinho, ainda não pronta: um classificador (por padrão o Jev,
serviço externo) escolhe entre ações pré-definidas e o código executa. Hoje é uma linha de comando
em `tools/desktop/atchi/`.

Aprofundar: [`tools/atchi/atchi.md`](tools/atchi/atchi.md).

### bitwarden-helper

Dois scripts que arrumam um cofre do Bitwarden pela CLI `bw` (duplicatas, nomes, URLs). Por padrão rodam
a seco e nunca imprimem senha. Ficam em `tools/desktop/bitwarden-helper/`.

Aprofundar: [`tools/bitwarden-helper.md`](tools/bitwarden-helper.md).

### Claude Code

Ferramenta de linha de comando que roda as sessões de IA do projeto. Ela lê o `CLAUDE.md` (entry point)
e o `AGENTS.md` do repo, e as configurações dela ficam em `.claude/`.

Aprofundar: [`harness/readme.md`](harness/readme.md).

### Desktop VM

Máquina virtual de demonstração do desktop, para abrir em Windows ou macOS, feita com QEMU. Ela não é
suporte nem a máquina da casa. Os scripts `build.sh` e `run.sh` ficam em
`tools/desktop/redemoinho-cli/emulation/`.

Aprofundar: [`tools/redemoinho-emulation.md`](tools/redemoinho-emulation.md) e [QEMU](https://www.qemu.org/).

### Git

Sistema de controle de versão: guarda o histórico de cada mudança em commits. O repo público e a
instância são repositórios Git separados, e cada commit passa pelo gancho de segredos antes de entrar.

Aprofundar: [Git](https://git-scm.com/doc) e [`../README.md`](../README.md).

### GitHub Actions

Serviço do GitHub que roda os testes a cada push. O arquivo `.github/workflows/ci.yml` tem a mesma
sequência do `make test`, em uma matriz por suíte, mais o gitleaks. Um teste de paridade confere se a
matriz e o Makefile listam as mesmas suítes.

Aprofundar: [GitHub Actions](https://docs.github.com/actions) e [`development.md`](development.md).

### Make

Ferramenta que roda sequências de comandos com nomes curtos. O `Makefile` da raiz tem `make test`,
`make lint`, `make check`, `make secrets`, `make apks` e `make deps`, e é a mesma sequência que a CI roda.

Aprofundar: [`development.md`](development.md) e [GNU Make](https://www.gnu.org/software/make/).

### mypy

Verificador de tipos do Python: confere se os valores batem com o que as funções esperam, sem rodar o
código. No repo ele cobre só os módulos já tipados, e roda em `make lint` quando está instalado.

Aprofundar: [`development.md`](development.md) e [mypy](https://mypy-lang.org/).

### Redemoinho (aplicativo)

App Android único da suíte, com três abas (Início, Alertas e Apps) e bloqueio biométrico.
Ele conversa com a API do Redemoinho, e o celular se cadastra nela por um certificado. O código fica em
`apps/redemoinho/`.

Aprofundar: [`apps/redemoinho.md`](apps/redemoinho.md).

### redemoinho-pki

Autoridade certificadora local do desktop, que emite o certificado de 180 dias do celular a partir do
pedido (CSR) que ele gera e entrega o certificado pela API com o certificado de admin. Os comandos
são `init`, `sign`, `approve`, `server`, `admin`, `revoke` e `verify`, e a chave da CA é cifrada com
senha. O código mora em `apps/redemoinho/backend/`.

Aprofundar: [`apps/redemoinho-pki.md`](apps/redemoinho-pki.md).

### Pedido de segredo

Ferramenta que abre um popup para a pessoa digitar um segredo e o grava cifrado em
`instance/dotfiles/secrets.enc.yaml`. O comando é `redemoinho secrets request`.

Aprofundar: [`development.md`](development.md).

### pytest e unittest

Ferramentas de teste do Python. O pytest roda as suítes que o usam, e o unittest roda o resto com
`unittest discover`. Os dois são chamados pelo `make test`, e cada suíte roda da própria pasta.

Aprofundar: [`development.md`](development.md) e [pytest](https://docs.pytest.org/).

### Python

Linguagem em que a maior parte dos scripts e ferramentas do repo está escrita (a CLI `redemoinho`, os
testes, os runners de deploy). A versão e as bibliotecas estão listadas em `deps/arch/core.txt` e
`deps/python/cad.txt`.

Aprofundar: [`deps.md`](deps.md) e [Python](https://docs.python.org/).

### redemoinho CLI

Comando único do ambiente, `redemoinho`: um despachante que só roda os nomes listados em `commands.json`.
Ele cuida do harness e dos ganchos, do `doctor`, do backlog e do tema. Fica em `tools/desktop/redemoinho-cli/`.

Aprofundar: [`tools/redemoinho-cli/redemoinho-cli.md`](tools/redemoinho-cli/redemoinho-cli.md).

### ruff

Verificador e formatador de código Python, rápido e com regras fixas. Roda em `make lint` quando está no
PATH, e a configuração do repo está em `ruff.toml`.

Aprofundar: [`development.md`](development.md) e [Ruff](https://docs.astral.sh/ruff/).

### shellcheck

Verificador de scripts de shell (sh, bash): aponta erros comuns, como variável sem aspas. Roda em
`make lint` com severidade de aviso, e a configuração fica em `.shellcheckrc`.

Aprofundar: [`development.md`](development.md) e [ShellCheck](https://www.shellcheck.net/).

### Waydroid

Forma de rodar apps Android dentro do Linux, sem root. O `waydroid-helper` instala e abre os APKs da
suíte nele, rodando como o usuário comum. Fica em `tools/desktop/redemoinho-cli/waydroid-helper/`.

Aprofundar: [`tools/waydroid-helper.md`](tools/waydroid-helper.md) e [Waydroid](https://waydroid.net/).

### web-helper

Ferramenta que abre uma página num Chromium headless isolado, com perfil temporário, para teste e para
agente. Nunca usa o navegador pessoal da pessoa, nem o perfil, o cache ou o chaveiro. Fica em
`tools/desktop/redemoinho-cli/web-helper/`.

Aprofundar: [`tools/web-helper.md`](tools/web-helper.md).
