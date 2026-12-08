# Linux como IDE no SO, não uma IDE

Decisão do arquiteto: o desktop Linux do Redemoinho é uma **IDE no SO**, não uma IDE.
O ambiente inteiro é a superfície: Sway, Waybar, bandeja, navegador e terminal. Não existe um app
único de IDE no centro, e o alvo continua Sway sobre Arch Linux base.

Este documento formaliza o princípio, separa o que é SO do que é IDE, declara o que fica de fora e
registra o que aproveitar de projetos de SO-como-IDE. Ele não instala nem configura nada: o contrato
de camadas e donos de efeito continua no [`ARCH.md`](architecture.md), o ambiente aplicado continua em
[`dotfiles/`](dotfiles/dotfiles.md) e a fatia visual do desktop continua em
[`brand/desktop/`](brand/desktop/desktop.md).

## Princípio

O Linux entrega as primitivas do sistema (processo, arquivo, janela, entrada, rede, notificação).
A IDE não é um programa que substitui essas primitivas; é a **composição** delas num ambiente de
trabalho. No Redemoinho, essa composição é declarada no repo e aplicada pelo ambiente, não escondida
dentro de um produto.

Consequências do princípio:

- a superfície é o ambiente, não uma janela: layout, barra, menu, terminal, navegador e bandeja
  participam do fluxo de trabalho;
- cada peça é substituível: trocar o editor, o terminal ou o menu não reescreve o resto;
- a composição usa contrato do SO (Wayland, XDG, D-Bus, arquivo, pipe, código de saída), não uma API
  privada;
- o estado que importa é arquivo texto versionado; estado opaco fica no app que o produziu;
- o teclado e o texto são a interface primária; a interface gráfica entra quando o texto não resolve
  (navegador, imagem, vídeo, diálogo do sistema).

## SO e IDE

| camada | o que entrega | não entrega |
|---|---|---|
| SO (Linux, Sway, systemd, rede) | processo, memória, dispositivo, arquivo, usuário, janela, entrada, notificação, rede | fluxo de edição, busca de projeto, build, navegação de código |
| IDE (produto único) | editor, build, execução, depuração, navegação, busca e terminal numa janela só | composição com o resto do SO; substituição de peça; contrato aberto |
| IDE no SO (Redemoinho) | as funções de IDE compostas por superfícies do próprio ambiente | um app dono do fluxo, um estado escondido, um tema por app |

O que uma IDE costuma oferecer e como o Redemoinho cobre hoje:

| função de IDE | superfície | observação |
|---|---|---|
| editar | Neovim, micro, VS Code | editores são ferramentas; nenhum é o centro do ambiente |
| construir e rodar | Ghostty + tmux + `Makefile`/script do repo | o terminal é a superfície de execução, não um painel embutido |
| depurar | terminal e log do app | não há contrato de depurador gráfico; a saída é texto e código de erro |
| navegar | yazi, nwg-menu, rofi, navegador | abrir arquivo, pasta, app ou URL é tarefa do SO |
| buscar | `rg`/`fd` no terminal, busca do navegador | busca de texto é primitiva, não plugin de editor |
| versionar | `git` no terminal | sem cliente gráfico obrigatório |
| documentar | navegador, `man`, `README` | documentação é arquivo, não tela de produto |
| status e alerta | Waybar, bandeja, dunst | estado vem por releitura, não por barramento (ver `ARCH.md`) |
| sessão de IA | Claude Code no terminal | a sessão roda na ferramenta da pessoa; o ambiente é o mesmo |

A fronteira é explícita: o SO continua geral e utilizável sem esse conjunto; a IDE no SO é um modo de
uso, não um ambiente fechado. Se o ambiente só funcionar dentro de um app, ele deixou de ser IDE no SO e
virou IDE.

## A superfície

