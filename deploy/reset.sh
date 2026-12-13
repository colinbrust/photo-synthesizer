#!/usr/bin/env bash
# Start Photo Synthesizer from scratch: stop the service, move all setups and history
# into backups/<time>/, then start it again with default settings.
#
#   ./deploy/reset.sh        asks before moving anything
#   ./deploy/reset.sh -y     doesn't ask
set -euo pipefail

NAME=photo-synthesizer
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

running=false
if systemctl is-active --quiet "$NAME"; then
  running=true
  echo "Stopping $NAME (all relays turn off)…"
  sudo systemctl stop "$NAME"
fi

status=0
(cd "$ROOT" && .venv/bin/python main.py --reset "$@") || status=$?

if $running; then
  echo "Starting $NAME again…"
  sudo systemctl start "$NAME"
fi
exit $status
