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
| 🌱 **Grow light 1** | GPIO 2 | **3** | **4** | **5V** | 🔴 5V power |
| 🌱 **Grow light 2** | GPIO 3 | **5** | **6** | GND | ⚫ ground |
| 🌱 **Grow light 3** | GPIO 4 | **7** | **8** | GPIO 14 | 📷 **Camera 1 focus** |
| ⚫ ground | GND | **9** | **10** | GPIO 15 | 📷 **Camera 1 shutter** ⚠️ high-trigger |
| 📷 **Camera 2 focus** | GPIO 17 | **11** | **12** | GPIO 18 | 📷 **Camera 2 shutter** ⚠️ high-trigger |
| 📷 **Camera 3 focus** | GPIO 27 | **13** | **14** | GND | ⚫ ground |
| 📷 **Camera 3 shutter** ⚠️ high-trigger | GPIO 22 | **15** | **16** | GPIO 23 | 💡 **Film light 1.1** |
| 🔴 3.3V power | **3.3V** | **17** | **18** | GPIO 24 | 💡 **Film light 1.2** |
| 💡 **Film light 1.3** | GPIO 10 | **19** | **20** | GND | ⚫ ground |
| 💡 **Film light 1.4** | GPIO 9 | **21** | **22** | GPIO 25 | 💡 **Film light 2.1** |
| 💡 **Film light 2.2** | GPIO 11 | **23** | **24** | GPIO 8 | 💡 **Film light 2.3** |
| ⚫ ground | GND | **25** | **26** | GPIO 7 | 💡 **Film light 2.4** |
| ⛔ don't use (HAT ID) | ID_SD | **27** | **28** | ID_SC | ⛔ don't use (HAT ID) |
| 💡 **Film light 3.1** | GPIO 5 | **29** | **30** | GND | ⚫ ground |
| 💡 **Film light 3.2** | GPIO 6 | **31** | **32** | GPIO 12 | 💡 **Film light 3.3** |
| 💡 **Film light 3.4** | GPIO 13 | **33** | **34** | GND | ⚫ ground |
| 💧 **Water pump** | GPIO 19 | **35** | **36** | GPIO 16 | · spare |
| · spare | GPIO 26 | **37** | **38** | GPIO 20 | · spare |
| ⚫ ground | GND | **39** | **40** | GPIO 21 | · spare |

📷 camera · 🌱 grow light · 💡 film light · 💧 pump · 🔴 power · ⚫ ground · · spare

## By equipment

| Equipment | Relay | GPIO | Header pin | Trigger |
| --- | --- | ---: | ---: | --- |
| 📷 Camera 1 | focus (half-press) | 14 | 8 | low |
| 📷 Camera 1 | shutter | 15 | 10 | high |
| 📷 Camera 2 | focus (half-press) | 17 | 11 | low |
| 📷 Camera 2 | shutter | 18 | 12 | high |
| 📷 Camera 3 | focus (half-press) | 27 | 13 | low |
| 📷 Camera 3 | shutter | 22 | 15 | high |
| 🌱 Grow light 1 |  | 2 | 3 | low |
| 🌱 Grow light 2 |  | 3 | 5 | low |
| 🌱 Grow light 3 |  | 4 | 7 | low |
| 💡 Film light 1.1 |  | 23 | 16 | low |
| 💡 Film light 1.2 |  | 24 | 18 | low |
| 💡 Film light 1.3 |  | 10 | 19 | low |
| 💡 Film light 1.4 |  | 9 | 21 | low |
| 💡 Film light 2.1 |  | 25 | 22 | low |
| 💡 Film light 2.2 |  | 11 | 23 | low |
| 💡 Film light 2.3 |  | 8 | 24 | low |
| 💡 Film light 2.4 |  | 7 | 26 | low |
| 💡 Film light 3.1 |  | 5 | 29 | low |
| 💡 Film light 3.2 |  | 6 | 31 | low |
| 💡 Film light 3.3 |  | 12 | 32 | low |
| 💡 Film light 3.4 |  | 13 | 33 | low |
| 💧 Water pump |  | 19 | 35 | low |

**Spare:** GPIO 16 (pin 36), GPIO 26 (pin 37), GPIO 20 (pin 38), GPIO 21 (pin 40).

## Notes

- **Trigger.** *Low* means the relay switches on when the pin goes LOW, which is what most relay
  boards do. The camera **shutters are high-trigger**. That's why they sit on GPIO 14 and up, and not
  on GPIO 2–8, which are pulled HIGH while the Pi boots: a high-trigger shutter there would be
  pressed on every boot.
- **Power and ground.** Each relay board also needs its VCC and GND connected. Check your board's
  label, but this is usually VCC to a 5V pin (2 or 4) and GND to any ground pin. The Pi and the
  relay boards must share a ground.
- **Leave I2C, SPI and serial off** in `raspi-config`. When they're on, they take over GPIO 2–3,
  7–11 and 14–15.
- **Don't use pins 27 and 28.** They're reserved for HAT identification.
- **Check the wiring:** stop the service, then run `uv run python examples/test_wiring.py`. It
  clicks each relay in turn and prints what it should be. Add a name to test just one, e.g.
  `uv run python examples/test_wiring.py camera_2`. Camera shutters really fire.
- **Rewiring:** edit `wiring.json`, restart the app, and update this page to match.