| superfície | papel | dono/config | limite |
|---|---|---|---|
| Sway | compositor Wayland, layout, workspaces e atalhos | `dotfiles/home/.config/sway/` | sem X11, GNOME ou KDE/Plasma |
| Waybar | barra de status, módulos e área de bandeja | `dotfiles/home/.config/waybar/` | uma barra só; sem segundo framework de barra |
| bandeja | applets SNI de terceiro (ex.: mensageiro ou cliente de arquivos) | config do app + módulo `tray` da Waybar | sem daemon de bandeja próprio; estado do sistema não mora aqui |
| navegador | documentação, web apps, portais da casa | Firefox com tema e papel de parede nativos (sem CSS do Redemoinho) | navegador é superfície, não o shell do SO |
| terminal | editor, build, git, testes e sessão de IA | Ghostty + tmux + zsh | sem terminal embutido em IDE |
| nwg-menu | menu de apps, busca, categorias, fixados e energia | `nwg-menu/menu-start.css` gerado | sem script Python que remonta a lista a cada clique |
| rofi | `drun` avulso e fallback do menu | `rofi/redemoinho.rasi` gerado | sem virar o menu principal |
| yazi | navegação e operação de arquivos no terminal | `yazi/` com tema gerado | sem API própria de gerenciador de arquivos |
| dunst | notificação | config do dunst | sem segundo notificador |
| portais XDG | seletor de arquivo, compartilhamento de tela e integração do app | pacote do portal | sem portal privado ou por app |

Regras da superfície:

- Sway é o dono do layout e dos atalhos de janela; Waybar e menu não duplicam essa função.
- O menu de apps é o `nwg-menu` (decisão); o Rofi fica no `drun` avulso.
- O tema é um só, gerado de `brand/tokens.json`; cada superfície consome o artefato gerado, sem
  estilo próprio. A lista de superfícies e o que cada uma lê está em `ARCH.md`, seção **Tema e
  superfícies**.
- Abrir arquivo, pasta, URL ou app é tarefa do ambiente (XDG, yazi, atalho do Sway), não de um
  plugin de editor.
- A bandeja e o navegador fazem parte da superfície mesmo sendo apps de terceiro: o que o ambiente
  controla é a colocação, o tema e o contrato de abertura, não o código do app.

O Firefox é a superfície que tem interface, mas não dá para unificar por completo: o chrome (abas,
barra de ferramentas, menus) segue a paleta do tema nativo escolhido, não a paleta Redemoinho.
Unificar exigiria `userChrome.css`, descartado por decisão porque sobrescrevia o tema
e o papel de parede que a pessoa escolhia na interface. O Redemoinho não estiliza o Firefox. O `user.js` do perfil só fixa o papel de parede da nova aba
(`browser.newtabpage.activity-stream.newtabWallpapers.wallpaper`; ex.: `dark-blue` = `#031A3E`,
`blue`, `custom`), que também se troca na engrenagem da nova aba. O tema do chrome é escolhido em
`about:addons` → Temas (ex.: Blue); o Firefox grava o estado em `extensions.json`, não numa pref, e
o `user.js` não consegue ativá-lo sozinho. Não há CSS do Redemoinho no navegador.

## O que fica de fora

| item | motivo |
|---|---|
| app único de IDE no centro | contradiz o princípio: o fluxo passaria a pertencer a um produto, não ao ambiente |
| Electron quando existe alternativa nativa | GTK, Qt, terminal ou app do próprio Sway resolvem sem runtime extra; exceção exige motivo registrado, como já pede o `ARCH.md` |
| plugin de editor como centro do ambiente | plugin é opcional e do editor; não pode ser o contrato de navegação, build ou abertura de arquivo |
| distro ou compositor próprio | o alvo é Arch Linux base + Sway; manter fork de SO é custo sem ganho para o princípio |
| X11, GNOME e KDE/Plasma | não são suporte; o que existir deles é compatibilidade |
| navegador como sistema operacional | web app é superfície; o SO não depende de uma aba para funcionar |
| daemon, barramento ou API privada | o contrato é arquivo, pipe, D-Bus padrão, Wayland e XDG; sem socket ou servidor próprio |
| estado opaco como fonte da verdade | o que importa é arquivo texto versionado; banco ou imagem interna fica no app que o produziu |
| configuração só por GUI | config é texto no repo; GUI pode editar, mas o contrato é o arquivo |
| fluxo só de mouse ou com acorde | teclado e texto são a interface primária; mouse é apoio |
| tema por app | a fonte é `brand/tokens.json`; valor fixo em CSS/config de app é dívida |
| root para montar o ambiente | o ambiente é userland; root de máquina nasce na instância e é assunto de `ansible/` |

## O que aproveitar de projetos de SO-como-IDE

A referência é conceitual: pegar a ideia que sobrevive ao teste do tempo e descartar o que amarra o
ambiente a uma linguagem, a um kernel ou a um produto. Nenhum projeto abaixo é dependência.

### Acme e Plan 9

O que aproveitar:

- **nome e arquivo como interface**: no Plan 9, quase tudo é arquivo (`/net`, `/proc`, `/dev`), e o
  Acme trata texto e janela como objetos endereçáveis. A ideia útil é expor estado e ação por nome
  estável, legível e scriptável.
