"""Read-only access to the FTP server the cameras upload their photos to."""

import ftplib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

MAX_DEPTH = 3  # how far into subfolders to look (some cameras upload into dated folders)


@dataclass(frozen=True)
class RemoteFile:
    path: str  # relative to the camera's folder, e.g. "DSC01234.JPG" or "100MSDCF/DSC01234.JPG"
    size: int
    modified: datetime | None  # UTC, from the server


class FtpServer:
    def __init__(self, url: str):
        u = urlsplit(url)
        if u.scheme != "ftp" or not u.hostname:
            raise ValueError("FTP URL should look like ftp://user:password@host")
        self.host = u.hostname
        self.port = u.port or 21
        self.user = unquote(u.username or "anonymous")
        self.password = unquote(u.password or "")

    def display(self, folder: str = "") -> str:
        """The URL without the password, safe to show on the web page."""
        return f"ftp://{self.user}@{self.host}/{folder.strip('/')}/" if folder else f"ftp://{self.user}@{self.host}/"

    def _connect(self) -> ftplib.FTP:
        ftp = ftplib.FTP(timeout=20)
        ftp.connect(self.host, self.port)
        ftp.login(self.user, self.password)
        return ftp

    def list_files(self, folder: str) -> list[RemoteFile]:
        """Every file in /<folder>/ (and its subfolders). Missing folder = no files yet."""
        with self._connect() as ftp:
            try:
                ftp.cwd("/" + folder.strip("/"))
            except ftplib.error_perm:
                return []
            out: list[RemoteFile] = []
            self._walk(ftp, "", out, 0)
            return out

    def _walk(self, ftp: ftplib.FTP, rel: str, out: list[RemoteFile], depth: int) -> None:
        for name, facts in ftp.mlsd(rel or ".", facts=["type", "size", "modify"]):
            if name.startswith("."):
                continue
            path = f"{rel}/{name}" if rel else name
            kind = facts.get("type", "")
            if kind == "file":
                out.append(RemoteFile(path, int(facts.get("size", 0)), _mlsd_time(facts.get("modify"))))
            elif kind == "dir" and depth < MAX_DEPTH:
                self._walk(ftp, path, out, depth + 1)

    def download(self, folder: str, path: str, dest: Path) -> None:
        with self._connect() as ftp, open(dest, "wb") as f:
            ftp.retrbinary(f"RETR /{folder.strip('/')}/{path}", f.write)


def _mlsd_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
