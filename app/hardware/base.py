from abc import ABC, abstractmethod


class Relay(ABC):
    name: str

    @abstractmethod
    def on(self) -> None: ...

    @abstractmethod
    def off(self) -> None: ...

    @property
    @abstractmethod
    def is_on(self) -> bool: ...


class Camera(ABC):
    @abstractmethod
    def capture(self, model: str) -> str:
        """Take a photo with the given camera model; return the saved file path."""
