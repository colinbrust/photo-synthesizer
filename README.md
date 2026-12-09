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

This installs dependencies and sets up a systemd service that runs with real GPIO, starts on boot and restarts if it crashes. Use `./deploy/install-service.sh --dummy` to run the service without switching any relays (actions are only logged). Then open `http://<pi-hostname>.local:8000` from any device on your network.

| Task | Command |
| --- | --- |
| Status | `systemctl status photo-synthesizer` |
| Live logs | `journalctl -u photo-synthesizer -f` |
| Restart | `sudo systemctl restart photo-synthesizer` |
| Update | `git pull && ./deploy/install-service.sh` |
| Remove | `./deploy/install-service.sh --uninstall` |
| Start from scratch | `./deploy/reset.sh` |

Stopping the service turns every relay off.

### Starting from scratch

`./deploy/reset.sh` stops the service, moves `setups/` and `data/` into `backups/reset-<time>/`, and starts it again with no setups. Then create setups from the web page. Without the service: `uv run main.py --reset`.

## Photos and the timelapse viewer

Each camera uploads its photos over FTP into a folder named after its **camera id** (set under Photos on the web page), e.g. `ftp://<server>/a7rv/`. Tell the app where the server is in a `.env` file (copy `.env.example`; git ignores `.env`):

```sh
PHOTO_SYNTHESIZER_FTP_URL=ftp://camera:YOUR_PASSWORD@192.168.7.133
```

Every JPEG in the camera's folder is recorded in `data/state.db` and gets a small preview in `data/previews/<camera>/`, which the **Timelapse** panel at the bottom of the page plays in order (RAW files are ignored). The app checks the folder every 10 seconds and only reads from the FTP server. Photos removed from the folder drop out of the viewer, so empty the camera's folder on the server before starting a new timelapse (formatting the card doesn't touch the copies already uploaded).

## Photo schedule

Photos follow the clock, counted from midnight, not the moment you save settings: every 1 minute fires at the start of each minute, every 15 at :00, :15, :30 and :45, every 60 at the top of each hour. Only times inside the photo window count.

## Where things are stored

- `setups/<id>.json`: settings for each timelapse setup (pins, schedules). Edited from the web page; safe to hand-edit while the service is stopped.
- `data/state.db`: SQLite log of every photo and watering (used for photo counts, history and keeping the schedule correct across restarts), plus every JPEG in each camera's FTP folder.
- `data/previews/<camera>/`: small copies of those JPEGs for the viewer. The full-size photos stay on the FTP server.
- `.env`: the FTP login. Not in git.

## Environment variables

| Variable | Default | |
| --- | --- | --- |
| `PHOTO_SYNTHESIZER_HARDWARE` | `dummy` | `gpio` to drive real pins (the service sets this) |
| `PHOTO_SYNTHESIZER_HOST` | `0.0.0.0` | |
| `PHOTO_SYNTHESIZER_PORT` | `8000` | |
| `PHOTO_SYNTHESIZER_HOME` | project folder | where `setups/` and `data/` live |
| `PHOTO_SYNTHESIZER_FTP_URL` | none | FTP server the cameras upload to |

These can also go in `.env`.
