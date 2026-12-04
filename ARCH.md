# ARCH.md

Contrato de desenho do Redemoinho: o princípio, as camadas, a direção das dependências, o dono de
cada efeito e as decisões do arquiteto. O detalhe de cada camada (responsabilidade, proibido, donos
e caminhos) mora na ficha `docs/<camada>/ARCH.md`; este arquivo é o denominador comum. Onde código
e documentação discordarem, a cadeia de custódia do Princípio diz o que fazer.

Quem usa o Redemoinho aparece em três papéis (decisão de 2026-12-01): **Usuário** (usa sem entender
os detalhes; é a pessoa atendida), **Arquiteto** (usa com IA ou muda à mão; é o dono das decisões) e
**Consultor** (implanta com IA para outra pessoa). Este arquivo é o contrato do arquiteto, e a sessão
trata o arquiteto como leigo por padrão: linguagem simples, e termo técnico com explicação ou com
link para o [glossário](docs/glossario.md). O que o arquiteto pede é encaixado aqui antes de virar
código; se o pedido conflitar com uma seção deste documento, a sessão **para e avisa** antes de
executar, apontando a seção e a decisão em conflito. Conflito não se resolve em silêncio.

## Princípio

A regra mais importante do repositório. O resto deste arquivo deriva dela.

1. **O repositório é o estado da rede.** Ele descreve a rede residencial inteira: máquinas,
   hardware, regras, lógica, travas de segurança, configuração de sistema operacional, ferramentas,
   apps, regras de IA, firmware do que nós construímos e identidade visual. A máquina é só o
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
| a definição da rede (máquinas, regras, apps, tema, firmware, regras de IA) | este repositório, público; o checkout fica em `~/Repos/redemoinho` | a sessão propõe, a pessoa decide e publica |
| valores da casa (IP, usuário, domínio, UUID de disco, impressora) | `instance/values.yaml`, privado | a pessoa, com `redemoinho set` e `redemoinho unset` |
| senhas, chaves e tokens das máquinas | cofre cifrado `instance/dotfiles/secrets.enc.yaml` ([sops + age](docs/glossario.md)); a chave que abre o cofre fica em `~/.config/sops/age/keys.txt`, fora do repo | a pessoa; `tools/secrets/` grava cifrado |
| login dos serviços web da casa | Authelia, na VPS (`auth.<domínio>`); a configuração está em `hosts/vps/host/authelia/` e os usuários e senhas ficam no cofre | a pessoa |
| senhas pessoais (sites e contas) | Vaultwarden no NAS (compatível com o Bitwarden), em `vault.<domínio>`, só pela [tailnet](docs/glossario.md), com senha mestra e TOTP; nada disso fica no repo | a pessoa |
| chave de acesso às máquinas (ssh) | `~/.ssh/id_ed25519`, da pessoa; a sessão de IA não tem chave nem acesso remoto | a pessoa |
| o que a pessoa precisa fazer | pendência em `pending/pendencia-<sessao>.json` na raiz do checkout (gitignorada, criada sob demanda; `redemoinho pending` abre); antes de aplicar numa máquina, `redemoinho deploy <host> --check` mostra o que muda | a pessoa roda; a sessão escreve a pendência |
| trabalho em aberto | `BACKLOG.md` na raiz do checkout, local e fora do git | a sessão principal |
| repos e scripts próprios da pessoa | `instance/repos/` e `instance/scripts/`; repo de terceiro fica em `/mnt/Data/Codes`, só leitura para a IA | a pessoa |
| o que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins) | repo `redemoinho-extras`, com o clone em `extras/` (fora do git do público); até a migração, os clones antigos `media/` e `games/` e o Lauda na instância | a pessoa decide a migração |
| documentos pessoais (compras, garantias, notas) | `~/Documentos`, fora do repo | a pessoa |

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
| Dependências | `deps/` | arquivos por ecossistema (`arch.txt`, `dev.txt`, `python.txt`, `android.txt`, `secrets.txt`) para testes/CI, Python, APK e cofre | pacote de AUR ou de derivado |
| Automação | `Makefile`, `tests/`, `.github/workflows/`, `.githooks/` | rodar as suítes, a validação de camadas e a CI headless | o código ou a sessão elevar privilégio por conta própria (quem aplica é a pessoa); guardar segredo |
| Oficina | `docs/workshop/` (só documentação, sem pasta de topo): [`docs/workshop/ARCH.md`](docs/workshop/ARCH.md) | kit recomendado por atividade: especificação mínima, motivo e o que evitar | guardar inventário, preço pago ou dado do usuário |
| Documentos | `MANIFESTO.md`, `README.md`, `SECURITY.md`, `ARCH.md` | a visão do dono (o `MANIFESTO.md`, que só ele edita), contrato do repo, segurança e desenho | virar histórico ou diário |

