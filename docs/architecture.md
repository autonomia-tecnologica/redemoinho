# Arquitetura do repositório

Mapa descritivo do Redemoinho para pessoas: pastas, dependências, donos de efeitos e organização do
repositório. A entrada é o `ARCH.md` da raiz, em bullets; este mapa é o detalhe. As decisões canônicas
ficam em `decisions/data/*.jsonl`; este mapa não cria regras nem substitui os registros. Os
índices das pastas também ficam em `docs/`.

A interação do arquiteto com a sessão acontece em `redemoinho backlog`: a IA trabalha e deixa ali uma
fila única, na ordem recomendada, com o que ele precisa decidir, rodar e avaliar (decisões, comandos e
diffs relevantes). Decisão, validação e acesso dele passam por essa fila, nunca solta no chat.

Quem usa o Redemoinho aparece em três papéis: **Pessoa atendida** (usa sem entender
os detalhes), **Arquiteto** (usa com IA ou muda à mão; é o idealizador das decisões) e
**Consultor** (implanta com IA para outra pessoa). A entrada do contrato é o `ARCH.md`; aqui fica o
detalhe, e a sessão fala com o arquiteto no tom do `MANIFESTO.md`: técnico, transparente, direto e
orientador. Orientar é explicar o termo ou apontar o [glossário](glossary.md), sem tratar o arquiteto
como leigo. O que o arquiteto pede é encaixado no estado canônico antes de virar código; se o pedido
conflitar com uma seção deste documento, a sessão **para e avisa** antes de executar, apontando a seção
e a decisão em conflito. Conflito não se resolve em silêncio.

## Princípio

A regra mais importante do repositório. O resto deste arquivo deriva dela.

1. **O repositório é o estado da rede.** Ele descreve a rede de pequeno porte inteira: máquinas,
   hardware, regras, lógica, travas de segurança, configuração de sistema operacional, ferramentas,
   apps, regras de IA, configuração e firmware dos aparelhos da rede (sem tratar marca) e identidade
   visual. A máquina é só o
   recipiente desse estado: o Ansible aplica a definição e a CLI `redemoinho` gerencia. O que a
   pessoa mudar à mão na máquina pode se perder na próxima aplicação, e isso é esperado.
2. **Tudo que define o estado é versionado no repo de definição**, inclusive o código administrativo que usa `sudo` ou
   root. A única coisa que
   não entra no repo de definição é o **dado individual**: dado pessoal, chave, senha e segredo, e os valores
   da casa (IP, usuário, UUID de disco, domínio, impressora e afins). Esse dado mora na instância
   (`instance/`, privada): os valores em `instance/redemoinho.yaml` e os segredos cifrados em
   `instance/dotfiles/secrets.enc.yaml`. O código do repo de definição lê esses valores; nunca os traz escritos.
3. **`sudo` é normal; a pessoa decide quando rodar.** A regra não é "não ter `sudo` no repo", é a
   pessoa saber quando executar. A sessão de IA nunca executa `sudo` ou root e nunca acessa a máquina
   solta: quem roda é a pessoa. O repo existe para expor o risco, e a pessoa aceita ou recusa: toda
   ação com efeito mostra, antes de aplicar, o que muda, o risco e como voltar (`--check`, reversor,
   ficha de risco). Ninguém é obrigado a nada, mas o risco é sempre apresentado. Decisão de segurança
   é tomada às claras e fica escrita no estado canônico em [`decisions/data/*.jsonl`](../decisions/readme.md): se não está escrita, não existe.
4. **Cadeia de custódia.** `MANIFESTO.md` (do idealizador; ninguém mais edita) → estado canônico de decisões
   (`decisions/data/*.jsonl`) → este mapa, `README.md`, harness e `docs/` → código e testes.
   O JSONL é a fonte de decisão; estes documentos são projeções e guias operacionais. Se divergirem,
   prevalece o registro e corrigem-se as projeções e a implementação.
5. **A proteção está na chave, não no código** (princípio de Kerckhoffs, item 3 do `MANIFESTO.md`).
   Como a definição não depende de sigilo, o sistema precisa continuar seguro mesmo que todos conheçam
   como ele funciona; a arquitetura aberta serve para medir o risco contra o modelo de ameaça. A
   segurança depende de autenticação e autorização correta no acesso à informação, com chaves,
   senhas e frases-senha fora do repo. O idealizador assume o risco de expor a definição da própria rede. Coação física
   contra o idealizador não faz parte do modelo de ameaça. O mapa do que só o idealizador sabe ou tem, com a
   recuperação de cada item, está no [`SECURITY.md`](../SECURITY.md) (seção "A proteção está na chave").
6. **Tudo integrado e sabido.** O idealizador usa a tecnologia a partir desta pasta e precisa saber onde
   estão os dados dele, onde está o login e o que ele precisa fazer. A seção abaixo responde isso.

