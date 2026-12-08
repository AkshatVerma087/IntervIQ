from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from gateway.adapters.llm import Completion
from gateway.errors import DailyLimitError, GatewayError, RequestTooLargeError
from gateway.server import create_app


class FakeGateway:
    def __init__(self, status="ok", fail=False, chat_error=None):
        self.status = status
        self.fail = fail
        self.chat_error = chat_error
        self.chats = []
        self.closed = False
        limits = SimpleNamespace(max_texts=2, max_text_chars=10)
        self.registry = SimpleNamespace(embedder=limits, llm={"planner": None})

    async def chat(self, role, messages, json_schema=None):
        self.chats.append((role, messages, json_schema))
        if self.chat_error:
            raise self.chat_error
        return Completion("{}", "big", True, 7, 2)

    async def start(self):
        pass

    async def aclose(self):
        self.closed = True

    def health(self):
        return {"status": self.status}

    async def embed(self, texts):
        if self.fail:
            raise GatewayError("embedder is not loaded")
        return np.array([[len(t), 1.0] for t in texts], dtype=np.float32)


def test_health_ok():
    gateway = FakeGateway("ok")
    with TestClient(create_app(lambda: gateway)) as client:
        assert client.get("/health").status_code == 200
    assert gateway.closed


def test_health_degraded_is_503():
    with TestClient(create_app(lambda: FakeGateway("degraded"))) as client:
        assert client.get("/health").status_code == 503


def _post_embed(json, gateway=None):
    with TestClient(create_app(lambda: gateway or FakeGateway())) as client:
        return client.post("/embed", json=json)


def test_embed_returns_one_vector_per_text():
    response = _post_embed({"texts": ["ab", "abc"]})
    assert response.status_code == 200
    assert response.json() == {"vectors": [[2.0, 1.0], [3.0, 1.0]]}


def test_embed_rejects_bad_requests():
    assert _post_embed({"texts": []}).status_code == 422
    assert _post_embed({"texts": ["a"], "extra": 1}).status_code == 422
    assert _post_embed({"texts": ["a", "b", "c"]}).status_code == 413
    assert _post_embed({"texts": ["x" * 11]}).status_code == 413


def test_embed_error_is_503():
    assert _post_embed({"texts": ["a"]}, FakeGateway(fail=True)).status_code == 503


def _post_chat(json, gateway):
    with TestClient(create_app(lambda: gateway)) as client:
        return client.post("/chat", json=json)


CHAT = {
    "role": "planner",
    "messages": [{"role": "user", "content": "q"}],
    "json_schema": {"name": "Plan", "schema": {"type": "object"}},
}


def test_chat_passes_role_messages_and_schema():
    gateway = FakeGateway()
    response = _post_chat(CHAT, gateway)
    assert response.status_code == 200
    assert response.json() == {
        "text": "{}",
        "model": "big",
        "fallback": True,
        "prompt_tokens": 7,
        "completion_tokens": 2,
    }
    assert gateway.chats == [
        ("planner", CHAT["messages"], {"name": "Plan", "schema": {"type": "object"}})
    ]


def test_chat_rejects_bad_requests():
    gateway = FakeGateway()
    assert _post_chat({**CHAT, "role": "nope"}, gateway).status_code == 404
    assert _post_chat({**CHAT, "messages": []}, gateway).status_code == 422
    bad_role = {**CHAT, "messages": [{"role": "tool", "content": "x"}]}
    assert _post_chat(bad_role, gateway).status_code == 422
    bad_name = {**CHAT, "json_schema": {"name": "a b", "schema": {}}}
    assert _post_chat(bad_name, gateway).status_code == 422
    assert gateway.chats == []


def test_chat_maps_gateway_errors():
    retry_at = datetime.now(UTC) + timedelta(seconds=90)
    daily = _post_chat(CHAT, FakeGateway(chat_error=DailyLimitError("p", retry_at)))
    assert daily.status_code == 429
    assert 85 <= int(daily.headers["retry-after"]) <= 90
    too_large = FakeGateway(chat_error=RequestTooLargeError("big"))
    assert _post_chat(CHAT, too_large).status_code == 413
    assert _post_chat(CHAT, FakeGateway(chat_error=GatewayError())).status_code == 503
