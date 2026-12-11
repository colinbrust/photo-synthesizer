"""Cameras. Each setup has one, named by a short id (like "a7rv") set in its photo settings."""

import asyncio
from abc import ABC, abstractmethod

from .base import Relay
from .shutter import take_photo


class Camera(ABC):
    def __init__(self, camera_id: str, setup_id: str):
        self.id = camera_id  # e.g. "a7rv": says which camera this is
        self.setup_id = setup_id

    @property
    def ftp_folder(self) -> str:
        """The camera uploads its photos into this folder on the FTP server (see PHOTO_SYNTHESIZER_FTP_URL)."""
        return self.id

    @abstractmethod
    async def capture(self, focus_seconds: float, press_seconds: float) -> None:
        """Take one photo."""


class RelayCamera(Camera):
    """A camera fired through the intervalometer relays. The camera uploads each shot to FTP itself.

    focus/shutter are None when the setup hasn't picked a camera yet.
    """

    def __init__(self, camera_id: str, setup_id: str, focus: Relay | None, shutter: Relay | None):
        super().__init__(camera_id, setup_id)
        self.focus = focus
        self.shutter = shutter

    async def capture(self, focus_seconds: float, press_seconds: float) -> None:
        if self.focus is None or self.shutter is None:
            raise RuntimeError("no camera picked for this setup")
        await asyncio.to_thread(take_photo, self.focus, self.shutter, focus_seconds, press_seconds)