## Onde fica cada coisa

| o quê | onde | quem mexe |
|---|---|---|
| a definição da rede (máquinas, regras, apps, tema, configuração e firmware dos aparelhos, regras de IA) | este repositório de definição; o checkout fica em `~/Repos/redemoinho` | a sessão propõe, a pessoa decide e publica |
| valores pessoais (IP, usuário, domínio, UUID de disco, impressora) | `instance/redemoinho.yaml`, privado | a pessoa, com `redemoinho set` e `redemoinho unset` |
| senhas, chaves e tokens das máquinas | cofre cifrado `instance/dotfiles/secrets.enc.yaml` ([sops + age](glossary.md)); a chave que abre o cofre fica em `~/.config/sops/age/keys.txt`, fora do repo | a pessoa; `tools/desktop/redemoinho-cli/secrets/` grava cifrado |
| login dos serviços web da casa | Authelia, no NAS (`auth.<domínio>`, repassado pelo Caddy da VPS); a configuração está em `services/nas/authelia/` e os usuários e senhas ficam no cofre | a pessoa |
| senhas pessoais (sites e contas) | Vaultwarden no NAS (compatível com o Bitwarden), em `vault.<domínio>`, só pela [tailnet](glossary.md), com senha mestra e TOTP; nada disso fica no repo | a pessoa |
| chave SSH pessoal | `~/.ssh/id_ed25519`, da pessoa; uso normal é manual | a pessoa |
| chave SSH emergencial do agente | chave distinta em `~/.ssh/`, fora do repo; ausente dos servidores até ativação explícita e revogável por CLI | a pessoa ativa e revoga |
| o que a pessoa precisa fazer | sessão em `backlog/sessao-<slug>.json` na raiz do checkout (gitignorada, criada sob demanda; `redemoinho backlog` abre); antes de aplicar numa máquina, `redemoinho deploy <host> --check` mostra o que muda | a pessoa roda; a sessão escreve o arquivo da sessão |
| trabalho em aberto | `backlog/backlog.jsonl`, local e fora do git | a sessão principal |
| repos e ferramentas próprias da pessoa | `instance/repos/` e `instance/tools/`; repo de terceiro fica em `/mnt/Data/Codes`, só leitura para a IA | a pessoa |
| o que é útil mas não é a definição da rede (mídia, jogos e afins) | extensão declarada pela instância, com o clone em `extras/` (fora do git do repo de definição); até a migração, os clones antigos `media/` e `games/` na instância | a pessoa decide a migração |
| documentos pessoais (compras, garantias, notas) | `~/Documents/Biblioteca`, fora do repo | a pessoa |

## Pastas

| nome | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Marca | `brand/` (dado) e `apps/brand-generator/` (código): [`docs/brand/brand.md`](brand/brand.md) | `brand/` guarda config, imagem e markdown (tokens, SVG-fonte, manifesto e `dist/`); o app gera tema, ícones e prévias e escreve em `brand/dist/` | guardar código em `brand/`; pintar tela de app; falar com serviço externo |
| Apps | `apps/`: [`docs/apps/apps.md`](apps/apps.md) | um aplicativo por pasta, plataforma em subpasta (`android/`, `linux/`) e o firmware do aparelho que o app controla em `firmware/`; build headless, ícone derivado da marca; o backend do Redemoinho (API, PKI e CLI da CA) fica em `apps/redemoinho/backend/` e o agente de monitoramento de cada máquina (heartbeat para a API, sem SSH) em `apps/redemoinho/agent/` | instalar no aparelho; guardar dado do usuário |
| Ambiente | `dotfiles/`: [`docs/dotfiles/dotfiles.md`](dotfiles/dotfiles.md) | dono do ambiente do desktop: ponteiros do `$HOME`, variáveis, segredos cifrados, tema aplicado | o código ou a sessão elevar privilégio por conta própria (quem aplica é a pessoa); gravar segredo em claro |
| Serviços | `services/`: [`docs/services/services.md`](services/services.md) | a definição do serviço por local (`nas`, `desktop`, `vps`), inclusive a variante por máquina; a máquina que o `ansible/` declara aplica | expor porta fora da rede sem `SECURITY.md`; escrever em `dotfiles/` |
| Ferramentas | `tools/`: [`docs/tools/tools.md`](tools/tools.md) | ferramentas e scripts avulsos, um assunto por pasta; inclui `desktop/redemoinho-cli` (a CLI `redemoinho`, com `vm/` e `emulation/`) e `atchi` | virar pasta de app; importar `apps/`, `brand/`, `dotfiles/` ou `services/` |
| Ansible | `ansible/`: [`docs/ansible/ansible.md`](ansible/ansible.md) | playbooks, roles genéricos de deploy (cada um opt-in), `preflight` que falha sem a lista de features e `files/`/`scripts/` com a config e os scripts das máquinas; sem dado de máquina | embutir dado pessoal; rodar sem opt-in declarado na instância; conectar em máquina fora do comando da pessoa |
| Dependências | `deps/` | arquivos por ecossistema (`arch/`, `python/` e `pins/`): pacotes Arch, pacote Python e pins buscados por URL/sha256 ou git; cada pacote com a finalidade no comentário de cima, e só o que o idealizador aprovou | pacote de AUR ou de derivado; pacote sem finalidade escrita ou sem aprovação do idealizador |
| Automação | `Makefile`, `tests/`, `.github/workflows/`, `.githooks/` | rodar as suítes, a validação de pastas e a CI headless | o código ou a sessão elevar privilégio por conta própria (quem aplica é a pessoa); guardar segredo |
| Oficina | `docs/workshop/` (só documentação, sem pasta de topo): [`docs/workshop/workshop.md`](workshop/workshop.md) | kit recomendado por atividade: especificação mínima, motivo e o que evitar | guardar inventário, preço pago ou dado do usuário |
| Decisões | `decisions/`: [`decisions/readme.md`](../decisions/readme.md) | estado canônico em JSONL, revisão e arquivo morto; regra de pasta só mora no código, teste ou doc da pasta | virar documentação para pessoas, que é o papel de `docs/`; guardar o que não é decisão |
| Documentos | `MANIFESTO.md`, `README.md`, `SECURITY.md` e `docs/architecture.md` | a visão do idealizador (o `MANIFESTO.md`, que só ele edita), resumo do projeto, segurança e arquitetura derivada | virar histórico ou diário |

