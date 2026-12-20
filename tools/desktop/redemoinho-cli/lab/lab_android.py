"""The phone of the lab (slice 5): Android in Waydroid inside the desktop VM, and the Redemoinho APK.

Waydroid needs binder in the guest kernel. The Arch kernel of the lab ships the Rust binder built in
(`CONFIG_ANDROID_BINDER_IPC_RUST=y`) with no static devices (`CONFIG_ANDROID_BINDER_DEVICES=""`), so
the devices come from binderfs (`/proc/filesystems` lists `binder`), which Waydroid mounts itself;
memfd stands in for ashmem (`sys.use_memfd=true`). Nothing of this touches the host: the Waydroid of
the host, its graphic session and its tailnet stay out (arch-116, har-065).

What the lab does here, in the desktop VM only:

- `waydroid init` (LineageOS VANILLA image, no Google apps), the container service and the session as
  the `lab-waydroid` user unit on the headless Sway (software rendering, swiftshader);
- the lab CA in the system trust store of Android, by the Waydroid overlay
  (`/var/lib/waydroid/overlay/system/etc/security/cacerts/<subject_hash_old>.0`): the APK embeds no
  CA and pins nothing, so Android must trust the lab CA like a phone trusts a public CA;
- the Redemoinho APK built on the host by the real `apps/redemoinho/build.py` with a lab config (`api_url`
  `https://api.<domain>`, signing key in `keys/redemoinho-app/` of the lab state, never the person's
  `~/.config/redemoinho-app`), installed with `waydroid app install`.

The Android reaches Redemoinho by the NAT of Waydroid (`waydroid0`) through the VM: same tailnet node
as the desktop (docs/tools/redemoinho-lab.md, Limites e riscos).
"""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import lab_desktop
import lab_house
import lab_instance
import lab_pki
import lab_ssh
import lab_state
from lab_state import Paths
from lab_topology import Topology

PACKAGE = "stream.redemoinho.app"
WAYDROID_UNIT = "lab-waydroid"
OVERLAY_CACERTS = "/var/lib/waydroid/overlay/system/etc/security/cacerts"
REMOTE_APK = "/var/tmp/lab-redemoinho.apk"
BUILD = lab_instance.REPO / "apps" / "redemoinho" / "build.py"
APP_SOURCES = (lab_instance.REPO / "apps" / "redemoinho" / "android", BUILD,
               lab_instance.REPO / "apps" / "shared")
SDK_DIR = json.loads((lab_instance.REPO / "apps" / "redemoinho" / "config.example.json")
                     .read_text(encoding="utf-8"))["sdk_dir"]
BOOT_WAIT = 240


class AndroidError(RuntimeError):
    """A step of the phone phase failed; the message is for the person."""


def ca_hash(paths: Paths) -> str:
    """`openssl x509 -subject_hash_old` of the lab CA: the file name Android looks up."""
    done = subprocess.run(["openssl", "x509", "-in", str(lab_pki.ca_cert(paths)), "-noout",
                           "-subject_hash_old"], capture_output=True, text=True)
    value = done.stdout.strip()
    if done.returncode != 0 or len(value) != 8:
        raise AndroidError(f"openssl não deu o hash da CA do lab: {done.stderr.strip()[-200:]}")
    return value


def shell(command: str) -> str:
    """A command inside Android (root shell of the container), quoted for the VM shell."""
    # stdin closed: the lab scripts arrive by stdin (`bash -s`) and lxc-attach would eat them.
    return f"sudo waydroid shell -- sh -c {shlex.quote(command)} </dev/null"


