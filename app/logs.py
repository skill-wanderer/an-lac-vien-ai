"""
Request ids and logging.

Every response carries X-Request-ID and every log line about it carries the same id, so a visitor's
error report leads to the cause. Questions, answers and addresses are never logged: people write
about illness and grief here.
"""

import logging
import sys
import uuid
from contextvars import ContextVar

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id: ContextVar[str] = ContextVar("request_id", default="-")
logger = logging.getLogger("app")


def error_detail(message: str) -> str:
    """Text for the visitor. The cause goes to the log only."""
    return f"{message} (Mã yêu cầu: {request_id.get()})"


def configure_logging() -> None:
    if logger.handlers:
        return

    def add_request_id(record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s [%(request_id)s] %(message)s"))
    handler.addFilter(add_request_id)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


class RequestIdMiddleware:
    """Gives each request an id, and turns an unexpected error into a logged, readable 500."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        token = request_id.set(uuid.uuid4().hex[:12])
        started = False

        async def send_with_id(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message["headers"] = [*message.get("headers", []), (b"x-request-id", request_id.get().encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            logger.exception("Unexpected error on %s %s", scope["method"], scope["path"])
            if started:
                raise
            detail = error_detail("Đã có lỗi ngoài ý muốn. Bạn thử lại sau ít phút nhé.")
            await JSONResponse({"detail": detail}, status_code=500)(scope, receive, send_with_id)
        finally:
            request_id.reset(token)
