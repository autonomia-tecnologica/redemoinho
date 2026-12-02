# redemoinho.zsh: o mínimo que o shell precisa para as ferramentas deste repo (pt-BR).
#
# Não é um .zshrc. O .zshrc é da pessoa (tema, plugins, aliases, caminhos de disco):
# ele importa este arquivo, uma vez, e segue com o resto dele. Uso, numa linha, no
# .zshrc da pessoa, ANTES do `source $ZSH/oh-my-zsh.sh` (o fpath precisa estar pronto
# quando o compinit roda):
#
#   source ~/Repos/redemoinho/dotfiles/shell/redemoinho.zsh
#
# Se o checkout não estiver em ~/Repos/redemoinho, use a variável do próprio checkout:
#
#   source "$REDEMOINHO_ROOT/dotfiles/shell/redemoinho.zsh"
#
# Nada pessoal aqui: sem alias, sem caminho de disco, sem variável de jogo, de Wine ou
# de provedor de IA. Cada linha abaixo existe porque algum código do repo a usa.

# PATH: as ferramentas do repo ficam em ~/.local/bin (waybar-top, waybar-disks,
# sway-*, vi/vim, ai-agent). Sem isto, o Sway e a Waybar não acham esses comandos.
export PATH="$HOME/.local/bin:$PATH"

# Ctrl+S salva no micro (home/.config/micro/bindings.json). Sem `-ixon`, o terminal
# recebe o XOFF do Ctrl+S e congela a tela no meio do salvamento.
stty -ixon 2>/dev/null

# Completions das ferramentas do repo (atchi escreve as suas aqui). O zsh só lê esta
# pasta se ela estiver no fpath antes do compinit.
fpath=("$HOME/.local/share/zsh/site-functions" $fpath)
