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

`./deploy/reset.sh` stops the service, moves `setups/`, `pump.json` and `data/` into `backups/reset-<time>/`, and starts it again with no setups. Then create setups from the web page. Without the service: `uv run main.py --reset`. `wiring.json` is kept.

## Wiring

See **[docs/wiring.md](docs/wiring.md)** for a pin-by-pin diagram of the whole header.

Every relay is pre-wired, and [`wiring.json`](wiring.json) says what each GPIO pin drives: 3 cameras (focus + shutter each), 3 grow lights, 12 film lights and the pump. Pins are used in order down the 40-pin header (`header_pin` is the physical pin number). Camera shutters are high-trigger relays, so they're kept off GPIO 2–8, which sit HIGH while the Pi boots. Everything else is low-trigger.

| Equipment | GPIO | Header pins |
| --- | --- | --- |
| Camera 1 / 2 / 3 (focus, shutter) | 14, 15 / 17, 18 / 27, 22 | 8, 10 / 11, 12 / 13, 15 |
| Grow light 1–3 | 2, 3, 4 | 3, 5, 7 |
| Film light 1.1–1.4 | 23, 24, 10, 9 | 16, 18, 19, 21 |
| Film light 2.1–2.4 | 25, 11, 8, 7 | 22, 23, 24, 26 |
| Film light 3.1–3.4 | 5, 6, 12, 13 | 29, 31, 32, 33 |
| Water pump | 19 | 35 |
| Spare | 16, 26, 20, 21 | 36, 37, 38, 40 |

Leave I2C, SPI and the serial port turned off in `raspi-config`, since they'd claim some of these pins. To check the wires, stop the service and run `uv run python examples/test_wiring.py`. It clicks each relay in turn and prints which one it should be (camera shutters really fire). If you rewire something, edit `wiring.json` and restart.

On the web page, each setup picks **one camera, one grow light and up to four film lights**. Equipment another setup is using is greyed out. The film lights all switch on together for each photo. The **water pump is shared**: its schedule is set once, in the panel above the setup tabs.

## Photos and the timelapse viewer

Each camera uploads its photos over FTP into a folder named after its **camera id** (the "FTP folder" setting under Photos on the web page), e.g. `ftp://<server>/a7rv/`. Tell the app where the server is in a `.env` file (copy `.env.example`; git ignores `.env`):

```sh
PHOTO_SYNTHESIZER_FTP_URL=ftp://camera:YOUR_PASSWORD@192.168.7.133
```

Every JPEG in the camera's folder is recorded in `data/state.db` and gets a small preview in `data/previews/<camera>/`, which the **Timelapse** panel at the bottom of the page plays in order (RAW files are ignored). The app checks the folder every 10 seconds and only reads from the FTP server. Photos removed from the folder drop out of the viewer, so empty the camera's folder on the server before starting a new timelapse (formatting the card doesn't touch the copies already uploaded).

## Photo schedule

Photos follow the clock, counted from midnight, not the moment you save settings: every 1 minute fires at the start of each minute, every 15 at :00, :15, :30 and :45, every 60 at the top of each hour. Only times inside the photo window count.

## Where things are stored

- `wiring.json`: which GPIO pin drives which piece of equipment. Fixed. Edit only if you rewire.
- `setups/<id>.json`: settings for each timelapse setup (equipment, schedules). Edited from the web page; safe to hand-edit while the service is stopped.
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
