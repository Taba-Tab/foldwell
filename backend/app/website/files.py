"""Delivers the built files of the browser part: scripts, styles, fonts and pictures."""

from pathlib import Path

from fastapi import Request, Response
from fastapi.responses import FileResponse

from app.core.settings import get_settings

TYPES = {
    ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml",
    ".avif": "image/avif", ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".woff2": "font/woff2",
    ".pdf": "application/pdf", ".csv": "text/csv",
}  # fmt: skip


def find(path: str) -> Path | None:
    """A file inside the build folder, never one outside of it and never a hidden one."""
    root = get_settings().frontend_dist.resolve()
    file = (root / path.lstrip("/")).resolve()
    return file if file.suffix in TYPES and file.is_relative_to(root) and not path.startswith((".", "/.")) and file.is_file() else None


def deliver(request: Request, path: str) -> Response | None:
    file = find(path)
    if file is None:
        return None
    # Files in /assets have a fingerprint in their name, so they can never change.
    age = "public, max-age=31536000, immutable" if path.lstrip("/").startswith("assets/") else "public, max-age=3600"
    headers = {"Cache-Control": age}
    if file.suffix in (".js", ".css", ".svg", ".json", ".webmanifest"):
        headers["Vary"] = "Accept-Encoding"
        accepts = request.headers.get("accept-encoding", "")
        for name, ending in (("br", ".br"), ("gzip", ".gz")):
            packed = file.with_name(file.name + ending)
            if name in accepts and packed.is_file():
                return FileResponse(packed, media_type=TYPES[file.suffix], headers=headers | {"Content-Encoding": name})
    return FileResponse(file, media_type=TYPES[file.suffix], headers=headers)