Cada pasta de código tem a documentação humana citada na tabela; `deps/` é um conjunto de arquivos
por ecossistema e a automação e os documentos vivem na raiz. Toda suíte mora em `tests/` na raiz,
espelhando a pasta testada (`tests/ansible/`, `tests/services/<local>/<stack>/`), e roda pelo
`make test-<suíte>`. `services/` guarda a definição do serviço
por local (`nas`, `desktop`, `vps`), inclusive o compose e a variante por máquina; a config da máquina
fica em `ansible/files/` (estado, inclusive os scripts de apoio/bin) e a lógica de deploy executável
mora em `tools/desktop/redemoinho-cli/deploy/`, com os roles aplicando. O valor
real continua na instância. A lista pública de apps recomendados do
desktop e do celular mora em [`docs/dotfiles/pkg/recommended-apps.md`](dotfiles/pkg/recommended-apps.md);
ela declara o conjunto do ambiente e não substitui o alvo de pacotes
[`dotfiles/pkg/arch-base.txt`](../dotfiles/pkg/arch-base.txt).

## Direção de dependência

- `brand/` é dado (config, imagem e markdown) e é a montante: guarda `tokens.json` e os SVG-fonte;
  o código que gera e escreve `brand/dist/` mora em `apps/brand-generator/`. Nenhum consumidor
  escreve em `brand/`; chamar o dono (rodar o gerador ou ler o SVG) não é importar a pasta.
- `dotfiles/` aplica o que saiu de `brand/dist/`; `apps/shared/brand_icon.py` lê o SVG de `brand/` no build.
- `ansible/files/` referencia `services/` por caminho e mantém cópia dos ícones de
  `brand/services/own/`, `brand/services/upstream/` e `brand/ui/`; não importa código de outra pasta.
- `apps/brand-generator/` lê o dado de `brand/` e não importa `dotfiles/`, `services/` nem `tools/`.
- `services/` pode ler `dotfiles/` (segredos e `pkg/`), nunca escrever nele; não conhece `ansible/`.
- `tools/` não importa `apps/`, `brand/`, `dotfiles/` nem `services/`; é folha. Exceções de
  caminho: `tools/desktop/redemoinho-cli/secrets` lê e escreve `instance/dotfiles/secrets.enc.yaml`; `tools/desktop/redemoinho-cli/vm`
  lê a chave WireGuard do mesmo cofre (nunca a escreve) e o `redemoinho` a chama em `commands.json`.
- `apps/` não importa `dotfiles/` nem `tools/`.
- Uma pasta da raiz só usa outra quando isso está declarado; duas pastas nunca dependem uma da outra.
- Arquivos de uma mesma pasta não dependem em círculo. Exceção: import dentro da função, com o motivo
  escrito no arquivo.

## Dono único por efeito

Cada efeito tem um dono; o resto pede a ele. O detalhe de cada dono está no `ARCH.md` da pasta.

