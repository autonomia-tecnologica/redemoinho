#!/bin/sh
# Instala o binário redemoinho-publish de uma release, com dono root (sec-201). Quem roda é a pessoa.
# Uso: install.sh publish-vN. REDEMOINHO_DIR é o checkout (padrão: ~/Repos/redemoinho) e
# REDEMOINHO_REPO o repositório das releases, para quem tem fork.
set -eu

fail() {
    echo "redemoinho-publish: $1" >&2
    exit 1
}

# Tudo numa função: um download cortado no meio do `curl | sh` não executa metade.
main() {
    version=${1:-}
    repo=${REDEMOINHO_REPO:-autonomia-tecnologica/redemoinho}
    checkout=${REDEMOINHO_DIR:-$HOME/Repos/redemoinho}
    root=/usr/local/lib/redemoinho/publish

    echo "$version" | grep -Eq '^publish-v[0-9]+$' || fail "informe a versão, por exemplo publish-v1"
    [ "$(id -u)" -ne 0 ] || fail "rode com a sua conta; o script chama sudo só para instalar"
    [ "$(uname -s)-$(uname -m)" = "Linux-x86_64" ] || fail "o binário é só para Linux x86_64"
    [ -f "$checkout/instance/publish.yaml" ] || fail "não achei $checkout/instance/publish.yaml"

    # Nunca /tmp: a sessão de IA escreve lá e trocaria o arquivo entre a conferência e a instalação.
    state=$HOME/.local/state/redemoinho
    mkdir -p -m 700 "$state"
    stage=$(mktemp -d "$state/install.XXXXXX")
    trap 'rm -rf "$stage"' EXIT

    url=https://github.com/$repo/releases/download/$version
    for file in redemoinho-publish redemoinho-publish.sha256; do
        curl -fsSL --proto '=https' -o "$stage/$file" "$url/$file" || fail "não baixei $url/$file"
    done
    (cd "$stage" && sha256sum --strict -c redemoinho-publish.sha256) || fail "SHA256 não confere"
    if command -v gh >/dev/null 2>&1; then
        gh attestation verify "$stage/redemoinho-publish" --repo "$repo" \
            --source-ref "refs/tags/$version" || fail "a atestação de origem não confere"
    else
        echo "sem gh: a origem do binário não foi conferida, só o SHA256."
    fi

    # A lista é privada e vem do checkout, que a sessão edita: a pessoa confere o que será instalado.
    cp "$checkout/instance/publish.yaml" "$stage/publish.yaml"
    echo "--- lista de repos a instalar ---"
    cat "$stage/publish.yaml"
    echo "---------------------------------"
    printf 'Instalar %s com esta lista? Digite sim: ' "$version"
    read -r answer < "${REDEMOINHO_TTY:-/dev/tty}" || answer=
    [ "$answer" = sim ] || fail "nada foi instalado"

    sudo install -d -m 755 "$root/instance/dotfiles" /var/lib/redemoinho
    sudo install -d -m 700 -o "$(id -u)" -g "$(id -g)" /var/lib/redemoinho/run
    sudo install -m 755 "$stage/redemoinho-publish" /usr/local/bin/redemoinho-publish
    sudo install -m 644 "$stage/publish.yaml" "$root/instance/publish.yaml"
    # O cofre é cifrado e fica no checkout: muda sem reinstalar.
    sudo ln -sfn "$checkout/instance/dotfiles/secrets.enc.yaml" "$root/instance/dotfiles/secrets.enc.yaml"
    echo "instalado: /usr/local/bin/redemoinho-publish ($version)"
}

main "$@"
