# dotfiles

Dono do ambiente de sistema desta máquina (hoje Manjaro; o alvo é Arch Linux base).
Reproduz o estado do ambiente a partir de uma pasta: `clone → decrypt → apply`.

Contrato da pasta (responsabilidade, proibições, donos de efeito e caminhos-chave): [`architecture.md`](../architecture.md).

O desktop como IDE no SO (Sway, Waybar, bandeja, navegador e terminal como superfície, sem app
único de IDE) está em [`../linux-ide.md`](../linux-ide.md).

> **Onde esta pasta mora:** em `~/Repos/redemoinho/dotfiles/`, versionada no repo
> `redemoinho` (o remote de produção é o repo público no GitHub; o NAS puxa por HTTPS público).
> O histórico de onde ela já morou é o do git.
>
> O versionamento é o do repo `redemoinho`; o checkout é a pasta primária do ambiente.
>
> Os ponteiros do `$HOME` para cá são feitos por `bin/link-configs.sh`. Mover esta pasta sem
> re-rodar o script deixa o shell **e** o terminal pendurados, foi o que qualquer
> mudança de pasta exigiu.
>
> **O layout mudou:** a pasta passou a espelhar o `$HOME` em `home/`, sem nome de
> usuário no caminho (`home/.zshrc` é `~/.zshrc`; `home/user/.zshrc` amarraria o repo ao nome do
> usuário e quebraria num clone novo). Os antigos `ghostty/`, `applications/` e
> `bin/ghostty-atividade` viraram o caminho de destino inteiro: `home/.config/ghostty/…`,
> `home/.local/share/applications/…`, `home/.local/bin/…`. Com isso o destino de um arquivo
> passou a ser o caminho dele, e a tabela de links, que era declarada no script **e** repetida
> aqui, morreu.

## O que mora aqui

| caminho | papel |
|---|---|
| `env/manifest.yaml` | fonte declarativa de **todos** os alvos do ambiente (`input-method`, `ssh-agent`, `claude-settings`, `code-flags`, `vscode-settings`); valores `${NOME}` vêm da seção `env:` de `instance/redemoinho.yaml` (seção *Manifesto de env*). Valores simples inline, segredos referenciados como `@<key>` |
| `instance/dotfiles/secrets.enc.yaml` | cofre sops + age, na instância (fora do git público) |
| `bin/apply-env.py` | o engine: resolve o manifest e escreve/mescla os alvos, de forma idempotente |
| `bin/link-configs.sh` | (re)aponta todo ponteiro do `$HOME` para esta pasta e para a instância (idempotente; `--dry-run` só mostra) |
| `shell/redemoinho.zsh` | o mínimo do shell que o Redemoinho exige; a pessoa o importa no próprio `.zshrc` (seção *O que é pessoal*) |
| `bin/pkg-snapshot.sh` | regenera `dotfiles/pkg/pkglist.txt` e `pkglist-aur.txt` a partir do banco local do pacman (veja [`pkg/package-lists.md`](pkg/package-lists.md)) |
| `dotfiles/pkg/pkglist.txt` · `pkglist-aur.txt` | snapshots dos pacotes instalados explicitamente nesta máquina (repositórios oficiais / AUR), escritos por `bin/pkg-snapshot.sh`; são definição da máquina e vivem no público |
| `pkg/arch-base.txt` | pacotes Arch curados do desktop Redemoinho; o alvo, sem pacote de derivado |
| [`docs/dotfiles/pkg/recommended-apps.md`](pkg/recommended-apps.md) | lista pública dos apps que compõem o desktop e o celular, por categoria e estado; declaração do ambiente, não inventário |
| `home/` | **o material público**: espelha o `$HOME`, e o destino de um arquivo é o caminho dele. Hoje: `home/.zshrc` (o shell: zsh + oh-my-zsh e o gosto da pessoa) e `home/.zprofile` (importa `environment.d` para o Sway); `home/.config/ghostty/` (fonte, `maximize`, `copy-on-select = both` para o Shift+arrastar copiar do TUI, o tema `redemoinho`); `home/.config/nvim/init.lua` (LSP do LanguageTool via `ltex-ls-plus`, apontando para `services/local-server/languagetool`; Python com destaque nas cores do terminal e autocomplete via `pyright`) e `home/.config/nvim/ltex/` (regras desativadas e falsos positivos, por idioma; o dicionário pt-BR é pessoal e vive na instância); `home/.config/micro/` (o editor de escrita, com o tema `writing`, o plugin de revisão e a impressão); `home/.config/sway/`, `waybar/`, `i3blocks/`, `rofi/` e `swaylock/` (o desktop compacto, tipografia de leitura e barras densas, na paleta Redemoinho; Sway, Waybar, Rofi e a tela de bloqueio com arquivos gerados por `apps/brand-generator/theme/make_theme.py`); `home/.config/gtk-{3,4}.0/gtk.css` (GTK na paleta Luna); `home/.config/yazi/` (`yazi.toml`, `theme.toml` gerado, `package.toml`/`keymap.toml`, que fixam o plugin `mount` na tecla `M`, e `init.lua` + `plugins/uncommitted.yazi`, que escurece o nome do que não está commitado, inclusive ignorado); `home/.local/bin/redemoinho theme` (aplica o tema todo de uma vez); `home/.local/bin/gamer-session` (gamescope + Steam Big Picture do usuário `gamer`,, instalado em `/usr/local/bin` pelo `ansible/files/trusted-device/bin/setup-gamer.sh`); `home/.local/bin/vi` e `vim` (shims que dão `exec nvim "$@"`, para o yazi e programas que abrem o editor fora do shell) |
| `home/.local/bin/xclip` · `home/.local/bin/xsel` | pontes do uso comum de xclip/xsel no X11 para o clipboard Wayland (seção *Clipboard*) |
| `home/.local/bin/clipboard-menu` | seletor do histórico do clipboard no Rofi, em `Super+Shift+V` (seção *Clipboard*) |
| `home/.config/systemd/user/cliphist.service` · `home/.config/systemd/user/wl-clip-persist.service` | histórico e persistência do clipboard Wayland, iniciados pelo Sway (seção *Clipboard*) |

