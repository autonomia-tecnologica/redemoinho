# ARCH.md

Contrato de desenho do Redemoinho: o princípio, as camadas, a direção das dependências, o dono de
cada efeito e as decisões do arquiteto. O detalhe de cada camada (responsabilidade, proibido, donos
e caminhos) mora na ficha `docs/<camada>/ARCH.md`; este arquivo é o denominador comum. Onde código
e documentação discordarem, a cadeia de custódia do Princípio diz o que fazer.

A interação do arquiteto com a sessão acontece em `redemoinho backlog`: a IA trabalha e deixa ali uma
fila única, na ordem recomendada, com o que ele precisa decidir, rodar e avaliar (decisões, comandos e
diffs relevantes). Decisão, validação e acesso dele passam por essa fila, nunca solta no chat.

Quem usa o Redemoinho aparece em três papéis: **Pessoa atendida** (usa sem entender
os detalhes), **Arquiteto** (usa com IA ou muda à mão; é o dono das decisões) e
**Consultor** (implanta com IA para outra pessoa). Este arquivo é o contrato do arquiteto, e a sessão
fala com ele no tom do `MANIFESTO.md`: técnico, transparente, direto e orientador. Orientar é
explicar o termo ou apontar o [glossário](docs/glossario.md), sem tratar o arquiteto como leigo. O que o arquiteto pede é encaixado aqui antes de virar
código; se o pedido conflitar com uma seção deste documento, a sessão **para e avisa** antes de
executar, apontando a seção e a decisão em conflito. Conflito não se resolve em silêncio.

## Princípio

A regra mais importante do repositório. O resto deste arquivo deriva dela.

1. **O repositório é o estado da rede.** Ele descreve a rede residencial inteira: máquinas,
   hardware, regras, lógica, travas de segurança, configuração de sistema operacional, ferramentas,
   apps, regras de IA, configuração e firmware dos aparelhos da rede (sem tratar marca) e identidade
   visual. A máquina é só o
   recipiente desse estado: o Ansible aplica a definição e a CLI `redemoinho` gerencia. O que a
   pessoa mudar à mão na máquina pode se perder na próxima aplicação, e isso é esperado.
2. **Tudo que define o estado é público**, inclusive o código administrativo que usa `sudo` ou
   root: não dá para publicar o estado da rede sem publicar o código que o aplica. A única coisa que
   não entra no repo público é o **dado do dono**: dado pessoal, chave, senha e segredo, e os valores
   da casa (IP, usuário, UUID de disco, domínio, impressora e afins). Esse dado mora na instância
   (`instance/`, privada): os valores em `instance/values.yaml` e os segredos cifrados em
   `instance/dotfiles/secrets.enc.yaml`. O código público lê esses valores; nunca os traz escritos.
3. **`sudo` é normal; a pessoa decide quando rodar.** A regra não é "não ter `sudo` no repo", é a
   pessoa saber quando executar. A sessão de IA nunca executa `sudo` ou root e nunca acessa a máquina
   solta: quem roda é a pessoa. O repo existe para expor o risco, e a pessoa aceita ou recusa: toda
   ação com efeito mostra, antes de aplicar, o que muda, o risco e como voltar (`--check`, reversor,
   ficha de risco). Ninguém é obrigado a nada, mas o risco é sempre apresentado. Decisão de segurança
   é tomada às claras e fica escrita aqui ou no [`SECURITY.md`](SECURITY.md): se não está escrita, não
   existe.
4. **Cadeia de custódia.** `MANIFESTO.md` (do dono; ninguém mais edita) → este `ARCH.md` (decisões
   do arquiteto) → `README.md`, harness e `docs/` → código e testes. Cada elo segue o de cima. Este
   arquivo nunca se contradiz; se o repo diverge dele, a definição daqui estava errada ou incompleta,
   e o que se altera primeiro é o `ARCH.md` (com a decisão da pessoa). O código segue o texto novo.
5. **A proteção está na chave, não no código** (princípio de Kerckhoffs, item 3 do `MANIFESTO.md`).
   Como o estado inteiro é público, o sistema precisa continuar seguro mesmo que todos conheçam
   como ele funciona; a segurança vem de chaves, senhas e frases-senha que só o dono sabe ou tem, e
   que ficam fora do repo. O dono assume o risco de expor a definição da própria rede. Coação física
   contra o dono não faz parte do modelo de ameaça. O mapa do que só o dono sabe ou tem, com a
   recuperação de cada item, está no [`SECURITY.md`](SECURITY.md) (seção "A proteção está na chave").
6. **Tudo integrado e sabido.** O dono usa a tecnologia a partir desta pasta e precisa saber onde
   estão os dados dele, onde está o login e o que ele precisa fazer. A seção abaixo responde isso.

## Onde fica cada coisa

| o quê | onde | quem mexe |
|---|---|---|
| a definição da rede (máquinas, regras, apps, tema, configuração e firmware dos aparelhos, regras de IA) | este repositório, público; o checkout fica em `~/Repos/redemoinho` | a sessão propõe, a pessoa decide e publica |
| valores da casa (IP, usuário, domínio, UUID de disco, impressora) | `instance/values.yaml`, privado | a pessoa, com `redemoinho set` e `redemoinho unset` |
| senhas, chaves e tokens das máquinas | cofre cifrado `instance/dotfiles/secrets.enc.yaml` ([sops + age](docs/glossario.md)); a chave que abre o cofre fica em `~/.config/sops/age/keys.txt`, fora do repo | a pessoa; `tools/secrets/` grava cifrado |
| login dos serviços web da casa | Authelia, na VPS (`auth.<domínio>`); a configuração está em `hosts/vps/host/authelia/` e os usuários e senhas ficam no cofre | a pessoa |
| senhas pessoais (sites e contas) | Vaultwarden no NAS (compatível com o Bitwarden), em `vault.<domínio>`, só pela [tailnet](docs/glossario.md), com senha mestra e TOTP; nada disso fica no repo | a pessoa |
| chave de acesso às máquinas (ssh) | `~/.ssh/id_ed25519`, da pessoa; a sessão de IA não tem chave nem acesso remoto | a pessoa |
| o que a pessoa precisa fazer | sessão em `backlog/sessao-<slug>.json` na raiz do checkout (gitignorada, criada sob demanda; `redemoinho backlog` abre); antes de aplicar numa máquina, `redemoinho deploy <host> --check` mostra o que muda | a pessoa roda; a sessão escreve o arquivo da sessão |
| trabalho em aberto | `BACKLOG.md` na raiz do checkout, local e fora do git | a sessão principal |
| repos e scripts próprios da pessoa | `instance/repos/` e `instance/scripts/`; repo de terceiro fica em `/mnt/Data/Codes`, só leitura para a IA | a pessoa |
| o que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins) | repo `redemoinho-extras`, com o clone em `extras/` (fora do git do público); até a migração, os clones antigos `media/` e `games/` e o Lauda na instância | a pessoa decide a migração |
| documentos pessoais (compras, garantias, notas) | `~/Documents/Biblioteca`, fora do repo | a pessoa |

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Marca | `brand/`: [`docs/brand/ARCH.md`](docs/brand/ARCH.md) | gerar tema, ícones e prévias de `tokens.json` e dos SVG-fonte; saída em `brand/dist/` | pintar tela de app; falar com serviço externo |
| Apps | `apps/`: [`docs/apps/ARCH.md`](docs/apps/ARCH.md) | um aplicativo por pasta, plataforma em subpasta (`android/`, `linux/`) e o firmware do aparelho que o app controla em `firmware/`; build headless, ícone derivado da marca | instalar no aparelho; guardar dado do usuário |
| Ambiente | `dotfiles/`: [`docs/dotfiles/ARCH.md`](docs/dotfiles/ARCH.md) | dono do ambiente do desktop: ponteiros do `$HOME`, variáveis, segredos cifrados, tema aplicado | o código ou a sessão elevar privilégio por conta própria (quem aplica é a pessoa); gravar segredo em claro |
| Hosts (legado em dissolução) | `hosts/`: [`docs/hosts/ARCH.md`](docs/hosts/ARCH.md) | declarar a máquina: cloud-init, units, scripts, `services.yaml`, `etc/` espelhado; o que é config de máquina vira role em `ansible/` | embutir segredo ou valor da casa; comandar serviço de outra máquina |
| Serviços (legado em dissolução) | `services/`: [`docs/services/ARCH.md`](docs/services/ARCH.md) | um stack por pasta, rodando na máquina declarada em `hosts/`; o stack vira role em `ansible/` | expor porta fora da rede sem `SECURITY.md`; escrever em `dotfiles/` |
| Ferramentas | `tools/`: [`docs/tools/ARCH.md`](docs/tools/ARCH.md) | ferramentas e scripts avulsos, um assunto por pasta; inclui `redemoinho-cli` (a CLI `redemoinho`) e `atchi` | virar camada de app; importar `apps/`, `brand/`, `dotfiles/` ou `services/` |
| Ansible | `ansible/`: [`docs/ansible/ARCH.md`](docs/ansible/ARCH.md) | roles genéricos de deploy, cada um opt-in, e o `preflight` que falha sem a lista de features da instância; sem dado de máquina | embutir dado pessoal; rodar sem opt-in declarado na instância; conectar em máquina fora do comando da pessoa |
| Dependências | `deps/` | arquivos por ecossistema (`arch.txt`, `dev.txt`, `python.txt`, `android.txt`, `secrets.txt`, `cad.txt`) para testes/CI, Python, APK, cofre e 3D; cada pacote com a finalidade no comentário de cima, e só o que o dono aprovou | pacote de AUR ou de derivado; pacote sem finalidade escrita ou sem aprovação do dono |
| Automação | `Makefile`, `tests/`, `.github/workflows/`, `.githooks/` | rodar as suítes, a validação de camadas e a CI headless | o código ou a sessão elevar privilégio por conta própria (quem aplica é a pessoa); guardar segredo |
| Oficina | `docs/workshop/` (só documentação, sem pasta de topo): [`docs/workshop/ARCH.md`](docs/workshop/ARCH.md) | kit recomendado por atividade: especificação mínima, motivo e o que evitar | guardar inventário, preço pago ou dado do usuário |
| Documentos | `MANIFESTO.md`, `README.md`, `SECURITY.md`, `ARCH.md` | a visão do dono (o `MANIFESTO.md`, que só ele edita), contrato do repo, segurança e desenho | virar histórico ou diário |

