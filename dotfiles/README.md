# dotfiles

Owner of the OS environment for this machine (currently Manjaro; the target is Arch Linux base).
Reproduces env state from one folder: `clone → decrypt → apply`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

> **Onde esta pasta mora (30/11/2026):** em `~/Repos/redemoinho/dotfiles/`, versionada no repo
> `redemoinho` (o remote de produção é o repo público no GitHub; o NAS puxa por deploy key, ).
> Até 29/11/2026 era `Config/` da pasta de trabalho, e antes disso
> (2026-09-27) morava dentro da instância antiga. Ela nasceu como `dotfiles/`; morou na raiz do
> `~/Infraestrutura`, virou repo próprio (`Fulano Exemplo/dotfiles`), virou pasta comum dentro da
> sandbox `bill` (`infra/dotfiles/`, 2026-09-18), e quando a sandbox foi aposentada, em 25/09, foi
> para `~/Infraestrutura/dotfiles/`. Em 2026-09-27 veio para cá junto com a config do Ghostty, e
> **o nome `dotfiles` morreu**: o que vivia dentro dele viveu dentro de `Config/` até voltar a se
> chamar `dotfiles/` (29/11/2026).
>
> O versionamento é o do repo `redemoinho`; o checkout é a pasta primária do ambiente.
>
> Os ponteiros do `$HOME` para cá são feitos por `bin/link-configs.sh`. Mover esta pasta sem
> re-rodar o script deixa o shell **e** o terminal pendurados, foi o que a mudança de 2026-09-27
> exigiu, como a de 25/09 antes dela.
>
> **O layout mudou em 2026-09-29:** a pasta passou a espelhar o `$HOME` em `home/`, sem nome de
> usuário no caminho (`home/.zshrc` é `~/.zshrc`; `home/user/.zshrc` amarraria o repo ao nome do
> usuário e quebraria num clone novo). O que antes era `ghostty/`, `applications/` e
> `bin/ghostty-atividade` virou o caminho de destino inteiro: `home/.config/ghostty/…`,
> `home/.local/share/applications/…`, `home/.local/bin/…`. Com isso o destino de um arquivo
> passou a ser o caminho dele, e a tabela de links, que era declarada no script **e** repetida
> aqui, morreu.

## What lives here

| path | role |
|---|---|
| `env/manifest.yaml` | declarative source of truth: which vars go to which target. Plain values inline, secrets referenced as `@<key>` |
| `secrets.enc.yaml` | secret values, encrypted with [sops] + [age]. Stays in the folder and **is committed**, see *Secrets* |
| `bin/apply-env.py` | the engine: resolves the manifest and writes/merges targets, idempotently |
| `bin/link-configs.sh` | (re)link every `$HOME` pointer to this folder (idempotent) |
| `pkg/pkglist.txt` · `pkglist-aur.txt` | snapshots of explicitly-installed packages on this machine (official repos / AUR); machine data, not the desktop target |
| `pkg/arch-base.txt` | curated Arch packages of the Redemoinho desktop; the target, with no derivative package |
| `home/` | **o material**: espelha o `$HOME`, e o destino de um arquivo é o caminho dele. Hoje: `home/.zshrc`; `home/.config/ghostty/` (font, `maximize`, o tema `redemoinho`); `home/.config/nvim/init.lua` (LSP do LanguageTool via `ltex-ls-plus`, apontando para `services/languagetool`) e `home/.config/nvim/ltex/` (dicionário, regras desativadas e falsos positivos, por idioma); `home/.config/sway/`, `waybar/`, `i3blocks/` e `rofi/` (o desktop compacto, cara de terminal, na paleta Redemoinho; Sway, Waybar e Rofi com arquivos gerados por `brand/make_theme.py`); `home/.config/gtk-{3,4}.0/gtk.css` (GTK na paleta Luna); `home/.config/yazi/` (`yazi.toml`, `theme.toml` gerado e `package.toml`/`keymap.toml`, que fixam o plugin `mount` na tecla `M`); `home/.local/bin/redemoinho-theme` (aplica o tema todo de uma vez); `home/.local/bin/vi` e `vim` (shims que dão `exec nvim "$@"`, para o yazi e programas que abrem o editor fora do shell) |

A divisória é uma só: **`home/` é o que o sistema executa e lê; `bin/` é o que escreve.** Por isso
`apply-env.py` e `link-configs.sh` moram em `bin/` e nunca são linkados, enquanto scripts do
usuário moram em `home/.local/bin/`.

Targets implemented so far: `settings_json` (merge `vars` into a JSON file and drop keys in
`remove`, preserving everything else), `environmentd` (own a `~/.config/environment.d/*.conf`
file), `env_file` (own a consumer `KEY=VALUE` `.env`, dotenv-safe), `flags_file` (own a
literal-lines CLI flags file, e.g. `~/.config/code-flags.conf`, which pins VSCode to X11 so
`GTK_IM_MODULE=cedilla` applies and `'`+`c` composes `ç`).

The `claude-settings` target only **removes** `env` and `model` from `~/.claude/settings.json`:
plain `claude` must use the Claude subscription (OAuth), with no provider variable in the shell or
in the standard JSON. DeepSeek and OpenRouter are selected per invocation by the alias with its own
JSON (`ccds` → `settings.deepseek.json`, `ccor` → `settings.openrouter.json`). `environmentd` and
`env_file` are currently unused: `env_file` lost its only target (`~/bill/scripts/.env`) on
2026-09-27, and the `claude.conf` under `environment.d` was removed on 2026-11-04 so no
`ANTHROPIC_*` leaks into the graphical session. Future targets (shell/zsh) plug in as new
handlers.

## Secrets

