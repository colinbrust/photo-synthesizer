from gpiozero import OutputDevice
from time import sleep

focus = OutputDevice(5, active_high=False)
shutter = OutputDevice(6)

input("Test 1: focus only. Press Enter, the relay should click and the camera should focus.")
focus.on()
sleep(2)
focus.off()

input("Test 2: full photo. Press Enter, the camera should take one picture.")
focus.on()
sleep(1)
shutter.on()
sleep(1)
shutter.off()
focus.off()

input("Test 3: three photos, 5 seconds apart. Press Enter.")
for i in range(3):
    focus.on()
    sleep(1)
    shutter.on()
    sleep(1)
    shutter.off()
    focus.off()
    print(f"Photo {i + 1} done")
    sleep(5)

print("Done. Check playback on the camera for 4 photos.")
