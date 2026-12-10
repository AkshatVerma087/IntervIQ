import asyncio
import os
import re
import uuid
import zlib

import pytest

from agents.rag.config import VECTOR_DB_URL_ENV
from agents.rag.storage import db
from agents.rag.storage.store import PgVectorStore


@pytest.fixture
def anyio_backend():
    # psycopg's async mode needs a selector loop (Windows defaults to Proactor).
    return "asyncio", {"loop_factory": asyncio.SelectorEventLoop}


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
def database_url():
    url = os.environ.get(VECTOR_DB_URL_ENV)
    if not url:
        pytest.skip(f"{VECTOR_DB_URL_ENV} not set: start infra/compose.yaml")
    return url


@pytest.fixture
async def conn(database_url):
    conn = await db.connect(database_url)
    await db.migrate(conn)
    yield conn
    await conn.close()


@pytest.fixture
async def store(conn):
    """A store for a fresh repo id, whose rows are deleted after the test."""
    repo_id = uuid.uuid4()
    yield PgVectorStore(conn, repo_id, "test-commit")
    await conn.execute("DELETE FROM chunks WHERE repo_id = %s", (repo_id,))
