# Listas de pacotes

As listas de pacotes da máquina não estão no repo público. Este arquivo diz onde elas vivem e como
gerá-las. O que fica no repo é só o alvo curado do desktop, `dotfiles/pkg/arch-base.txt`.

## Onde cada lista vive

| lista | onde fica | o que é |
|---|---|---|
| `dotfiles/pkg/arch-base.txt` | repo público | alvo curado do desktop Redemoinho (pacotes Arch, sem derivado) |
| `instance/dotfiles/pkg/pkglist.txt` | instância privada | pacotes instalados explicitamente, repositórios oficiais |
| `instance/dotfiles/pkg/pkglist-aur.txt` | instância privada | pacotes instalados explicitamente, AUR |

A instância é a pasta `instance/` na raiz do checkout, gitignored e fora do repo público. As duas
listas da máquina são dado pessoal: não entram no git público, nem no histórico dele.

## Como gerar

`dotfiles/bin/pkg-snapshot.sh` lê o banco local do pacman e regrava as duas listas na instância:

```sh
dotfiles/bin/pkg-snapshot.sh            # regrava as duas listas
dotfiles/bin/pkg-snapshot.sh --dry-run  # mostra o que mudaria, sem escrever
dotfiles/bin/pkg-snapshot.sh --check    # sai 1 se alguma lista estiver velha
```

O caminho de destino é `$REDEMOINHO_INSTANCE/dotfiles/pkg/` quando a variável está definida; sem ela,
`instance/dotfiles/pkg/` na raiz do checkout. A pasta `dotfiles/pkg/` da instância precisa existir.
Se faltar, o script sai com erro e não cria a instância: crie a pasta, ou aponte `REDEMOINHO_INSTANCE`
para a instância certa.

## Como restaurar

```sh
sudo pacman -S --needed - < instance/dotfiles/pkg/pkglist.txt      # repositórios oficiais
yay -S --needed - < instance/dotfiles/pkg/pkglist-aur.txt          # AUR
```

Numa instalação Arch Linux base, o desktop usa só `dotfiles/pkg/arch-base.txt`:

```sh
sudo pacman -S --needed - < dotfiles/pkg/arch-base.txt
```
