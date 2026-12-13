# Wiring diagram

What each pin on the Raspberry Pi's 40-pin header is wired to. This page is generated from
[`wiring.json`](../wiring.json), which is what the app actually reads. If the two ever disagree,
`wiring.json` wins.

## Finding pin 1

Hold the Pi with the header along the top edge and the USB ports on the right. **Pin 1** is the
square solder pad at the left end of the header, in the row nearer the middle of the board.

- **Odd pins** (1, 3, 5 … 39) are the inner row, nearer the middle of the board: the left column below.
- **Even pins** (2, 4, 6 … 40) are the outer row, along the board edge: the right column below.

## The header

| Wired to | Function | Pin | Pin | Function | Wired to |
| ---: | ---: | :---: | :---: | :--- | :--- |
| 🔴 3.3V power | **3.3V** | **1** | **2** | **5V** | 🔴 5V power |
| 🌱 **Grow light 1** (Setup 1) high-trigger | GPIO 2 | **3** | **4** | **5V** | 🔴 5V power |
| 💡 **Film lights 1** (Setup 1, all together) high-trigger | GPIO 3 | **5** | **6** | GND | ⚫ ground |
| · spare | GPIO 4 | **7** | **8** | GPIO 14 | 📷 **Camera 1 focus** (Setup 1) |
| ⚫ ground | GND | **9** | **10** | GPIO 15 | 📷 **Camera 1 shutter** (Setup 1) ⚠️ high-trigger |
| · spare | GPIO 17 | **11** | **12** | GPIO 18 | · spare |
| · spare | GPIO 27 | **13** | **14** | GND | ⚫ ground |
| · spare | GPIO 22 | **15** | **16** | GPIO 23 | · spare |
| 🔴 3.3V power | **3.3V** | **17** | **18** | GPIO 24 | · spare |
| · spare | GPIO 10 | **19** | **20** | GND | ⚫ ground |
| · spare | GPIO 9 | **21** | **22** | GPIO 25 | · spare |
| · spare | GPIO 11 | **23** | **24** | GPIO 8 | · spare |
| ⚫ ground | GND | **25** | **26** | GPIO 7 | · spare |
| ⛔ don't use (HAT ID) | ID_SD | **27** | **28** | ID_SC | ⛔ don't use (HAT ID) |
| · spare | GPIO 5 | **29** | **30** | GND | ⚫ ground |
| · spare | GPIO 6 | **31** | **32** | GPIO 12 | · spare |
| · spare | GPIO 13 | **33** | **34** | GND | ⚫ ground |
| 💧 **Water pump** (shared) high-trigger | GPIO 19 | **35** | **36** | GPIO 16 | · spare |
| · spare | GPIO 26 | **37** | **38** | GPIO 20 | · spare |
| ⚫ ground | GND | **39** | **40** | GPIO 21 | · spare |

📷 camera · 🌱 grow light · 💡 film light · 💧 pump · 🔴 power · ⚫ ground · · spare

## By equipment

Only Setup 1 is connected for now. Setups 2 and 3 show in the web page but are inactive.

| Equipment | Setup | Relay | GPIO | Header pin | Trigger |
| --- | --- | --- | ---: | ---: | --- |
| 📷 Camera 1 | 1 | focus (half-press) | 14 | 8 | low |
| 📷 Camera 1 | 1 | shutter | 15 | 10 | high |
| 🌱 Grow light 1 | 1 |  | 2 | 3 | high |
| 💡 Film lights 1 (all four together) | 1 |  | 3 | 5 | high |
| 💧 Water pump | shared |  | 19 | 35 | high |

**Spare:** every other GPIO.

## Notes

- **Trigger.** *Low* means the relay switches on when the pin goes LOW, which is what most relay
  boards do. The camera **shutters**, the **grow light**, the **film lights** and the **pump** are high-trigger
  (`"active_high": true` in `wiring.json`). The grow light on GPIO 2 is therefore on while the Pi
  boots, until the app starts. That's why they sit on GPIO 14 and up, and not
  on GPIO 2–8, which are pulled HIGH while the Pi boots: a high-trigger shutter there would be
  pressed on every boot.
- **Power and ground.** Each relay board also needs its VCC and GND connected. Check your board's
  label, but this is usually VCC to a 5V pin (2 or 4) and GND to any ground pin. The Pi and the
  relay boards must share a ground.
- **Leave I2C, SPI and serial off** in `raspi-config`. When they're on, they take over GPIO 2–3,
  7–11 and 14–15.
- **Don't use pins 27 and 28.** They're reserved for HAT identification.
- **Check the wiring:** stop the service, then run `uv run python examples/test_wiring.py`. It
  clicks each relay in turn and prints what it should be. To switch one relay on and leave it on
  while you look, use `uv run python examples/relay.py` (e.g. `relay.py pump on`). Camera
  shutters really fire.
- **Rewiring:** edit `wiring.json`, and `SETUPS` in `app/config.py` if a setup's equipment
  changes, restart the app, and update this page to match.
