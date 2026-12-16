"""LLM client (D54): calls the gateway's POST /chat. Agents name a role, never a model.

The gateway owns the Groq key, the token budget and the fallback model; this client
only adds the JSON check: a reply that doesn't match the schema is sent back once.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

Message = dict[str, str]


class LLMError(Exception):
    """A JSON reply didn't match its schema after one retry, or a stream broke."""


@dataclass(frozen=True, slots=True)
class Reply:
    text: str
    model: str
    fallback: bool  # True when the role ran on the smaller fallback model (D20)
    prompt_tokens: int
    completion_tokens: int


class ChatClient:
    def __init__(
        self,
        base_url: str,
        timeout_s: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url, timeout=timeout_s, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def chat(
        self,
        role: str,
        messages: list[Message],
        json_schema: dict[str, Any] | None = None,
    ) -> Reply:
        body: dict[str, Any] = {"role": role, "messages": messages}
        if json_schema:
            body["json_schema"] = json_schema
        response = await self._http.post("/chat", json=body)
        response.raise_for_status()  # 429 carries Retry-After for the daily limit
        return Reply(**response.json())

    async def stream(
        self, role: str, messages: list[Message]
    ) -> AsyncIterator[str | Reply]:
        """The reply's text as it arrives, then one Reply with the whole text.

        Reads the gateway's SSE (D92). A stream that fails part way, or ends
        without its `done` event, raises LLMError.
        """
        body = {"role": role, "messages": messages}
        async with self._http.stream("POST", "/chat/stream", json=body) as response:
            response.raise_for_status()  # 429 carries Retry-After for the daily limit
            parts: list[str] = []
            event = ""
            async for line in response.aiter_lines():
                if line.startswith("event: "):
                    event = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    data = json.loads(line.removeprefix("data: "))
                    if event == "delta":
                        parts.append(data["text"])
                        yield data["text"]
                    elif event == "done":
                        yield Reply(text="".join(parts), **data)
                        return
                    elif event == "error":
                        raise LLMError(f"{role}: stream failed: {data['error']}")
            raise LLMError(f"{role}: stream ended without its done event")

    async def chat_json[T: BaseModel](
        self, role: str, messages: list[Message], schema: type[T]
    ) -> tuple[T, list[Reply]]:
        """A reply parsed as `schema`, and every reply it took (for token counts)."""
        json_schema = {"name": schema.__name__, "schema": schema.model_json_schema()}
        replies = []
        for attempt in range(2):
            reply = await self.chat(role, messages, json_schema)
            replies.append(reply)
            try:
                return schema.model_validate_json(reply.text), replies
            except ValidationError as e:
                if attempt:
                    raise LLMError(
                        f"{role}: reply did not match {schema.__name__}"
                    ) from e
                errors = e.errors(include_url=False, include_input=False)
                messages = [
                    *messages,
                    {"role": "assistant", "content": reply.text},
                    {
                        "role": "user",
                        "content": f"That JSON did not match the schema: {errors}. "
                        "Reply with only the corrected JSON.",
                    },
                ]
        raise AssertionError("unreachable")