A divisória é uma só: **`home/` é o que o sistema executa e lê; `bin/` é o que escreve.** Por isso
`apply-env.py` e `link-configs.sh` moram em `bin/` e nunca são linkados, enquanto scripts do
usuário moram em `home/.local/bin/`.

Alvos implementados até agora: `settings_json` (mescla `vars` num arquivo JSON e remove as chaves de
`remove`, preservando o resto), `environmentd` (dono de um arquivo `~/.config/environment.d/*.conf`),
`env_file` (dono de um `.env` consumidor `KEY=VALUE`, dotenv-safe) e `flags_file` (dono de um
arquivo de flags de CLI em linhas literais, por exemplo `~/.config/code-flags.conf`, que fixa o VSCode
no X11 para que `GTK_IM_MODULE=cedilla` valha e `'`+`c` componha `ç`).

O alvo `claude-settings` (manifesto da instância) só **remove** `env` e `model` de `~/.claude/settings.json`:
o `claude` puro precisa usar a assinatura Claude (OAuth), sem variável de provedor no shell nem no
JSON padrão. DeepSeek e OpenRouter são escolhidos por chamada pelo alias com o próprio
JSON (`ccds` → `settings.deepseek.json`, `ccor` → `settings.openrouter.json`). `environmentd` e
`env_file` estão sem uso hoje: o `env_file` perdeu seu único alvo (`~/bill/scripts/.env`), e o `claude.conf` sob `environment.d` foi removido para que nenhum
`ANTHROPIC_*` vaze para a sessão gráfica. Alvos futuros (shell/zsh) entram como handlers novos.

## Segredos

O `instance/dotfiles/secrets.enc.yaml` é o cofre sops + age; mora na instância e nunca no repo público.

A chave privada do age mora em `~/.config/sops/age/keys.txt`, fora de todo repositório. É a única
coisa que nunca viaja, e nada aqui a toca.

Escrever no cofre: `redemoinho secrets request <chave>`.

## O shell (zsh + oh-my-zsh)

O `.zshrc` é público e vive em `home/.zshrc`; o `bin/link-configs.sh` o linka em `~/.zshrc`. Ele carrega
o oh-my-zsh de `$ZSH/.oh-my-zsh` (tema `robbyrussell`, plugins `git` e `docker`), e o resto é o gosto da
pessoa: aliases, caminhos de disco, PATH de agente, jogos e Wine. O pacote `zsh` está em
`pkg/arch-base.txt`.

