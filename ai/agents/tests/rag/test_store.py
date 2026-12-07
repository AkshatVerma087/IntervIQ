import pytest

from agents.rag.chunker import Chunk
from agents.rag.store import SqliteStore

CHUNKS = [
    Chunk("auth/login.py", 1, 5, "def check_password(user): ...", "python", "check"),
    Chunk("db/pool.py", 3, 9, "def open_pool(url): ...", "python", "open_pool"),
    Chunk("README.md", 1, 2, "IntervIQ runs mock interviews", None, None),
]
VECTORS = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


@pytest.fixture
def filled(store):
    store.add(CHUNKS, VECTORS)
    return store


def test_vector_search_orders_by_cosine_distance(filled):
    ids = filled.vector_search([0.1, 0.9, 0.0], k=2)
    assert [filled.get(ids)[i].path for i in ids] == ["db/pool.py", "auth/login.py"]


def test_keyword_search_matches_text_path_and_symbol(filled):
    def paths(query):
        found = filled.get(ids := filled.keyword_search(query, k=5))
        return [found[i].path for i in ids]

    assert paths("check_password") == ["auth/login.py"]
    assert paths("pool") == ["db/pool.py"]
    assert paths("interviews") == ["README.md"]


def test_keyword_search_treats_fts_syntax_as_text(filled):
    assert filled.keyword_search('" OR * NEAR( ) -', k=5) == []
    assert filled.keyword_search('"open_pool" AND', k=5) != []


def test_get_returns_full_chunks(filled):
    [id_] = filled.keyword_search("check_password", k=1)
    assert filled.get([id_]) == {id_: CHUNKS[0]}


def test_data_survives_reopen(filled, tmp_path):
    filled.close()
    reopened = SqliteStore(tmp_path / "chunks.db")
    assert len(reopened.vector_search([1.0, 0.0, 0.0], k=10)) == 3
    reopened.close()


def test_add_requires_one_vector_per_chunk(store):
    with pytest.raises(ValueError):
        store.add(CHUNKS, VECTORS[:2])
