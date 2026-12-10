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


async def test_keyword_search_stems_words(store):
    text = "def skip(p):  # rejects symlinks"
    await store.add([Chunk("files.py", 1, 2, text, "python", "skip")], VECTORS[:1])
    assert await store.keyword_search("how are symlinks rejected", k=5) != []


async def test_outline_gives_first_lines_in_file_order(store):
    await store.add(
        [
            Chunk("b.py", 9, 9, "def late(): ...", "python", "late"),
            Chunk("b.py", 1, 3, "def early():\n    pass", "python", "early"),
            Chunk("a.md", 1, 1, "# Title", None, None),
        ],
        VECTORS,
    )
    assert [(r.path, r.symbol, r.first_line) for r in await store.outline()] == [
        ("a.md", None, "# Title"),
        ("b.py", "early", "def early():"),
        ("b.py", "late", "def late(): ..."),
    ]


async def test_file_text_joins_chunks_and_cuts(filled):
    assert await filled.file_text("README.md", 7) == "IntervI"
    assert await filled.file_text("missing.md", 100) == ""


async def test_cache_round_trip_is_scoped_to_the_commit(store, conn):
    assert await store.get_cached("profile") is None
    await store.set_cached("profile", "{}")
    await store.set_cached("profile", '{"a": 1}')
    repo_id, commit = store._scope
    same = PgVectorStore(conn, repo_id, commit)
    assert await same.get_cached("profile") == '{"a": 1}'
    assert await PgVectorStore(conn, repo_id, "other").get_cached("profile") is None


async def test_clear_deletes_only_this_commit(filled, conn):
    repo_id, _ = filled._scope
    other = PgVectorStore(conn, repo_id, "another-commit")
    await other.add(CHUNKS[:1], VECTORS[:1])
    await filled.set_cached("ingested", "3")
    await filled.clear()
    assert await filled.outline() == []
    assert await filled.get_cached("ingested") is None
    assert len(await other.outline()) == 1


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
