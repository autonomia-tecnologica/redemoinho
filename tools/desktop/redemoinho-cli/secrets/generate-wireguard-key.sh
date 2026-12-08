#!/usr/bin/env bash
# Gera um par de chaves WireGuard (Curve25519), grava a chave PRIVADA em instance/dotfiles/secrets.enc.yaml
# (sops+age) e imprime só a chave PÚBLICA. A privada nunca vai para a tela, argv, arquivo em claro
# nem para a sessão da LLM. Não precisa do `wg` instalado (usa python `cryptography`).
#
# Uso: generate-wireguard-key.sh <chave>   ex.: surfshark_wireguard_private_key
# Se a chave já existir no cofre, NÃO sobrescreve (aborta): apagar à mão primeiro, de propósito.
set -euo pipefail
SECRETS="${SECRETS:-$HOME/Repos/redemoinho/instance/dotfiles/secrets.enc.yaml}"
SOPSCFG="$(dirname "$SECRETS")/.sops.yaml"
[ $# -eq 1 ] || { echo "uso: $0 <chave-do-cofre>" >&2; exit 2; }

KEY="$1" SECRETS="$SECRETS" SOPSCFG="$SOPSCFG" python3 -I - <<'PY'
import base64, os, subprocess, sys, tempfile, yaml
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric import x25519

key, vault, cfg = os.environ["KEY"], os.environ["SECRETS"], os.environ["SOPSCFG"]
dec = subprocess.run(["sops", "--config", cfg, "-d", vault], capture_output=True, check=True).stdout
data = yaml.safe_load(dec) or {}
if key in data:
    sys.exit(f"{key} já existe no cofre: nada gravado (apague de propósito se quiser trocar)")

priv = x25519.X25519PrivateKey.generate()
raw = priv.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
pub = priv.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
data[key] = base64.b64encode(raw).decode()

enc = subprocess.run(
    ["sops", "--config", cfg, "-e", "--input-type", "yaml", "--output-type", "yaml",
     "--filename-override", vault, "/dev/stdin"],
    input=yaml.safe_dump(data, sort_keys=False, allow_unicode=True).encode(),
    capture_output=True, check=True).stdout
cache = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "segredos")
os.makedirs(cache, mode=0o700, exist_ok=True)
fd, tmp = tempfile.mkstemp(prefix="secrets.enc.yaml.", dir=cache)
with os.fdopen(fd, "wb") as f:
    f.write(enc)
os.chmod(tmp, 0o600)
os.replace(tmp, vault)
print(f"gravado: {key}")
print("chave pública (cole no Surfshark):", base64.b64encode(pub).decode())
PY
