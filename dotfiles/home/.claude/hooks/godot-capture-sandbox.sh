#!/bin/sh
# Run a windowed Godot (capture.gd) inside a sandbox that cannot reach the user's desktop:
# no Wayland/X sockets (tmpfs over /run/user/UID and /tmp/.X11-unix), no abstract sockets (--unshare-net).
# Rendering goes to a private Xvfb started inside the sandbox.
# Renderer is opengl3 (llvmpipe) on purpose: Xvfb has no DRI3, so Vulkan cannot present, the x11
# driver fails and Godot would fall back to the user's real Wayland session. Inside this sandbox
# that fallback has nowhere to connect, so a failure just exits instead of opening a window.
# Usage: godot-capture-sandbox.sh --path godot -s tools/capture.gd -- --map casa-10km --start 21:25 --times 21:30 --settle 10 --out <dir>
uid=$(id -u)
exec bwrap --die-with-parent --unshare-net --unshare-ipc --bind / / --dev-bind /dev /dev \
  --tmpfs "/run/user/$uid" --tmpfs /tmp/.X11-unix \
  env -u DISPLAY -u WAYLAND_DISPLAY -u XAUTHORITY -u DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR="/run/user/$uid" \
  xvfb-run -a -s "-screen 0 1280x720x24" godot --display-driver x11 --rendering-driver opengl3 "$@"
