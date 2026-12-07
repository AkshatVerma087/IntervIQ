import json

import httpx
import pytest

from agents.rag.embed import EmbedClient, EmbedError

pytestmark = pytest.mark.anyio


def _client(handler):
    return EmbedClient("http://gateway", 5, transport=httpx.MockTransport(handler))


async def test_posts_texts_and_returns_vectors():
    def handler(request):
        assert request.url.path == "/embed"
        texts = json.loads(request.content)["texts"]
        return httpx.Response(200, json={"vectors": [[1.0, 0.0]] * len(texts)})

    client = _client(handler)
    assert await client.embed(["a", "b"]) == [[1.0, 0.0], [1.0, 0.0]]
    await client.aclose()


async def test_wrong_vector_count_raises():
    client = _client(lambda request: httpx.Response(200, json={"vectors": [[1.0]]}))
    with pytest.raises(EmbedError):
        await client.embed(["a", "b"])
    await client.aclose()


async def test_gateway_error_raises():
    client = _client(lambda request: httpx.Response(503, json={"detail": "down"}))
    with pytest.raises(httpx.HTTPStatusError):
        await client.embed(["a"])
    await client.aclose()
