#!/usr/bin/env bash
# Install (or remove) Photo Synthesizer as a systemd service on the Pi.
#
#   ./deploy/install-service.sh              install, start, and enable on boot (drives the real relays)
#   ./deploy/install-service.sh --dummy      same, but in dummy mode: nothing is switched, actions are only logged
#   ./deploy/install-service.sh --uninstall  stop and remove the service
set -euo pipefail

NAME=photo-synthesizer
UNIT=/etc/systemd/system/$NAME.service
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_AS="${SUDO_USER:-$USER}"
HARDWARE=gpio
[[ "${1:-}" == "--dummy" ]] && HARDWARE=dummy

if [[ "${1:-}" == "--uninstall" ]]; then
  sudo systemctl disable --now "$NAME" 2>/dev/null || true
  sudo rm -f "$UNIT"
  sudo systemctl daemon-reload
  echo "Removed $NAME service. Your setups/ and data/ folders were left in place."
  exit 0
fi

if [[ "$RUN_AS" == "root" ]]; then
  echo "Run this as your normal user (it uses sudo where needed), not as root." >&2
  exit 1
fi

if ! id -nG "$RUN_AS" | tr ' ' '\n' | grep -qx gpio; then
  echo "Warning: $RUN_AS is not in the 'gpio' group, so the service may not be able to drive the relays."
  echo "         Fix with: sudo usermod -aG gpio $RUN_AS   (then log out and back in)"
fi

if ! command -v uv >/dev/null; then
  echo "uv isn't installed. Install it with: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 1
fi

echo "Installing Python dependencies…"
(cd "$ROOT" && uv sync)

echo "Writing $UNIT…"
sed -e "s|{{USER}}|$RUN_AS|g" -e "s|{{ROOT}}|$ROOT|g" -e "s|{{HARDWARE}}|$HARDWARE|g" "$ROOT/deploy/$NAME.service" \
  | sudo tee "$UNIT" >/dev/null

sudo systemctl daemon-reload
sudo systemctl enable --now "$NAME"
sudo systemctl restart "$NAME"  # pick up code changes if it was already running

cat <<EOF

$NAME is running in $HARDWARE mode and will start on boot.
  Open:     http://$(hostname).local:8000
  Status:   systemctl status $NAME
  Logs:     journalctl -u $NAME -f
  Restart:  sudo systemctl restart $NAME
  Stop:     sudo systemctl stop $NAME
EOF
