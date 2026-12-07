import pytest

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