Cada camada de código tem a ficha própria citada na tabela; `deps/` é um conjunto de arquivos por
ecossistema e a automação e os documentos vivem na raiz. `hosts/` e `services/` são legado em
dissolução (decisão de 2026-12-02): o que for config de máquina ou stack vira role genérico em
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
- O menu de aplicativos do Sway é o **nwg-menu** (decisão do arquiteto, 30/11/2026): componente em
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
  Config de tema e de app não é dado pessoal e mora no público (decisão de 2026-12-01).
- Playbooks e lógica de provedor de nuvem (cloud-init, bootstrap da VPS) são definição e ficam no
  público: os playbooks no `ansible/`; o inventário e os `host_vars` ficam na instância. Só o nome
  do provedor, o domínio, o IP e a credencial são valores da instância (decisão de 2026-12-03).
- Ainda estão na instância, à espera de migração: os playbooks por host e o cloud-init da VPS, que
  hoje trazem valor real escrito (vão para o público separando os valores, item do backlog); o
  Lauda, que vai para o `redemoinho-extras` quando o dono quiser; e o `visualizer` (decisão de
  2026-12-01, que só a pessoa pode rever). Até lá, ficam onde estão.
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

- Código em inglês: pastas, arquivos, identificadores. Texto para gente, comentário e docs em pt-BR.
- i18n planejado, não ativo: o texto ao usuário é separado da lógica e chaveado (`strings.xml` no
  app Android, catálogo (JSON ou gettext) nas demais superfícies), mas só pt-BR é gerado agora.
  Tradução entra depois, gerada por IA, sem tocar a lógica; até lá, nenhuma superfície lê outro
  locale que não pt-BR. Exceção: a CLI `redemoinho` é inteira em inglês (ver abaixo).
- A CLI `redemoinho` é inteira em inglês: nomes de comando e subcomando, ajuda, mensagens e erros.
  Traduzir subcomandos fica para uma revisão futura; até lá não há tradução da CLI. A tela de
  pendências (`redemoinho pending`) é interface para a pessoa e segue o padrão do repo, em pt-BR,
  assim como o conteúdo que a sessão escreve para ela (resumos e decisões).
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
- `## Outros` guarda o que não é do repo e fica fora do despacho.
- `Categoria` continua sendo o freio do harness (`Segurança`, `HARNESS.md`, `Arquitetura`); não
  é seção nem ordem.
- O parser do `tools/redemoinho-cli` agrupa pelo `###` da seção (hoje, a prioridade), com fallback
  para `Categoria`.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| `ARCH.md` derivado do código em 2026-11-30 | o repo não tinha `ARCH.md`; a sessão revisou os fatos contra o código, mas as decisões de desenho ainda não passaram pelo arquiteto | aval da pessoa nas seções Camadas e Dono único; o que ela mudar vale sobre o texto atual |
| 7 arquivos-fonte acima de 600 linhas (lista congelada em `tests/test_architecture.py`) | já passavam do limite quando o freio de tamanho nasceu; quebrar todos de uma vez seria fatia grande demais | quebrar em módulos ao tocar cada arquivo; a lista só encolhe, nunca cresce; o freio é `tests/test_architecture.py` |
| o que cada pasta XDG da home (`~/Documentos` e as demais) pode receber, e como conversa com o Redemoinho, não está decidido | pendência declarada na decisão de 2026-12-02 sobre `~/Documentos` | a pessoa decide; até lá a sessão não grava nada na home |
| os tipos de entidade da rede (desktop, servidor, roteador, modem, KVM, celular) e os nomes deles não estão decididos, e roteador, modem e KVM ainda não têm definição no repo | tipos e nomes são decisão do dono, em aberto na fila do [`docs/DECISIONS.md`](docs/DECISIONS.md) (item A); até lá o role `nas` não é renomeado e nenhum nome é inventado | o dono decide tipos e nomes; depois, uma definição Ansible simples por tipo, só com as configurações a fazer (fixar IP, DNS do AdGuard e afins), sem tratar marca de modem ou roteador; o KVM é do dono |
| lint de estilo (`ruff`, `shellcheck`, `mypy`) cobre o código novo, mas o legado ainda vive de exceção em `ruff.toml`, `.shellcheckrc` e `MYPY_TARGETS` | o repo entrou no freio com centenas de arquivos antigos; reformar tudo de uma vez seria uma fatia grande e misturaria estilo com mudança de comportamento | retrofit por arquivo ou pasta ao tocar cada um; cada exceção só encolhe, `E501` e o `mypy` entram quando o módulo for reformatado ou tipado, e a linha sai quando a lista zerar |