O clone do oh-my-zsh é do Ansible, não do `dotfiles/`: a tag `ohmyzsh` da role `trusted_device_dotfiles` clona
`https://github.com/ohmyzsh/ohmyzsh.git` em `~/.oh-my-zsh` só quando falta (`git clone --depth=1`). Depois
disso quem atualiza é a pessoa, com `omz update`; o repo não mexe no clone que já existe. A rede fica na
ansible porque o `dotfiles/` não faz chamada de rede. O `.zshrc` não cai calado num prompt sem tema se o
clone faltar: ele avisa e segue, para um clone novo continuar utilizável antes do deploy.

```sh
redemoinho deploy desktop --tags ohmyzsh     # instala o clone que falta (sem sudo)
```

Sem Ansible, o passo é o mesmo à mão:

```sh
git clone --depth=1 https://github.com/ohmyzsh/ohmyzsh.git ~/.oh-my-zsh
```

O `shell/redemoinho.zsh` continua sendo o mínimo que as ferramentas do repo exigem: PATH de
`~/.local/bin` (`waybar-top`, `sway-*`, `vi`/`vim`, `ai-agent`), `stty -ixon` (o Ctrl+S do micro) e o
`fpath` das completions do atchi. O `.zshrc` público já traz as três linhas; quem escreve um `.zshrc`
próprio importa o arquivo antes do `source $ZSH/oh-my-zsh.sh` (o compinit precisa ver o `fpath`):

```sh
source ~/Repos/redemoinho/dotfiles/shell/redemoinho.zsh
```

Com o checkout em outro lugar, use a variante com `REDEMOINHO_ROOT`, que a pessoa exporta apontando para a
raiz do checkout (o repo não define essa variável):

```sh
source "$REDEMOINHO_ROOT/dotfiles/shell/redemoinho.zsh"
```

O que continua fora do público é segredo e dado pessoal irredutível: o cofre
(`instance/dotfiles/secrets.enc.yaml`), a chave age e o dicionário/falsos positivos do corretor
(`instance/dotfiles/home/.config/nvim/ltex/`). Um `.zshrc` que a pessoa queira manter fora do repo ainda
pode viver em `instance/dotfiles/home/.zshrc`; a instância vence no mesmo caminho.

Depois de mudar algo na instância, rode `bin/link-configs.sh`; `--dry-run` mostra o que seria linkado de
cada árvore, sem tocar no `$HOME`.

## Manifesto de env: público e da instância

O `env/manifest.yaml` público traz só os alvos do ambiente (`input-method`, `ssh-agent`). Os alvos de gosto
e dado da pessoa (`claude-settings`, `code-flags`, `vscode-settings`) vivem em
`dotfiles/env/manifest.yaml`. O `bin/apply-env.py` lê o manifesto público e usa `env:` de `instance/redemoinho.yaml`;
vence num id repetido, e os ids novos dela entram depois dos públicos. Sem instância, só o público roda.

A instância é achada nesta ordem: `--instance CAMINHO` (um arquivo, ou a raiz `instance/`), a variável
`REDEMOINHO_CONFIG` e o `instance/redemoinho.yaml` do checkout. Caminho dado
por flag ou variável tem de existir; o padrão pode faltar. `--dry-run` mostra a origem (`public` ou
`instance`) de cada alvo, sem escrever nada. Id duplicado no mesmo arquivo, id ausente ou YAML ruim param
a execução com o arquivo e a linha, sem imprimir o conteúdo.

## Links

O `bin/link-configs.sh` aponta **todo arquivo sob `home/`** para o caminho correspondente no `$HOME`,
e também **todo arquivo sob `instance/dotfiles/home/`** da instância privada (a pasta `instance/` na raiz
do checkout, fora do git público). Se o mesmo caminho existe nas duas, vale a instância: é assim que o
pessoal chega ao `$HOME` sem entrar no público. Sem a pasta da instância, o script só linka o público.
A árvore *é* a referência: não há tabela para manter em sincronia, nem lista de ignorados; tudo sob
`home/` ou sob a `instance/dotfiles/home/` é material, e nada fora dessas duas é linkado.

`bin/link-configs.sh --dry-run` mostra o que faria nas duas árvores e não muda nada.

