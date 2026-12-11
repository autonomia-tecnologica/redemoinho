#!/usr/bin/env bash
# Install teach-helper: OBS collection/profile, WebSocket, Sway binds, launcher.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OBS="${XDG_CONFIG_HOME:-$HOME/.config}/obs-studio"
SWAY_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/sway"
SWAY_CONFIG="$SWAY_DIR/redemoinho-sway.conf"
SWAY_TARGET="$(readlink -f "$SWAY_CONFIG" 2>/dev/null || true)"
STAMP="$(date +%Y%m%d-%H%M%S)"

if pgrep -x obs >/dev/null 2>&1; then
  echo "OBS is running. Close it before installing teach-helper." >&2
  exit 1
fi

command -v python3 >/dev/null || { echo "python3 ausente" >&2; exit 1; }
command -v chromium >/dev/null || echo "aviso: chromium não encontrado; a lousa não abre" >&2
command -v obs >/dev/null || echo "aviso: obs não encontrado" >&2

python3 "$ROOT/make_assets.py"
python3 "$ROOT/obs/make_scenes.py"

mkdir -p "$OBS/basic/scenes" "$OBS/basic/profiles/teach-helper"
backup() { [ -f "$1" ] && cp -a "$1" "$1.bak.$STAMP" || true; }
backup "$OBS/basic/scenes/teach-helper.json"
backup "$OBS/basic/profiles/teach-helper/basic.ini"
backup "$OBS/global.ini"
backup "$OBS/user.ini"
cp "$ROOT/obs/teach-helper.json" "$OBS/basic/scenes/teach-helper.json"
cp "$ROOT/obs/profile/basic.ini" "$OBS/basic/profiles/teach-helper/basic.ini"

# OBS WebSocket: local control for the global shortcuts. Password stays in OBS.
python3 - "$OBS" "$HOME" <<'PY'
from pathlib import Path
import json
import secrets
import sys

obs = Path(sys.argv[1])
home = Path(sys.argv[2])
config_root = str(home / ".config")
ws_path = obs / "plugin_config" / "obs-websocket" / "config.json"
ws_path.parent.mkdir(parents=True, exist_ok=True)
try:
    ws = json.loads(ws_path.read_text(encoding="utf-8"))
except (FileNotFoundError, json.JSONDecodeError):
    ws = {}
ws["server_enabled"] = True
ws["auth_required"] = True
ws["first_load"] = False
if not ws.get("server_password"):
    ws["server_password"] = secrets.token_urlsafe(18)
ws.setdefault("server_port", 4455)
ws.setdefault("alerts_enabled", False)
ws_path.write_text(json.dumps(ws, indent=2) + "\n", encoding="utf-8")


def set_key(path: Path, section: str, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out = []
    in_section = False
    section_seen = False
    key_seen = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_section and not key_seen:
                out.append(f"{key}={value}")
                key_seen = True
            in_section = stripped == f"[{section}]"
            section_seen = section_seen or in_section
            out.append(line)
            continue
        if in_section and stripped.startswith(f"{key}="):
            out.append(f"{key}={value}")
            key_seen = True
        else:
            out.append(line)
    if in_section and not key_seen:
        out.append(f"{key}={value}")
    if not section_seen:
        out.append(f"[{section}]")
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


global_ini = obs / "global.ini"
for key in ("Configuration", "SceneCollections", "Profiles", "PluginManagerSettings"):
    set_key(global_ini, "Locations", key, config_root)
user_ini = obs / "user.ini"
set_key(user_ini, "General", "FirstRun", "false")
set_key(user_ini, "Basic", "Profile", "teach-helper")
set_key(user_ini, "Basic", "ProfileDir", "teach-helper")
set_key(user_ini, "Basic", "SceneCollection", "teach-helper")
set_key(user_ini, "Basic", "SceneCollectionFile", "teach-helper.json")
PY

# Sway: a generic include point in the public config; the actual binds live here.
mkdir -p "$SWAY_DIR/config.d"
ln -sfn "$ROOT/sway.conf" "$SWAY_DIR/config.d/teach-helper.conf"
if [ -n "$SWAY_TARGET" ] && [ -f "$SWAY_TARGET" ]; then
  if ! grep -q 'include ~/.config/sway/config.d/\*' "$SWAY_TARGET"; then
    backup "$SWAY_TARGET"
    cat >> "$SWAY_TARGET" <<'EOF'

# Extensões da instância (ferramentas pessoais). A definição mora em instance/.
include ~/.config/sway/config.d/*
EOF
  fi
fi

# Desktop entry (the `redemoinho` launcher and its completion belong to the CLI, not to this script).
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/teach-helper.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Teach Helper
Comment=Aula ao vivo: câmera, desenho e pool de mídia
Exec=redemoinho teach start
Terminal=false
Categories=AudioVideo;Video;
Icon=video-display
EOF

mkdir -p "$HOME/Videos/teach-helper/pool" "$HOME/.cache/teach-helper"
chmod +x "$ROOT/make_assets.py" "$ROOT/obs/make_scenes.py"

if command -v swaymsg >/dev/null 2>&1; then
  swaymsg reload >/dev/null 2>&1 || true
fi

echo "ok: coleção teach-helper"
echo "ok: perfil teach-helper (1080p60, ~/Videos/Autonomia Tecnológica)"
echo "ok: OBS WebSocket ligado em 127.0.0.1:4455 (senha no config do OBS)"
echo "ok: atalhos Ctrl+1..5, Ctrl+Enter e Ctrl+Shift+Enter"
echo "pool: ~/Videos/teach-helper/pool"
echo "agora: redemoinho teach start"