| efeito | dono | como se pede |
|---|---|---|
| cor e tema | `brand/tokens.json` + `apps/brand-generator/theme/make_theme.py` ([`docs/brand/brand.md`](brand/brand.md)) | muda o token; roda `redemoinho theme` |
| ícone de marca, serviço e interface | SVG em `brand/`, validado pelos geradores de `apps/brand-generator/` ([`docs/brand/brand.md`](brand/brand.md)) | edita o SVG; roda o validador |
| tema aplicado | `tools/desktop/redemoinho-cli/theme/` ([`docs/dotfiles/dotfiles.md`](dotfiles/dotfiles.md)) | `redemoinho theme` |
| ponteiro do `$HOME`; variável e segredo | `dotfiles/bin/link-configs.sh`; `dotfiles/env/manifest.yaml` + `apply-env.py` ([`docs/dotfiles/dotfiles.md`](dotfiles/dotfiles.md)) | declara em `dotfiles/home/` ou no manifesto e roda o script |
| build de app e ícone de app | `apps/<nome>/build.py` (APK) ou o build da plataforma em `apps/<nome>/linux/`; `apps/shared/brand_icon.py` ([`docs/apps/apps.md`](apps/apps.md)) | roda na pasta do app |
| cada chamada a serviço externo | `tools/desktop/atchi/atchi/core/jev.py` (Jev) e o doc de cada stack em `docs/services/<stack>.md` ([`docs/tools/tools.md`](tools/tools.md), [`docs/services/services.md`](services/services.md)) | o módulo/stack chama; nada de socket, servidor ou API própria fora dele |
| escrita de arquivo e persistência | a pasta dona do domínio: `brand/dist/`, `$HOME`, APK, máquina (`ansible/files/`, aplicado pelos roles) ou o arquivo de estado da ferramenta | escreve só no próprio domínio; o resto pede ao dono |
| formatação de caminho | `pathlib` na pasta dona; caminho de `$HOME` só em `dotfiles/bin/link-configs.sh` e `apply-env.py`; caminho do repo só em `apps/shared/brand_icon.py` e nos scripts de `dotfiles/`/`tools/desktop/redemoinho-cli/deploy/` | resolve com a raiz da pasta; não monta string com `/home/...` |
| id do backlog | backlog local, não versionado (próximo id no topo) | a sessão principal escreve |
| texto ao usuário e i18n | recurso do app (`android/res/values/strings.xml`) ou o doc da pasta em `docs/` | não nasce no meio da lógica |
| configuração e registro da sessão de IA | `~/.config/forced-harness/{config.yaml,state/}`, dono `tools/desktop/redemoinho-cli` ([`docs/tools/tools.md`](tools/tools.md)) | a pessoa edita a config; a ferramenta escreve o estado |

## Papéis

Nomenclatura canônica de gente, equipamento e servidor, usada por `ansible/`, `services/` e
`SECURITY.md`. O detalhe de cada papel mora na ficha da pasta que o aplica.

| dimensão | papéis | definição |
|---|---|---|
| gente (acesso) | `admin` | idealizador do Redemoinho: controle total do ambiente e das decisões |
| gente (acesso) | `guest` (visitante) | pessoa na rede com acesso restrito ao ambiente; uma credencial única (usuário + senha) |
| equipamento | `desktop` | estação principal |
| equipamento | `mobile` | celular (o A17 hoje) |
| equipamento | `nas` | servidor local da casa (discos, mídia, backup) |
| servidor | `gateway` | VPS pública: borda, Headscale, Authelia; dona de permitir ser `guest` numa rede alheia |
| servidor | `nas` | servidor local |

- Os papéis de gente no acesso são `admin` e `guest`, com acesso restrito.
- Ser `guest` em outra rede (e federar acesso entre Redemoinhos) é responsabilidade do `gateway`,
  não do `nas`.

## Tema e superfícies

O contrato do desktop como IDE no SO (o que é SO, o que é IDE, a superfície e o que fica de fora)
está em [`docs/linux-ide.md`](linux-ide.md); as regras de tema e superfície abaixo continuam
valendo.

- Uma fonte, `brand/tokens.json`, e um gerador, `apps/brand-generator/theme/make_theme.py`. Nenhuma superfície visual
  ganha estilo próprio fora do artefato gerado; valor fixo em CSS/config de app é dívida.
- Cada superfície declara de onde lê o tema: Sway (`redemoinho-colors.conf`), Waybar (`style.css`),
  Rofi (`redemoinho.rasi`), GTK 3/4 (`gtk.css` + `settings.ini`),
  Ghostty (`themes/redemoinho`), Qt (`QT_QPA_PLATFORMTHEME=qt6ct` + paleta em
  `~/.config/qt6ct`, e os apps KF6 pelo `Redemoinho.colors` e por `kde/fonts.ini` no
  `kdeglobals`), Firefox (`user.js` + `chrome/userChrome.css`) e terminal.
