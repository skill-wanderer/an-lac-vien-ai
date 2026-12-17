"""
Limits how many answers one visitor, and everyone together, can ask for.

Every answer costs money and the API is open to browsers, so this caps the damage a script can do.
It is the backstop: a rate-limiting rule at the proxy stops a flood before it gets here. Counts
live in memory, so they suit a single process and start again when it restarts.
"""

import ipaddress
import time
from collections.abc import Callable

from fastapi import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings
from app.logs import error_detail

_MINUTE, _DAY = 60, 86_400
_EVERYONE = ""


class AnswerLimiter:
    def __init__(self, per_minute: int, per_day: int, total_per_day: int, clock: Callable[[], float] = time.time):
        self._rules = ((total_per_day, _DAY, True), (per_day, _DAY, False), (per_minute, _MINUTE, False))
        self._clock = clock
        self._counts: dict[tuple[int, int, str], int] = {}
        self._swept = 0

    def check(self, visitor: str) -> int:
        """Count one answer for a visitor. Returns 0, or the seconds to wait if they are over a limit."""
        now = self._clock()
        self._forget_old_windows(now)
        keys = []
        for limit, seconds, shared in self._rules:
            if not limit:
                continue
            key = (seconds, int(now // seconds), _EVERYONE if shared else visitor)
            if self._counts.get(key, 0) >= limit:
                return max(1, int(seconds - now % seconds))
            keys.append(key)
        for key in keys:
            self._counts[key] = self._counts.get(key, 0) + 1
        return 0

    def _forget_old_windows(self, now: float) -> None:
        minute = int(now // _MINUTE)
        if minute != self._swept:
            self._swept = minute
            self._counts = {k: n for k, n in self._counts.items() if k[1] == int(now // k[0])}


def visitor_address(request: Request, settings: Settings) -> str:
    """Who is asking, as an IP address. A whole IPv6 /64 counts as one visitor, since one line gets that many."""
    claimed = request.headers.get(settings.CLIENT_IP_HEADER, "") if settings.CLIENT_IP_HEADER else ""
    raw = claimed.split(",")[0].strip() or (request.client.host if request.client else "")
    try:
        address = ipaddress.ip_address(raw)
    except ValueError:
        return "unknown"
    if address.version == 6:
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


class BodySizeLimit:
    """
    Refuses a request body over max_bytes with 413 instead of reading it all into memory.

    A request is validated only after its whole body is read, and a single pod has little memory.
    Bodies without a Content-Length are counted as they arrive.
    """

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            return await self._refuse(scope, receive, send)

        seen, too_large, started = 0, False, False

        async def counting_receive() -> Message:
            nonlocal seen, too_large
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_bytes:
                    too_large = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if not too_large:
                started = started or message["type"] == "http.response.start"
                await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not too_large:
                raise
        if too_large and not started:
            await self._refuse(scope, receive, send)

    @staticmethod
    async def _refuse(scope: Scope, receive: Receive, send: Send) -> None:
        detail = error_detail("Nội dung gửi lên quá lớn.")
        await JSONResponse({"detail": detail}, status_code=413)(scope, receive, send)