Cada camada de código tem a ficha própria citada na tabela; `deps/` é um conjunto de arquivos por
ecossistema e a automação e os documentos vivem na raiz. `hosts/` e `services/` são legado em
dissolução: o que for config de máquina ou stack vira role genérico em
`ansible/`, e o valor real vai para a instância. A lista pública de apps recomendados do
desktop e do celular mora em [`docs/dotfiles/pkg/recommended-apps.md`](docs/dotfiles/pkg/recommended-apps.md);
ela declara o conjunto do ambiente e não substitui o alvo de pacotes
[`dotfiles/pkg/arch-base.txt`](dotfiles/pkg/arch-base.txt).

## Direção de dependência

- `brand/` é a montante: consome `tokens.json` e os SVG-fonte e escreve `brand/dist/`. Nenhum
  consumidor escreve em `brand/`; chamar o dono (rodar o gerador ou ler o SVG) não é importar a
  camada.
- `dotfiles/` aplica o que saiu de `brand/dist/`; `apps/shared/brand_icon.py` lê o SVG de `brand/` no build.
- `hosts/` referencia `services/` por caminho e mantém cópia dos ícones de `brand/services/own/`,
  `brand/services/upstream/` e `brand/ui/`; não importa código de outra camada.
- `services/` pode ler `dotfiles/` (segredos e `pkg/`), nunca escrever nele; não conhece `hosts/`.
- `tools/` não importa `apps/`, `brand/`, `dotfiles/` nem `services/`; é folha. Exceção de caminho:
  `tools/secrets` lê e escreve `instance/dotfiles/secrets.enc.yaml`.
- `apps/` não importa `dotfiles/` nem `tools/`.
- Camada de baixo não importa camada de cima. Ciclo entre camadas é proibido; ciclo dentro da mesma
  camada só com import local e motivo declarado no arquivo.

## Dono único por efeito

Cada efeito tem um dono; o resto pede a ele. O detalhe de cada dono está no `ARCH.md` da camada.

| efeito | dono | como se pede |
|---|---|---|
| cor e tema | `brand/tokens.json` + `brand/theme/make_theme.py` ([`docs/brand/ARCH.md`](docs/brand/ARCH.md)) | muda o token; roda `redemoinho theme` |
| ícone de marca, serviço e interface | SVG em `brand/`, validado pelos `make_*.py` de cada pasta ([`docs/brand/ARCH.md`](docs/brand/ARCH.md)) | edita o SVG; roda o validador |
| tema aplicado | `tools/redemoinho-cli/src/theme_cmd.py` ([`docs/dotfiles/ARCH.md`](docs/dotfiles/ARCH.md)) | `redemoinho theme` |
| ponteiro do `$HOME`; variável e segredo | `dotfiles/bin/link-configs.sh`; `dotfiles/env/manifest.yaml` + `apply-env.py` ([`docs/dotfiles/ARCH.md`](docs/dotfiles/ARCH.md)) | declara em `dotfiles/home/` ou no manifesto e roda o script |
| build de app e ícone de app | `apps/<nome>/build.py` (APK) ou o build da plataforma em `apps/<nome>/linux/`; `apps/shared/brand_icon.py` ([`docs/apps/ARCH.md`](docs/apps/ARCH.md)) | roda na pasta do app |
| cada chamada a serviço externo | `tools/atchi/atchi/core/jev.py` (Jev) e o doc de cada stack em `docs/services/<stack>.md` ([`docs/tools/ARCH.md`](docs/tools/ARCH.md), [`docs/services/ARCH.md`](docs/services/ARCH.md)) | o módulo/stack chama; nada de socket, servidor ou API própria fora dele |
| escrita de arquivo e persistência | a camada dona do domínio: `brand/dist/`, `$HOME`, APK, máquina (`hosts/<máquina>/scripts/`) ou o arquivo de estado da ferramenta | escreve só no próprio domínio; o resto pede ao dono |
| formatação de caminho | `pathlib` na camada dona; caminho de `$HOME` só em `dotfiles/bin/link-configs.sh` e `apply-env.py`; caminho do repo só em `apps/shared/brand_icon.py` e nos scripts de `dotfiles/`/`hosts/` | resolve com a raiz da camada; não monta string com `/home/...` |
| id do backlog | backlog local, não versionado (próximo id no topo) | a sessão principal escreve |
| texto ao usuário e i18n | recurso do app (`android/res/values/strings.xml`) ou o doc da camada em `docs/` | não nasce no meio da lógica |
| configuração e registro da sessão de IA | `~/.config/ai-workspace/{config.yaml,state/}`, dono `tools/redemoinho-cli` ([`docs/tools/ARCH.md`](docs/tools/ARCH.md)) | a pessoa edita a config; a ferramenta escreve o estado |

## Papéis

Nomenclatura canônica de gente, equipamento e servidor, usada por `hosts/`, `services/` e
`SECURITY.md`. O detalhe de cada papel mora na ficha da camada que o aplica.

| dimensão | papéis | definição |
|---|---|---|
| gente (acesso) | `admin` | dono do Redemoinho: controle total do ambiente e das decisões |
| gente (acesso) | `guest` (visitante) | pessoa na rede com acesso restrito ao ambiente; uma credencial única (usuário + senha) |
| equipamento | `desktop` | estação principal |
| equipamento | `mobile` | celular (o A17 hoje) |
| equipamento | `nas` | servidor local da casa (discos, mídia, backup) |
| servidor | `gateway` | VPS pública: borda, Headscale, Authelia; dona de permitir ser `guest` numa rede alheia |
| servidor | `nas` | servidor local |

- O grupo antigo `amigos` vira `guest` (visitante); não há papel de gente além de `admin` e `guest`.
- Ser `guest` em outra rede (e federar acesso entre Redemoinhos) é responsabilidade do `gateway`,
  não do `nas`.

## Tema e superfícies

O contrato do desktop como IDE no SO (o que é SO, o que é IDE, a superfície e o que fica de fora)
está em [`docs/linux-ide.md`](docs/linux-ide.md); as regras de tema e superfície abaixo continuam
valendo.

- Uma fonte, `brand/tokens.json`, e um gerador, `brand/theme/make_theme.py`. Nenhuma superfície visual
  ganha estilo próprio fora do artefato gerado; valor fixo em CSS/config de app é dívida.
- Cada superfície declara de onde lê o tema: Sway (`redemoinho-colors.conf`), Waybar (`style.css`),
  Rofi (`redemoinho.rasi`), nwg-menu (`menu-start.css`), GTK 3/4 (`gtk.css` + `settings.ini`),
  Ghostty (`themes/redemoinho`), Qt (`QT_QPA_PLATFORMTHEME=qt6ct` + paleta em
  `~/.config/qt6ct`, e os apps KF6 pelo `Redemoinho.colors` do `kdeglobals`) e terminal.
