import json

import httpx
import pytest
from pydantic import BaseModel

from agents.platform.llm import ChatClient, LLMError

pytestmark = pytest.mark.anyio


class Score(BaseModel):
    score: int


def client(*texts, status=200):
    """A client whose /chat calls are answered, in order, by `texts`."""
    queue = list(texts)
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        reply = {
            "text": queue.pop(0),
            "model": "big",
            "fallback": False,
            "prompt_tokens": 10,
            "completion_tokens": 2,
        }
        return httpx.Response(status, json=reply)

    return ChatClient("http://gw", 5, httpx.MockTransport(handler)), bodies


async def test_chat_json_sends_schema_and_parses():
    llm, bodies = client('{"score": 3}')
    score, replies = await llm.chat_json(
        "evaluator", [{"role": "user", "content": "q"}], Score
    )
    assert score == Score(score=3)
    assert [r.prompt_tokens for r in replies] == [10]
    assert bodies[0]["role"] == "evaluator"
    assert bodies[0]["json_schema"]["name"] == "Score"
    assert bodies[0]["json_schema"]["schema"]["required"] == ["score"]


async def test_chat_json_asks_once_more_then_gives_up():
    llm, bodies = client("nope", '{"score": 4}')
    score, replies = await llm.chat_json(
        "evaluator", [{"role": "user", "content": "q"}], Score
    )
    assert score.score == 4 and len(replies) == 2
    assert bodies[1]["messages"][-2] == {"role": "assistant", "content": "nope"}

    llm, _ = client("nope", "still nope")
    with pytest.raises(LLMError):
        await llm.chat_json("evaluator", [{"role": "user", "content": "q"}], Score)


async def test_gateway_errors_raise():
    llm, _ = client("x", status=429)
    with pytest.raises(httpx.HTTPStatusError):
        await llm.chat("evaluator", [{"role": "user", "content": "q"}])


DONE = {"model": "big", "fallback": False, "prompt_tokens": 9, "completion_tokens": 4}


def sse_client(*events, status=200):
    """A client whose /chat/stream answers with these (event, data) pairs."""
    body = "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(
            status, text=body, headers={"content-type": "text/event-stream"}
        )

    return ChatClient("http://gw", 5, httpx.MockTransport(handler)), paths


async def _collect(llm):
    return [
        e async for e in llm.stream("interviewer", [{"role": "user", "content": "q"}])
    ]


async def test_stream_yields_text_then_reply():
    llm, paths = sse_client(
        ("delta", {"text": "Hel"}), ("delta", {"text": "lo\nyou"}), ("done", DONE)
    )
    *texts, reply = await _collect(llm)
    assert texts == ["Hel", "lo\nyou"]
    assert reply.text == "Hello\nyou"
    assert (reply.prompt_tokens, reply.completion_tokens) == (9, 4)
    assert paths == ["/chat/stream"]


async def test_stream_errors():
    error = {"error": {"code": "model_unavailable", "message": "cut"}}
    llm, _ = sse_client(("delta", {"text": "a"}), ("error", error))
    with pytest.raises(LLMError, match="stream failed"):
        await _collect(llm)
    llm, _ = sse_client(("delta", {"text": "a"}))
    with pytest.raises(LLMError, match="without its done"):
        await _collect(llm)
    llm, _ = sse_client(status=429)
    with pytest.raises(httpx.HTTPStatusError):
        await _collect(llm)
