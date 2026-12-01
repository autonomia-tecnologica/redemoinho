#!/usr/bin/env bash
# Grava ~/.config/caddy/internal-auth.env (0600) com o Basic do servidor web do OpenCode.
# A senha é lida de ~/.local/state/opencode/service.json (campo `password`, arquivo 0600) e vira
# OPENCODE_AUTHZ=Basic base64("opencode:" + senha). O valor nunca vai para argv, stdout, stderr nem
# log: só a senha do json e o arquivo temporário (0600) carregam o conteúdo, e o temporário vira o
# destino por mv. O resto do internal-auth.env (as chaves de outros serviços) é preservado.
# Idempotente: mesmo conteúdo, não reescreve. Sem root.
#
# Uso: opencode-auth.sh   (gera o header que o Caddy do desktop injeta no opencode.<dominio>)
set -euo pipefail
umask 077

service="${OPENCODE_SERVICE_FILE:-$HOME/.local/state/opencode/service.json}"
dest="${CADDY_INTERNAL_AUTH_FILE:-$HOME/.config/caddy/internal-auth.env}"
key="OPENCODE_AUTHZ"

# Lê a senha do json (o valor fica só dentro do python; os argumentos são caminhos, não segredo) e
# monta o arquivo completo no stdout, que o bash redireciona para o temporário. Recusa senha vazia,
# com espaço/quebra de linha, ou OPENCODE_AUTHZ antigo sem `Basic `; nesses casos não grava nada.
py='import base64, json, sys
service, dest = sys.argv[1], sys.argv[2]
try:
    with open(service, encoding="utf-8") as f:
        data = json.load(f)
except FileNotFoundError:
    sys.exit("service.json do OpenCode não encontrado: nada gravado")
except (OSError, ValueError) as exc:
    sys.exit("não consegui ler o service.json do OpenCode: nada gravado (%s)" % exc)
password = data.get("password") if isinstance(data, dict) else None
if not isinstance(password, str) or not password or any(c.isspace() for c in password):
    sys.exit("senha do OpenCode vazia ou com espaço/quebra de linha: nada gravado")
try:
    with open(dest, encoding="utf-8") as f:
        lines = f.read().splitlines()
except FileNotFoundError:
    lines = []
except OSError as exc:
    sys.exit("não consegui ler %s: nada gravado (%s)" % (dest, exc))
kept = []
for line in lines:
    if line.startswith("OPENCODE_AUTHZ="):
        if not line[len("OPENCODE_AUTHZ="):].startswith("Basic "):
            sys.exit("OPENCODE_AUTHZ existente em formato estranho (sem `Basic `): nada gravado")
        continue
    kept.append(line)
authz = "Basic " + base64.b64encode(("opencode:" + password).encode()).decode()
kept.append("OPENCODE_AUTHZ=" + authz)
sys.stdout.write("\n".join(kept) + "\n")'

mkdir -p "$(dirname "$dest")"
tmp="$(mktemp "$dest.XXXXXX")"          # mktemp cria com 0600
trap 'rm -f "$tmp"' EXIT

python3 -I -c "$py" "$service" "$dest" > "$tmp"

if cmp -s "$tmp" "$dest"; then
    rm -f "$tmp"
    trap - EXIT
    echo "sem mudança: $dest já tem $key"
    exit 0
fi

chmod 600 "$tmp"
mv -f "$tmp" "$dest"
trap - EXIT
echo "gravado: $dest (0600), chave $key"
