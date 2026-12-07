# If you come from bash you might have to change your $PATH.
# export PATH=$HOME/bin:$HOME/.local/bin:/usr/local/bin:$PATH

# Path to your Oh My Zsh installation. Quem instala é o repo (role `desktop_dotfiles`,
# tag `ohmyzsh`, só quando falta); o clone em ~/.oh-my-zsh é estado da máquina, não versionado.
export ZSH="$HOME/.oh-my-zsh"

# Completions das ferramentas (workspace, atchi) vivem aqui; precisam estar no fpath antes do compinit
# (oh-my-zsh.sh below calls compinit itself).
fpath=(~/.local/share/zsh/site-functions $fpath)

# Set name of the theme to load --- if set to "random", it will
# load a random theme each time Oh My Zsh is loaded, in which case,
# to know which specific one was loaded, run: echo $RANDOM_THEME
# See https://github.com/ohmyzsh/ohmyzsh/wiki/Themes
ZSH_THEME="robbyrussell"

# Set list of themes to pick from when loading at random
# Setting this variable when ZSH_THEME=random will cause zsh to load
# a theme from this variable instead of looking in $ZSH/themes/
# If set to an empty array, this variable will have no effect.
# ZSH_THEME_RANDOM_CANDIDATES=( "robbyrussell" "agnoster" )

# Uncomment the following line to use case-sensitive completion.
# CASE_SENSITIVE="true"

# Uncomment the following line to use hyphen-insensitive completion.
# Case-sensitive completion must be off. _ and - will be interchangeable.
# HYPHEN_INSENSITIVE="true"

# Uncomment one of the following lines to change the auto-update behavior
# zstyle ':omz:update' mode disabled  # disable automatic updates
# zstyle ':omz:update' mode auto      # update automatically without asking
# zstyle ':omz:update' mode reminder  # just remind me to update when it's time

# Uncomment the following line to change how often to auto-update (in days).
# zstyle ':omz:update' frequency 13

# Uncomment the following line if pasting URLs and other text is messed up.
# DISABLE_MAGIC_FUNCTIONS="true"

# Uncomment the following line to disable colors in ls.
# DISABLE_LS_COLORS="true"

# Uncomment the following line to disable auto-setting terminal title.
# DISABLE_AUTO_TITLE="true"

# Uncomment the following line to enable command auto-correction.
# ENABLE_CORRECTION="true"

# Uncomment the following line to display red dots whilst waiting for completion.
# You can also set it to another string to have that shown instead of the default red dots.
# e.g. COMPLETION_WAITING_DOTS="%F{yellow}waiting...%f"
# Caution: this setting can cause issues with multiline prompts in zsh < 5.7.1 (see #5765)
# COMPLETION_WAITING_DOTS="true"

# Uncomment the following line if you want to disable marking untracked files
# under VCS as dirty. This makes repository status check for large repositories
# much, much faster.
# DISABLE_UNTRACKED_FILES_DIRTY="true"

# Uncomment the following line if you want to change the command execution time
# stamp shown in the history command output.
# You can set one of the optional three formats:
# "mm/dd/yyyy"|"dd.mm.yyyy"|"yyyy-mm-dd"
# or set a custom format using the strftime function format specifications,
# see 'man strftime' for details.
# HIST_STAMPS="mm/dd/yyyy"

# Would you like to use another custom folder than $ZSH/custom?
# ZSH_CUSTOM=/path/to/new-custom-folder

# Which plugins would you like to load?
# Standard plugins can be found in $ZSH/plugins/
# Custom plugins may be added to $ZSH_CUSTOM/plugins/
# Example format: plugins=(rails git textmate ruby lighthouse)
# Add wisely, as too many plugins slow down shell startup.
plugins=(git docker)

# Sem o oh-my-zsh o shell não cai calado num prompt sem tema: diz o que falta e segue, para
# um clone novo (ou um `~/.zshrc` restaurado antes do deploy) continuar utilizável.
if [[ -r "$ZSH/oh-my-zsh.sh" ]]; then
  source "$ZSH/oh-my-zsh.sh"
else
  print -u2 "oh-my-zsh ausente em $ZSH; instale com: redemoinho deploy desktop --tags ohmyzsh"
fi

# User configuration

# export MANPATH="/usr/local/man:$MANPATH"

# You may need to manually set your language environment
# export LANG=en_US.UTF-8

# Enter the sandbox when coming in over SSH (interactive only); local logins stay put.
if [[ -o interactive && -n $SSH_CONNECTION && -d $HOME ]]; then
  cd "$HOME"
  export EDITOR='vim'   # remote work: vim is everywhere; the local shell is left untouched
fi

# Compilation flags
# export ARCHFLAGS="-arch $(uname -m)"

# Set personal aliases, overriding those provided by Oh My Zsh libs,
# plugins, and themes. Aliases can be placed here, though Oh My Zsh
# users are encouraged to define aliases within a top-level file in
# the $ZSH_CUSTOM folder, with .zsh extension. Examples:
# - $ZSH_CUSTOM/aliases.zsh
# - $ZSH_CUSTOM/macos.zsh
# For a full list of active aliases, run `alias`.
#
# Example aliases
# alias zshconfig="mate ~/.zshrc"
# alias ohmyzsh="mate ~/.oh-my-zsh"

# No GTK_IM_MODULE/QT_IM_MODULE here, on purpose. `cedilla` was an X11-era fix
# for typing ç on a layout without dead keys. The keyboard uses us-intl, so the
# dead keys already cover ç, á, ã. Worse, Ghostty is GTK4 and GTK4 dropped the
# immodules architecture entirely: setting GTK_IM_MODULE=cedilla makes it load a
# module that does not exist, and dead-key composition dies with it.
export WINEARCH=win64

# Raw LLM interaction archive, consumed by the archive-session.sh hook.
# Only the variable lives here: the destination path never enters a repo or code.
export RAW_INTERACTIONS_PATH=/mnt/Data/LLM
export PATH="$HOME/.local/bin:$PATH"
export WINEPREFIX=/mnt/Data/Wine

# `claude` sozinho usa a assinatura Claude (OAuth) e só o ~/.claude/settings.json.
# Nenhum ANTHROPIC_* é exportado no shell: cada alias troca o provedor passando
# o JSON respectivo em --settings. Não existe mais alias `cc`.
alias ccds='claude --settings ~/.claude/settings.deepseek.json'   # DeepSeek direct API (cheaper)
alias ccor='claude --settings ~/.claude/settings.openrouter.json' # OpenRouter
alias ccqw='claude --settings ~/.claude/settings.qwen.json'
alias ccstrata='claude --settings ~/.claude/settings.strata.json'

# Blender (portable install in ~/.local/opt)
alias blender="$HOME/.local/opt/blender-4.5.15-linux-x64/blender"

# opencode
export PATH=$HOME/.opencode/bin:$PATH

# Ctrl+S é salvar no micro, não XOFF. Sem isto, o terminal “congela” ao salvar.
stty -ixon 2>/dev/null
