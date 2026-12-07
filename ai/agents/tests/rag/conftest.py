import re
import zlib

import pytest

from agents.rag.store import SqliteStore


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeEmbedder:
    """Bag of words hashed into 64 dims: texts that share words get close vectors."""

    def __init__(self):
        self.calls: list[list[str]] = []

    async def embed(self, texts):
        self.calls.append(texts)
        return [_vector(t) for t in texts]


def _vector(text):
    vec = [0.0] * 64
    vec[0] = 0.01  # never all zeros, which has no cosine distance
    for word in re.findall(r"\w+", text.lower()):
        vec[zlib.crc32(word.encode()) % 64] += 1
    return vec


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def store(tmp_path):
    store = SqliteStore(tmp_path / "chunks.db")
    yield store
    store.close()
