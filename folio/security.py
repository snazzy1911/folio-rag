"""HTTP boundary for a single trusted workspace."""

import base64
import os
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse


@dataclass(frozen=True)
class Settings:
    db: Path
    production: bool = False
    password: str = field(default="", repr=False)
    api_key: str = field(default="", repr=False)
    model: str = "gpt-4.1-mini"

    def __post_init__(self):
        if self.production and len(self.password.strip()) < 16:
            raise ValueError("Production requires FOLIO_PASSWORD with at least 16 characters.")

    @classmethod
    def from_env(cls):
        mode = os.getenv("FOLIO_ENV", "development")
        if mode not in ("development", "production"):
            raise ValueError("FOLIO_ENV must be development or production.")
        prod = mode == "production"
        return cls(
            Path(os.getenv("FOLIO_DB", "data/folio.db" if prod else "folio.db")),
            prod,
            os.getenv("FOLIO_PASSWORD", ""),
            os.getenv("OPENAI_API_KEY", "").strip(),
            os.getenv("FOLIO_MODEL", "gpt-4.1-mini"),
        )


class Guard:
    def __init__(self, app, settings):
        self.app = app
        self.expected = (
            b"Basic " + base64.b64encode(("folio:" + settings.password).encode())
            if settings.password
            else None
        )
        self.windows = {}

    def limited(self, bucket, limit):
        # Single event loop per worker. Bound work per shared account, not by forwarded IP.
        now = time.monotonic()
        window = self.windows.setdefault(bucket, deque())
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= limit:
            return True
        window.append(now)
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        path = scope["path"]
        method = scope["method"]

        async def secured(message):
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out["Cache-Control"] = "no-store"
                out["X-Content-Type-Options"] = "nosniff"
                out["Referrer-Policy"] = "no-referrer"
                out["Content-Security-Policy"] = (
                    "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'self'"
                )
            await send(message)

        async def reject(status, detail, extra=None):
            return await JSONResponse({"detail": detail}, status_code=status, headers=extra)(
                scope, receive, secured
            )

        if path not in {"/healthz", "/readyz"}:
            if self.expected and not secrets.compare_digest(
                headers.get("authorization", "").encode("latin1"), self.expected
            ):
                if self.limited("auth", 30):
                    return await reject(429, "Try again in one minute.", {"Retry-After": "60"})
                return await reject(
                    401,
                    "Authentication required.",
                    {"WWW-Authenticate": 'Basic realm="Folio", charset="UTF-8"'},
                )
            if method not in {"GET", "HEAD"}:
                origin = headers.get("origin", "").lower()
                host = headers.get("host", "").lower()
                if (
                    headers.get("sec-fetch-site") in ("same-site", "cross-site")
                    or (origin and origin not in {f"http://{host}", f"https://{host}"})
                    or headers.get("x-folio") != "1"
                ):
                    return await reject(403, "Use same-origin requests with X-Folio: 1.")
                bucket, limit = {
                    "/upload": ("uploads", 10),
                    "/ask": ("questions", 30),
                    "/evaluate": ("benchmarks", 6),
                }.get(path, ("edits", 60))
                if self.limited(bucket, limit):
                    return await reject(
                        429,
                        "Request limit reached. Wait one minute.",
                        {"Retry-After": "60"},
                    )
                # Bound bytes before multipart parsing, including chunked bodies.
                limit = 2_020_000 if path == "/upload" else 16_384
                buf = bytearray()
                while True:
                    msg = await receive()
                    if msg["type"] == "http.disconnect":
                        return
                    if len(buf) + len(msg["body"]) > limit:
                        return await reject(413, "Request too large. Maximum file size is 2 MB.")
                    buf.extend(msg["body"])
                    if not msg.get("more_body"):
                        break
                sent = False

                async def replay():
                    nonlocal sent
                    if sent:
                        return await receive()
                    sent = True
                    return {
                        "type": "http.request",
                        "body": bytes(buf),
                        "more_body": False,
                    }

                return await self.app(scope, replay, secured)
        return await self.app(scope, receive, secured)
