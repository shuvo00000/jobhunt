"""Protections that apply to every request.

There is no login, so the rule is: only pages from this computer may use the API.
docs/SECURITY.md explains what that covers and what it does not.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOCAL_HOSTS = ["127.0.0.1", "localhost"]
MAX_BODY = 6 * 1024 * 1024  # an upload may have 5 MB, and the form around it needs a little

PAGE_POLICY = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
               "form-action 'self'; frame-ancestors 'none'")
# The API description at /docs loads its interface from this one address.
DOCS_POLICY = PAGE_POLICY.replace("default-src 'self'", "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net").replace(
    "style-src 'self'", "style-src 'self' https://cdn.jsdelivr.net").replace("img-src 'self' data:", "img-src 'self' data: https://fastapi.tiangolo.com")
HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
           "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin"}


class TooLarge(Exception):
    pass


class LocalOnly:
    """Refuse other websites and oversized requests, and add security headers to every reply."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers, started, received = Headers(scope=scope), False, 0

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                out = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    out.setdefault(name, value)
                out.setdefault("Content-Security-Policy", DOCS_POLICY if scope["path"] in ("/docs", "/redoc") else PAGE_POLICY)
                if scope["path"].startswith("/api/"):
                    out.setdefault("Cache-Control", "no-store")  # personal data does not belong in a browser cache
            await send(message)

        async def receive_limited() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BODY:
                raise TooLarge
            return message

        def refuse(text: str, status: int):
            return JSONResponse({"detail": text}, status)(scope, receive, send_with_headers)

        # Browsers send one of these with every request that another website causes.
        origin = headers.get("origin")
        if (origin and urlsplit(origin).hostname not in LOCAL_HOSTS) or (headers.get("sec-fetch-site") == "cross-site" and scope["path"].startswith("/api/")):
            return await refuse("Requests from other websites are not allowed", 403)
        size = headers.get("content-length", "0")
        if not size.isdigit() or int(size) > MAX_BODY:
            return await refuse("This is too large. The limit is 5 MB.", 413)
        try:
            await self.app(scope, receive_limited, send_with_headers)
        except TooLarge:
            if not started:
                await refuse("This is too large. The limit is 5 MB.", 413)
