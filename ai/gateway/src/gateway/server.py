"""HTTP server for the Model Gateway (D34).

Run from ai/:  uv run --env-file ../.env uvicorn gateway.server:app
"""

from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .core import Gateway
from .errors import GatewayError
from .registry import load_registry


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
        try:
            vectors = await gateway.embed(body.texts)
        except GatewayError as e:
            raise HTTPException(503, str(e)) from e
        return EmbedResponse(vectors=vectors.tolist())

    return app


app = create_app(lambda: Gateway(load_registry()))