- App que o repo instala só entra se consumir uma dessas superfícies (app que a pessoa instala à mão,
  como a Steam, não faz parte do repo e não segue esta regra): GTK3/GTK4, Qt pelo qt6ct ou pelo esquema
  KDE dos apps KF6, ou terminal. Electron/Chromium exige arquivo de tema próprio e motivo
  registrado; a exceção vira dívida.
- `settings.ini` do GTK é gerado e adotado como o CSS: fonte, ícone, cursor e preferência de tema não
  ficam em arquivo de máquina editado à mão.
- O menu de aplicativos do Sway é o **Rofi** `drun`, no meio da tela, aberto por Super+D, Super+Espaço e
  pelo logo da Waybar (`sway-menu`); o botão de energia abre `sway-power` (Rofi dmenu). O tema é o
  `rofi/redemoinho.rasi` gerado dos tokens. Sem overlay, lock nem processo de apoio.

## Eventos

Não há barramento nem processo residente. O que existe: units do `systemd` declaradas em
`ansible/files/<máquina>/systemd/`, stacks do compose em `services/`, e leitura sob demanda (git, pacman,
`dotfiles/pkg/`, backlog local). Sinal só acorda; estado vem por releitura do arquivo, não por
mensagem. Detalhe nas fichas de [`ansible/`](ansible/ansible.md) e [`services/`](services/services.md).

## Ciclo de vida do agente

A sessão roda na ferramenta da pessoa (Claude Code ou Codex) e nunca abre janela. Quem
prepara arquivos é `tools/desktop/redemoinho-cli` (configuração, caminhos, backlog, regras); a ferramenta
externa é dona de id de sessão, retomada e fim. `dotfiles/` entrega o ambiente que a sessão usa; o
`docs/architecture.md` e o backlog local entregam o desenho e o trabalho aberto.

Acima de 200k de contexto, a sessão principal ou o subagente para e entrega ao arquiteto para limpar
a sessão; por isso o mínimo fica na sessão principal e o resto vai para subagente. "Ignore limites de
contexto" manda ir ao máximo definido (no estilo `/goal`).

## Adaptadores de agente

`tools/desktop/redemoinho-cli` é o adaptador: toda diferença entre agentes (Claude e Codex) passa por ele, não
por `if` espalhado. A sessão não escreve na cópia instalada do harness; entrega o comando de uma linha
que leva a política do repo à cópia instalada. A cópia guarda só `enforced.yaml` e `source.json`; não há
texto de harness nem `rules/`. Contrato em [`docs/tools/redemoinho-cli/redemoinho-cli.md`](tools/redemoinho-cli/redemoinho-cli.md).

## Integração externa

A fronteira é o `ansible/files/`: NAS (Syncthing, mídia e o deploy do repo público por HTTPS, com o
bare `nas:` até a migração), a VPS e os stacks de `services/` (Caddy como borda,
AdGuard); a suíte de mídia vive no repo de extras (hoje o clone `media/`, que vai para
`redemoinho-extras`). A VPS é a única pública
(Headscale, Authelia, Caddy); os serviços da casa atendem pelo Caddy do NAS na tailnet. Cada serviço
tem um único ponto de chamada, declarado no doc do stack (`docs/services/<stack>.md`); nada de socket, servidor ou API própria
fora dele. Papéis e endpoints nas fichas de [`ansible/`](ansible/ansible.md) e [`services/`](services/services.md).
O modelo de ameaça do ambiente (ativos, fronteiras e táticas Enterprise e Mobile) está em [`SECURITY.md`](../SECURITY.md), na seção **Modelo de ameaça do ambiente (MITRE ATT&CK)**; host, serviço ou API nova cita o modelo antes de existir.

## Instância e definição

- O repo de definição é o estado da rede por padrão (ver Princípio): toda definição entra nele, inclusive
  script administrativo com `sudo` ou root, unit de sistema, arquivo de `/etc`, cloud-init e role do
  Ansible. O que muda de uma casa para outra (o dado individual) não entra: vira variável lida da
  instância.
- O deploy executa a árvore de trabalho declarada, sem exigir commit. `instance/` fornece inventário, host_vars, valores e segredos; esses dados chegam ao código do núcleo ou da extensão por variáveis de ambiente ou parâmetros explícitos. Nenhum arquivo executável ou configuração da instância pode sobrescrever o núcleo. Commit, push e visibilidade do repo são publicação, não deploy.
- A instância guarda **valor e composição**, num arquivo unificado: `instance/redemoinho.yaml` (values, env e extensions; valores pessoais,
  não secretos; escrito à mão ou por `redemoinho set/unset`). Além dele, só o inventário/`host_vars`
  em `instance/ansible/inventory` e o manifesto do NAS `instance/hosts/nas/deploy.yaml`. Playbook,
  role, compose, unit, script e configuração não são copiados para lá: o role gera no host o
  `.env`/`site.env` de cada stack e os arquivos de `/etc` (DNS, firewall, CUPS) a partir do
  `redemoinho.yaml`; o `.env` do host com segredo nunca é sobrescrito. A exceção temporária (o que ainda
  espera migração) está nomeada em `tests/test_instance_variables.py` e só encolhe.
