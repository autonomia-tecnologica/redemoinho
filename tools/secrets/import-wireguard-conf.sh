#!/usr/bin/env bash
# Lê um .conf de WireGuard baixado de um provedor (ex.: Surfshark) e grava no cofre
# (instance/dotfiles/secrets.enc.yaml, sops+age) <prefixo>_wireguard_private_key e <prefixo>_wireguard_addresses.
# Nada é impresso: a chave privada não vai para a tela, argv nem para a sessão da LLM.
# Não sobrescreve chave que já exista no cofre. NÃO apaga o .conf: ele tem a privada em claro, apague
# depois (shred -u <arquivo>).
#
# Uso: import-wireguard-conf.sh <arquivo.conf> <prefixo>   ex.: ~/Downloads/br-sao.conf surfshark
set -euo pipefail
SECRETS="${SECRETS:-$HOME/Repos/redemoinho/instance/dotfiles/secrets.enc.yaml}"
SOPSCFG="$(dirname "$SECRETS")/.sops.yaml"
[ $# -eq 2 ] || { echo "uso: $0 <arquivo.conf> <prefixo>" >&2; exit 2; }

CONF="$1" PREFIX="$2" SECRETS="$SECRETS" SOPSCFG="$SOPSCFG" python3 -I - <<'PY'
import configparser, os, subprocess, sys, tempfile, yaml

conf, prefix, vault, cfg = (os.environ[k] for k in ("CONF", "PREFIX", "SECRETS", "SOPSCFG"))
cp = configparser.ConfigParser(interpolation=None, strict=False)
cp.optionxform = str
cp.read(conf, encoding="utf-8")
iface = cp["Interface"]
private = iface["PrivateKey"].strip()
address = ",".join(a.strip() for a in iface["Address"].split(","))
if len(private) != 44 or private[-1] != "=" or " " in address:
    sys.exit("PrivateKey ou Address com formato inesperado: nada gravado")

keys = {f"{prefix}_wireguard_private_key": private, f"{prefix}_wireguard_addresses": address}
data = yaml.safe_load(subprocess.run(["sops", "--config", cfg, "-d", vault],
                                     capture_output=True, check=True).stdout) or {}
existing = [k for k in keys if k in data]
if existing:
    sys.exit(f"já existe no cofre ({', '.join(existing)}): nada gravado")
data.update(keys)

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
for k in keys:
    print("gravado:", k)
PY
