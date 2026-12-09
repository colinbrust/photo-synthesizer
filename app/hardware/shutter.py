"""Fire the camera through the intervalometer relays (same steps as examples/test_intervalometer.py)."""

import time

from .base import Relay


def take_photo(focus: Relay, shutter: Relay, focus_seconds: float = 1.0, press_seconds: float = 1.0) -> None:
    """Half-press to focus, then press the shutter, then let go of both.

    This blocks while it waits, so call it with asyncio.to_thread() from async code.
    """
    try:
        focus.on()
        time.sleep(focus_seconds)
        shutter.on()
        time.sleep(press_seconds)
    finally:
        # Always let go, even if something went wrong, so the camera isn't stuck half-pressed.
        shutter.off()
        focus.off()
