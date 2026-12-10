from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from gateway.errors import DailyLimitError, GatewayError
from gateway.server import create_app


class FakeGateway:
    def __init__(self, status="ok", fail=None):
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
            raise self.fail
        return np.array([[len(t), 1.0] for t in texts], dtype=np.float32)


def test_health_ok():
    gateway = FakeGateway("ok")
    with TestClient(create_app(lambda: gateway)) as client:
        assert client.get("/health").status_code == 200
    assert gateway.closed


def test_health_degraded_is_503():
    with TestClient(create_app(lambda: FakeGateway("degraded"))) as client:
        assert client.get("/health").status_code == 503


def _post_embed(json, gateway=None, headers=None):
    with TestClient(create_app(lambda: gateway or FakeGateway())) as client:
        return client.post("/embed", json=json, headers=headers)


def _error(response):
    error = response.json()["error"]
    assert error["request_id"] == response.headers["X-Request-ID"]
    return response.status_code, error["code"]


def test_embed_returns_one_vector_per_text():
    response = _post_embed({"texts": ["ab", "abc"]})
    assert response.status_code == 200
    assert response.json() == {"vectors": [[2.0, 1.0], [3.0, 1.0]]}


def test_embed_rejects_bad_requests_in_one_error_shape():
    assert _error(_post_embed({"texts": []})) == (422, "invalid_request")
    assert _error(_post_embed({"texts": ["a"], "extra": 1})) == (422, "invalid_request")
    too_many = _post_embed({"texts": ["a", "b", "c"]})
    assert _error(too_many)[0] == 413
    assert _error(_post_embed({"texts": ["x" * 11]}))[0] == 413


def test_validation_error_does_not_echo_input():
    response = _post_embed({"texts": "secret repo code"})
    assert "secret repo code" not in response.text


def test_gateway_errors_map_to_their_status():
    down = FakeGateway(fail=GatewayError("embedder is not loaded"))
    assert _error(_post_embed({"texts": ["a"]}, down)) == (503, "model_unavailable")
    limit = FakeGateway(fail=DailyLimitError("planner", datetime.now(UTC)))
    assert _error(_post_embed({"texts": ["a"]}, limit)) == (429, "daily_limit")


def test_unhandled_error_is_500_without_details():
    gateway = FakeGateway(fail=RuntimeError("gsk_secret leaked"))
    response = _post_embed({"texts": ["a"]}, gateway)
    assert _error(response) == (500, "internal")
    assert "gsk_secret" not in response.text


def test_request_id_is_kept_when_safe_and_replaced_when_not():
    ok = _post_embed({"texts": ["a"]}, headers={"X-Request-ID": "turn-42"})
    assert ok.headers["X-Request-ID"] == "turn-42"
    bad = _post_embed({"texts": ["a"]}, headers={"X-Request-ID": "x" * 100})
    assert bad.headers["X-Request-ID"] != "x" * 100