- A composição das extensões fica em `extensions` do `redemoinho.yaml`: `path` relativo ao checkout
  e `targets`. O fragmento `deploy/<host>.yaml` mora no repo da extensão; o deploy funde no manifesto
  do host e passa o catálogo `services.yaml` ao render. A instância não guarda cópia do fragmento.
- A instância (`instance/`) fica fora do git do repo de definição (`.gitignore`) e tem repo próprio no NAS
  (`redemoinho-instancia.git`). Nela fica só o dado individual: o cofre cifrado, os valores pessoais, o
  dado pessoal e o inventário das máquinas; os repos e scripts próprios da pessoa também moram lá.
  Config de tema e de app não é dado individual e mora no repo de definição.
- Playbooks e lógica de provedor de nuvem (cloud-init, bootstrap da VPS) são definição e ficam no
  repo de definição: os playbooks no `ansible/`; o inventário e os `host_vars` ficam na instância. Só o nome
  do provedor, o domínio, o IP e a credencial são valores da instância.
- Ainda estão na instância, à espera de migração (nomeados no freio, item do backlog): o playbook e
  as units legacy do desktop; o vigia da TV; e o `visualizer`
  (decisão: só a pessoa pode rever).
- O que é útil mas não é a definição da rede (mídia, jogos e afins) mora em extensão declarada pela instância,
  com o clone de trabalho em `extras/`, repo aninhado fora do git do repo de definição
  (não é submodule). Os clones antigos `media/` e `games/` ficam até a migração, que mexe em
  histórico, é irreversível e depende do idealizador.
- Freios: `HouseValues` (valor de `instance/redemoinho.yaml` escrito em arquivo do repo de definição),
  `VersionedSecrets` (arquivo de segredo versionado), o `gitleaks` no pre-commit e na CI, e o
  `tools/desktop/redemoinho-cli/pii-scan`, com os padrões fora do git, para dado pessoal em texto livre.
- Publicar é ato da pessoa: a sessão prepara local e remoto juntos (GitHub e NAS, para não
  divergirem) e o push é do <usuario>. A instância nunca publica por conta própria, e o histórico
  local com dado real nunca é empurrado para o público.
- Remover tem dois sentidos, e a sessão pergunta qual antes de agir: parar de usar (sai do uso, o
  código fica) ou apagar do repositório (sai do git e do histórico).

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `brand/tokens.json` | `brand/` | a pessoa |
| `brand/dist/` (gerado, fora do git) | `apps/brand-generator/*/make_*.py` | `redemoinho theme` e os geradores |
| `dotfiles/env/manifest.yaml` | `apply-env.py` | `apply-env.py` |
| `instance/dotfiles/secrets.enc.yaml` | sops + age | a pessoa; `tools/desktop/redemoinho-cli/secrets/*` e `services/nas/backup` |
| `ansible/files/<máquina>/*.yaml` | `tools/desktop/redemoinho-cli/deploy/*/render*.py` | a pessoa |
| `instance/redemoinho.yaml` (valores pessoais que não são segredo) | `tools/desktop/redemoinho-cli` (`redemoinho_cli/core/values.py`) | a pessoa e `redemoinho set`/`unset` |
| `~/.config/forced-harness/config.yaml` | `tools/desktop/redemoinho-cli` | a pessoa |
| `~/.config/forced-harness/state/` | `tools/desktop/redemoinho-cli` | a ferramenta |
| backlog local (não versionado) | `tools/desktop/redemoinho-cli`, ids globais | a sessão principal |
| `ARCH.md` | a pessoa (arquiteta) | a sessão propõe; a pessoa decide |
| `dotfiles/pkg/pkglist*.txt` | `dotfiles/bin/pkg-snapshot.sh` | `dotfiles/bin/pkg-snapshot.sh` |
| `dotfiles/pkg/arch-base.txt` | alvo curado do desktop | a pessoa |
| `apps/<nome>/config.json` | `build.py` do app | a pessoa |

Cada ficha de pasta repete só os arquivos do próprio domínio.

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
- O código não guarda nome antigo nem caminho de transição: atualizar pode quebrar o uso, e não há camada de compatibilidade.

## Backlog

- A **Fila** é a aba `queue` da sessão, distinta do backlog (o banco de tarefas). "Bota na fila" é
  registrar o item no backlog e ordenar a Fila da sessão.