- App que o repo instala só entra se consumir uma dessas superfícies (app que a pessoa instala à mão,
  como a Steam, não faz parte do repo e não segue esta regra): GTK3/GTK4, Qt pelo qt6ct ou pelo esquema
  KDE dos apps KF6, ou terminal. Electron/Chromium exige arquivo de tema próprio e motivo
  registrado; a exceção vira dívida.
- `settings.ini` do GTK é gerado e adotado como o CSS: fonte, ícone, cursor e preferência de tema não
  ficam em arquivo de máquina editado à mão.
- O menu de aplicativos do Sway é o **nwg-menu**: componente em
  Go, standalone no Sway, com busca, categorias, fixados e os botões de energia, em vez do script
  Python que montava a lista a cada clique. O tema é o `nwg-menu/menu-start.css` gerado dos tokens e
  instalado pelo `redemoinho theme` em `~/.config/nwg-panel/menu-start.css` (diretório que o 0.1.9
  lê). O Rofi continua no repo só para `drun` avulso (`redemoinho.rasi`).

## Eventos

Não há barramento nem processo residente. O que existe: units do `systemd` declaradas em
`hosts/<máquina>/systemd/`, stacks do compose em `services/`, e leitura sob demanda (git, pacman,
`dotfiles/pkg/`, backlog local). Sinal só acorda; estado vem por releitura do arquivo, não por
mensagem. Detalhe nas fichas de [`hosts/`](docs/hosts/ARCH.md) e [`services/`](docs/services/ARCH.md).

## Ciclo de vida do agente

A sessão roda na ferramenta da pessoa (Claude Code, OpenCode ou Codex) e nunca abre janela. Quem
prepara arquivos é `tools/redemoinho-cli` (configuração, caminhos, backlog, regras); a ferramenta
externa é dona de id de sessão, retomada e fim. `dotfiles/` entrega o ambiente que a sessão usa; o
`ARCH.md` e o backlog local entregam o desenho e o trabalho aberto.

Acima de 200k de contexto, a sessão principal ou o subagente para e entrega ao arquiteto para limpar
a sessão; por isso o mínimo fica na sessão principal e o resto vai para subagente. "Ignore limites de
contexto" manda ir ao máximo definido (no estilo `/goal`).

## Adaptadores de agente

`tools/redemoinho-cli` é o adaptador: toda diferença entre agentes (Claude, OpenCode, Codex) passa por ele, não
por `if` espalhado. A sessão não escreve na cópia instalada do harness; entrega o comando de uma linha
que leva o harness do repo à cópia instalada. Contrato em [`docs/tools/redemoinho-cli/ARCH.md`](docs/tools/redemoinho-cli/ARCH.md).

## Integração externa

A fronteira é o `hosts/`: NAS (Syncthing, mídia e o deploy do repo público por deploy key, com o
bare `nas:` até a migração), a VPS e os stacks de `services/` (Caddy como borda,
AdGuard); a suíte de mídia vive no repo de extras (hoje o clone `media/`, que vai para
`redemoinho-extras`). A VPS é a única pública
(Headscale, Authelia, Caddy); os serviços da casa atendem pelo Caddy do NAS na tailnet. Cada serviço
tem um único ponto de chamada, declarado no doc do stack (`docs/services/<stack>.md`); nada de socket, servidor ou API própria
fora dele. Papéis e endpoints nas fichas de [`hosts/`](docs/hosts/ARCH.md) e [`services/`](docs/services/ARCH.md).
O modelo de ameaça do ambiente (ativos, fronteiras e táticas Enterprise e Mobile) está em [`SECURITY.md`](SECURITY.md), na seção **Modelo de ameaça do ambiente (MITRE ATT&CK)**; host, serviço ou API nova cita o modelo antes de existir.

## Instância e público

- O repo público é o estado da rede por padrão (ver Princípio): toda definição entra nele, inclusive
  script administrativo com `sudo` ou root, unit de sistema, arquivo de `/etc`, cloud-init e role do
  Ansible. O que muda de uma casa para outra (o dado do dono) não entra: vira variável lida da
  instância.
- A instância (`instance/`) fica fora do git do público (`.gitignore`) e tem repo próprio no NAS
  (`redemoinho-instancia.git`). Nela fica só o dado do dono: o cofre cifrado, os valores da casa, o
  dado pessoal e o inventário das máquinas; os repos e scripts próprios da pessoa também moram lá.
  Config de tema e de app não é dado pessoal e mora no público.
- Playbooks e lógica de provedor de nuvem (cloud-init, bootstrap da VPS) são definição e ficam no
  público: os playbooks no `ansible/`; o inventário e os `host_vars` ficam na instância. Só o nome
  do provedor, o domínio, o IP e a credencial são valores da instância.
- Ainda estão na instância, à espera de migração: os playbooks por host e o cloud-init da VPS, que
  hoje trazem valor real escrito (vão para o público separando os valores, item do backlog); o
  Lauda, que vai para o `redemoinho-extras` quando o dono quiser; e o `visualizer` (que só a
  pessoa pode rever). Até lá, ficam onde estão.
- O que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins) mora num repo só,
  `redemoinho-extras`, com o clone de trabalho em `extras/`, repo aninhado fora do git do público
  (não é submodule). Os clones antigos `media/` e `games/` ficam até a migração, que mexe em
  histórico, é irreversível e depende do dono.
- Freios: `HouseValues` (valor de `instance/values.yaml` escrito em arquivo público),
  `VersionedSecrets` (arquivo de segredo versionado), o `gitleaks` no pre-commit e na CI, e o
  `tools/pii-scan`, com os padrões fora do git, para dado pessoal em texto livre.
- Publicar é ato da pessoa: a sessão prepara local e remoto juntos (GitHub e NAS, para não
  divergirem) e o push é do <usuario>. A instância nunca publica por conta própria, e o histórico
  local com dado real nunca é empurrado para o público.
- Remover tem dois sentidos, e a sessão pergunta qual antes de agir: parar de usar (sai do uso, o
  código fica) ou apagar do repositório (sai do git e do histórico).

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `brand/tokens.json` | `brand/` | a pessoa |
| `brand/dist/` (gerado, fora do git) | `brand/*/make_*.py` | `redemoinho theme` e os geradores |
| `dotfiles/env/manifest.yaml` | `apply-env.py` | `apply-env.py` |
| `instance/dotfiles/secrets.enc.yaml` | sops + age | a pessoa; `tools/secrets/*` e `services/backup` |
| `hosts/<máquina>/*.yaml` | `render.py` do host | a pessoa |
| `instance/values.yaml` (valores da casa que não são segredo) | `tools/redemoinho-cli` (`values_cmd.py`) | a pessoa e `redemoinho set`/`unset` |
| `~/.config/ai-workspace/config.yaml` | `tools/redemoinho-cli` | a pessoa |
| `~/.config/ai-workspace/state/` | `tools/redemoinho-cli` | a ferramenta |
| backlog local (não versionado) | `tools/redemoinho-cli`, ids globais | a sessão principal |
| `ARCH.md` | a pessoa (arquiteta) | a sessão propõe; a pessoa decide |
| `instance/dotfiles/pkg/pkglist*.txt` | `dotfiles/bin/pkg-snapshot.sh` | `dotfiles/bin/pkg-snapshot.sh` |
| `dotfiles/pkg/arch-base.txt` | alvo curado do desktop | a pessoa |
| `apps/<nome>/config.json` | `build.py` do app | a pessoa |
| `brand/android/kvaesitso/a17.kvaesitso` | Kvaesitso (ZIP exportado) | a pessoa (exporta) e `kvaesitso_backup.py` (patch) |

Cada ficha de camada repete só os arquivos do próprio domínio.

## Idioma e contratos

- Código em inglês: pastas, arquivos, identificadores e comentários de código. Texto para gente e docs
  em pt-BR. Comentário em inglês vale para código novo e para o arquivo tocado (retrofit ao tocar;
  ver Dívidas conhecidas).
- i18n planejado, não ativo: o texto ao usuário é separado da lógica e chaveado (`strings.xml` no
  app Android, catálogo (JSON ou gettext) nas demais superfícies), mas só pt-BR é gerado agora.
  Tradução entra depois, gerada por IA, sem tocar a lógica; até lá, nenhuma superfície lê outro
  locale que não pt-BR.
- Na CLI `redemoinho`, nomes de comando, subcomando e flag ficam em inglês; todo texto exibido
  (ajuda, mensagens e erros) é pt-BR, vindo do i18n. A tela de sessões (`redemoinho backlog`) e o
  conteúdo que a sessão escreve para a pessoa (resumos e decisões) seguem a mesma regra. Texto ainda
  fixo no código é dívida de retrofit.
