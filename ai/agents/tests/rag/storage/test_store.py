import pytest

from agents.rag.chunking.chunker import Chunk
from agents.rag.storage import db
from agents.rag.storage.store import PgVectorStore

pytestmark = pytest.mark.anyio

CHUNKS = [
    Chunk("auth/login.py", 1, 5, "def check_password(user): ...", "python", "check"),
    Chunk("db/pool.py", 3, 9, "def open_pool(url): ...", "python", "open_pool"),
    Chunk("README.md", 1, 2, "IntervIQ runs mock interviews", None, None),
]
VECTORS = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


@pytest.fixture
async def filled(store):
    await store.add(CHUNKS, VECTORS)
    return store


async def _paths(store, ids):
    found = await store.get(ids)
    return [found[i].path for i in ids]


async def test_vector_search_orders_by_cosine_distance(filled):
    ids = await filled.vector_search([0.1, 0.9, 0.0], k=2)
    assert await _paths(filled, ids) == ["db/pool.py", "auth/login.py"]


async def test_keyword_search_matches_text_path_and_symbol(filled):
    async def paths(query):
        return await _paths(filled, await filled.keyword_search(query, k=5))

    assert await paths("check_password") == ["auth/login.py"]
    assert await paths("pool") == ["db/pool.py"]
    assert await paths("login") == ["auth/login.py"]  # from the path only
    assert await paths("interviews") == ["README.md"]


async def test_keyword_search_treats_tsquery_syntax_as_text(filled):
    assert await filled.keyword_search("' | & ! ( ) :* <-> \\", k=5) == []
    assert await filled.keyword_search("open_pool & !(", k=5) != []


async def test_get_returns_full_chunks(filled):
    [id_] = await filled.keyword_search("check_password", k=1)
    assert await filled.get([id_]) == {id_: CHUNKS[0]}


async def test_store_only_sees_its_own_commit(filled, conn):
    repo_id, _ = filled._scope
    other = PgVectorStore(conn, repo_id, "another-commit")
    assert await other.vector_search([1.0, 0.0, 0.0], k=10) == []
    assert await other.keyword_search("pool", k=10) == []
    [id_] = await filled.keyword_search("pool", k=1)
    assert await other.get([id_]) == {}


async def test_add_requires_one_vector_per_chunk(store):
    with pytest.raises(ValueError):
        await store.add(CHUNKS, VECTORS[:2])


async def test_add_rejects_non_numbers(store):
    with pytest.raises(ValueError):
        await store.add(CHUNKS[:1], [["1); DROP TABLE chunks; --"]])


async def test_migrate_applies_each_file_once(conn, tmp_path):
    (tmp_path / "0001_a.sql").write_text("CREATE TEMP TABLE m_a (x int);")
    (tmp_path / "0002_b.sql").write_text("CREATE TEMP TABLE m_b (x int);")
    try:
        assert await db.migrate(conn, tmp_path) == ["0001_a", "0002_b"]
        assert await db.migrate(conn, tmp_path) == []
    finally:
        await conn.execute(
            "DELETE FROM schema_migrations WHERE version IN ('0001_a', '0002_b')"
        )


async def test_failed_migration_is_rolled_back(conn, tmp_path):
    (tmp_path / "0001_bad.sql").write_text(
        "CREATE TEMP TABLE m_bad (x int); SELECT no_such_function();"
    )
    with pytest.raises(Exception, match="no_such_function"):
        await db.migrate(conn, tmp_path)
    cur = await conn.execute(
        "SELECT count(*) FROM schema_migrations WHERE version = '0001_bad'"
    )
    assert await cur.fetchone() == (0,)