- Um arquivo local e não versionado, `backlog/backlog.jsonl`, com id global e o próximo id na linha
  de metadados; entrega concluída sai do arquivo.
- Cada item tem seção (`refinadas` ou `a refinar`), prioridade de `P0` a `P3`, categoria, tipo,
  pilar e os campos do Formato 2; dentro da prioridade vale a ordem de ataque.
- `P0` é o que está quebrado ou trava o resto, e cabem cinco abertos (`redemoinho backlog check` cobra);
  dentro da mesma prioridade, a ordem segue o pilar mais alto que o item toca.
- `Categoria` continua sendo o freio do harness (`Segurança`, `Harness`, `Arquitetura`); não
  é seção nem ordem.
- O parser do `tools/desktop/redemoinho-cli` lê o JSONL; a sessão não escreve direto.
- O backlog só é escrito por `redemoinho backlog add|set|take|release|done` (dono:
  `tools/desktop/redemoinho-cli/redemoinho_cli/features/backlog/store.py`): trava, relê, id pelo código, reserva por sessão.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| `ARCH.md` derivado do código | o repo não tinha `ARCH.md`; a sessão revisou os fatos contra o código, mas as decisões de desenho ainda não passaram pelo arquiteto | aval da pessoa nas seções Pastas e Dono único; o que ela mudar vale sobre o texto atual |
| 5 arquivos-fonte acima de 600 linhas (lista congelada em `tests/test_architecture.py`) | já passavam do limite quando o freio de tamanho nasceu; quebrar todos de uma vez seria fatia grande demais | quebrar em módulos ao tocar cada arquivo; a lista só encolhe, nunca cresce; o freio é `tests/test_architecture.py` |
| o que cada pasta XDG da home (`~/Documents` e as demais) pode receber, e como conversa com o Redemoinho, não está decidido | a regra do `~/Documents/Biblioteca` é uma recomendação; o resto da home segue em aberto | a pessoa decide; até lá a sessão não grava nada na home |
| os tipos de entidade da rede (desktop, servidor, roteador, modem, KVM, celular) e os nomes deles não estão decididos, e roteador, modem e KVM ainda não têm definição no repo | tipos e nomes são decisão do idealizador, em aberto na fila do [`decisions/readme.md`](../decisions/readme.md) (item A); até lá o role `nas` não é renomeado e nenhum nome é inventado | o idealizador decide tipos e nomes; depois, uma definição Ansible simples por tipo, só com as configurações a fazer (fixar IP, DNS do AdGuard e afins), sem tratar marca de modem ou roteador; o KVM é do idealizador |
| comentários de código em pt-BR (cerca de 141 arquivos) e textos da CLI ainda fixos no código | a regra mudou para comentário em inglês e texto exibido pelo i18n; reescrever tudo de uma vez seria fatia grande demais | retrofit ao tocar cada arquivo (comentário para inglês, texto para o i18n); a linha sai quando a lista zerar |
| lint de estilo (`ruff`, `shellcheck`, `mypy`) cobre o código novo, mas o legado ainda vive de exceção em `ruff.toml`, `.shellcheckrc` e `MYPY_TARGETS` | o repo entrou no freio com centenas de arquivos antigos; reformar tudo de uma vez seria uma fatia grande e misturaria estilo com mudança de comportamento | retrofit por arquivo ou pasta ao tocar cada um; cada exceção só encolhe, `E501` e o `mypy` entram quando o módulo for reformatado ou tipado, e a linha sai quando a lista zerar |

## Manutenção

- Mudou pasta, dono, evento ou dívida, o `docs/architecture.md` muda no mesmo commit do código; mudou o
  detalhe de uma pasta, muda o `ARCH.md` daquela pasta.
- A migração que fecha uma dívida tira a linha daqui e a do freio no mesmo commit.
- Este arquivo é um documento fechado: descreve só o estado atual, sem data, autor nem "substitui a de".
  O histórico mora no commit.
- Arquivo-fonte (`.py`, `.sh`, `.bash`, `.js`, `.mjs`) acima de 600 linhas reprova a suíte
  (`tests/test_architecture.py`); a saída é módulo novo com uma responsabilidade, não
  exceção.
- Pedido novo do arquiteto que conflite com seção existente: a sessão aponta o conflito e espera a
  decisão; não reescreve a seção por conta própria.
- A raiz fica enxuta: detalhe que só vale para uma pasta desce para `<pasta>/ARCH.md`; o contrato
  comum sobe para cá.

## Freios

O freio é determinístico e o mapa abaixo é o contrato: freio sem teste, teste sem regra e linha
`texto` sem motivo reprovam (`tests/test_arch_contract.py`). Freio é colocação ou segurança; estilo
(PEP 8, shellcheck, mypy) roda no `make lint`, não aqui. Allowlist congela o que já existia e só
encolhe: entrada obsoleta reprova no mesmo commit.