## Manutenção

- Mudou camada, dono, evento ou dívida, o `ARCH.md` da raiz muda no mesmo commit do código; mudou o
  detalhe de uma camada, muda o `ARCH.md` daquela pasta.
- A migração que fecha uma dívida tira a linha daqui e a do freio no mesmo commit.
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

Uma linha por decisão: `- <regra> · <AAAA-MM-DD> · <escopo>`; escopo `geral` ou o nome do repo.
`geral` é ambiente: a cópia canônica é o `HARNESS.md` instalado e este arquivo guarda a leitura; o que
está só aqui vale para o Redemoinho até ser promovido ao harness pela pessoa (a sessão entrega o
comando/patch, nunca escreve na cópia instalada). Decisão nova entra aqui na hora em que a pessoa
responde, antes do próximo passo.

- A pendência é dado, não script: a sessão gera um JSON (`pending/pendencia-<sessao>.json`) com textos e dependências, e a lógica (validação estrita, travas, log, respostas, execução) fica no código da tela (`src/pending_core.py`); a tela nunca roda script e o template `pendencia.py` foi aposentado · 2026-12-03 · geral
- A sessão nunca usa root, nem para ler log: o log do Caddy do NAS já é `root:nas 0640` e o usuário `nas` lê sem root · 2026-12-03 · geral (substitui a exceção de 2026-11-29 que deixava a sessão ler o log do Caddy do NAS com root)
- Um repo de extras só: `redemoinho-extras` guarda o que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins), no lugar de um repo por assunto; o clone de trabalho fica em `extras/`, repo aninhado fora do git do público (não é submodule). O Lauda vai para ele quando o dono quiser. Mover o conteúdo atual de `media/`, `games/` e do Lauda mexe em histórico, é irreversível e depende do dono (item do backlog) · 2026-12-03 · redemoinho (substitui a de 2026-12-01 sobre o nome `redemoinho-media` e o `redemoinho-games`, a de 2026-12-02 sobre os repos por assunto como templates e a de 2026-12-02 sobre o Lauda só na instância)
- Lógica de provedor de nuvem (cloud-init, bootstrap da VPS) e os playbooks por host são definição e ficam públicos: os playbooks no `ansible/`, o inventário e os `host_vars` na instância; só o nome do provedor, o domínio, o IP e a credencial são valores da instância · 2026-12-03 · redemoinho (substitui a parte de 2026-12-02 sobre os playbooks por host na instância)
- O `MANIFESTO.md` é commitado pelo dono, sozinho; o repo o cita só em texto, sem link, e a sessão não mexe na allowlist de markdown por causa dele · 2026-12-03 · redemoinho
- Roteador, modem e KVM: uma definição Ansible simples por tipo de aparelho, só com as configurações a fazer (fixar IP, DNS do AdGuard e afins), sem tratar marca de modem ou roteador; o KVM é do dono. Os tipos de entidade e os nomes deles são decisão do dono (fila do `docs/DECISIONS.md`); até lá nada é renomeado · 2026-12-03 · redemoinho (ajusta a de 2026-11-30 em que o roteador entrava quando estivesse no escopo)
- Nunca encher o `/tmp`: venv, download, render, build e qualquer saída pesada vão para o disco de dados, com a pasta dita no despacho; o scratchpad só leva arquivo pequeno, e quem cria apaga ao terminar · 2026-11-29 · geral
- Tom objetivo e simples, para leigo, em documentação, comentários e texto de UI: termo técnico com explicação ou link para o glossário (`docs/glossario.md`), sem metáfora, slogan ou texto de marketing; a frase oficial do projeto ("Uma rede inteira em uma pasta.") é a exceção · 2026-12-03 · geral (substitui a de 2026-11-30 sobre tom objetivo e técnico)
- Acima de 200k de contexto (sessão principal ou subagente) parar e entregar ao arquiteto para limpar a sessão; o mínimo fica na sessão principal. "Ignore limites de contexto" manda ir ao máximo definido · 2026-11-30 · geral
- Pacote de repositório oficial é o padrão; AUR só quando não houver alternativa oficial, com o motivo registrado no item · 2026-11-30 · redemoinho
- A home não tem pasta primária; `~/Repos` guarda só o checkout `~/Repos/redemoinho`, e `~/Apps` e `~/Documentos` ficam na raiz; `~/Codes`, `~/Codes/home` e `~/Scripts` não existem; o backlog pessoal foi absorvido no backlog local do Redemoinho · 2026-11-30 · geral (ajustada em 2026-12-03 pelas decisões de 2026-12-02 sobre repos, scripts e `~/Documentos`)
- Decisão do ambiente mora neste `ARCH.md`, não num arquivo solto na home; fora do repo só fica atalho (ponteiro de `$HOME`, hook de harness) · 2026-11-30 · redemoinho
- Código separado ao máximo em módulos e arquivos, uma responsabilidade por arquivo, para que fatias paralelas em branch não disputem o mesmo arquivo · 2026-11-30 · redemoinho
- A licença é MIT para o código e CC BY 4.0 para o conteúdo · 2026-11-30 · redemoinho
- O Sway usa 5 workspaces por monitor; terminal/pasta à esquerda, Firefox/Thunderbird/VM à direita; app sem regra cai na workspace 1 do monitor focado · 2026-11-30 · redemoinho
- O Moonlight troca para o VT do gamescope manualmente (Ctrl+Alt+F2) · 2026-11-30 · redemoinho
- Compra de hardware e failover (roteador, 4G, caixa do S24) mora em `~/Documentos` (antes `~/Biblioteca`), não no backlog · 2026-11-30 · geral
- Coisas visuais são testadas no guest Arch+Sway, headless; o desktop da pessoa não é ambiente de teste · 2026-11-30 · geral
- Toda VM de teste nasce com pasta shared, copy/paste, aceleração GPU e guest tools (`spice-vdagent`/`qemu-guest-agent`); não se configura isso por VM · 2026-11-30 · redemoinho
- O que não é do repo (música, consultoria, S24, perfis, migração do desktop, hardware do NAS) mora em `## Outros` no backlog; a sessão não despacha de lá · 2026-11-30 · redemoinho
- Tema: uma fonte em `brand/tokens.json` e um gerador; superfície visual só consome artefato gerado, e app que o repo instala precisa ser GTK3/GTK4, Qt via `qt6ct` ou terminal (app instalado à mão pela pessoa fica fora) · 2026-11-30 · redemoinho
- Backlog por prioridade: `## Refinadas` dividida em `### P0` a `### P3`, item `####` na ordem de ataque; `## A refinar` com o campo `Prioridade` em cada item; `## Outros` fora do despacho; `Categoria` continua sendo o freio · 2026-12-03 · redemoinho (substitui a de 2026-11-30 sobre backlog por área)
- O `README.md` e o `ARCH.md` da raiz são divididos em pedaços menores por parte do repo: a raiz vira índice/contrato enxuto e o detalhe de cada camada mora na doc da própria pasta · 2026-11-30 · redemoinho
- Redemoinho só suporta tema escuro no desktop, portal, apps e visualizador: o gerador não emite variante clara (`gtk-light.css`, `RedemoinhoLight.colors`, modo `light`) e essas superfícies não aplicam claro; o Lauda é a única exceção e mantém tema claro próprio · 2026-11-30 · redemoinho
- Design: a identidade é azul claro e azul escuro; vermelho e demais cores de estado (verde, âmbar) são permitidos com suavidade, sempre dessaturados (dull), sem extremo de brilho nem branco puro, e nunca como decoração. O design system é definido por completo no repo (tokens, regras, aplicação por superfície); a IA decide onde cada coisa fica e o arquiteto só customiza depois · 2026-12-03 · redemoinho (substitui a decisão de 2026-11-30 sobre erro em azul claro)
- Tema tratado como sistema único de geometria + tipografia em `tokens.json` (botão, aba, diálogo, input, espaçamento, fonte), gerado para todas as superfícies e validado na VM Arch + Waydroid + Chromium, numa rodada só, não item a item por widget · 2026-11-30 · redemoinho
- Interface unificada Linux/Android com componente maduro antes de Python próprio (rofi, yazi, nwg-menu, wofi); gerador de tema declarativo e enxuto, não script grande feito à mão · 2026-11-30 · redemoinho
- A máquina Oracle (`hosts/oracle/`, infra-01) foi aposentada e sai do repo: a VPS pública é a única VPS e o LanguageTool é stack do `services/` · 2026-11-30 · redemoinho
- A configuração de tudo que é Redemoinho é centralizada neste repo: desktop (`dotfiles/`), NAS (`hosts/nas/`), VPS (`hosts/vps/`), serviços (`services/`) e celular (`brand/android/kvaesitso/`); roteador entra quando estiver no escopo · 2026-11-30 · redemoinho (ajustada em 2026-12-03: roteador, modem e KVM ganham definição Ansible simples por tipo, depois que o dono decidir os tipos)
- As superfícies de tema no desktop são GTK3/GTK4 e Qt; Plasma/KDE fica fora, nada de `plasma-integration`; o Qt usa `qt6ct` e os apps KF6 leem o esquema `Redemoinho.colors` do `kdeglobals` (`General` e `UiSettings`), sem integração de KDE · 2026-11-30 · redemoinho
- O Qt herda a paleta do `brand/tokens.json` por dois artefatos gerados, sem `qgtk3`: `qt6ct/redemoinho.conf` (QPalette completa, carregada por `QT_QPA_PLATFORMTHEME=qt6ct`) para apps Qt genéricos e `kde/Redemoinho.colors` + `kdeglobals [UiSettings]` para os apps KF6; o `gtk-theme-name` não chega ao `qgtk3` no Sway e um tema GTK nomeado só com o CSS de override quebra os apps GTK · 2026-11-30 · redemoinho
- O Authelia é o login padrão do catálogo: serviço sem `login` usa `forward_auth`; exceção (`oidc`/`app`/`none`) é explícita e leva o motivo no `note`; app interno atrás do Caddy usa credencial interna gerada · 2026-12-01 · redemoinho
- O `painel` é o app único da suíte Android: substitui `apps` e `alertas`; `lauda` segue APK próprio e o `visualizer` saiu para a instância · 2026-12-01 · redemoinho
- O painel só fala com a API do painel, na VPS atrás da tailnet; a API agrega Beszel, portal e ntfy e persiste o histórico de alertas · 2026-12-01 · redemoinho
- Enrollment de aparelho é aprovado por outro aparelho (o desktop primário), não pela sessão do portal; o celular monta o CSR PKCS#10 e o desktop, com a chave CA local cifrada por passphrase, emite o certificado X.509; a API só verifica · 2026-12-01 · redemoinho
- O threat model do ambiente em MITRE ATT&CK (Enterprise + Mobile) precede o desenho de API nova · 2026-12-01 · redemoinho
- `apps/` é multicamada: um aplicativo por pasta e a plataforma vira subpasta (`android/`, `linux/`); `apps/` deixa de significar "um APK por pasta" · 2026-12-01 · redemoinho
- O kit recomendado de ferramentas e insumos é contrato do ambiente e mora em `docs/workshop/` (só documentação, sem pasta de topo); inventário, compra, preço pago e garantia ficam em `~/Documentos` · 2026-12-01 · redemoinho (ajustada em 2026-12-03)
- O repo público `redemoinho` (org `org-exemplo`) carrega o núcleo (brand, apps, workshop, deps, tools genéricas) e `services/`/`hosts/` como template com placeholder; a instância pessoal (só o dado do dono: cofre `secrets.enc.yaml`, valores da casa e dado pessoal; config de tema e de app é pública, decisão de 2026-12-01) vive em `instance/` dentro do checkout, fora do git do público (`.gitignore`), com repo próprio `redemoinho-instancia.git` no NAS; o que é útil mas não é a definição da rede (mídia, jogos e afins) sai para o `redemoinho-extras` · 2026-12-01 · redemoinho (ajustada em 2026-12-03: a instância não guarda dotfiles; mídia e jogos vão para um repo de extras só)
- O histórico público é reescrito com `git filter-repo`: remove as pastas pessoais do histórico público e substitui dado pessoal (domínio, e-mails, IPs da casa, nomes) em mensagens e arquivos, mantendo a jornada (bill, MANIFESTO, AT) e o autor `redemoinho` como mantenedor · 2026-12-01 · redemoinho
- Nomes: `Redemoinho` é o projeto aberto; o nome da empresa e do serviço comercial fica em `~/Documentos` (antes `~/Biblioteca`), não no repo · 2026-12-01 · geral
- Papéis de gente no acesso: `admin` (dono) e `guest` (visitante, credencial única usuário+senha, acesso restrito); o grupo antigo `amigos` vira `guest` · 2026-12-01 · redemoinho
- Papéis de equipamento: `desktop`, `mobile` e `nas`; servidores: `gateway` (VPS) e `nas` (local); ser `guest` em outra rede é responsabilidade do `gateway` · 2026-12-01 · redemoinho
- Perspectivas de uso: `Usuário` (usa sem entender; a pessoa atendida), `Arquiteto` (usa com LLM ou muda na mão; dono das decisões) e `Consultor` (implanta com LLM) · 2026-12-01 · redemoinho
- i18n planejado, não ativo: o texto ao usuário é separado da lógica e chaveado (`strings.xml` no app, catálogo nas demais superfícies), mas só pt-BR é gerado agora; as traduções entram depois, geradas por IA, sem tocar a lógica · 2026-12-01 · redemoinho
- IDs de papel e de equipamento são identificadores em inglês e não traduzem: `admin`, `guest`, `desktop`, `mobile`, `nas`, `gateway` · 2026-12-01 · redemoinho
- Log de script tem formato padrão único (timestamp ISO-8601 UTC + nível + script + mensagem; erro e aviso no stderr, resto no stdout; sem cor fora de TTY); scripts usam um helper compartilhado em vez de `echo` solto · 2026-12-01 · redemoinho
- Modelos por papel: o padrão é `Flash` (implementação); `Opus`/`Pro` só por pedido explícito da pessoa, como manda o `HARNESS.md`; modelos de topo (ex.: Claude Fable) só para arquitetura pontual de segurança, também por pedido; vale igual para Claude Code, OpenCode e Codex, assim mesmo quem não é arquiteto tem um ponto de partida · 2026-12-03 · geral (substitui a de 2026-12-01 sobre modelos)
- Sem travessão (`U+2014`) no texto do repo: frase que usaria travessão é reescrita com vírgula, dois-pontos, parênteses ou ponto; o travessão de `Depende de:` e de célula vazia de tabela vira `nenhum` · 2026-12-01 · redemoinho
- Markdown é pt-BR por padrão; para cada arquivo `.md` existe uma pasta `i18n/` irmã com as traduções (por exemplo, `arquivo.en_US.txt`); i18n planejado, ainda não implementado · 2026-12-01 · redemoinho
- Coisa privada é só dado pessoal (chave, segredo, dado da pessoa); configuração de tema e de app não é privada: config do micro, tema do Sway, tema Android e pacote de ícones vão para o repo público · 2026-12-01 · redemoinho
- Post-quantum cryptography (PQC) é avaliação geral da arquitetura, não implementação imediata: a criptografia atual (ECDSA/ECDH P-256, AES-GCM, X.509 do enrollment, `sops`+`age`) ganha plano de migração pós-quântica (ML-KEM/ML-DSA do NIST), avaliada no threat model e aplicada quando os algoritmos estiverem maduros e suportados · 2026-12-01 · redemoinho
- O que sai para o repo público é decisão do <usuario>, que avisa a sessão; `instance/` é privado e nunca publica por conta própria · 2026-12-01 · redemoinho
- O `crossing` usa dois dongles ESP32-S3, um no Linux com serial para o daemon e um no Mac como HID USB, e o link entre eles é ponto a ponto fora da rede IP; escolhido por segurança · 2026-12-01 · redemoinho
- O SSD do NAS é cifrado inteiro (sistema e protegida no LVM de dentro) quando o NVMe chegar; o destravamento é a senha digitada no console do KVM-over-IP, não uma senha de rede, e o liga-sozinho depois de queda deixa de valer · 2026-12-02 · redemoinho
- O console de boot do NAS é um KVM-over-IP só na tailnet; o painel embute o console atrás do mTLS de aparelho, do enrollment, do 2FA e da biometria, sem clipboard, e nenhuma rota do painel escreve no host · 2026-12-02 · redemoinho
- Mudança no repo público considera o remoto: local e remoto (GitHub/NAS) não divergem; a sessão prepara os dois e o push é do <usuario> · 2026-12-02 · redemoinho
- Remover tem dois sentidos e a sessão pergunta qual antes de agir: parar de usar (sai do uso, o código fica) ou apagar do repositório (sai do git e do histórico) · 2026-12-02 · redemoinho
- Deploy separa artefato de unidade: a camada produz o pacote (APK, tema, imagem, config), o host declara a unidade (destino, dono, modo, ação, verificação) e o runner aplica; todo runner expõe o plano em JSON para o painel · 2026-12-02 · redemoinho
- A chave de deploy é da pessoa (`~/.ssh/id_ed25519`); a sessão não tem chave nem acesso remoto, e o deploy é manual · 2026-12-02 · redemoinho
- Desenvolvimento do Redemoinho usa só branch, nunca worktree: worktree multiplica o custo de merge; sessão paralela é esperada e a fatia isola por caminho · 2026-12-02 · redemoinho
- O desktop Linux é uma IDE no SO, não uma IDE: Sway, Waybar, tray, browser e terminal são a superfície; projetos de SO-como-IDE são referência, não cópia · 2026-12-02 · redemoinho
- Pendência que precisa do acesso da pessoa é arquivo em `pending/` na raiz do checkout (`pending/pendencia-<sessao>.json`, com log e decisões ao lado), gitignorada, com modo 0700, criada sob demanda; `redemoinho pending` só lista e roda o que estiver dentro dela, e recusa arquivo que não seja do usuário, seja gravável por outros ou tenha symlink; `/tmp` não é usado porque é público (quem invade injetaria uma pendência); o arquivo sai depois da validação · 2026-12-03 · geral (substitui a decisão de 2026-12-02 sobre `/tmp`)
- Só existe uma CLI, `redemoinho`, e ela faz tudo do ambiente em linha de comando (harness, tema, menu, backlog, deploy); não existem as CLIs `workspace` nem `ai-workspace`. O código mora em `tools/redemoinho-cli/` · 2026-12-02 · redemoinho
- O `BACKLOG.md` não é versionado: fica na raiz do checkout, gitignored, como manda o harness; o histórico do que fechou fica no commit da entrega · 2026-12-02 · redemoinho
- Codex é o terceiro agente suportado, ao lado de Claude Code e OpenCode: mesmo `HARNESS.md`, mesma política e diferença só no adaptador da CLI `redemoinho` · 2026-12-02 · geral
- Unificação visual de app de terceiro tenta primeiro o esquema de cor nativo; se não der, um tema nativo; se nenhum dos dois, o limite fica documentado na superfície · 2026-12-02 · redemoinho
- O Firefox não recebe CSS do Redemoinho: usa o tema nativo (Blue) e, na nova aba, o mesmo papel de parede do desktop como wallpaper personalizado; a borda do Sway não é desenhada nele · 2026-12-02 · redemoinho
- Configuração é versionada em git e o backup é só de dado: config alterada direto no servidor é drift e volta para o repo por export, nunca fica só no host · 2026-12-02 · geral
- Dado da máquina usado por script de administração (UUID de disco, usuário, caminho, IP) fica fora do público, na instância; o script lê o valor de lá · 2026-12-02 · redemoinho (ajustada em 2026-12-03: o script com `sudo` é público pelo Princípio)
- Os repos próprios do <usuario> moram em `instance/repos/` (minúsculo), fora do git da instância; só repo próprio entra, por causa de prompt injection (código de terceiro fica de fora); substitui o `~/Repos` da decisão de 2026-11-30 · 2026-12-02 · geral
- Repo que não é da instância (de terceiro, ou que o <usuario> não migrou) fica em `/mnt/Data/Codes`, só leitura para o agente, fora do `instance/` e fora das pastas XDG da home; em `~/Repos` fica só o checkout `redemoinho` · 2026-12-02 · geral
- Scripts do <usuario> moram em `instance/scripts/` (minúsculo), junto dos repos; substitui o `~/Scripts` da decisão de 2026-11-30 · 2026-12-02 · geral
- `~/Biblioteca` passa a ser `~/Documentos`; o que cada pasta XDG pode receber e como ela conversa com o Redemoinho fica por decidir · 2026-12-02 · geral
- `redemoinho deploy <host>` (`nas`, `vps`, `desktop`) é o ponto único de deploy do ambiente: casca na CLI `redemoinho` sobre Ansible (`ansible-core`, pacote oficial), com os playbooks no `ansible/` público e o inventário e os `host_vars` na instância; substitui o `deploy_kit` próprio · 2026-12-02 · redemoinho (ajustada em 2026-12-03: sai a regra de root de máquina na instância, e os playbooks por host passam a ser públicos)
- Acesso do deploy: ssh-agent com ControlMaster (a passphrase da chave uma vez por sessão) e o sudo pedido uma vez por deploy, só em memória (`become` com pergunta); sem `NOPASSWD` no NAS nem na VPS · 2026-12-02 · redemoinho
- O código chega às máquinas por git: o deploy faz o push da instância e o `pull --ff-only` sozinho; deploy é o que está commitado, com rollback por revisão; sem rsync do checkout · 2026-12-02 · redemoinho
- Os scripts de deploy atuais (`hosts/nas/deploy.py`, `hosts/vps/scripts/deploy.sh`, `deploy_runner.py` e `tools/deploy-kit/`) saem do uso quando o `redemoinho deploy` provar nos três hosts; só então uma fatia própria os apaga do repo · 2026-12-02 · redemoinho
- Estrutura fixa por camada, imposta pelo freio `LayerShape`: a raiz de `apps/`, `brand/`, `hosts/`, `services/` e `tools/` só tem pastas de assunto (arquivo solto reprova, salvo allowlist com motivo); `hosts/` só tem `desktop`, `nas` e `vps`; `apps/<app>/` com a plataforma em `android/` ou `linux/`; código e teste compartilhados entre apps em `apps/shared/`; um stack por pasta em `services/` e uma ferramenta por pasta em `tools/`, cada uma com os próprios `tests/`; o `deploy_kit` legado vira `tools/deploy-kit/` (o Ansible o substitui) · 2026-12-02 · redemoinho
- Taxonomia alvo de 7 pastas de topo: `ansible/`, `apps/`, `brand/`, `docs/`, `dotfiles/`, `tests/` e `tools/` (mais os arquivos de raiz e `.github/`); pasta nova entra só por decisão aqui. `hosts/` e `services/` são legado em dissolução: o que for config de máquina ou stack vira role genérico em `ansible/` e o dado real vai para a `instance/`; `deps/` passa a fazer parte da automação · 2026-12-02 · redemoinho
- A proteção está na chave, não no código (Kerckhoffs): a definição da rede é pública inclusive o código administrativo, e a segurança depende só do que o dono sabe ou tem; coação física fora do modelo de ameaça; o dono assume o risco da exposição · 2026-12-03 · redemoinho
- A CLI `redemoinho` é inteira em inglês (comandos, ajuda, mensagens e erros); traduzir subcomandos fica para revisão futura; o comando de pendências se chama `redemoinho pending`, mas a tela dele é interface para a pessoa e fica em pt-BR, como o texto que a sessão escreve para ela · 2026-12-03 · redemoinho (substitui o texto da CLI em pt-BR)
- O opt-in de um role é a instância listá-lo em `redemoinho_features` (ou preencher a variável própria); tag só estreita; `never` fica só nas ações que podem tirar o acesso à máquina (bootstrap, tailnet, ssh_lock da VPS) · 2026-12-03 · redemoinho
- Princípio: o repositório é o estado da rede residencial inteira (máquinas, hardware, regras, lógica, travas de segurança, configuração de SO, ferramentas, apps, regras de IA, firmware do que nós construímos e identidade visual) e a máquina é só o recipiente (o Ansible aplica; a CLI `redemoinho` gerencia). Tudo que define o estado é público, inclusive código administrativo com `sudo`/root; não entra no público só o dado do dono (dado pessoal, chave, senha e segredo, e os valores da casa: IP, usuário, UUID de disco, domínio, impressora), que fica na instância (`instance/values.yaml` e o cofre `instance/dotfiles/secrets.enc.yaml`). `sudo` é esperado: a regra é a pessoa saber quando executar; a sessão de IA nunca executa sudo/root nem acessa a máquina solta, e cada ação com efeito mostra o que muda, o risco e a volta antes de aplicar; ninguém é obrigado a nada · 2026-12-03 · redemoinho (substitui a de 2026-12-01 sobre perguntar onde o item nasce e as de 2026-12-02 "todo item nasce na instância" e "root de máquina não entra no público")
- Cadeia de custódia: `MANIFESTO.md` (do dono; ninguém edita) → `ARCH.md` (decisões do arquiteto; nunca se contradiz) → README, harness e docs → código e testes; se o repo diverge, o `ARCH.md` definiu errado e é ele que se altera primeiro. O dono usa a tecnologia a partir da pasta `redemoinho`, tudo integrado e sabido: ele precisa saber onde estão os dados dele, onde está o login e o que precisa fazer (seção Onde fica cada coisa) · 2026-12-03 · redemoinho
- `redemoinho 3d <arquivo.glb>`: exceção declarada a "a CLI não sobe servidor nem abre janela"; sobe um servidor HTTP só em `127.0.0.1`, somente leitura, que serve o visualizador (`tools/model3d/viewer/`, three.js vendorizado), os tokens da marca e o único GLB nomeado, e abre o navegador padrão; para quando a pessoa interrompe. A IA gera o objeto em build123d e o exporta em GLB; build123d é dependência `pip` declarada em `deps/cad.txt` e instalada em ambiente isolado (a regra de só pacote oficial vale para pacman e AUR, não para pip) · 2026-12-03 · redemoinho
