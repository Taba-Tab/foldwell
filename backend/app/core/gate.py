"""Stands around every request: a number, the origin check, size limits, security headers, the cookie and one log line."""

import asyncio
import json
from time import perf_counter
from urllib.parse import urlsplit
from weakref import WeakKeyDictionary

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import body
from app.core.logs import log, new_number, request_number
from app.core.security import cookie_name
from app.core.settings import get_settings

CHANGES = ("POST", "PUT", "PATCH", "DELETE")
LARGEST_BODY = 600_000
LARGEST_UPLOAD = 9_000_000
UPLOADS = ("/api/crew/photos", "/api/office/uploads", "/api/office/returns/photos", "/api/office/imports")
# Signed messages come from another server, without a browser. Their signature is the check.
FROM_OUTSIDE = "/api/payments/messages/"


# Drawing and pricing is pure calculation. Many at once only slow each other down, so a few work and the others wait in line.
CALCULATIONS = ("/api/plans/draw", "/api/plans/price", "/api/plans/guests")
AT_ONCE = 3


def content_policy() -> str:
    """No scripts or styles inside of pages, nothing from other servers. The 3D code needs no exception."""
    dev = get_settings().vite_dev_url
    extra = f" {dev} {dev.replace('http', 'ws', 1)} 'unsafe-inline'" if dev else ""
    return "; ".join(
        (
            f"default-src 'self'{extra}",
            f"script-src 'self'{extra}",
            f"style-src 'self'{extra}",
            f"img-src 'self' data: blob:{extra}",
            "worker-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self' https://checkout.stripe.com",
            "frame-ancestors 'none'",
        )
    )


# The interactive documentation of the API loads its scripts from a CDN, so it gets its own policy.
DOCS_POLICY = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com"
)


def from_our_site(headers: Headers) -> bool:
    """Browsers send the Origin header with every change. Other websites may not send changes to us."""
    origin = headers.get("origin")
    if origin is None:
        return headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")
    return origin in get_settings().allowed_origins or urlsplit(origin).netloc == headers.get("host")


def refusal(scope: Scope, headers: Headers) -> tuple[int, dict[str, object]] | None:
    """Reasons to stop a request before any other code sees it."""
    path, length = scope["path"], headers.get("content-length", "0")
    if scope["method"] in CHANGES and not path.startswith(FROM_OUTSIDE) and not from_our_site(headers):
        return 403, body("wrong_origin", "Changes can only be sent from our own website.", number=request_number.get())
    largest = LARGEST_UPLOAD if path.startswith(UPLOADS) else LARGEST_BODY
    if not length.isdigit() or int(length) > largest or "chunked" in headers.get("transfer-encoding", ""):
        return 413, body("too_large", "This is too large to send.", number=request_number.get())
    return None


class Gate:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.lines: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()

    def line(self) -> asyncio.Semaphore:
        """One waiting line per event loop. The server has one loop, but every test client brings its own."""
        return self.lines.setdefault(asyncio.get_running_loop(), asyncio.Semaphore(AT_ONCE))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        number, started, status = new_number(), perf_counter(), 500
        request_number.set(number)
        scope.setdefault("state", {})

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                self.add_headers(scope, MutableHeaders(scope=message), number)
            await send(message)

        stop = refusal(scope, Headers(scope=scope))
        if stop:
            await answer(send_with_headers, *stop)
        elif scope["path"] in CALCULATIONS:
            async with self.line():
                await self.app(scope, receive, send_with_headers)
        else:
            await self.app(scope, receive, send_with_headers)
        route = getattr(scope.get("route"), "path", "-")
        # Built files and pictures would fill the log, so only their errors are written down.
        if route != "/{path:path}" or status >= 400:
            log.info("%s %s %s %d ms", scope["method"], route, status, (perf_counter() - started) * 1000)

    @staticmethod
    def add_headers(scope: Scope, headers: MutableHeaders, number: str) -> None:
        settings, path = get_settings(), scope["path"]
        headers.setdefault("Content-Security-Policy", DOCS_POLICY if path == "/api/docs" else content_policy())
        headers["X-Content-Type-Options"] = "nosniff"
        headers["Referrer-Policy"] = "same-origin"
        headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        headers["Cross-Origin-Opener-Policy"] = "same-origin"
        headers["X-Request-Number"] = number
        if settings.cookie_secure:
            headers["Strict-Transport-Security"] = "max-age=31536000"
        # Pages and answers depend on the visitor, so no cache in between may keep them.
        headers.setdefault("Cache-Control", "private, no-cache")
        browser = scope["state"].get("browser")
        if browser is not None and browser.company.is_copy:
            headers["X-Own-Copy"] = "1"
        if browser is not None and browser.new_token:
            headers.append("Set-Cookie", cookie(browser.new_token))
            headers["X-CSRF-Token"] = browser.csrf_token
        elif scope["state"].get("signed_out"):
            headers.append("Set-Cookie", cookie("", 0))


def cookie(token: str, seconds: int = 14 * 86400) -> str:
    secure = "; Secure" if get_settings().cookie_secure else ""
    return f"{cookie_name()}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={seconds}{secure}"


async def answer(send: Send, status: int, content: dict[str, object]) -> None:
    data = json.dumps(content).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": data})
