import pytest

from agents.rag.chunking.chunker import Chunk
from agents.rag.config import load_rag_config
from agents.rag.retrieval.retriever import Retriever, fuse


def test_fuse_rewards_ids_found_by_both_searches():
    fused = fuse([[1, 2, 3], [3, 4]], k=60)
    assert [id_ for id_, _ in fused] == [3, 1, 2, 4]


class RankedStore:
    """Both searches rank the docs chunk first, then the test, then the code."""

    CHUNKS = {
        1: Chunk("docs/auth.md", 1, 9, "rotate the token", None, None),
        2: Chunk("tests/test_auth.py", 1, 9, "rotate", "python", "test_rotate"),
        3: Chunk("auth/session.py", 1, 9, "rotate", "python", "rotate_token"),
    }

    async def vector_search(self, vector, k):
        return [1, 2, 3]

    async def keyword_search(self, query, k):
        return [1, 2, 3]

    async def get(self, ids):
        return {i: self.CHUNKS[i] for i in ids}


@pytest.mark.anyio
async def test_path_weights_rank_code_above_docs_and_tests(embedder):
    settings = load_rag_config().retriever

    def paths(hits):
        return [h.chunk.path for h in hits]

    plain = settings.model_copy(update={"path_weights": ()})
    hits = await Retriever(RankedStore(), embedder, plain).search("rotate")
    assert paths(hits) == ["docs/auth.md", "tests/test_auth.py", "auth/session.py"]

    hits = await Retriever(RankedStore(), embedder, settings).search("rotate")
    assert paths(hits) == ["auth/session.py", "tests/test_auth.py", "docs/auth.md"]
    assert hits == sorted(hits, key=lambda h: h.score, reverse=True)
