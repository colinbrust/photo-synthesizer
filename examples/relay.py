"""Turn any relay in wiring.json on or off by name, to test one piece of equipment.

Run on the Pi with the service stopped (it holds the pins):
    sudo systemctl stop photo-synthesizer

    uv run python examples/relay.py                       # interactive: list, pick, toggle
    uv run python examples/relay.py pump on               # on until you press Enter, then off
    uv run python examples/relay.py grow_light_1 off      # held off until you press Enter
    uv run python examples/relay.py film_lights_1 on -s 10 # on for 10 seconds, then off
    uv run python examples/relay.py camera_1_shutter on -s 0.2
    uv run python examples/relay.py gpio19 on             # by BCM number instead of name

On vs off follows each line's active_high in wiring.json, so "on" always means the
equipment is running. The pin is only held while the script runs: everything is
switched off as it exits, and then let go (pins with a pull-up, like GPIO 2 and 3, drift HIGH).
"""

import argparse
import sys
import time
from pathlib import Path

from gpiozero import OutputDevice

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.wiring import Line, label, load  # noqa: E402


def relays() -> dict[str, Line]:
    """name -> Line, with spaces as underscores ("camera_1 focus" -> "camera_1_focus")."""
    return {name.replace(" ", "_"): line for name, line in load().lines()}


def find(query: str, lines: dict[str, Line]) -> tuple[str, Line]:
    q = query.strip().lower().replace(" ", "_")
    if q.startswith("gpio") and q[4:].isdigit():
        gpio = int(q[4:])
        hits = [(n, l) for n, l in lines.items() if l.gpio == gpio]
    elif q in lines:
        return q, lines[q]
    elif q.isdigit() and 1 <= int(q) <= len(lines):  # number from the interactive list
        return list(lines.items())[int(q) - 1]
    else:
        hits = [(n, l) for n, l in lines.items() if q in n]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise LookupError(f"Nothing in wiring.json matches “{query}”.")
    raise LookupError(f"“{query}” matches several: {', '.join(n for n, _ in hits)}")


def describe(name: str, line: Line) -> str:
    device, _, role = name.rpartition("_")
    if role not in ("focus", "shutter"):
        device, role = name, ""
    what = f"{label(device)} {role}".strip()
    trigger = "active-high" if line.active_high else "low-trigger"
    return f"{what:<20} {name:<18} GPIO {line.gpio:<3} pin {line.header_pin:<3} {trigger}"


class Bench:
    """Opens pins on demand and keeps them open, so a relay stays where you put it."""

    def __init__(self):
        self.open: dict[str, OutputDevice] = {}

    def set(self, name: str, line: Line, on: bool) -> None:
        dev = self.open.get(name)
        if dev is None:
            dev = self.open[name] = OutputDevice(line.gpio, active_high=line.active_high, initial_value=False)
        dev.on() if on else dev.off()
        pin = "HIGH" if on == line.active_high else "LOW"
        print(f"{name}: {'ON ' if on else 'OFF'} (GPIO {line.gpio} {pin})")

    def is_on(self, name: str) -> bool:
        return name in self.open and bool(self.open[name].value)

    def close(self) -> None:
        for name, dev in self.open.items():
            dev.off()
            dev.close()
        if self.open:
            print("All relays off.")
        self.open.clear()


def interactive(lines: dict[str, Line], bench: Bench) -> None:
    def show():
        for i, (name, line) in enumerate(lines.items(), start=1):
            state = "ON " if bench.is_on(name) else "   "
            print(f"{i:>3}. {state} {describe(name, line)}")

    show()
    print("\nType a name, list number or gpioN, optionally followed by on/off (default: toggle).")
    print("“list” shows everything again, “off” turns all off, “q” quits.")
    while True:
        try:
            cmd = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not cmd:
            continue
        if cmd in ("q", "quit", "exit"):
            return
        if cmd in ("l", "ls", "list"):
            show()
            continue
        if cmd == "off":
            for name in list(bench.open):
                bench.set(name, lines[name], False)
            continue
        target, _, state = cmd.rpartition(" ") if cmd.split()[-1] in ("on", "off") else (cmd, "", "")
        try:
            name, line = find(target, lines)
        except LookupError as e:
            print(e)
            continue
        want = (state == "on") if state else not bench.is_on(name)
        bench.set(name, line, want)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("relay", nargs="?", help="name (or part of one), list number, or gpioN")
    parser.add_argument("state", nargs="?", choices=("on", "off"), default="on")
    parser.add_argument("-s", "--seconds", type=float, help="hold this long, then let go (default: until Enter)")
    parser.add_argument("-l", "--list", action="store_true", help="list every relay and exit")
    args = parser.parse_args()

    lines = relays()
    if args.list:
        for i, (name, line) in enumerate(lines.items(), start=1):
            print(f"{i:>3}. {describe(name, line)}")
        return

    bench = Bench()
    try:
        if args.relay is None:
            interactive(lines, bench)
            return
        try:
            name, line = find(args.relay, lines)
        except LookupError as e:
            sys.exit(str(e))
        print(describe(name, line))
        # Hold the pin either way: once the script exits the pin is let go, and GPIO 2 and 3
        # have pull-ups on the board, so a let-go pin reads HIGH whatever we last set.
        bench.set(name, line, args.state == "on")
        if args.seconds is not None:
            time.sleep(args.seconds)
        else:
            try:
                input("Holding. Press Enter to let go… ")
            except (EOFError, KeyboardInterrupt):
                print()
    finally:
        bench.close()


if __name__ == "__main__":
    main()
