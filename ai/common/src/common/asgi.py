"""Request middleware for every HTTP service (D61, D62)."""

import json
import logging
import time
from typing import Any

from .logs import REQUEST_ID_HEADER, error_body, new_request_id, request_id

log = logging.getLogger(__name__)

_HEADER = REQUEST_ID_HEADER.lower().encode()


class RequestContextMiddleware:
    """Sets the request id, logs one line per request, and turns any unhandled
    exception into a 500 that carries no details (rules.md §1)."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = dict(scope["headers"]).get(_HEADER, b"").decode("latin-1")
        rid = new_request_id(incoming)
        token = request_id.set(rid)
        started = time.perf_counter()
        status = None

        async def send_with_id(message: dict) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [*message.get("headers", []), (_HEADER, rid.encode())]
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            log.exception("unhandled error")
            if status is not None:
                raise  # the response already started; nothing else can be sent
            await _send_json(
                send_with_id, 500, error_body("internal", "internal error")
            )
        finally:
            log.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            request_id.reset(token)


async def _send_json(send: Any, status: int, body: dict) -> None:
    payload = json.dumps(body).encode()
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(payload)).encode()),
    ]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": payload})
