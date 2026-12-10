import json

import httpx
import pytest

from agents.rag.embedding.client import EmbedClient
from agents.rag.errors import EmbedError
from common.logs import REQUEST_ID_HEADER, request_id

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


async def test_gateway_error_is_wrapped_with_its_message():
    body = {"error": {"code": "model_unavailable", "message": "embedder is not loaded"}}
    client = _client(lambda request: httpx.Response(503, json=body))
    with pytest.raises(EmbedError, match="503: embedder is not loaded") as caught:
        await client.embed(["a"])
    assert isinstance(caught.value.__cause__, httpx.HTTPStatusError)
    await client.aclose()


async def test_unreachable_gateway_is_wrapped():
    def handler(request):
        raise httpx.ConnectError("refused")

    client = _client(handler)
    with pytest.raises(EmbedError, match="ConnectError"):
        await client.embed(["a"])
    await client.aclose()


async def test_request_id_is_forwarded():
    seen = []

    def handler(request):
        seen.append(request.headers.get(REQUEST_ID_HEADER))
        return httpx.Response(200, json={"vectors": [[1.0]]})

    client = _client(handler)
    token = request_id.set("ingest-7")
    try:
        await client.embed(["a"])
    finally:
        request_id.reset(token)
    await client.embed(["a"])
    assert seen == ["ingest-7", None]
    await client.aclose()
