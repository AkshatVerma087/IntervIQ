"""HTTP server for the Model Gateway (D34).

Run from ai/:  uv run --env-file ../.env uvicorn gateway.server:app
"""

import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from common.asgi import RequestContextMiddleware
from common.logs import error_body, setup_logging

from .core import Gateway
from .errors import GatewayError
from .registry import load_registry

log = logging.getLogger(__name__)


class EmbedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texts: list[str] = Field(min_length=1)


class EmbedResponse(BaseModel):
    vectors: list[list[float]]


def create_app(make_gateway: Callable[[], Gateway]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        gateway = make_gateway()
        await gateway.start()  # loads the embedder once, before serving
        app.state.gateway = gateway
        try:
            yield
        finally:
            await gateway.aclose()

    app = FastAPI(title="IntervIQ Model Gateway", lifespan=lifespan)
    app.add_middleware(RequestContextMiddleware)
    _add_error_handlers(app)

    @app.get("/health")
    async def health(request: Request) -> JSONResponse:
        report = request.app.state.gateway.health()
        return JSONResponse(
            report, status_code=200 if report["status"] == "ok" else 503
        )

    @app.post("/embed")
    async def embed(body: EmbedRequest, request: Request) -> EmbedResponse:
        gateway = request.app.state.gateway
        limits = gateway.registry.embedder
        if len(body.texts) > limits.max_texts:
            raise HTTPException(413, f"at most {limits.max_texts} texts per request")
        if any(len(t) > limits.max_text_chars for t in body.texts):
            raise HTTPException(
                413, f"texts are limited to {limits.max_text_chars} chars"
            )
        vectors = await gateway.embed(body.texts)
        return EmbedResponse(vectors=vectors.tolist())

    return app


def _add_error_handlers(app: FastAPI) -> None:
    """Every error leaves the gateway in one JSON shape (D61)."""

    @app.exception_handler(GatewayError)
    async def gateway_error(request: Request, e: GatewayError) -> JSONResponse:
        log.warning(
            "gateway error", extra={"error": type(e).__name__, "detail": str(e)}
        )
        return JSONResponse(error_body(e.code, str(e)), e.status)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, e: StarletteHTTPException) -> JSONResponse:
        code = HTTPStatus(e.status_code).phrase.lower().replace(" ", "_")
        body = error_body(code, str(e.detail))
        return JSONResponse(body, e.status_code, headers=e.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        request: Request, e: RequestValidationError
    ) -> JSONResponse:
        # loc and msg only: the input itself may be repo code.
        errors = [{"loc": err["loc"], "msg": err["msg"]} for err in e.errors()]
        body = error_body("invalid_request", "request is invalid", errors=errors)
        return JSONResponse(body, 422)


def _make_gateway() -> Gateway:
    setup_logging("gateway")  # at startup, not on import
    return Gateway(load_registry())


app = create_app(_make_gateway)