- **plumbing**: passar um texto de uma janela para outra por um contrato simples, em vez de um
  botão proprietário. No Redemoinho, o equivalente é pipe, arquivo, seleção e comando de terminal.
- **texto como formato universal**: log, saída de build, código e documentação são texto; a
  superfície não precisa de um formato binário para conversar.
- **comando por janela**: cada contexto tem seu shell e seu comando; não há um único processo que
  concentra tudo.

O que não copiar: exigir 9P como transporte, reescrever o kernel, o modelo de acorde de mouse e o
editor `sam` como contrato. O Redemoinho usa o que o Linux já oferece.

### Emacs

O que aproveitar:

- **buffer como superfície**: arquivo, terminal, saída de comando e documentação vivem no mesmo
  modelo de texto, o que reduz a troca de contexto.
- **extensível e self-documenting**: a configuração é texto versionado e a própria ferramenta
  explica o comando; descobrir não depende de manual externo.
- **teclado primeiro**: atalho, comando nomeado e minibuffer cobrem o fluxo sem mouse.
- **estado inspecionável**: o que está aberto e o que está rodando pode ser lido, não só clicado.

O que não copiar: um processo único dono de tudo, a dependência de Emacs Lisp e a configuração
monolítica que transforma o editor em sistema operacional. No Redemoinho o editor é uma peça.

### Oberon

O que aproveitar:

- **módulo com interface explícita**: fronteira pequena, contrato claro e implementação substituível;
  é a mesma direção de camadas e dono único por efeito do `ARCH.md`.
- **texto executável**: no Sistema Oberon, selecionar um comando num texto e executá-lo é parte da
  interface. A ideia útil é tratar comando como texto nomeado, não como botão escondido.
- **sistema pequeno**: pouca superfície, biblioteca enxuta e ausência de framework desnecessário.

O que não copiar: acoplar o SO a uma linguagem e a um compilador específicos, ou reproduzir o
gerenciador de janelas e o formato de módulo como dependência. A ideia de módulo e comando textual
vale; a implementação não.

### Smalltalk e Lively

O que aproveitar:

- **objeto vivo e edição no lugar**: mudar a config ou o tema e ver o efeito sem reiniciar todo o
  ambiente. O Redemoinho já faz isso no tema (`redemoinho theme` recarrega Sway e Waybar) e deve
  tratar recarga como regra, não exceção.
- **inspeção direta**: um objeto, uma janela ou um estado pode ser examinado no lugar, sem exportar
  para outro formato.
- **feedback imediato**: editar, aplicar e conferir no mesmo ciclo; o guest Arch + Sway existe para
  isso.

O que não copiar: imagem persistente que guarda todo o estado num blob opaco, dependência de um
ambiente de objetos proprietário e edição que só existe dentro da imagem. No Redemoinho o estado
persistente é arquivo texto e o efeito é reproduzível por script.

### Unix e outros

- **pipe e pequenas ferramentas**: cada comando faz uma coisa, compõe por texto e devolve código de
  saída; é o mesmo espírito de `tools/desktop/redemoinho-cli` e dos scripts de camada.
- **arquivo como contrato**: config declarativa, `Makefile`, `README` e `ARCH.md` valem mais que uma
  tela de configuração.
- **leitura sob demanda**: sem barramento nem processo residente; sinal acorda, estado vem por
  releitura (decisão já registrada em `ARCH.md`, seção **Eventos**).
- **Rio (Plan 9), NeXTSTEP e Xerox Star**: a lição comum é separar superfície de aplicação e manter
  abertura de arquivo, foco e janela como serviço do ambiente. Não há cópia de toolkit.

## Regras de desenho

| regra | consequência | o que reprova |
|---|---|---|
| a superfície é o ambiente | layout, barra, menu, terminal e navegador são contrato | desenhar o fluxo dentro de um app só |
| composição por contrato do SO | Wayland, XDG, D-Bus padrão, arquivo, pipe e código de saída | API, socket ou barramento privado |
| cada peça é substituível | trocar editor, terminal ou menu não muda o resto | acoplamento a plugin ou produto |
| estado em arquivo texto | config versionada, reproduzível e auditável | estado opaco como fonte da verdade |
| tema de fonte única | toda superfície consome `brand/dist/` | CSS, hex ou tema local |
| teclado e texto primeiro | atalho, comando nomeado e terminal | fluxo só de mouse ou acorde |
| editor é ferramenta | Neovim, micro e VS Code coexistem | plugin de editor como centro |
| abertura é do ambiente | XDG, yazi, atalho do Sway | abrir arquivo só pelo editor |
| userland | `$HOME`, `~/.config`, `~/.local` | root para montar o ambiente |
| testar no guest | Arch + Sway headless em VM | usar o desktop da pessoa como ambiente de teste |