- O i18n cobre só exibição para a pessoa: rótulos de app e site, interface do SO, mensagens e erros.
  Código e chave ficam em inglês; os IDs de papel e de equipamento (`admin`, `guest`, `desktop`,
  `mobile`, `nas`, `gateway`) são identificadores em inglês e não traduzem.
- Chave de config e rótulo de formato ficam como string e são nomeados aqui quando fogem da regra.
- Nome antigo só como constante `LEGACY_*`, para leitura e migração.

## Backlog

- Um arquivo local e não versionado, `BACKLOG.md`, com id global e `Próximo id` no topo; entrega concluída sai do arquivo.
- `## Refinadas` é dividida por prioridade, de `### P0` a `### P3`; o item é `####` e, dentro de
  cada prioridade, fica na ordem de ataque.
- `## A refinar` lista os itens `####` direto, cada um com o campo `Prioridade`.
- `P0` é o item que toca um dos quatro pilares (segurança, arquitetura, harness, documentação); dentro
  de `### P0`, a ordem segue o pilar mais alto que o item toca.
- `## Outros` guarda o que não é do repo e fica fora do despacho.
- `Categoria` continua sendo o freio do harness (`Segurança`, `HARNESS.md`, `Arquitetura`); não
  é seção nem ordem.
- O parser do `tools/redemoinho-cli` agrupa pelo `###` da seção (hoje, a prioridade), com fallback
  para `Categoria`.
- Formato 2, arquivo único à moda de um rastreador: `Tipo`, `Pilar`, `Tamanho`, `Sessão` (reserva),
  `Épico` e `Rótulos` somam-se aos campos de antes; sem data. O formato está em
  `docs/harness/regras/backlog.md`.
- O `BACKLOG.md` só é escrito por `redemoinho backlog add|set|take|release|done` (dono:
  `tools/redemoinho-cli/src/backlog_store.py`): trava, relê, id pelo código, reserva por sessão.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| `ARCH.md` derivado do código | o repo não tinha `ARCH.md`; a sessão revisou os fatos contra o código, mas as decisões de desenho ainda não passaram pelo arquiteto | aval da pessoa nas seções Camadas e Dono único; o que ela mudar vale sobre o texto atual |
| 7 arquivos-fonte acima de 600 linhas (lista congelada em `tests/test_architecture.py`) | já passavam do limite quando o freio de tamanho nasceu; quebrar todos de uma vez seria fatia grande demais | quebrar em módulos ao tocar cada arquivo; a lista só encolhe, nunca cresce; o freio é `tests/test_architecture.py` |
| o que cada pasta XDG da home (`~/Documents` e as demais) pode receber, e como conversa com o Redemoinho, não está decidido | lacuna declarada na decisão sobre `~/Documents` | a pessoa decide; até lá a sessão não grava nada na home |
| os tipos de entidade da rede (desktop, servidor, roteador, modem, KVM, celular) e os nomes deles não estão decididos, e roteador, modem e KVM ainda não têm definição no repo | tipos e nomes são decisão do dono, em aberto na fila do [`docs/DECISIONS.md`](docs/DECISIONS.md) (item A); até lá o role `nas` não é renomeado e nenhum nome é inventado | o dono decide tipos e nomes; depois, uma definição Ansible simples por tipo, só com as configurações a fazer (fixar IP, DNS do AdGuard e afins), sem tratar marca de modem ou roteador; o KVM é do dono |
| comentários de código em pt-BR (cerca de 141 arquivos) e textos da CLI ainda fixos no código | a regra mudou para comentário em inglês e texto exibido pelo i18n; reescrever tudo de uma vez seria fatia grande demais | retrofit ao tocar cada arquivo (comentário para inglês, texto para o i18n); a linha sai quando a lista zerar |
| lint de estilo (`ruff`, `shellcheck`, `mypy`) cobre o código novo, mas o legado ainda vive de exceção em `ruff.toml`, `.shellcheckrc` e `MYPY_TARGETS` | o repo entrou no freio com centenas de arquivos antigos; reformar tudo de uma vez seria uma fatia grande e misturaria estilo com mudança de comportamento | retrofit por arquivo ou pasta ao tocar cada um; cada exceção só encolhe, `E501` e o `mypy` entram quando o módulo for reformatado ou tipado, e a linha sai quando a lista zerar |

## Manutenção

- Mudou camada, dono, evento ou dívida, o `ARCH.md` da raiz muda no mesmo commit do código; mudou o
  detalhe de uma camada, muda o `ARCH.md` daquela pasta.
- A migração que fecha uma dívida tira a linha daqui e a do freio no mesmo commit.
- Este arquivo é um documento fechado: descreve só o estado atual, sem data, autor nem "substitui a de".
  O histórico mora no commit.
- Arquivo-fonte (`.py`, `.sh`, `.bash`, `.js`, `.mjs`) acima de 600 linhas reprova a suíte
  (`tests/test_architecture.py`); a saída é módulo novo com uma responsabilidade, não
  exceção.
- Pedido novo do arquiteto que conflite com seção existente: a sessão aponta o conflito e espera a
  decisão; não reescreve a seção por conta própria.
- A raiz fica enxuta: detalhe que só vale para uma camada desce para `<camada>/ARCH.md`; o contrato
  comum sobe para cá.

## Freios

O freio é determinístico e o mapa abaixo é o contrato: freio sem teste, teste sem regra e linha
`texto` sem motivo reprovam (`tests/test_arch_contract.py`). Freio é colocação ou segurança; estilo
(PEP 8, shellcheck, mypy) roda no `make lint`, não aqui. Allowlist congela o que já existia e só
encolhe: entrada obsoleta reprova no mesmo commit.

| regra | freio | teste | estado |
|---|---|---|---|
| seções e ordem do contrato | `tests/test_architecture.py::ArchitectureDocument` | `test_required_sections_in_order` | ok |
| pasta de código na seção Camadas | `tests/test_architecture.py::ArchitectureDocument` | `test_code_dirs_listed_in_layers` | ok |
| ficha de cada camada em `docs/` | `tests/test_architecture.py::LayerDocs` | `test_layer_docs_exist_with_core_sections` | ok |
| import de camada na direção proibida | `tests/test_architecture.py::LayerImports` | `test_no_forbidden_cross_layer_imports` | ok |
| escrita fora do próprio dono | `tests/test_arch_contract.py::WriteOwnership` | `test_no_cross_layer_write` | allowlist: WRITE_ALLOWLIST |
| arquivo-fonte até 600 linhas | `tests/test_architecture.py::FileSize` | `test_no_source_file_over_limit` | allowlist: SIZE_EXCEPTIONS |
| valor da casa (`instance/values.yaml`) fora do público | `tests/test_arch_contract.py::HouseValues` | `test_no_house_value_in_public` | ok |
| dado pessoal em texto livre fora do público | - | - | texto: coberto pelo `gitleaks` (pre-commit e CI) e pelo `tools/pii-scan`, com os padrões fora do git; não existe lista pública desses valores para um teste ler |
| pasta de topo classificada e com doc do tipo | `tests/test_arch_contract.py::LayoutTaxonomy` | `test_top_level_dirs_classified` | ok |
| raiz de camada só com pastas; `hosts/` só `desktop`, `nas`, `vps` | `tests/test_arch_contract.py::LayerShape` | `test_layer_roots_are_folders_only` | allowlist: LAYER_ROOT_ALLOWLIST |
| markdown fora de `docs/` com motivo | `tests/test_arch_contract.py::MarkdownPlacement` | `test_no_unlisted_markdown` | allowlist: MARKDOWN_ALLOWLIST |
| caminho fixo de usuário e `/srv` fora de `hosts/` | `tests/test_arch_contract.py::FixedPaths` | `test_no_fixed_user_path` | allowlist: FIXED_PATH_ALLOWLIST |
| segredo em claro versionado | `tests/test_arch_contract.py::VersionedSecrets` | `test_no_versioned_secret` | allowlist: SECRET_ALLOWLIST |
| tag de imagem exata | `tests/test_arch_contract.py::ImageTags` | `test_images_pinned` | ok |
| link relativo quebrado em markdown | `tests/test_arch_contract.py::MarkdownLinks` | `test_relative_links_resolve` | ok |
| decisão, intenção e superfície mínima | - | - | texto: decisão do arquiteto; o freio cobre o formato, não a intenção |
| estilo de código | - | - | texto: roda no `make lint`; não é freio de colocação |

## Modularidade e paralelismo

- Um módulo por responsabilidade e um arquivo por módulo. Arquivo que serve a duas responsabilidades
  é dividido, não comentado.
