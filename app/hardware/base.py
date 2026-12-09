from abc import ABC, abstractmethod


class Relay(ABC):
    name: str
    pin: int | None

    @abstractmethod
    def on(self) -> None: ...

    @abstractmethod
    def off(self) -> None: ...

    @property
    @abstractmethod
    def is_on(self) -> bool: ...

    def close(self) -> None:
        """Release the GPIO pin. Called when a setup is deleted or its pins change."""
