#!/usr/bin/env bash
# Post-provision bootstrap. Run on the box over SSH (needs sudo).
#   1. Bring the box into your tailnet (interactive auth URL).
#   2. Clone/deploy this repo to /opt/infra.
#   3. Start the Docker stack.
#   4. Expose Caddy over HTTPS via Tailscale Serve (tailnet-only).
set -euo pipefail

# DEAD CLONE URL (2026-09-16): the infra repo left GitHub — it is a folder of the
# bill sandbox now, with no remote of its own. Recreating the box has no source
# to clone from until there is a git server: open infra task.
REPO="https://github.com/Fulano Exemplo/infra.git"
DEPLOY_DIR="/opt/infra"
CADDY_LOOPBACK="http://127.0.0.1:8080"   # Caddy host publish (see compose.yaml)

echo "==> [1/4] Join the tailnet (open the printed URL and authenticate)"
sudo tailscale up

echo "==> [2/4] Deploy repo to $DEPLOY_DIR"
sudo install -d -o "$USER" -g "$USER" "$DEPLOY_DIR"
if [ -d "$DEPLOY_DIR/.git" ]; then
  git -C "$DEPLOY_DIR" pull --ff-only
else
  git clone "$REPO" "$DEPLOY_DIR"
fi

echo "==> [3/4] Start the stack"
sudo docker compose -f "$DEPLOY_DIR/compose.yaml" up -d

echo "==> [4/4] Tailscale Serve: https -> Caddy"
sudo tailscale serve --bg --https=443 "$CADDY_LOOPBACK"

echo
echo "All set. Your services are served under this box's tailnet URL:"
echo "  https://$(hostname).<nome-da-tailnet>   (see: sudo tailscale serve status)"
echo "Note: first boot of services can take a while (LanguageTool downloads models)."
