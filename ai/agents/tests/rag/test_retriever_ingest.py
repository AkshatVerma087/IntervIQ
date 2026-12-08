import pytest

from agents.rag.chunker import Chunk
from agents.rag.config import RagConfig, load_rag_config
from agents.rag.ingest import ingest_repo
from agents.rag.retriever import Retriever, fuse


def test_fuse_rewards_ids_found_by_both_searches():
    fused = fuse([[1, 2, 3], [3, 4]], k=60)
    assert [id_ for id_, _ in fused] == [3, 1, 2, 4]


def _config(batch_size):
    data = load_rag_config().model_dump()
    data["embed"]["batch_size"] = batch_size
    return RagConfig.model_validate(data)


def _make_repo(root):
    (root / "auth").mkdir()
    (root / "auth" / "login.py").write_text(
        "def check_password(user, password):\n    return hash(password) == user.hash\n"
    )
    (root / "db.py").write_text(
        "def open_pool(url):\n    return Pool(url)\n\n\n"
        "def close_pool(pool):\n    pool.close()\n"
    )
    (root / "README.md").write_text("Mock interviews about your own repo.\n")


@pytest.mark.anyio
async def test_ingest_then_search_finds_the_right_chunk(tmp_path, store, embedder):
    repo = tmp_path / "repo"
    repo.mkdir()
    _make_repo(repo)
    config = _config(batch_size=2)

    assert await ingest_repo(repo, config, store, embedder) == 4
    assert [len(batch) for batch in embedder.calls] == [2, 2]
    texts = [t for batch in embedder.calls for t in batch]
    assert "README.md\nMock interviews about your own repo." in texts

    retriever = Retriever(store, embedder, config.retriever)
    [hit, *_] = await retriever.search("how is the password checked?")
    assert (hit.chunk.path, hit.chunk.symbol) == ("auth/login.py", "check_password")
    assert (hit.chunk.start_line, hit.chunk.end_line) == (1, 2)

    hits = await retriever.search("close_pool", top_k=1)
    assert [h.chunk.symbol for h in hits] == ["close_pool"]


class RankedStore:
    """Both searches rank the docs chunk first, then the test, then the code."""

    CHUNKS = {
        1: Chunk("docs/auth.md", 1, 9, "rotate the token", None, None),
        2: Chunk("tests/test_auth.py", 1, 9, "rotate", "python", "test_rotate"),
        3: Chunk("auth/session.py", 1, 9, "rotate", "python", "rotate_token"),
    }

    def vector_search(self, vector, k):
        return [1, 2, 3]

    def keyword_search(self, query, k):
        return [1, 2, 3]

    def get(self, ids):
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