Para ligar só parte do material, `--only PREFIXO` (repetível, também na forma `--only=PREFIXO`) filtra
pelo caminho relativo a `home/`, nas duas árvores, e vale com `--dry-run`. O prefixo é texto puro, então
`--only .config/sway` pega `.config/sway/…` e `--only .local/bin/sway-` pega `sway-menu`. Um prefixo vazio,
absoluto, ou que não case nenhum arquivo sai com erro (exit 2) antes de tocar no `$HOME`. Sem `--only`, o
comportamento é o de sempre:

```sh
bin/link-configs.sh --only .config/sway --only .local/bin/sway-
```

Os arquivos são linkados um a um, nunca um diretório inteiro. É isso que mantém `~/.config/ghostty/`
um diretório real em vez de um symlink para o repo, porque o Ghostty escreve `crash/` ali e isso não
pode cair dentro do repositório.

É idempotente, e `--force` faz backup e substitui o que divergir. Dois casos dispensam `--force`,
ambos consequência de uma mudança de lugar: um symlink apontando para o repo é re-apontado mesmo
quando está pendurado (que é exatamente o que sobra ao mover um arquivo), e um ancestral que é
symlink para o repo é substituído por um diretório real; sem isso, linkar dentro dele escreveria o
symlink dentro do próprio repositório.

Reinstalar o oh-my-zsh sobrescreve `~/.zshrc`; restaure o link rodando o script de novo. O clone do
oh-my-zsh em si não é linkado: quem o garante é a tag `ohmyzsh` da role `trusted_device_dotfiles` (só quando
falta). Mover um arquivo dentro de `home/`, ou mover o próprio `dotfiles/`, exige a mesma
re-execução: os ponteiros seguem o caminho, não o arquivo.

## Claude Code (`~/.claude`)

Apagar a `~/.claude` e recomeçar é um teste de idempotência do harness. O que volta, e por quem:

| o que | quem recria |
|---|---|
| hooks do gate, `permissions.deny` e `sandbox` no `settings.json` | `redemoinho harness update` (passo "Hooks do Claude Code": `redemoinho hooks install`); cria o arquivo se faltar, junta com o que existe e guarda `settings.json.bak-workspace` |
| harness instalado, `security/`, settings por perfil e o link `~/.local/bin/redemoinho` | `redemoinho harness update` (fora da `~/.claude`) |
| `CLAUDE.md` global (aponta para o `AGENTS.md`) e os hooks `block-godot-window.py` e `godot-capture-sandbox.sh` | kit público: `home/.claude/`, ligado por `bin/link-configs.sh` |
| seleção do tema (`theme`) | kit público: alvo `claude-theme` do `env/manifest.yaml`, via `bin/apply-env.py` |
| arquivo do tema `~/.claude/themes/redemoinho.json` | `redemoinho theme` (gera `brand/dist/` e copia); o update não o cria |
| preferências, plugins habilitados, marketplaces extras, atribuição de commit e `autoMode` | alvo `claude-settings-prefs` de `dotfiles/env/manifest.yaml` |

O `harness update` com o gate ligado **não** escreve o `CLAUDE.md` (o shim só existe com `manage: false`)
e **não** instala tema nem hooks próprios. Ele nunca guarda credencial.

Ordem de restauração, numa linha (a pessoa roda; nada disso exige root nem `sops`):

```sh
bash dotfiles/bin/link-configs.sh --only .claude && python3 dotfiles/bin/apply-env.py --target claude-theme && python3 dotfiles/bin/apply-env.py --target claude-settings-prefs && redemoinho harness update
```

O arquivo do tema é do `redemoinho theme`, que aplica o tema do desktop inteiro; rode-o à parte se quiser
o tema do Claude Code de volta. Os dois `apply-env` só trocam as chaves que declaram; `hooks`, `permissions` e `sandbox` do gate ficam
como estão, e rodar de novo não muda nenhum byte. `--dry-run` mostra o que mudaria. O `apply-env` só
decifra o cofre quando um alvo escolhido usa `@chave`, então a restauração dispensa a chave age.

