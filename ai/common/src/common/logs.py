"""Logging for every Python service (D60, D62).

One line per record on stderr: JSON (LOG_FORMAT=json, the default) or readable
text (LOG_FORMAT=text). Fields passed with `extra=` and the current request id
are added to every line, like Go's slog attributes.
"""

import json
import logging
import os
import re
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

LOG_LEVEL_ENV = "LOG_LEVEL"
LOG_FORMAT_ENV = "LOG_FORMAT"
REQUEST_ID_HEADER = "X-Request-ID"

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

# Attributes every LogRecord has; anything else came from `extra=`.
# uvicorn adds color_message, a copy of the message with terminal colours.
_RESERVED = set(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "color_message",
}
# An incoming id is untrusted: anything else could forge log lines.
_VALID_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def new_request_id(incoming: str | None = None) -> str:
    """`incoming` if it is a safe id, else a fresh random one."""
    if incoming and _VALID_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


def error_body(code: str, message: str, **details: Any) -> dict[str, Any]:
    """The one JSON error shape every service returns (D61)."""
    error = {"code": code, "message": message, "request_id": request_id.get()}
    return {"error": error | details}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            **_fields(record),
        }
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = " ".join(f"{k}={v}" for k, v in _fields(record).items())
        line = (
            f"{self.formatTime(record)} {record.levelname:<7} {record.name}: "
            f"{record.getMessage()} {fields}"
        ).rstrip()
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


def setup_logging(*packages: str) -> None:
    """Route every logger, uvicorn's included, through one stderr handler.

    LOG_LEVEL applies to `packages` (the service's own code), `common` and
    uvicorn. Third-party libraries log at WARNING and above only.
    """
    fmt = os.environ.get(LOG_FORMAT_ENV, "json")
    formatters = {"json": JsonFormatter, "text": TextFormatter}
    if fmt not in formatters:
        raise ValueError(f"{LOG_FORMAT_ENV} must be json or text, not {fmt!r}")
    level = os.environ.get(LOG_LEVEL_ENV, "INFO").upper()
    handler = logging.StreamHandler()
    handler.setFormatter(formatters[fmt]())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.WARNING)
    for name in (*packages, "common", "uvicorn"):
        logging.getLogger(name).setLevel(level)
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # Replaced by the per-request line of RequestContextMiddleware.
    logging.getLogger("uvicorn.access").disabled = True


def _fields(record: logging.LogRecord) -> dict[str, Any]:
    fields = {k: v for k, v in vars(record).items() if k not in _RESERVED}
    if rid := request_id.get():
        fields = {"request_id": rid, **fields}
    return fields
