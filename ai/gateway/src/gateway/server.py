"""HTTP server for the Model Gateway (D34).

Run from ai/:  uv run --env-file ../.env uvicorn gateway.server:app
"""

import math
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .core import Gateway
from .errors import DailyLimitError, GatewayError, RequestTooLargeError
from .registry import load_registry


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmbedRequest(_Request):
    texts: list[str] = Field(min_length=1)


class EmbedResponse(BaseModel):
    vectors: list[list[float]]


class ChatMessage(_Request):
    role: Literal["system", "user", "assistant"]
    content: str


class JsonSchema(_Request):
    name: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    schema_: dict[str, Any] = Field(alias="schema")


class ChatRequest(_Request):
    role: str
    messages: list[ChatMessage] = Field(min_length=1)
    json_schema: JsonSchema | None = None  # ask for JSON of this shape


class ChatResponse(BaseModel):
    text: str
    model: str
    fallback: bool  # True when the role ran on its smaller fallback model (D20)
    prompt_tokens: int
    completion_tokens: int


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

    @app.post("/chat")
    async def chat(body: ChatRequest, request: Request) -> ChatResponse:
        gateway = request.app.state.gateway
        if body.role not in gateway.registry.llm:
            raise HTTPException(404, f"unknown LLM role {body.role!r}")
        messages = [m.model_dump() for m in body.messages]
        schema = (
            body.json_schema.model_dump(by_alias=True) if body.json_schema else None
        )
        try:
            c = await gateway.chat(body.role, messages, schema)
        except RequestTooLargeError as e:
            raise HTTPException(413, str(e)) from e
        except DailyLimitError as e:
            wait = math.ceil((e.retry_at - datetime.now(UTC)).total_seconds())
            headers = {"Retry-After": str(max(wait, 0))}
            raise HTTPException(429, str(e), headers=headers) from e
        except GatewayError as e:
            raise HTTPException(503, str(e)) from e
        return ChatResponse(
            text=c.text,
            model=c.model,
            fallback=c.fallback,
            prompt_tokens=c.prompt_tokens,
            completion_tokens=c.completion_tokens,
        )

    return app


app = create_app(lambda: Gateway(load_registry()))
