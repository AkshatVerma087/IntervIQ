import re
import zlib

import pytest

from agents.ingest.profile import ModuleNotes, ProfileDraft
from agents.platform.llm import Reply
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


class FakeLLM:
    """Answers each schema with a fixed object and counts 100 tokens per call."""

    def __init__(self):
        self.calls = []

    async def chat_json(self, role, messages, schema):
        self.calls.append((role, messages, schema))
        if schema is ModuleNotes:
            obj = ModuleNotes(
                purpose=f"purpose {len(self.calls)}",
                patterns=["repository"],
                risks=["no tests"],
                key_files=[{"path": "app/auth/login.py", "why": "auth"}],
            )
        else:
            obj = ProfileDraft(
                summary="A web app.",
                architecture={"style": "layered", "components": [], "data_flow": "x"},
                patterns=["repository"],
                risks=[{"title": "t", "detail": "d", "files": ["./app/db.py", "x.py"]}],
                key_files=[
                    {"path": "app/auth/login.py", "why": "auth"},
                    {"path": "invented.py", "why": "not real"},
                ],
            )
        return obj, [Reply("{}", "big", False, 80, 20)]


@pytest.fixture
def llm():
    return FakeLLM()
