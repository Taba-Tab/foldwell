"""Files in a private folder. A server with S3-compatible storage would need the same three functions."""

import secrets
from pathlib import Path
from typing import Protocol

from app.core.settings import get_settings


class FileStore(Protocol):
    def save(self, data: bytes, ending: str) -> str: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalFiles:
    """The names are random, so nobody can guess one, and nothing from outside becomes part of a path."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def _path(self, key: str) -> Path:
        path = (self.folder / key).resolve()
        if not path.is_relative_to(self.folder.resolve()):
            raise ValueError("This key leaves the folder.")
        return path

    def save(self, data: bytes, ending: str) -> str:
        name = secrets.token_hex(16)
        key = f"{name[:2]}/{name}{ending}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def get_files() -> FileStore:
    return LocalFiles(get_settings().files_folder)