Pendente (backlog #435): o hook de bloqueio do Godot não é registrado de novo no `settings.json`
(o registro é um item de array junto com os do gate; falta uma etapa declarativa de hooks de usuário).
Até lá, ele volta como arquivo mas fica sem efeito.

### O que não se recupera

Estes itens não vão para o repo (credencial, histórico ou dado de sessão); só voltam do backup em tar:

- login: `.credentials.json` (entre de novo com `claude`, ou restaure do tar);
- histórico de prompts (`history.jsonl`), transcrições e memória por projeto (`projects/`), `sessions/`,
  `plans/`, `paste-cache/`, `file-history/`, `session-env/`, `shell-snapshots/` e `tasks/`;
- cache e dado de plugins (`plugins/`): o Claude Code baixa de novo na primeira sessão, a partir de
  `enabledPlugins` e dos marketplaces; a versão exata instalada não é fixada;
- perfis antigos `settings.*.json` e os `settings.json.bak-*`: o perfil novo é gerado pelo update; os
  antigos podem ter token de provedor e por isso não entram em nenhum repo;
- `skills/synced`, `ssh/`, `uploads/`, `downloads/`, `jobs/`, `rm-guard/`, `telemetry/` e `daemon*`: estado
  da ferramenta, recriado ou descartável.

## Uso

```sh
bin/apply-env.py --show      # resolve + print vars, secrets masked
bin/apply-env.py --dry-run   # preview writes/removals, change nothing
bin/apply-env.py             # apply all targets (idempotent)
bin/apply-env.py --target claude-settings
```

## Tema do desktop

`home/.local/bin/redemoinho theme` gera o `brand/dist/` a partir de `brand/tokens.json`
e aplica Sway, Waybar, Rofi, Ghostty, GTK, KDE e as fontes do `kdeglobals`. Ele faz backup
do que não for symlink antes de trocar e recarrega Sway/Waybar. O Firefox é opcional (`--firefox`)
porque mexe no `user.js` e no `userChrome.css` do perfil.

```sh
redemoinho theme              # aplica e recarrega
redemoinho theme --dry-run    # mostra o que faria
redemoinho theme --no-reload  # aplica sem recarregar
redemoinho theme --firefox    # instala o user.js e o userChrome.css
```

Mudar um alvo ou valor é uma edição em dois passos:

1. Edite `env/manifest.yaml`. Para segredo, **não há interface suportada agora** (ver
   *Segredos*); nunca edite nem manipule valor de segredo à mão.
2. Rode `bin/apply-env.py` de novo (ou `--target <name>` para um alvo).

Se um alvo `environmentd` for adicionado de novo, os valores dele só alcançam apps gráficos no
próximo login (logout/login).

## Clipboard

O clipboard do desktop é um só: o do Wayland, servido por `wl-clipboard`
(`wl-copy`/`wl-paste`). Não existe clipboard manager de X11 nem Klipper; o que chega por outro
caminho é traduzido para esse clipboard.

| peça | papel |
|---|---|
| `wl-clipboard` (`wl-copy`/`wl-paste`) | dono do clipboard Wayland; é o que os apps nativos e o Ghostty usam |
| `cliphist` (`home/.config/systemd/user/cliphist.service`) | grava cada mudança da seleção regular num banco local (`$XDG_CACHE_HOME/cliphist/db`), texto e imagem; `cliphist list`/`cliphist decode` alimentam o seletor |
| `wl-clip-persist` (`home/.config/systemd/user/wl-clip-persist.service`) | relê e reexpõe o conteúdo copiado para ele sobreviver ao fechamento do app de origem; só o clipboard regular |
| `home/.local/bin/xclip` · `xsel` | pontes do uso comum de xclip/xsel: traduzem `-selection clipboard`, `-o`, `-in`, `-l`, `-t`, stdin/stdout e arquivos para `wl-copy`/`wl-paste`; sem `WAYLAND_DISPLAY` caem no binário real `/usr/bin/xclip`/`/usr/bin/xsel` |
| `home/.local/bin/clipboard-menu` | `cliphist list` no `rofi -dmenu`; escolhe, `cliphist decode` e `wl-copy`. Texto e imagem; sem `cliphist` mostra o erro no Rofi |

As duas units não são habilitadas no login: quem as inicia é o `redemoinho-sway.conf`, depois de
importar o `WAYLAND_DISPLAY` da sessão no gerenciador do systemd. Isso evita subir antes de existir
socket Wayland; sem a sessão, elas não têm o que observar. Cada uma tem `Restart=on-failure`. Os
pacotes `cliphist` e `wl-clip-persist` estão em `pkg/arch-base.txt`.

O Ghostty permite **ler** por OSC 52 (`clipboard-read = allow`): é como o Claude Code lê o clipboard. A
**escrita** fica em `clipboard-write = deny`: no Ghostty 1.4 (GTK) uma escrita por OSC 52 deixa o
cache de formatos do GDK velho e o Ctrl+Shift+V para de colar, mesmo com o conteúdo no clipboard
(`wl-paste` lê, o Ghostty não vê). Acontece no Sway também, não é só o Klipper do KDE; ver
ghostty#13903 e ghostty#14932. O Claude Code dentro da sessão de IA copia por `xclip`; o wrapper em
`~/.local/bin` tem precedência no PATH dos agentes e leva essa cópia ao mesmo clipboard Wayland.
Cópia de TUI que dependa só de OSC 52 não chega ao clipboard; selecionar com Shift+arrasto copia
nativo.

### Aplicar e validar

Depois de `bin/link-configs.sh` (que linka os wrappers e as units), a sessão atual ainda não conhece
as units novas; numa sessão nova o Sway já as sobe. Para aplicar agora, sem esperar logout:

```sh
systemctl --user daemon-reload
systemctl --user start wl-clip-persist.service cliphist.service
systemctl --user status wl-clip-persist.service cliphist.service
```

Conferir o clipboard e a ponte:

```sh
printf 'teste wayland\n' | wl-copy
wl-paste
printf 'teste xclip\n' | xclip -selection clipboard
xclip -selection clipboard -o
```

Na interface: `Super+Shift+V` abre o histórico; copie um texto e uma imagem e veja os dois no
seletor. Copie no Claude Code (dentro da sessão de IA) e cole de volta; feche o app de origem depois de copiar
e confira que o conteúdo continua no clipboard.

Limitações da ponte: `xclip`/`xsel` só traduzem o uso comum. Opções avançadas do X11
(transferência incremental, múltiplos alvos, `-filter`), a seleção `secondary` e o `-l` do xclip não
têm equivalente e são aceitas/ignoradas ou mapeadas para o clipboard regular. Apps XWayland que
guardam a seleção no X11 não são sincronizados; a ponte é do comando `xclip`/`xsel`, não do
protocolo.

## Listas de pacotes

`dotfiles/pkg/pkglist.txt` e `pkglist-aur.txt` são **snapshots desta máquina**, e saíram do
repo público: vivem só na instância privada. O conjunto de pacotes
instalados explicitamente (repositórios oficiais e AUR) no dia em que a lista foi congelada. Eles
servem para reconstruir esta instalação, não para descrever o desktop Redemoinho; por isso o
snapshot carrega pacotes de derivado, KDE, jogos e hardware desta máquina.

O alvo do desktop é `pkg/arch-base.txt`: uma lista curada de **pacotes Arch** necessários ao Sway,
Waybar, Ghostty, Rofi (o menu de apps), GTK, Firefox, fontes, `librsvg`, `imagemagick`,
o clipboard Wayland (`wl-clipboard`, `cliphist`, `wl-clip-persist`) e o apoio do tema e da barra.
Ela não tem `manjaro-*`, `endeavouros-*` nem qualquer pacote de derivado; Manjaro e EndeavourOS são
compatibilidade, não dependência. Numa instalação Arch Linux base:

```sh
sudo pacman -S --needed - < pkg/arch-base.txt
```

O AUR (`dotfiles/pkg/pkglist-aur.txt`) e o snapshot completo da máquina ficam fora do alvo: o desktop novo não
depende deles. Depois dos pacotes, os passos são os de *Bootstrap* e *Tema do desktop* abaixo.

Para reconstruir esta máquina a partir do snapshot:

```sh
sudo pacman -S --needed - < dotfiles/pkg/pkglist.txt      # repositórios oficiais
yay -S --needed - < dotfiles/pkg/pkglist-aur.txt          # AUR
```

Os snapshots são regerados pelo `bin/pkg-snapshot.sh`, que grava na instância (`$REDEMOINHO_INSTANCE`,
ou `instance/` na raiz do checkout) e lê o banco local do pacman
(`pacman -Qqen` para os repositórios oficiais e `pacman -Qqem` para o AUR), ordena em `LC_ALL=C`
e remove repetição. Numa máquina sem mudança os arquivos saem idênticos, e o script não pede
elevação: só lê o banco e regrava `pkg/`.

```sh
bin/pkg-snapshot.sh            # regrava os dois snapshots
bin/pkg-snapshot.sh --dry-run  # mostra o que mudaria, sem escrever
bin/pkg-snapshot.sh --check    # sai 1 se algum snapshot estiver velho
```

Onde a lista vive, como gerar e o que fazer sem a pasta da instância está em
[`pkg/package-lists.md`](pkg/package-lists.md).

O `pkg/arch-base.txt` fica de fora: é alvo declarado do desktop Arch, não snapshot da máquina, e o
script nunca o toca. O teste da pasta (`tests/dotfiles/home/.local/bin/test_pkg_snapshot.py`) usa um
`pacman` falso no `PATH` e não consulta o banco real. Os snapshots anteriores a este mecanismo
seguem congelados na data que carregam até a próxima execução do script.

## Apps recomendados

[`docs/dotfiles/pkg/recommended-apps.md`](pkg/recommended-apps.md) é a lista pública dos apps que compõem o
desktop e o celular, por categoria e estado. Ela não é inventário e não substitui `pkg/arch-base.txt`: o `arch-base.txt` diz
o que instalar; a lista diz o que é app do ambiente e por quê.

A config do micro (`home/.config/micro/`) e o gerenciador de rede apontam para ela. O gerenciador é
o NetworkManager, que atende o desktop; o estado da rede aparece no módulo `network` da Waybar e a
escolha da rede abre pelo `nmtui`. O pacote `networkmanager` está no `pkg/arch-base.txt`.

## Rede

O NetworkManager é o gerenciador único do desktop e do guest; `iwd` e `iwgtk` não entram, porque
criariam um segundo gerenciador. O estado (wifi, cabo, desconectado) é o módulo `network` da Waybar,
com glifo da Nerd Font e a cor de ícone dos tokens; o clique abre o `nmtui` no Ghostty para escolher
a rede. O `nm-applet` saiu: a bandeja (`tray`) fica só para app de terceiro (SNI), com o ícone
oficial. Não há mais linha de start do applet no `home/.config/sway/redemoinho-sway.conf`, e o
pacote `network-manager-applet` saiu do `arch-base.txt`.

Depois de uma queda, quem reconecta é o perfil do NetworkManager, não o módulo. Confira e ajuste:

```sh
nmcli -f NAME,TYPE,ACTIVE,AUTOCONNECT connection show
nmcli connection modify "<perfil>" connection.autoconnect yes
nmcli connection modify "<perfil>" connection.autoconnect-retries 0
nmcli connection up "<perfil>"
```

`autoconnect-retries 0` tenta para sempre; o padrão do NetworkManager é desistir depois de quatro
tentativas. O perfil de wifi criado pelo instalador já nasce com `autoconnect=yes`, então o comando
serve para conferir e corrigir perfil antigo. A interface precisa aparecer como gerenciada pelo
NetworkManager (`nmcli device status` não pode mostrar `unmanaged`); esse estado é da máquina, não há
arquivo de `/etc` no repo.

## Bootstrap (máquina nova)

```sh
sudo pacman -S --needed age sops zsh
git clone https://github.com/org-exemplo/redemoinho.git ~/Repos/redemoinho
# restore your age key to ~/.config/sops/age/keys.txt (chmod 600), then:
cd ~/Repos/redemoinho/dotfiles
bin/link-configs.sh          # points $HOME at this folder
bin/apply-env.py             # writes the manifest's targets
git clone --depth=1 https://github.com/ohmyzsh/ohmyzsh.git ~/.oh-my-zsh   # or: redemoinho deploy desktop --tags ohmyzsh
```

O `.zshrc` público já carrega o oh-my-zsh; sem o clone ele avisa no stderr e segue, então a ordem
entre os passos não deixa a máquina sem shell.

Depois do bootstrap, o yazi ainda precisa de `ya pkg install`: ele baixa (com rede) o plugin `mount`
que o `home/.config/yazi/package.toml` fixa em `rev`/`hash`. O `$HOME/.config/yazi/plugins/` que o
comando cria é estado da máquina, não versionado. O `ya pkg` reescreve o `package.toml` a cada
`install`/`add`/`upgrade` (e não preserva comentário), então esse arquivo é dele.

[sops]: https://github.com/getsops/sops [age]: https://age-encryption.org/