`secrets.enc.yaml` is the sops + age vault. It stays in this folder (`bin/apply-env.py` resolves
it as `REPO_ROOT/secrets.enc.yaml`, so taking it away breaks the engine) and it **is committed**,
like every other encrypted thing here. The rule is *encrypted is not sensitive*: what never goes up
is a secret **in the clear**.

The age private key lives at `~/.config/sops/age/keys.txt`, outside every repository. It is the one
thing that never travels, and nothing here touches it.

One gap, still open: **there is no supported way to *write* to the vault.** The interface this
README used to name, `os/manage_secrets.py`, lived in the retired `bill` sandbox. Rotating or
adding a value is an open problem.

## Links

`bin/link-configs.sh` links **every file under `home/`** to the matching path in `$HOME`. The tree
*is* the reference: there is no table to keep in sync, and no ignore list either, everything under
`home/` is material, and nothing outside it is ever linked.

Files are linked one by one, never a directory as a whole. That is what keeps `~/.config/ghostty/` a
real directory instead of a symlink into the repo, because Ghostty writes `crash/` there and that
must not land inside the repository.

It is idempotent, and `--force` backs up and replaces anything that diverges. Two cases need no
`--force`, both of them consequences of a move: a symlink pointing into the repo is re-pointed even
when it is dangling (which is exactly what moving a file leaves behind), and an ancestor that is a
symlink into the repo is replaced by a real directory, without that, linking into it would write
the symlink inside the repository itself.

Reinstalling oh-my-zsh overwrites `~/.zshrc`, restore the link by re-running the script. Moving a
file inside `home/`, or moving `dotfiles/` itself, needs the same re-run: the pointers follow the
path, not the file.

## Usage

```sh
bin/apply-env.py --show      # resolve + print vars, secrets masked
bin/apply-env.py --dry-run   # preview writes/removals, change nothing
bin/apply-env.py             # apply all targets (idempotent)
bin/apply-env.py --target claude-settings
```

## Tema do desktop

`home/.local/bin/redemoinho-theme` gera o `brand/dist/` a partir de `brand/tokens.json`
e aplica Sway, Waybar, Rofi, nwg-menu, Ghostty, GTK e KDE. Ele faz backup do que não for symlink
antes de trocar e recarrega Sway/Waybar. O Firefox é opcional (`--firefox`) porque mexe
no `user.js` do perfil.

```sh
redemoinho-theme              # aplica e recarrega
redemoinho-theme --dry-run    # mostra o que faria
redemoinho-theme --no-reload  # aplica sem recarregar
redemoinho-theme --firefox    # inclui userChrome/userContent/user.js
```

Changing a target or value is a two-step edit:

1. Edit `env/manifest.yaml`. For a secret, there is **no supported interface right now** (see
   *Secrets*), never edit or handle secret values by hand.
2. Re-run `bin/apply-env.py` (or `--target <name>` for one target).

If an `environmentd` target is ever added again, its values only reach graphical apps on the next
login (logout/login).

## Listas de pacotes

`pkg/pkglist.txt` e `pkg/pkglist-aur.txt` são **snapshots desta máquina**: o conjunto de pacotes
instalados explicitamente (repositórios oficiais e AUR) no dia em que a lista foi congelada. Eles
servem para reconstruir esta instalação, não para descrever o desktop Redemoinho; por isso o
snapshot carrega pacotes de derivado, KDE, jogos e hardware desta máquina.

O alvo do desktop é `pkg/arch-base.txt`: uma lista curada de **pacotes Arch** necessários ao Sway,
Waybar, Ghostty, Rofi, nwg-menu (o menu de apps), GTK, Firefox, fontes, `librsvg`, `imagemagick`
e o apoio do tema e da barra.
Ela não tem `manjaro-*`, `endeavouros-*` nem qualquer pacote de derivado; Manjaro e EndeavourOS são
compatibilidade, não dependência. Numa instalação Arch Linux base:

```sh
sudo pacman -S --needed - < pkg/arch-base.txt
```

O AUR (`pkglist-aur.txt`) e o snapshot completo da máquina ficam fora do alvo: o desktop novo não
depende deles. Depois dos pacotes, os passos são os de *Bootstrap* e *Tema do desktop* abaixo.

Para reconstruir esta máquina a partir do snapshot:

```sh
sudo pacman -S --needed - < pkg/pkglist.txt      # repositórios oficiais
yay -S --needed - < pkg/pkglist-aur.txt          # AUR
```

**Refreshing these lists has no mechanism right now.** `bill backup pacman-pkgs` / `aur-pkgs` died
with the sandbox (2026-09-25), and `bin/backup-pkgs.sh` had been retired before that
(2026-09-16). The snapshots are frozen at whatever date they carry.

## Bootstrap (new machine)

```sh
sudo pacman -S --needed age sops
git clone https://github.com/org-exemplo/redemoinho.git ~/Repos/redemoinho
# restore your age key to ~/.config/sops/age/keys.txt (chmod 600), then:
cd ~/Repos/redemoinho/dotfiles
bin/link-configs.sh          # points $HOME at this folder
bin/apply-env.py             # writes the manifest's targets
```

Depois dos dois, o yazi ainda precisa de `ya pkg install`: ele baixa (com rede) o plugin `mount`
que o `home/.config/yazi/package.toml` fixa em `rev`/`hash`. O `$HOME/.config/yazi/plugins/` que o
comando cria é estado da máquina, não versionado. O `ya pkg` reescreve o `package.toml` a cada
`install`/`add`/`upgrade` (e não preserva comentário), então esse arquivo é dele.

[sops]: https://github.com/getsops/sops [age]: https://age-encryption.org/
