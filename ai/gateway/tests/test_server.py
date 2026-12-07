from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from gateway.errors import GatewayError
from gateway.server import create_app


class FakeGateway:
    def __init__(self, status="ok", fail=False):
        self.status = status
        self.fail = fail
        self.closed = False
        limits = SimpleNamespace(max_texts=2, max_text_chars=10)
        self.registry = SimpleNamespace(embedder=limits)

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
