"""Start the Photo Synthesizer web app and API.

    python main.py

Environment:
    PHOTO_SYNTHESIZER_HARDWARE  "dummy" (default) or "gpio" on the Pi
    PHOTO_SYNTHESIZER_HOST      default 0.0.0.0 (reachable from other devices on your network)
    PHOTO_SYNTHESIZER_PORT      default 8000
"""

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host=os.getenv("PHOTO_SYNTHESIZER_HOST", "0.0.0.0"),
        port=int(os.getenv("PHOTO_SYNTHESIZER_PORT", "8000")),
    )


if __name__ == "__main__":
    main()
