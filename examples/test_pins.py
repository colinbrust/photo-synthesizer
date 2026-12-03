import gpiozero
import time

pins = [17, 27, 22, 23]
relays = [gpiozero.OutputDevice(p, active_high=False, initial_value=False) for p in pins]

for i, r in enumerate(relays, start=1):
    print(f"Relay {i} ON")
    r.on()
    time.sleep(1)
    r.off()