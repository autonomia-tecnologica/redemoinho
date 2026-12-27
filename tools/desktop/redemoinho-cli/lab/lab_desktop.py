"""Desktop of the lab (slice 5): the checkout of the VM, the headless Sway session and screenshots.

The desktop VM gets Sway, the dotfiles and the theme from the real roles (`trusted_device_packages`,
`trusted_device_dotfiles`, `trusted_device_theme` by `redemoinho deploy desktop`, lab_apply). What production gets
from outside those roles, the lab does here, in the VM only:

- the checkout: production clones the repo on the desktop (the only machine that clones); the lab
  publishes the working tree of the host into `~/Repos/redemoinho` of the VM, a tar with the excludes
  of the NAS artifact (`ansible/roles/local_server/tasks/repo.yml`, read from there so there is one list) and a
  stamp (`.redemoinho-artifact`, sha256 + `worktree`) that skips the copy when nothing changed;
- the session: production logs in by greetd (`trusted_device_login`); the lab starts Sway as a user unit
  (`lab-sway`, lingering on) with `WLR_BACKENDS=headless` and the pixman renderer, no GPU, no window
  on the host (har-065, arch-116);
- screenshots: `grim` of the headless output, or `screencap` of the Android in Waydroid, copied to
  `screenshots/` of the lab state.

Values never go in argv; the tar goes by stdin and the PNG comes back by stdout.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

import lab_instance
import lab_ssh
import lab_state
from lab_state import Paths
from lab_topology import Topology

REPO_TASKS = lab_instance.REPO / "ansible" / "roles" / "local_server" / "tasks" / "repo.yml"
EXCLUDE = re.compile(r"'--exclude=([^']+)'")
STAMP = ".redemoinho-artifact"
SWAY_UNIT = "lab-sway"
RUNTIME = "/run/user/$(id -u)"
OUTPUT = "HEADLESS-1"
RESOLUTION = "1920x1080"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class DesktopError(RuntimeError):
    """A step of the desktop phase failed; the message is for the person."""


def checkout_dir(topology: Topology) -> str:
    return f"/home/{topology.user}/{lab_instance.DESKTOP_CHECKOUT}"


def artifact_excludes() -> list[str]:
    """The excludes of the NAS artifact (one list, in the role): `.git`, `instance`, `dist`..."""
    found = EXCLUDE.findall(REPO_TASKS.read_text(encoding="utf-8"))
    if ".git" not in found or "instance" not in found:
        raise DesktopError(f"{REPO_TASKS}: não achei os --exclude do artefato (.git, instance)")
    return found


def tar_argv(out: Path) -> list[str]:
    return ["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner",
            "--format=gnu", *(f"--exclude={item}" for item in artifact_excludes()),
            "-cf", str(out), "-C", str(lab_instance.REPO), "."]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _ssh(topology: Topology, paths: Paths, script: str, data: bytes | None = None,
         timeout: float = 600) -> subprocess.CompletedProcess:
    """One remote `bash -c <script>` with binary stdin/stdout (the tar in, the PNG out)."""
    argv = lab_ssh.node_argv(topology, paths, "desktop", [f"bash -c {shlex.quote(script)}"])
    return subprocess.run(argv, input=data if data is not None else b"", capture_output=True,
                          timeout=timeout)


def publish_checkout(topology: Topology, paths: Paths) -> list[str]:
    """Publish the working tree into the checkout of the desktop VM when its stamp differs."""
    lab_state.ensure_private_dir(paths.tmp)
    archive = paths.tmp / "desktop-checkout.tar"
    try:
        done = subprocess.run(tar_argv(archive), capture_output=True, text=True)
        if done.returncode != 0:
            raise DesktopError(f"tar da árvore de trabalho falhou: {done.stderr.strip()[-300:]}")
        digest = _sha256(archive)
        target = checkout_dir(topology)
        stamp = _ssh(topology, paths, f"cat {target}/{STAMP} 2>/dev/null || true", timeout=60)
        if stamp.stdout.decode("utf-8", "replace").split("\n", 1)[0].strip() == digest:
            return []
        script = (f"set -euo pipefail; d={target}; mkdir -p \"$d\"; "
                  # brand/dist is what `redemoinho theme` generated in the checkout (untracked
                  # in a clone, so a pull keeps it): the republish keeps it too.
                  "find \"$d\" -mindepth 1 -maxdepth 1 ! -name brand -exec rm -rf {} +; "
                  "find \"$d/brand\" -mindepth 1 -maxdepth 1 ! -name dist -exec rm -rf {} + "
                  "2>/dev/null || true; "
                  "tar -x -C \"$d\" -f -; "
                  f"printf '%s\\nworktree\\n' {digest} > \"$d/{STAMP}\"")
        res = _ssh(topology, paths, script, archive.read_bytes())
        if res.returncode != 0:
            raise DesktopError(f"publicar o checkout falhou: "
                               f"{res.stderr.decode('utf-8', 'replace').strip()[-300:]}")
        return [f"checkout em {target} ({digest[:12]}, árvore de trabalho)"]
    finally:
        archive.unlink(missing_ok=True)


def session_script() -> str:
    """Idempotent: lingering on and Sway headless as the `lab-sway` user unit, one output set."""
    return f"""set -euo pipefail
