# photo-synthesizer

Controlling camera lighting with a Pi 5

## Running

### On your computer (no hardware)

```sh
uv sync
uv run main.py
```

Open <http://localhost:8000>. Relays and the shutter are simulated and only logged.

### On the Pi, as a background service

```sh
./deploy/install-service.sh
```

This installs dependencies and sets up a systemd service that runs with real GPIO, starts on boot and restarts if it crashes. Then open `http://<pi-hostname>.local:8000` from any device on your network.

| Task | Command |
| --- | --- |
| Status | `systemctl status photo-synthesizer` |
| Live logs | `journalctl -u photo-synthesizer -f` |
| Restart | `sudo systemctl restart photo-synthesizer` |
| Update | `git pull && ./deploy/install-service.sh` |
| Remove | `./deploy/install-service.sh --uninstall` |

Stopping the service turns every relay off.

## Where things are stored

- `setups/<id>.json`: settings for each timelapse setup (pins, schedules). Edited from the web page; safe to hand-edit while the service is stopped.
- `data/state.db`: SQLite log of every photo and watering, used for photo counts, history and keeping the schedule correct across restarts.

## Environment variables

| Variable | Default | |
| --- | --- | --- |
| `PHOTO_SYNTHESIZER_HARDWARE` | `dummy` | `gpio` to drive real pins (the service sets this) |
| `PHOTO_SYNTHESIZER_HOST` | `0.0.0.0` | |
| `PHOTO_SYNTHESIZER_PORT` | `8000` | |
| `PHOTO_SYNTHESIZER_HOME` | project folder | where `setups/` and `data/` live |