def setup_script(topology: Topology, paths: Paths) -> str:
    """Idempotent: binderfs, image, CA in the overlay, container and session, boot completed.

    Prints one `changed: <what>` line per change; fails with the reason on stderr.
    """
    ca = lab_pki.ca_cert(paths).read_text(encoding="utf-8").strip()
    name = f"{ca_hash(paths)}.0"
    return f"""set -euo pipefail
grep -qw binder /proc/filesystems || {{
  echo "o kernel do guest não tem binderfs (zgrep BINDER /proc/config.gz)" >&2; exit 1; }}
command -v waydroid >/dev/null || {{ echo "waydroid ausente: rode o apply desktop" >&2; exit 1; }}
if [ ! -f /var/lib/waydroid/images/system.img ]; then
  sudo waydroid init -s VANILLA </dev/null >/var/tmp/lab-waydroid-init.log 2>&1 || {{
    tail -5 /var/tmp/lab-waydroid-init.log >&2; exit 1; }}
  echo "changed: waydroid init (LineageOS VANILLA)"
fi
ca=$(cat <<'PEM'
{ca}
PEM
)
restart=""
if [ "$(sudo cat {OVERLAY_CACERTS}/{name} 2>/dev/null || true)" != "$ca" ]; then
  printf '%s\\n' "$ca" | sudo install -D -m 0644 /dev/stdin {OVERLAY_CACERTS}/{name}
  echo "changed: CA do lab no armazém do sistema Android (overlay {name})"; restart=1
fi
if ! systemctl is-active --quiet waydroid-container; then
  sudo systemctl enable --now waydroid-container >/dev/null 2>&1
  echo "changed: waydroid-container ligado"
fi
{lab_desktop.env_prefix()}
[ -n "$WAYLAND_DISPLAY" ] || {{ echo "sem sessão Sway (Wayland) para o Waydroid" >&2; exit 1; }}
if [ -n "$restart" ] && systemctl --user is-active --quiet {WAYDROID_UNIT}; then
  waydroid session stop >/dev/null 2>&1 || true
  systemctl --user stop {WAYDROID_UNIT} 2>/dev/null || true
fi
if ! systemctl --user is-active --quiet {WAYDROID_UNIT}; then
  systemctl --user reset-failed {WAYDROID_UNIT} 2>/dev/null || true
  systemd-run --user --unit={WAYDROID_UNIT} -E WAYLAND_DISPLAY="$WAYLAND_DISPLAY" \\
    -E XDG_SESSION_TYPE=wayland waydroid session start >/dev/null
  echo "changed: sessão do Waydroid ({WAYDROID_UNIT})"
fi
for _ in $(seq 1 {BOOT_WAIT // 2}); do
  [ "$(sudo waydroid shell -- getprop sys.boot_completed 2>/dev/null </dev/null | tr -d '\\r')" = 1 ] && break
  sleep 2
done
[ "$(sudo waydroid shell -- getprop sys.boot_completed 2>/dev/null </dev/null | tr -d '\\r')" = 1 ] || {{
  echo "o Android não terminou o boot em {BOOT_WAIT} s" >&2; exit 1; }}
# Headless, nobody touches the screen: Android turns it off and Waydroid freezes the container
# (`suspend_action = freeze`), which hangs every `waydroid shell`. The lab phone stays awake.
if [ "$(waydroid prop get persist.waydroid.suspend 2>/dev/null </dev/null)" != false ]; then
  waydroid prop set persist.waydroid.suspend false </dev/null
  echo "changed: Waydroid sem suspensão (persist.waydroid.suspend=false)"
fi
sudo waydroid container unfreeze </dev/null >/dev/null 2>&1 || true
{shell("svc power stayon true; settings put system screen_off_timeout 2147483647; "
       "input keyevent KEYCODE_WAKEUP")}
"""


def setup(topology: Topology, paths: Paths) -> list[str]:
    result = lab_ssh.run(topology, paths, "desktop", setup_script(topology, paths), timeout=900)
    return [line.split(":", 1)[1].strip() for line in result.stdout.splitlines()
            if line.startswith("changed:")]


# --- APK (host side) ------------------------------------------------------------------------

def apk_dir(paths: Paths) -> Path:
    return paths.root / "apk"


def apk_path(paths: Paths) -> Path:
    return apk_dir(paths) / "redemoinho-lab.apk"


