"""Keeps a record of every JPEG in each camera's FTP folder, for the web page's timelapse viewer.

Each new JPEG is downloaded once and shrunk to a preview, and the full-size download is
thrown away (the originals stay on the FTP server; RAW files are ignored). When photos are
removed from the folder, e.g. it's emptied before a new timelapse, they leave the viewer too.
"""

import ftplib
import logging
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from . import db
from .config import DATA_DIR, FTP_URL
from .ftp import FtpServer, RemoteFile

log = logging.getLogger("photo_synthesizer.timelapse")

PREVIEWS_DIR = DATA_DIR / "previews"
PREVIEW_SIZE = (1600, 1600)  # longest side, in pixels
JPEG_EXT = (".jpg", ".jpeg")


def ftp_server() -> FtpServer | None:
    return FtpServer(FTP_URL) if FTP_URL else None


def preview_path(camera: str, path: str) -> Path:
    """Where the preview of the photo at `path` (in the camera's folder) is kept."""
    return PREVIEWS_DIR / camera / (path.replace("/", "__") + ".jpg")


def _iso(f: RemoteFile) -> str | None:
    return f.modified.isoformat(timespec="seconds") if f.modified else None


class Watcher:
    """Syncs one camera's FTP folder into the database. Blocking: run poll() with asyncio.to_thread()."""

    def __init__(self, camera: str) -> None:
        self.camera = camera
        # JPEGs seen on the last poll that weren't recorded yet, with their size then.
        # A file is only recorded once its size stops changing, so we never grab a half-uploaded photo.
        self._pending: dict[str, int] = {}

    def poll(self, server: FtpServer) -> int:
        """Record new JPEGs (making previews) and forget removed ones. Returns how many were added."""
        camera = self.camera
        remote = [f for f in server.list_files(camera) if f.path.lower().endswith(JPEG_EXT)]
        known = db.jpeg_paths(camera)

        gone = known - {f.path for f in remote}
        if gone:
            db.remove_jpegs(camera, gone)
            for path in gone:
                preview_path(camera, path).unlink(missing_ok=True)
            log.info("%s: %d photo(s) no longer on the FTP server", camera, len(gone))

        new = [f for f in remote if f.path not in known]
        ready = [f for f in new if self._pending.get(f.path) == f.size]
        self._pending = {f.path: f.size for f in new if f not in ready}

        # Oldest first, so the viewer plays them in the order they were taken.
        ready.sort(key=lambda f: (f.modified is None, f.modified, f.path))
        added = 0
        for f in ready:
            # Make the preview first, so a recorded photo's preview is always there to show.
            dest = preview_path(camera, f.path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(suffix=".jpg", dir=dest.parent) as tmp:
                try:
                    server.download(camera, f.path, Path(tmp.name))
                except ftplib.all_errors as e:
                    # Network trouble: leave it unrecorded so the next check tries again.
                    log.warning("Couldn't download %s/%s, will retry: %s", camera, f.path, e)
                    continue
                try:
                    _make_preview(Path(tmp.name), dest)
                    has_preview = True
                except Exception:
                    log.exception("Couldn't make a preview of %s/%s", camera, f.path)
                    has_preview = False
            db.add_jpeg(camera, f.path, f.size, _iso(f), preview=has_preview)
            added += 1
        if added:
            log.info("%s: %d new photo(s) from %s", camera, added, server.display(camera))
        return added


def _make_preview(src: Path, dest: Path) -> None:
    with Image.open(src) as im:
        im.draft("RGB", PREVIEW_SIZE)  # decode big JPEGs at reduced size: much faster
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail(PREVIEW_SIZE)
        part = dest.with_suffix(".part")
        im.save(part, "JPEG", quality=85)
        part.replace(dest)