if [ ! -e /var/lib/systemd/linger/$(id -un) ]; then
  sudo loginctl enable-linger "$(id -un)"; echo "changed: linger do usuário (units de usuário sem login)"
  for _ in $(seq 1 20); do [ -d {RUNTIME} ] && break; sleep 0.5; done
fi
export XDG_RUNTIME_DIR={RUNTIME}
# A Sway started before the dotfiles (or with other ones) keeps its config and never ran the `exec`
# lines of the new one (bar, wallpaper): restart it. The Waydroid session goes down with it and the
# phone step starts it again.
if systemctl --user is-active --quiet {SWAY_UNIT}; then
  sock=$(ls -t "$XDG_RUNTIME_DIR"/sway-ipc.*.sock 2>/dev/null | head -1)
  want=$(cat ~/.config/sway/config 2>/dev/null || true)
  have=$(swaymsg -s "$sock" -t get_config -r 2>/dev/null | jq -r .config 2>/dev/null || true)
  if [ -n "$want" ] && [ "$want" != "$have" ]; then
    systemctl --user stop {SWAY_UNIT}; echo "changed: Sway reiniciado com a config dos dotfiles"
  fi
fi
if ! systemctl --user is-active --quiet {SWAY_UNIT}; then
  systemctl --user reset-failed {SWAY_UNIT} 2>/dev/null || true
  systemd-run --user --unit={SWAY_UNIT} -E WLR_BACKENDS=headless -E WLR_LIBINPUT_NO_DEVICES=1 \\
    -E WLR_RENDERER=pixman -E XDG_SESSION_TYPE=wayland -E XDG_CURRENT_DESKTOP=sway sway >/dev/null
  echo "changed: sessão Sway headless ({SWAY_UNIT})"
fi
for _ in $(seq 1 40); do ls "$XDG_RUNTIME_DIR"/sway-ipc.*.sock >/dev/null 2>&1 && break; sleep 0.5; done
sock=$(ls -t "$XDG_RUNTIME_DIR"/sway-ipc.*.sock 2>/dev/null | head -1)
[ -n "$sock" ] || {{ echo "sem socket do Sway" >&2; exit 1; }}
swaymsg -s "$sock" output {OUTPUT} resolution {RESOLUTION} >/dev/null 2>&1 || true
"""


def env_prefix() -> str:
    """Shell prefix that points at the running Sway (socket and Wayland display) of the lab."""
    return (f"export XDG_RUNTIME_DIR={RUNTIME}; "
            "export SWAYSOCK=$(ls -t \"$XDG_RUNTIME_DIR\"/sway-ipc.*.sock 2>/dev/null | head -1); "
            "export WAYLAND_DISPLAY=$(cd \"$XDG_RUNTIME_DIR\" && ls wayland-? 2>/dev/null | head -1); ")


def session(topology: Topology, paths: Paths) -> list[str]:
    result = lab_ssh.run(topology, paths, "desktop", session_script(), timeout=120)
    return [line.split(":", 1)[1].strip() for line in result.stdout.splitlines()
            if line.startswith("changed:")]


def screenshot_script(target: str) -> str:
    """Remote script that writes one PNG to stdout: the Sway output or the Android screen."""
    if target == "desktop":
        return env_prefix() + f"grim -o {OUTPUT} -"
    return ("set -e; sudo waydroid shell -- screencap -p /data/local/tmp/lab-shot.png; "
            f"sudo cat /home/$(id -un)/.local/share/waydroid/data/local/tmp/lab-shot.png")


def screenshot(topology: Topology, paths: Paths, target: str, label: str = "") -> Path:
    """Take a screenshot of `desktop` (Sway) or `celular` (Waydroid) into `screenshots/`."""
    if target not in ("desktop", "celular"):
        raise DesktopError(f"alvo do screenshot: desktop ou celular, não {target!r}")
    res = _ssh(topology, paths, screenshot_script(target), timeout=120)
    if res.returncode != 0 or not res.stdout.startswith(PNG_MAGIC):
        raise DesktopError(f"screenshot de {target} falhou (saída {res.returncode}): "
                           f"{res.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    folder = paths.root / "screenshots"
    lab_state.ensure_private_dir(folder)
    name = f"{target}-{time.strftime('%Y%m%d-%H%M%S')}{'-' + label if label else ''}.png"
    out = folder / name
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(res.stdout)
    return out


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from the IHDR of a PNG (no image library on the host side)."""
    head = path.read_bytes()[:24]
    if not head.startswith(PNG_MAGIC):
        return (0, 0)
    return (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big"))
