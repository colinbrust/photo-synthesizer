"""Start the Photo Synthesizer web app and API.

    python main.py            run the app
    python main.py --reset    start over from scratch (see reset() below)

Environment (also read from a .env file in the project folder):
    PHOTO_SYNTHESIZER_HARDWARE  "dummy" (default) or "gpio" on the Pi
    PHOTO_SYNTHESIZER_FTP_URL   where the cameras upload photos, e.g. ftp://camera:secret@192.168.7.133
    PHOTO_SYNTHESIZER_HOST      default 0.0.0.0 (reachable from other devices on your network)
    PHOTO_SYNTHESIZER_PORT      default 8000
"""

import argparse
import os
import shutil
import sys
from datetime import datetime

import uvicorn


def reset(yes: bool) -> None:
    """Move every setup, the pump settings and all history (setups/, pump.json, data/) into backups/<time>/.

    The next start begins with no setups. .env (the FTP login) and wiring.json are kept.
    Stop the service first, or it will keep running with the old setups.
    """
    from app.config import DATA_DIR, PUMP_PATH, ROOT, SETUPS_DIR

    targets = [p for p in (SETUPS_DIR, DATA_DIR, PUMP_PATH) if p.exists()]
    if not targets:
        print("Nothing to reset: there are no setups or history yet.")
        return
    dest = ROOT / "backups" / datetime.now().strftime("reset-%Y%m%d-%H%M%S")
    names = ", ".join(p.name + ("/" if p.is_dir() else "") for p in targets)
    if not yes:
        answer = input(f"Move {names} to {dest.relative_to(ROOT)}/ and start from scratch? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            sys.exit(1)
    dest.mkdir(parents=True)
    for p in targets:
        shutil.move(str(p), dest / p.name)
    print(f"Done. Old setups and history are in {dest}. Delete that folder if you don't need them.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Photo Synthesizer")
    parser.add_argument("--reset", action="store_true", help="start over: back up and remove all setups and history")
    parser.add_argument("-y", "--yes", action="store_true", help="with --reset: don't ask first")
    args = parser.parse_args()
    import app.config  # noqa: F401  (reads .env, so HOST/PORT there apply too)

    if args.reset:
        reset(args.yes)
        return
    uvicorn.run(
        "app.main:app",
        host=os.getenv("PHOTO_SYNTHESIZER_HOST", "0.0.0.0"),
        port=int(os.getenv("PHOTO_SYNTHESIZER_PORT", "8000")),
    )


if __name__ == "__main__":
    main()