## O que já existe

- Sway com layout e workspaces no padrão (Super+1..9), com atalhos declarados
  em `dotfiles/home/.config/sway/`.
- Waybar com módulos próprios (incluindo o estado de rede), barra de cima e de baixo e área de
  bandeja só para app de terceiro.
- `nwg-menu` como menu de apps e Rofi no `drun` avulso.
- Ghostty com tmux e zsh; yazi como gerenciador de arquivos no terminal.
- Neovim com LanguageTool do NAS, micro para escrita e VS Code como editor gráfico.
- Firefox com tema e papel de parede nativos (sem CSS do Redemoinho); Chromium como secundário e nos testes headless.
- dunst para notificação, `swaybg`/`swayidle`/`swaylock` para papel de parede, idle e bloqueio.
- Tema de fonte única em `brand/tokens.json`, gerado por `apps/brand-generator/theme/make_theme.py` e aplicado por
  `redemoinho theme`.
- Ambiente reproduzível por `dotfiles/bin/link-configs.sh` e `dotfiles/bin/apply-env.py`; apps
  declarados em [`docs/dotfiles/pkg/recommended-apps.md`](dotfiles/pkg/recommended-apps.md).
- Guest Arch + Sway em VM para validar o que é visual, sem tocar no desktop da pessoa.

## O que falta

Lacunas declaradas, candidatas a item; nenhuma delas é pré-requisito para o princípio acima.

- **registro de ações da superfície**: atalho do Sway, módulo da Waybar, item do nwg-menu e comando
  de terminal declaram a mesma ação em lugares diferentes; falta um contrato único de nome e
  comando, sem criar daemon.
- **abertura única**: não há regra documentada de "abrir este caminho no editor, no navegador ou no
  terminal" que valha para yazi, menu e terminal ao mesmo tempo; hoje cada um tem seu atalho.
- **plumbing entre superfícies**: seleção, caminho e saída de comando passam por clipboard e pipe,
  mas não há contrato escrito de como uma superfície entrega texto para outra.
- **comando como texto**: a ideia de Oberon (texto nomeado que executa) não tem equivalente no
  ambiente; o mais próximo é comando de shell e atalho do Sway.
- **recarga geral**: o tema recarrega Sway e Waybar; outras configs (menu, yazi, editor) não têm
  ciclo declarado de aplicar e conferir.
- **convenção de projeto**: a regra de workspace existe, mas não há manifesto de projeto que diga
  quais pastas, comandos e superfícies aquela tarefa usa.
- **status consultável**: a Waybar mostra estado, mas não há uma leitura única, por comando, do que
  está rodando e do que está quebrado.
- **teste de composição**: o freio cobre tema e links; não cobre a combinação de atalho, menu e
  abertura de arquivo. A validação visual continua no guest.

## Limites

- O desktop da pessoa não é ambiente de teste; o que é visual se valida no guest Arch + Sway do
  VM, headless. A decisão continua valendo.
- Este documento não instala pacote, não cria unit, não eleva privilégio e não substitui
  `dotfiles/` nem `ansible/`. Root de máquina nasce na instância.
- O alvo é Sway + Arch Linux base; Manjaro, EndeavourOS, X11, GNOME e KDE/Plasma são
  compatibilidade ou estão fora.
- O navegador e a bandeja fazem parte da superfície, mas continuam apps de terceiro: o ambiente
  controla colocação, tema e contrato de abertura, não o código deles.
- Sem app único de IDE: qualquer proposta que concentre edição, build, navegação, arquivo e terminal
  num só produto contradiz esta decisão e volta para o arquiteto.

## Referências

- Plan 9 e 9P: <https://9p.io/plan9/>
- Acme: <https://acme.cat-v.org/>
- Emacs, buffers e minibuffer: <https://www.gnu.org/software/emacs/manual/html_node/emacs/Buffers.html>
- Sistema Oberon: <https://people.inf.ethz.ch/wirth/Oberon/>
- Lively: <https://lively-kernel.org/>
- Smalltalk e Morphic: <https://pharo.org/>
