from gpiozero import OutputDevice

from .base import Relay


class GpioRelay(Relay):
    """A relay wired to a Raspberry Pi GPIO pin."""

    def __init__(self, name: str, pin: int, active_high: bool):
        self.name = name
        self.pin = pin
        self._dev = OutputDevice(pin, active_high=active_high, initial_value=False)

    def on(self) -> None:
        self._dev.on()

    def off(self) -> None:
        self._dev.off()

    @property
    def is_on(self) -> bool:
        return bool(self._dev.value)

    def close(self) -> None:
        self._dev.close()