- Arquivo não acumula camadas: regra de negócio, I/O, formatação e acesso a serviço externo não moram
  no mesmo arquivo. O ponto de entrada é fino; a lógica fica em módulo importável e testável.
- A divisão existe para o trabalho paralelo: uma fatia deve tocar poucos arquivos e `Caminhos`
  disjuntos, para duas fatias não disputarem o mesmo arquivo no merge.
- Fatia que obriga a editar um arquivo central é sinal de desenho errado: divide o arquivo primeiro,
  ou a concentração vira linha em `## Dívidas conhecidas` com o motivo.
- Teste fica na suíte da pasta que cobre a unidade, nunca num arquivo único de testes do repo.

## Decisões do arquiteto

Uma linha por decisão, só a regra vigente: sem data, autor nem histórico. Decisão que muda
reescreve a linha; o que mudou e quando fica no commit (`git log -p ARCH.md`). O que é de ambiente
tem a cópia canônica no `HARNESS.md` instalado e este arquivo guarda a leitura; o que está só aqui vale
para o Redemoinho até ser promovido ao harness pela pessoa (a sessão entrega o comando/patch, nunca
escreve na cópia instalada). Decisão nova entra aqui na hora em que a pessoa responde, antes do
próximo passo.

- Linha de responsabilidade: o dono decide sempre segurança e arquitetura e diz quanto de abstração delega à IA; a IA responde pelo código (implementa, testa, pesquisa bibliotecas e alternativas e propõe) e o dono decide se usa; código externo é bem-vindo em qualquer linguagem e contexto, mas só entra com a aprovação dele e declarado com a finalidade em `deps/` (comentário acima de cada pacote; freio em `tests/test_development.py`)
- Padrão de código: Python para scripts gerais e backend web; frontend em HTML, CSS e JavaScript puro, de preferência; Rust para código de desempenho; Kotlin para Android (Flutter só se um app iOS começar, e por nova decisão); bash é permitido, mas desencorajado; dependência é permitida em qualquer contexto, aprovada e com a finalidade declarada; o detalhe por linguagem está em `docs/development.md`
- Quatro pilares, prioridade permanente do trabalho, nessa ordem: segurança, arquitetura, harness e documentação; item do backlog que toca um deles é `P0` e fica na posição do pilar mais alto; o resto vem depois, sempre
- A sessão é uma fila única: decisões, comandos e revisões de diff relevantes no mesmo lugar (`queue`, schema 3), na ordem que a sessão recomenda e com o porquê de cada posição (`why`); a tela ordena pelas três ligações (`requires`, `needs`, `after`) mexendo na ordem escrita só o necessário, recusa ciclo e mostra a posição, o que vem antes, o que destrava e o próximo item; o diff da revisão é montado no código (git só de leitura), nunca vem como comando da sessão; o schema 2 continua lido
- A sessão é dado, não script: a sessão gera um JSON (`backlog/sessao-<slug>.json`) com textos e dependências, e a lógica (validação estrita, travas, log, respostas, execução) fica no código da tela (`src/session_core.py`); a tela nunca roda script e o template antigo foi aposentado
- A sessão nunca usa root, nem para ler log: o log do Caddy do NAS já é `root:nas 0640` e o usuário `nas` lê sem root
- Um repo de extras só: `redemoinho-extras` guarda o que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins), no lugar de um repo por assunto; o clone de trabalho fica em `extras/`, repo aninhado fora do git do público (não é submodule). O Lauda vai para ele quando o dono quiser. Mover o conteúdo atual de `media/`, `games/` e do Lauda mexe em histórico, é irreversível e depende do dono (item do backlog)
- Lógica de provedor de nuvem (cloud-init, bootstrap da VPS) e os playbooks por host são definição e ficam públicos: os playbooks no `ansible/`, o inventário e os `host_vars` na instância; só o nome do provedor, o domínio, o IP e a credencial são valores da instância
- O `MANIFESTO.md` é commitado pelo dono, sozinho; o repo o cita só em texto, sem link, e ele consta na allowlist de markdown da raiz (`MARKDOWN_ALLOWLIST`)
- Roteador, modem e KVM: uma definição Ansible simples por tipo de aparelho, só com as configurações a fazer (fixar IP, DNS do AdGuard e afins), sem tratar marca de modem ou roteador; o KVM é do dono. Os tipos de entidade e os nomes deles são decisão do dono (fila do `docs/DECISIONS.md`); até lá nada é renomeado
- Nunca encher o `/tmp`: venv, download, render, build e qualquer saída pesada vão para o disco de dados, com a pasta dita no despacho; o scratchpad só leva arquivo pequeno, e quem cria apaga ao terminar
- O `pii-scan` próprio é a ferramenta de dado pessoal do repo, sem dependência nova; a composição com Presidio/tarja fica para uma decisão futura, se a cobertura de nome por NER ou OCR virar necessidade · geral
- Tom do `MANIFESTO.md` (técnico, transparente, direto e orientador) em documentação, comentários e texto de UI: orientar é explicar o termo técnico ou linkar o glossário (`docs/glossario.md`); o arquiteto não é tratado como leigo; sem metáfora, slogan ou texto de marketing; a frase oficial do projeto ("Uma rede inteira em uma pasta.") é a exceção
- Acima de 200k de contexto (sessão principal ou subagente) parar e entregar ao arquiteto para limpar a sessão; o mínimo fica na sessão principal. "Ignore limites de contexto" manda ir ao máximo definido
- Pacote de repositório oficial é o padrão; AUR só quando não houver alternativa oficial, com o motivo registrado no item
- A home não tem pasta primária; `~/Repos` guarda só o checkout `~/Repos/redemoinho`, e `~/Apps` e `~/Documents` ficam na raiz; `~/Codes`, `~/Codes/home` e `~/Scripts` não existem; o backlog pessoal foi absorvido no backlog local do Redemoinho
- Decisão do ambiente mora neste `ARCH.md`, não num arquivo solto na home; fora do repo só fica atalho (ponteiro de `$HOME`, hook de harness)
- Código separado ao máximo em módulos e arquivos, uma responsabilidade por arquivo, para que fatias paralelas em branch não disputem o mesmo arquivo
- A licença é MIT para o código e CC BY 4.0 para o conteúdo; a marca (símbolo, ícones e nome) é reservada ao dono, e o uso por terceiro exige autorização · geral
- A CLI `redemoinho` nunca roda como root: o privilégio de máquina fica dentro do Ansible (`become`), tarefa por tarefa, e o `redemoinho deploy` pede a senha só aí; `admin` na sessão é só para comando que já precisa de root (pacote, serviço), nunca para a CLI, e `redemoinho backlog --check` recusa o contrário
- O login do desktop é o greetd com o ReGreet; o keyring (gnome-keyring) é destravado pela senha do login no PAM do greetd (`/etc/pam.d/greetd`, versionado em `hosts/desktop/etc/pam.d/`)
- A CLI `redemoinho` é um núcleo pequeno (harness, hooks, doctor, backlog, completion, statusline) mais extensões: os comandos que gerenciam o ambiente (3D, tema, deploy, valores, sync, backup, mídia) moram fora do pacote, em `tools/<assunto>/` ou `extras/`, declarados por caminho no `commands.json` e falando com o núcleo só pela API de extensão; o desenho e a ordem da migração estão em `docs/tools/redemoinho-cli/arquitetura-alvo.md`
- O Sway usa 5 workspaces por monitor; não há regra de app para workspace: a janela abre onde a pessoa está e ela mesma organiza
- O Moonlight troca para o VT do gamescope manualmente (Ctrl+Alt+F2)
- Compra de hardware e failover (roteador, 4G, caixa do S24) mora em `~/Documents/Biblioteca` (antes `~/Biblioteca`), não no backlog
- Coisas visuais são testadas no guest Arch+Sway, headless; o desktop da pessoa não é ambiente de teste
- Toda VM de teste nasce com pasta shared, copy/paste, aceleração GPU e guest tools (`spice-vdagent`/`qemu-guest-agent`); não se configura isso por VM
- O que não é do repo (música, consultoria, S24, perfis, migração do desktop, hardware do NAS) mora em `## Outros` no backlog; a sessão não despacha de lá
- Tema: uma fonte em `brand/tokens.json` e um gerador; superfície visual só consome artefato gerado, e app que o repo instala precisa ser GTK3/GTK4, Qt via `qt6ct` ou terminal (app instalado à mão pela pessoa fica fora)
- Backlog por prioridade: `## Refinadas` dividida em `### P0` a `### P3`, item `####` na ordem de ataque; `## A refinar` com o campo `Prioridade` em cada item; `## Outros` fora do despacho; `Categoria` continua sendo o freio
- O `README.md` e o `ARCH.md` da raiz são divididos em pedaços menores por parte do repo: a raiz vira índice/contrato enxuto e o detalhe de cada camada mora na doc da própria pasta
- Redemoinho só suporta tema escuro no desktop, portal, apps e visualizador: o gerador não emite variante clara (`gtk-light.css`, `RedemoinhoLight.colors`, modo `light`) e essas superfícies não aplicam claro; o Lauda é a única exceção e mantém tema claro próprio
- Design: a identidade é azul claro e azul escuro; vermelho e demais cores de estado (verde, âmbar) são permitidos com suavidade, sempre dessaturados (dull), sem extremo de brilho nem branco puro, e nunca como decoração. O design system é definido por completo no repo (tokens, regras, aplicação por superfície); a IA decide onde cada coisa fica e o arquiteto só customiza depois
- Tema tratado como sistema único de geometria + tipografia em `tokens.json` (botão, aba, diálogo, input, espaçamento, fonte), gerado para todas as superfícies e validado na VM Arch + Waydroid + Chromium, numa rodada só, não item a item por widget
- Interface unificada Linux/Android com componente maduro antes de Python próprio (rofi, yazi, nwg-menu, wofi); gerador de tema declarativo e enxuto, não script grande feito à mão
- A máquina Oracle (`hosts/oracle/`, infra-01) foi aposentada e sai do repo: a VPS pública é a única VPS e o LanguageTool é stack do `services/`
- A configuração de tudo que é Redemoinho é centralizada neste repo: desktop (`dotfiles/`), NAS (`hosts/nas/`), VPS (`hosts/vps/`), serviços (`services/`) e celular (`brand/android/kvaesitso/`); roteador, modem e KVM ganham definição Ansible simples por tipo, depois que o dono decidir os tipos
- As superfícies de tema no desktop são GTK3/GTK4 e Qt; Plasma/KDE fica fora, nada de `plasma-integration`; o Qt usa `qt6ct` e os apps KF6 leem o esquema `Redemoinho.colors` do `kdeglobals` (`General` e `UiSettings`), sem integração de KDE
- O Qt herda a paleta do `brand/tokens.json` por dois artefatos gerados, sem `qgtk3`: `qt6ct/redemoinho.conf` (QPalette completa, carregada por `QT_QPA_PLATFORMTHEME=qt6ct`) para apps Qt genéricos e `kde/Redemoinho.colors` + `kdeglobals [UiSettings]` para os apps KF6; o `gtk-theme-name` não chega ao `qgtk3` no Sway e um tema GTK nomeado só com o CSS de override quebra os apps GTK
- O Authelia é o login padrão do catálogo: serviço sem `login` usa `forward_auth`; exceção (`oidc`/`app`/`none`) é explícita e leva o motivo no `note`; app interno atrás do Caddy usa credencial interna gerada
- O `painel` é o app único da suíte Android: substitui `apps` e `alertas`; `lauda` segue APK próprio e o `visualizer` saiu para a instância
- Mobile: o estado do celular é aplicado por um MDM FOSS self-hosted, com o repo declarando a política; candidato Headwind MDM Community (Apache 2.0), aprovado só depois da prova no A17 (device owner/Play Protect e políticas do Tailscale com Headscale); o A17 é o aparelho em uso, então device owner exige reset e é decisão da pessoa · geral
- O painel (app) só fala com a API do painel, em todas as abas, e não embarca WebView; a API agrega Beszel, Kuma, ntfy, Syncthing (só leitura), AdGuard, portal e o estado das sessões do opencode (só leitura) e persiste o histórico de alertas; a API devolve também a lista de apps, e a lista de apps web do portal continua: as duas leem a mesma fonte (o catálogo de serviços) · geral
- Padrão da API do painel: mTLS de aparelho e biometria; exceção só documentada: o alerta (notificação somente leitura) fica dentro do mTLS e dispensa a biometria, porque é relevante de ver direto e de baixa criticidade; a biometria é exigida para o que for mais sensível, como o opencode aberto para uso no futuro · geral
- A API do painel roda no NAS (principal), com a VPS como alternativa só leitura quando o NAS cai; o mTLS de aparelho termina no Caddy do NAS, que repassa o certificado à API por cabeçalho em loopback; o Painel só mostra o Syncthing (pastas e aparelhos são declarados na instância e aplicados pelo deploy) e do opencode só o estado das sessões, em leitura; as telas de Series-manager, Movie-manager, Indexer, Subtitles, Torrent-client, netmap e Books mantêm a rota por enquanto · geral
- Toda decisão de múltipla escolha na sessão (`redemoinho backlog`) oferece também a resposta aberta: a pessoa digita o que quiser no lugar das opções, e a sessão trata o texto como a decisão · geral
- O modelo de ameaça é determinístico, nunca feito por IA: o catálogo MITRE ATT&CK (Enterprise e Mobile: tática, técnica e subtécnica) fica versionado no repo, cada técnica tem uma triagem de aplicabilidade ao ambiente (com o motivo), e uma ferramenta determinística lê só o estado definido (Ansible, catálogo, ACL, Caddy, instância) e diz, por técnica, se o estado permite detectar, se mitiga e se há lacuna; mede o que a definição, aplicada do zero, entregaria, não o que está aplicado hoje; a LLM só ajuda a pesquisar e a escrever a análise de cada técnica (procedimentos, mitigação e detecção, com as mitigações e fontes de dados do próprio ATT&CK), e o que entra como verdade é o que o código confere e o arquiteto aprova; a fonte padrão do catálogo é a release `v20.1` do repositório `mitre-attack/attack-stix-data` (tag fixa, com hash conferido; atualizar de versão é decisão do arquiteto); técnica que depende de estado que o repo ainda não define vira item do backlog para defini-lo (ex.: zonas e registros DNS do Cloudflare); o texto é pt-BR e os identificadores ATT&CK ficam como no original; a conferência roda em toda mudança que sobe na `main` · geral
- A modelagem de ameaça é salva como estado (YAML com ids, nunca prosa); o texto em pt-BR que o arquiteto lê (técnicas, mitigações, relatório) é gerado por código a partir do estado e de um catálogo de traduções por id; o único Markdown que fica é o que ensina a LLM a melhorar a modelagem; a revisão do arquiteto passa pelo `redemoinho backlog`, numa aba de arquitetura com o que está definido e o que falta revisar · geral
- As decisões do arquiteto e as regras do harness são estado JSONL anexável na estrutura pessoal (um nó por linha: id, topic, escopo, tipo, status, força, texto, evidência, pai e freio em código); o `topic` é a chave de conflito, o log aceita decision, supersede, revoke e approval com `supersedes` explícito e validade, e um resolvedor determinístico e testado diz o que está vigente; a CLI recusa conflito no mesmo `topic`, lista as abertas cujo pai já foi decidido e projeta o `HARNESS.md` e trechos do `ARCH.md` e do `README.md`, com teste de divergência; o log é público e o dado pessoal fica na instância · geral
- Publicação do repo: o histórico com dado pessoal já foi empurrado ao GitHub, então o repo remoto atual é apagado e recriado do zero com o histórico filtrado (`git filter-repo`), depois de um espelho de segurança local; force push no mesmo repo não basta porque o histórico antigo continua alcançável por hash e fork; o filtro, a criação, o push, as proteções do repo e a exclusão do antigo são comandos da pessoa · geral
- O armazenamento do backlog passa a ser dado estruturado (JSONL, um item por linha, na pasta da ferramenta), lido e escrito só pela CLI `redemoinho backlog`; a sessão de IA nunca escreve nele direto, e um freio determinístico recusa a escrita; o `BACKLOG.md` deixa de ser a fonte e vira, no máximo, uma exportação de leitura; a migração dos backlogs de cada repo próprio faz parte da troca · geral
- Vocabulário: `backlog` é a ferramenta (`redemoinho backlog`, a tela, a fila, as sessões, a pasta e os arquivos dela) e `BACKLOG.md` é só o armazenamento das tarefas; falar de backlog é falar da ferramenta, e `pending`/`pendência` saem do código, das pastas, dos nomes de arquivo e dos documentos; o único nome é `backlog` · geral
- Definições dos indicadores do modelo de ameaça: a contagem é só por subtécnica, tomando a técnica como o conjunto delas (técnica sem subtécnica conta como ela mesma); a razão estado/código segue a lista do `docs/tools/threat-model.md` (template `j2` e unit são configuração, comentário não conta); nenhum percentual é publicado enquanto houver técnica pendente de triagem; o levantador lê só a fonte declarativa e nunca executa código; sem gradiente de mitigação: o código levanta a evidência (mitigações do ATT&CK aplicadas e o estado que as sustenta), mas "mitigado" é sempre decisão final do arquiteto, registrada por técnica como estado (decisão `mitigado` ou `risco aceito`, com id e motivo); o que ele não revisou não conta como mitigado · geral
- O ano de um aviso de licença ou copyright exigido por terceiro é dado válido em arquivo versionado; a proibição de data vale para metadado de autoria ou de quando algo foi feito, que é papel do commit · geral
- Três indicadores abrem o `README.md`, depois da introdução e junto das etiquetas de CI: percentual de estado definido (técnicas e subtécnicas aplicáveis detectáveis pelo estado que o repo define), percentual mitigado e razão entre linhas de estado (YAML, JSON e configuração) e linhas de código (sh, py e afins); o número é gerado pela ferramenta determinística, a publicação é a aprovação do arquiteto, e o objetivo é mais estado e menos código · geral
- Enrollment de aparelho é aprovado por outro aparelho (o desktop primário), não pela sessão do portal; o celular monta o CSR PKCS#10 e o desktop, com a chave CA local cifrada por passphrase, emite o certificado X.509; a API só verifica
- O threat model do ambiente em MITRE ATT&CK (Enterprise + Mobile) precede o desenho de API nova
- `apps/` é multicamada: um aplicativo por pasta e a plataforma vira subpasta (`android/`, `linux/`); `apps/` deixa de significar "um APK por pasta"
- O kit recomendado de ferramentas e insumos é contrato do ambiente e mora em `docs/workshop/` (só documentação, sem pasta de topo); inventário, compra, preço pago e garantia ficam em `~/Documents/Biblioteca`
- O repo público `redemoinho` (org `org-exemplo`) carrega o núcleo (brand, apps, workshop, deps, tools genéricas) e `services/`/`hosts/` como template com placeholder; a instância pessoal (só o dado do dono: cofre `secrets.enc.yaml`, valores da casa e dado pessoal; config de tema e de app é pública) vive em `instance/` dentro do checkout, fora do git do público (`.gitignore`), com repo próprio `redemoinho-instancia.git` no NAS; o que é útil mas não é a definição da rede (mídia, jogos e afins) sai para o `redemoinho-extras`
- O histórico público é reescrito com `git filter-repo`: remove as pastas pessoais do histórico público e substitui dado pessoal (domínio, e-mails, IPs da casa, nomes) em mensagens e arquivos, mantendo a jornada (bill, MANIFESTO, AT) e o autor `redemoinho` como mantenedor
- Nomes: `Redemoinho` é o projeto aberto; o nome da empresa e do serviço comercial fica em `~/Documents/Biblioteca` (antes `~/Biblioteca`), não no repo
- Papéis de gente no acesso: `admin` (dono) e `guest` (visitante, credencial única usuário+senha, acesso restrito); o grupo antigo `amigos` vira `guest`
- Papéis de equipamento: `desktop`, `mobile` e `nas`; servidores: `gateway` (VPS) e `nas` (local); ser `guest` em outra rede é responsabilidade do `gateway`
- Perspectivas de uso: `Pessoa atendida` (usa sem entender os detalhes), `Arquiteto` (usa com LLM ou muda na mão; dono das decisões) e `Consultor` (implanta com LLM)
- i18n planejado, não ativo: o texto ao usuário é separado da lógica e chaveado (`strings.xml` no app, catálogo nas demais superfícies), mas só pt-BR é gerado agora; as traduções entram depois, geradas por IA, sem tocar a lógica
- IDs de papel e de equipamento são identificadores em inglês e não traduzem: `admin`, `guest`, `desktop`, `mobile`, `nas`, `gateway`
- Log de script tem formato padrão único (timestamp ISO-8601 UTC + nível + script + mensagem; erro e aviso no stderr, resto no stdout; sem cor fora de TTY); scripts usam um helper compartilhado em vez de `echo` solto
- Modelos por papel: o padrão é `Flash` (implementação); `Opus`/`Pro` só por pedido explícito da pessoa, como manda o `HARNESS.md`; modelos de topo (ex.: Claude Fable) só para arquitetura pontual de segurança, também por pedido; vale igual para Claude Code, OpenCode e Codex, assim mesmo quem não é arquiteto tem um ponto de partida
- Sem travessão (`U+2014`) no texto do repo: frase que usaria travessão é reescrita com vírgula, dois-pontos, parênteses ou ponto; o travessão de `Depende de:` e de célula vazia de tabela vira `nenhum`
- Markdown é pt-BR por padrão; para cada arquivo `.md` existe uma pasta `i18n/` irmã com as traduções (por exemplo, `arquivo.en_US.txt`); i18n planejado, ainda não implementado
- Coisa privada é só dado pessoal (chave, segredo, dado da pessoa); configuração de tema e de app não é privada: config do micro, tema do Sway, tema Android e pacote de ícones vão para o repo público
- Post-quantum cryptography (PQC) é avaliação geral da arquitetura, não implementação imediata: a criptografia atual (ECDSA/ECDH P-256, AES-GCM, X.509 do enrollment, `sops`+`age`) ganha plano de migração pós-quântica (ML-KEM/ML-DSA do NIST), avaliada no threat model e aplicada quando os algoritmos estiverem maduros e suportados
- O que sai para o repo público é decisão do <usuario>, que avisa a sessão; `instance/` é privado e nunca publica por conta própria
- O `crossing` usa dois dongles ESP32-S3, um no Linux com serial para o daemon e um no Mac como HID USB, e o link entre eles é ponto a ponto fora da rede IP; escolhido por segurança
- O SSD do NAS é cifrado inteiro (sistema e protegida no LVM de dentro) quando o NVMe chegar; o destravamento é a senha digitada no console do KVM-over-IP, não uma senha de rede, e o liga-sozinho depois de queda deixa de valer
- O console de boot do NAS é um KVM-over-IP só na tailnet; o painel não traz console (sem VNC e sem WebView): o acesso ao KVM é direto, por enquanto, e nenhuma rota do painel escreve no host
- Mudança no repo público considera o remoto: local e remoto (GitHub/NAS) não divergem; a sessão prepara os dois e o push é do <usuario>
- Remover tem dois sentidos e a sessão pergunta qual antes de agir: parar de usar (sai do uso, o código fica) ou apagar do repositório (sai do git e do histórico)
- Deploy separa artefato de unidade: a camada produz o pacote (APK, tema, imagem, config), o host declara a unidade (destino, dono, modo, ação, verificação) e o runner aplica; todo runner expõe o plano em JSON para o painel
- A chave de deploy é da pessoa (`~/.ssh/id_ed25519`); a sessão não tem chave nem acesso remoto, e o deploy é manual
- Desenvolvimento do Redemoinho usa só branch, nunca worktree: worktree multiplica o custo de merge; sessão paralela é esperada e a fatia isola por caminho
- O desktop Linux é uma IDE no SO, não uma IDE: Sway, Waybar, tray, browser e terminal são a superfície; projetos de SO-como-IDE são referência, não cópia
- Sessão que precisa do acesso da pessoa é arquivo em `backlog/` na raiz do checkout (`backlog/sessao-<slug>.json`, com log e decisões ao lado), gitignorada, com modo 0700, criada sob demanda; `redemoinho backlog` só lista e roda o que estiver dentro dela, e recusa arquivo que não seja do usuário, seja gravável por outros ou tenha symlink; `/tmp` não é usado porque é público (quem invade injetaria uma sessão); o arquivo sai depois da validação
- Só existe uma CLI, `redemoinho`, e ela faz tudo do ambiente em linha de comando (harness, tema, menu, backlog, deploy); não existem as CLIs `workspace` nem `ai-workspace`. O código mora em `tools/redemoinho-cli/`
- O `BACKLOG.md` não é versionado: fica na raiz do checkout, gitignored, como manda o harness; o histórico do que fechou fica no commit da entrega
- Comentário de código em inglês, em código novo e no arquivo tocado; o retrofit dos comentários em pt-BR acontece ao tocar cada arquivo
- Sessão de outro repo mora em `backlog/repos/<nome>/` do núcleo; `Tipo` e `Pilar` seguem obrigatórios no item do backlog
- Correção central de texto: proxy compatível com o LanguageTool em Python, em container com tag exata, depois da configuração do LanguageTool; regra curada na instância (deploy) e palavras dos apps no NAS com backup; apps gravam palavra pela rede com token no cofre; `/v2/check` só na tailnet, gate admin, sem login; sessão de IA não usa a API (sem exceção de rede no sandbox); frases pessoais saem do histórico público com reescrita, executada só pelo dono (detalhe em `docs/tools/text-review.md`)
- Codex é o terceiro agente suportado, ao lado de Claude Code e OpenCode: mesmo `HARNESS.md`, mesma política e diferença só no adaptador da CLI `redemoinho`
- Unificação visual de app de terceiro tenta primeiro o esquema de cor nativo; se não der, um tema nativo; se nenhum dos dois, o limite fica documentado na superfície
- O Firefox não recebe CSS do Redemoinho: usa o tema nativo (Blue) e, na nova aba, o mesmo papel de parede do desktop como wallpaper personalizado; a borda do Sway não é desenhada nele
- Configuração é versionada em git e o backup é só de dado: config alterada direto no servidor é drift e volta para o repo por export, nunca fica só no host
- Dado da máquina usado por script de administração (UUID de disco, usuário, caminho, IP) fica fora do público, na instância; o script lê o valor de lá
- Os repos próprios do <usuario> moram em `instance/repos/` (minúsculo), fora do git da instância; só repo próprio entra, por causa de prompt injection (código de terceiro fica de fora)
- Repo que não é da instância (de terceiro, ou que o <usuario> não migrou) fica em `/mnt/Data/Codes`, só leitura para o agente, fora do `instance/` e fora das pastas XDG da home; em `~/Repos` fica só o checkout `redemoinho`
- Scripts do <usuario> moram em `instance/scripts/` (minúsculo), junto dos repos
- `~/Biblioteca` passa a viver em `~/Documents/Biblioteca` e `~/Biblioteca` não existe como caminho; a pasta XDG continua `~/Documents` (o nome do sistema, sem tradução); o que cada pasta XDG pode receber e como ela conversa com o Redemoinho fica por decidir
- `redemoinho deploy <host>` (`nas`, `vps`, `desktop`) é o ponto único de deploy do ambiente: casca na CLI `redemoinho` sobre Ansible (`ansible-core`, pacote oficial), com os playbooks no `ansible/` público e o inventário e os `host_vars` na instância; substitui o `deploy_kit` próprio
- Acesso do deploy: ssh-agent com ControlMaster (a passphrase da chave uma vez por sessão) e o sudo pedido uma vez por deploy, só em memória (`become` com pergunta); sem `NOPASSWD` no NAS nem na VPS
- O código chega às máquinas por git: o deploy faz o push da instância e o `pull --ff-only` sozinho; deploy é o que está commitado, com rollback por revisão; sem rsync do checkout
- O desktop é a única máquina que clona repo; VPS e NAS recebem os artefatos do deploy (`vps_sync`), e o `checkout` não roda em servidor · geral
- Os scripts de deploy atuais (`hosts/nas/deploy.py`, `hosts/vps/scripts/deploy.sh`, `deploy_runner.py` e `tools/deploy-kit/`) saem do uso quando o `redemoinho deploy` provar nos três hosts; só então uma fatia própria os apaga do repo
- Estrutura fixa por camada, imposta pelo freio `LayerShape`: a raiz de `apps/`, `brand/`, `hosts/`, `services/` e `tools/` só tem pastas de assunto (arquivo solto reprova, salvo allowlist com motivo); `hosts/` só tem `desktop`, `nas` e `vps`; `apps/<app>/` com a plataforma em `android/` ou `linux/`; código e teste compartilhados entre apps em `apps/shared/`; um stack por pasta em `services/` e uma ferramenta por pasta em `tools/`, cada uma com os próprios `tests/`; o `deploy_kit` legado vira `tools/deploy-kit/` (o Ansible o substitui)
- Taxonomia alvo de 7 pastas de topo: `ansible/`, `apps/`, `brand/`, `docs/`, `dotfiles/`, `tests/` e `tools/` (mais os arquivos de raiz, `.github/` e `frameworks/`, esta última não versionada: guarda os dados brutos de frameworks baixados por pacote declarado em `deps/`, uma pasta por fonte, ex.: `frameworks/mitre-attack/v20.1/`); pasta nova entra só por decisão aqui. `hosts/` e `services/` são legado em dissolução: o que for config de máquina ou stack vira role genérico em `ansible/` e o dado real vai para a `instance/`; `deps/` passa a fazer parte da automação
- A proteção está na chave, não no código (Kerckhoffs): a definição da rede é pública inclusive o código administrativo, e a segurança depende só do que o dono sabe ou tem; coação física fora do modelo de ameaça; o dono assume o risco da exposição
- CLI `redemoinho`: nomes de comando, subcomando e flag em inglês; todo texto exibido (ajuda, mensagens, erros) em pt-BR pelo i18n; o comando de sessões e tarefas se chama `redemoinho backlog`; o retrofit dos textos ainda fixos no código é item de backlog
- O opt-in de um role é a instância listá-lo em `redemoinho_features` (ou preencher a variável própria); tag só estreita; `never` fica só nas ações que podem tirar o acesso à máquina (bootstrap, tailnet, ssh_lock da VPS)
- Princípio: o repositório é o estado da rede residencial inteira (máquinas, hardware, regras, lógica, travas de segurança, configuração de SO, ferramentas, apps, regras de IA, configuração e firmware dos aparelhos da rede, sem tratar marca, e identidade visual) e a máquina é só o recipiente (o Ansible aplica; a CLI `redemoinho` gerencia). Tudo que define o estado é público, inclusive código administrativo com `sudo`/root; não entra no público só o dado do dono (dado pessoal, chave, senha e segredo, e os valores da casa: IP, usuário, UUID de disco, domínio, impressora), que fica na instância (`instance/values.yaml` e o cofre `instance/dotfiles/secrets.enc.yaml`). `sudo` é esperado: a regra é a pessoa saber quando executar; a sessão de IA nunca executa sudo/root nem acessa a máquina solta, e cada ação com efeito mostra o que muda, o risco e a volta antes de aplicar; ninguém é obrigado a nada
- Cadeia de custódia: `MANIFESTO.md` (do dono; ninguém edita) → `ARCH.md` (decisões do arquiteto; nunca se contradiz) → README, harness e docs → código e testes; se o repo diverge, o `ARCH.md` definiu errado e é ele que se altera primeiro. O dono usa a tecnologia a partir da pasta `redemoinho`, tudo integrado e sabido: ele precisa saber onde estão os dados dele, onde está o login e o que precisa fazer (seção Onde fica cada coisa)
- `redemoinho 3d <arquivo.glb>`: exceção declarada a "a CLI não sobe servidor nem abre janela"; sobe um servidor HTTP só em `127.0.0.1`, somente leitura, que serve o visualizador (`tools/model3d/viewer/`, three.js vendorizado), os tokens da marca e o único GLB nomeado, e abre o navegador padrão; para quando a pessoa interrompe. A IA gera o objeto em build123d e o exporta em GLB; build123d é dependência `pip` declarada em `deps/cad.txt` e instalada em ambiente isolado (a regra de só pacote oficial vale para pacman e AUR, não para pip)
- `redemoinho backlog` é a tela única da pessoa e o comando de toda sessão: repos próprios, depois o menu do repo (Sessões e Tarefas, sempre o início, mesmo com uma sessão só), depois a sessão ou a tarefa. Existe porque coisa importante se perde em texto longo de IA (`MANIFESTO.md`, item 7): pedido segue em texto aberto, decisão, comando e diff vão para a fila
- O contrato entre sessão e pessoa é agnóstico à ferramenta de sessão: só arquivo (`backlog/*.json`, log, decisões, `BACKLOG.md`) e CLI (`--check`, `--wait` com código de saída); nada de mecanismo de uma ferramenta no contrato, e como cada uma arma a espera fica numa seção à parte das regras
- Espaços: o núcleo e cada repo próprio em `instance/repos/<nome>/` (pasta real, da pessoa, checkout git); repo de terceiro não entra. O backlog é o `BACKLOG.md` de cada repo; a sessão de outro repo mora em `backlog/repos/<nome>/` do núcleo (0700), nunca dentro do outro repo. Abrir o espaço do multiplexador é ponto de extensão, não dependência
- Coordenação entre sessões: o `BACKLOG.md` só muda pela CLI, sob flock e releitura, com id pelo código e reserva `Sessão:` por item; o log de eventos fica na pasta de sessões do repo
- Descartar uma sessão é da pessoa (tela ou `discard`, com a palavra digitada no terminal dela): sai o JSON e as saídas, ficam log e decisões, e o `--wait` de quem esperava sai com `40`. Sessão parada é medida na hora (sem data gravada) e só sugerida para descarte, nunca apagada sozinha; a sessão de IA limpa só os próprios arquivos
- Ponto único de entrada da rede é o Caddy do NAS; a alternativa (quando o NAS não atende) cai na VPS; o desktop não roda Caddy · geral
