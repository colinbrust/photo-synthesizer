"""Click every relay in wiring.json, one at a time, so you can check each wire goes where the file says.

Run on the Pi with the service stopped (it holds the pins):
    sudo systemctl stop photo-synthesizer
    uv run python examples/test_wiring.py            # everything
    uv run python examples/test_wiring.py camera_2   # just the names that contain "camera_2"

Camera shutters really fire, so expect photos.
"""

import sys
import time
from pathlib import Path

from gpiozero import OutputDevice

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.wiring import label, load  # noqa: E402

ON_SECONDS = 1.0

only = sys.argv[1] if len(sys.argv) > 1 else ""
lines = [(name, line) for name, line in load().lines() if only in name]
if not lines:
    sys.exit(f"Nothing in wiring.json matches “{only}”.")

for name, line in lines:
    device, _, role = name.partition(" ")
    what = f"{label(device)} {role}".strip()
    print(f"{what:<22} GPIO {line.gpio:<3} header pin {line.header_pin:<3}", end="", flush=True)
    relay = OutputDevice(line.gpio, active_high=line.active_high, initial_value=False)
    try:
        relay.on()
        time.sleep(ON_SECONDS)
        relay.off()
    finally:
        relay.close()
    print("  clicked")
    time.sleep(0.5)

print("Done.")