| regra | freio | teste | estado |
|---|---|---|---|
| seções e ordem do contrato | `tests/test_architecture.py::ArchitectureDocument` | `test_required_sections_in_order` | ok |
| pasta de código na seção Pastas | `tests/test_architecture.py::ArchitectureDocument` | `test_code_dirs_listed_in_layers` | ok |
| ficha de cada pasta em `docs/` | `tests/test_architecture.py::LayerDocs` | `test_layer_documentation_exists` | ok |
| import de pasta na direção proibida | `tests/test_architecture.py::LayerImports` | `test_no_forbidden_cross_layer_imports` | ok |
| `brand/` é dado, não código | `tests/test_architecture.py::BrandIsDataOnly` | `test_no_code_under_brand` | allowlist: BRAND_CODE_ALLOWLIST |
| `ansible/` declara a máquina, não carrega lógica de deploy | `tests/test_architecture.py::AnsibleIsDeclaration` | `test_no_deploy_code_under_ansible` | allowlist: ANSIBLE_CODE_ALLOWLIST |
| escrita fora do próprio dono | `tests/test_arch_contract.py::WriteOwnership` | `test_no_cross_layer_write` | allowlist: WRITE_ALLOWLIST |
| arquivo-fonte até 600 linhas | `tests/test_architecture.py::FileSize` | `test_no_source_file_over_limit` | allowlist: SIZE_EXCEPTIONS |
| valor da casa (`instance/redemoinho.yaml`) fora do público | `tests/test_arch_contract.py::HouseValues` | `test_no_house_value_in_public` | ok |
| instância guarda só valor, nunca definição copiada | `tests/test_instance_variables.py::InstanceVariablesOnly` | `test_instance_keeps_only_values` | ok |
| dado pessoal em texto livre fora do público | - | - | texto: coberto pelo `gitleaks` (pre-commit e CI) e pelo `tools/desktop/redemoinho-cli/pii-scan`, com os padrões fora do git; não existe lista pública desses valores para um teste ler |
| pasta de topo classificada e com doc do tipo | `tests/test_arch_contract.py::LayoutTaxonomy` | `test_top_level_dirs_classified` | ok |
| raiz de pasta só com pastas | `tests/test_arch_contract.py::LayerShape` | `test_layer_roots_are_folders_only` | allowlist: LAYER_ROOT_ALLOWLIST |
| toda suíte em `tests/` na raiz, espelhando a pasta testada | `tests/test_arch_contract.py::TestsLocation` | `test_no_tests_dir_outside_root` | allowlist: TESTS_ALLOWLIST |
| markdown fora de `docs/` com motivo | `tests/test_arch_contract.py::MarkdownPlacement` | `test_no_unlisted_markdown` | allowlist: MARKDOWN_ALLOWLIST |
| caminho fixo de usuário e `/srv` fora de `ansible/files/` | `tests/test_arch_contract.py::FixedPaths` | `test_no_fixed_user_path` | allowlist: FIXED_PATH_ALLOWLIST |
| segredo em claro versionado | `tests/test_arch_contract.py::VersionedSecrets` | `test_no_versioned_secret` | allowlist: SECRET_ALLOWLIST |
| tag de imagem exata | `tests/test_arch_contract.py::ImageTags` | `test_images_pinned` | ok |
| link relativo quebrado em markdown | `tests/test_arch_contract.py::MarkdownLinks` | `test_relative_links_resolve` | ok |
| decisão, intenção e superfície mínima | - | - | texto: decisão do arquiteto; o freio cobre o formato, não a intenção |
| estilo de código | - | - | texto: roda no `make lint`; não é freio de colocação |

## Modularidade e paralelismo

- Um módulo por responsabilidade e um arquivo por módulo. Arquivo que serve a duas responsabilidades
  é dividido, não comentado.
- Arquivo não acumula pastas: regra de negócio, I/O, formatação e acesso a serviço externo não moram
  no mesmo arquivo. O ponto de entrada é fino; a lógica fica em módulo importável e testável.
- A divisão existe para o trabalho paralelo: uma fatia deve tocar poucos arquivos e `Caminhos`
  disjuntos, para duas fatias não disputarem o mesmo arquivo no merge.
- Fatia que obriga a editar um arquivo central é sinal de desenho errado: divide o arquivo primeiro,
  ou a concentração vira linha em `## Dívidas conhecidas` com o motivo.
- Teste fica na suíte da pasta que cobre a unidade, nunca num arquivo único de testes do repo.

## Fonte das decisões

As decisões arquiteturais e regras do harness versionadas ficam em [`decisions/data/*.jsonl`](../decisions/readme.md). Esta página descreve a arquitetura e não mantém uma segunda lista de decisões.
