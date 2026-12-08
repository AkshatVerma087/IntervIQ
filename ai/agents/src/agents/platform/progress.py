"""Progress events. Logged for now; AI Phase 6 publishes them on Redis pub/sub."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger("agents.progress")

Progress = Callable[[str, dict[str, Any]], Awaitable[None]]


async def log_progress(event: str, data: dict[str, Any]) -> None:
    log.info("%s %s", event, data)
