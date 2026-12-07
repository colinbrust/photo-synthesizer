#!/usr/bin/env python3
"""Connect to a Sony camera via RemoteCli and take one picture.

Requires: pip install pexpect
"""
import sys
import time
import pexpect

BUILD_DIR = "/home/photomaster/sony-sdk/RemoteCli/build"
EXECUTABLE = f"{BUILD_DIR}/RemoteCli"
PROMPT = r"input>"      # RemoteCli prompt text; adjust if yours differs
NUM_INPUTS = 4          # number of '1' responses needed to fire the shutter
TIMEOUT = 30            # seconds to wait for each prompt
CAPTURE_WAIT = 5        # seconds to let the capture finish before exiting


def main():
    child = pexpect.spawn(EXECUTABLE, cwd=BUILD_DIR, encoding="utf-8", timeout=TIMEOUT)
    child.logfile_read = sys.stdout  # echo camera output to the terminal

    try:
        for _ in range(NUM_INPUTS):
            child.expect(PROMPT)
            child.sendline("1")
        time.sleep(CAPTURE_WAIT)
    except (pexpect.TIMEOUT, pexpect.EOF) as e:
        print(f"\nFailed waiting for prompt: {type(e).__name__}", file=sys.stderr)
        return 1
    finally:
        child.terminate(force=True)

    print("\nPicture taken.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
