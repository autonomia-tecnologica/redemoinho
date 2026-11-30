# ~/.zprofile — ambiente de login do zsh.
#
# Por que este arquivo existe: o Sway NÃO é um serviço systemd. O SDDM o inicia
# por /usr/share/sddm/scripts/wayland-session, que roda o shell de login do
# usuário (zsh --login) e só então faz `exec sway`. O systemd --user lê
# ~/.config/environment.d/, mas o Sway e tudo que nasce dele (Ghostty, waybar,
# rofi, novos terminais) herdam o ambiente desse shell de login, não o do
# systemd. Sem importar estes arquivos aqui, variáveis como GTK_IM_MODULE=simple
# nunca chegam ao Ghostty GTK4 e as teclas mortas (´ ` ~ ^) e o ç param de
# compor.
#
# O .zshrc não serve para isso: ele roda depois, já dentro do ambiente, e não
# alcança processos que o Sway já iniciou. O .zprofile roda antes do `exec sway`
# justamente porque o wayland-session é um login shell.
#
# A fonte única continua sendo ~/.config/environment.d/*.conf (gerado pelo
# manifest do repo de dotfiles). Nada é hardcoded aqui: só importamos.
#
# Tolerante a diretório/arquivo ausente ou ilegível; qualquer erro é silencioso
# para não sujar o login.
__envd="${XDG_CONFIG_HOME:-$HOME/.config}/environment.d"

if [[ -d $__envd ]]; then
  # (N) = nullglob só neste glob: sem .conf, o laço simplesmente não roda.
  for __envd_file in "$__envd"/*.conf(N); do
    [[ -f $__envd_file && -r $__envd_file ]] || continue
    # set -a exporta automaticamente tudo que o arquivo definir (KEY=VALUE).
    set -a
    . "$__envd_file" 2>/dev/null
    set +a
  done
fi

unset __envd __envd_file
