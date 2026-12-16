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

`./deploy/reset.sh` stops the service, moves `setups/`, `pump.json` and `data/` into `backups/reset-<time>/`, and starts it again with default settings. Without the service: `uv run main.py --reset`. `wiring.json` is kept.

## Wiring

See **[docs/wiring.md](docs/wiring.md)** for a pin-by-pin diagram of the whole header.

[`wiring.json`](wiring.json) says what each GPIO pin drives (`header_pin` is the physical pin number). For now only **Setup 1** is connected:

| Equipment | GPIO | Header pin | Trigger |
| --- | --- | --- | --- |
| Camera 1 (focus, shutter) | 14, 15 | 8, 10 | low, high |
| Grow light 1 | 2 | 3 | high |
| Film lights 1 (all four on one relay) | 3 | 5 | high |
| Water pump (shared) | 19 | 35 | high |

Leave I2C, SPI and the serial port turned off in `raspi-config`, since they'd claim some of these pins. To check the wires, stop the service and run `uv run python examples/test_wiring.py`. It clicks each relay in turn and prints which one it should be (camera shutters really fire). To switch one relay on and leave it on, use `uv run python examples/relay.py` (run it with no arguments for a prompt, or e.g. `relay.py pump on`). If you rewire something, edit `wiring.json` and restart.

The web page has three fixed tabs: **Setup 1**, **Setup 2** and **Setup 3**. Setup 1 uses Camera 1, Grow light 1 and Film lights 1. Setups 2 and 3 aren't connected yet, so their tabs are greyed out. Which setup uses which equipment is set in `SETUPS` in [`app/config.py`](app/config.py); setups can't be added, renamed or deleted from the page. A setup's film lights all switch on together for each photo. The **water pump is shared**: its schedule is set once, in the panel above the setup tabs.

## Photos and the timelapse viewer

**Live view:** `http://<pi-hostname>.local:8000/live` is a view-only page with just the timelapse: the newest photo, playback, and when the next photo is due. It can't change settings or switch anything, so it's the one to share or leave open on a screen. Setups 2 and 3 show there as "coming soon" until they're connected.

Each camera uploads its photos over FTP into a folder named after its **camera id** (the "FTP folder" setting under Photos on the web page), e.g. `ftp://<server>/a7rv/`. Tell the app where the server is in a `.env` file (copy `.env.example`; git ignores `.env`):

```sh
PHOTO_SYNTHESIZER_FTP_URL=ftp://camera:YOUR_PASSWORD@192.168.7.133
```

Every JPEG in the camera's folder is recorded in `data/state.db` and gets a small preview in `data/previews/<camera>/`, which the **Timelapse** panel at the bottom of the page plays in order (RAW files are ignored). The app checks the folder every 10 seconds and only reads from the FTP server. Photos removed from the folder drop out of the viewer, so empty the camera's folder on the server before starting a new timelapse (formatting the card doesn't touch the copies already uploaded).

## Photo schedule

Photos follow the clock, counted from midnight, not the moment you save settings: every 1 minute fires at the start of each minute, every 15 at :00, :15, :30 and :45, every 60 at the top of each hour. Add seconds for shorter or in-between intervals: 0 min 30 s fires at :00 and :30 of each minute, 1 min 30 s at 00:00:00, 00:01:30, 00:03:00 and so on. Only times inside the photo window count. The interval must be at least 5 seconds, and longer than one photo takes.

Each photo counts back from the moment the shutter fires. The grow light, if it's on, switches off **5 seconds** before the shot ("Grow light off before"). The film lights come on "Film light before" seconds before the camera starts focusing. After the shot the film lights stay on for "Film light after", then switch off and the grow light goes back to its schedule. If the grow light is already off (e.g. for the night), its relay isn't touched.

## Where things are stored

- `wiring.json`: which GPIO pin drives which piece of equipment. Fixed. Edit only if you rewire.
- `setups/<id>.json`: schedules for each setup (`setup-1.json` …). Edited from the web page; safe to hand-edit while the service is stopped. Each setup's equipment is fixed in `app/config.py`.
- `pump.json`: the shared pump's schedule.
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