def build_config(topology: Topology, paths: Paths) -> dict:
    """The build config of the lab APK: the lab API, the lab signing key; no CA, no pin."""
    domain = topology.domain
    return {"api_url": f"https://{lab_house.API_HOST}.{domain}",
            "apps_url": f"https://apps.{domain}", "app_name": "Painel lab",
            "icon_color": "#10304b", "icon_svg": "brand/redemoinho.svg",
            "output": str(apk_path(paths)), "sdk_dir": SDK_DIR, "build_tools": "35.0.0",
            "platform": "android-35", "keystore_dir": str(paths.keys / "redemoinho-app")}


def sources_digest(config: dict) -> str:
    digest = hashlib.sha256(json.dumps(config, sort_keys=True).encode())
    for root in APP_SOURCES:
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*")
                                                     if p.is_file() and "__pycache__" not in p.parts)
        for path in files:
            digest.update(str(path.relative_to(lab_instance.REPO)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def build_apk(topology: Topology, paths: Paths) -> list[str]:
    """Build the lab APK with `apps/redemoinho/build.py` when the sources or the config changed."""
    folder = apk_dir(paths)
    lab_state.ensure_private_dir(folder)
    config = build_config(topology, paths)
    stamp = folder / "redemoinho-lab.sha256"
    digest = sources_digest(config)
    if apk_path(paths).is_file() and stamp.is_file() and stamp.read_text().strip() == digest:
        return []
    config_file = folder / "config.json"
    lab_instance.write_text(config_file, json.dumps(config, indent=2) + "\n")
    cache = paths.tmp / "cache"
    lab_state.ensure_private_dir(cache)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("REDEMOINHO_", "REDEMOINHO_API_"))}
    env.update({"XDG_CACHE_HOME": str(cache), "TMPDIR": str(paths.tmp)})
    done = subprocess.run([sys.executable, "-I", str(BUILD), "--config", str(config_file)],
                          capture_output=True, text=True, env=env, cwd=str(lab_instance.REPO),
                          stdin=subprocess.DEVNULL, timeout=900)
    if done.returncode != 0 or not apk_path(paths).is_file():
        raise AndroidError(f"build do APK falhou: {(done.stderr or done.stdout).strip()[-400:]}")
    lab_instance.write_text(stamp, digest + "\n")
    return [f"APK do Redemoinho do lab ({apk_path(paths).stat().st_size // 1024} KiB, "
            f"api_url {config['api_url']}, sem CA embutida)"]


def install_apk(topology: Topology, paths: Paths) -> list[str]:
    """Copy the APK to the VM and `waydroid app install` it when its sha256 changed."""
    apk = apk_path(paths)
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    check = (f"[ \"$(cat {REMOTE_APK}.sha256 2>/dev/null)\" = {digest} ] && "
             f"{shell(f'pm path {PACKAGE}')} | grep -q package: && echo instalado || true")
    if "instalado" in lab_ssh.run(topology, paths, "desktop", check, timeout=120).stdout:
        return []
    argv = lab_ssh.node_argv(topology, paths, "desktop",
                             [f"bash -c {shlex.quote(f'cat > {REMOTE_APK}')}"])
    sent = subprocess.run(argv, input=apk.read_bytes(), capture_output=True, timeout=300)
    if sent.returncode != 0:
        raise AndroidError(f"cópia do APK falhou: {sent.stderr.decode(errors='replace')[-200:]}")
    script = (lab_desktop.env_prefix() + f"waydroid app install {REMOTE_APK} </dev/null; "
              f"for _ in $(seq 1 30); do {shell(f'pm path {PACKAGE}')} | grep -q package: "
              f"&& break; sleep 2; done; {shell(f'pm path {PACKAGE}')} | grep -q package: && "
              f"echo {digest} > {REMOTE_APK}.sha256")
    res = lab_ssh.run(topology, paths, "desktop", script, check=False, timeout=180)
    if res.returncode != 0:
        raise AndroidError(f"waydroid app install falhou: {(res.stderr or res.stdout)[-300:]}")
    return [f"APK instalado no Android ({PACKAGE})"]


def prepare(topology: Topology, paths: Paths) -> list[str]:
    """The whole phone step of `apply desktop`: Waydroid up with the lab CA, APK built and installed."""
    return setup(topology, paths) + build_apk(topology, paths) + install_apk(topology, paths)
