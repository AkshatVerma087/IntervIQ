"""Vector store (D58, D59, D65): Postgres + pgvector, one `chunks` table.

A store is scoped to one repo commit: every query filters on (repo_id,
commit_sha). Vector search is exact cosine distance over that commit's rows;
keyword search uses the generated `search` tsvector. Every query is
parameterized (rules.md §4).
"""

import re
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

import psycopg

from ..chunking.chunker import Chunk


class VectorStore(Protocol):
    """Where chunks and their vectors live; swappable behind this interface (§7)."""

    async def add(
        self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]
    ) -> None: ...

    async def vector_search(self, vector: Sequence[float], k: int) -> list[int]:
        """Ids of the k chunks closest to `vector`, best first."""
        ...

    async def keyword_search(self, query: str, k: int) -> list[int]:
        """Ids of the k chunks that best match the words of `query`, best first."""
        ...

    async def get(self, ids: Sequence[int]) -> dict[int, Chunk]: ...


class PgVectorStore:
    def __init__(
        self, conn: psycopg.AsyncConnection, repo_id: UUID, commit_sha: str
    ) -> None:
        self._conn = conn
        self._scope = (repo_id, commit_sha)

    async def add(
        self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]
    ) -> None:
        rows = [
            (
                *self._scope,
                c.path,
                c.start_line,
                c.end_line,
                c.language,
                c.symbol,
                c.text,
                _vector(v),
            )
            for c, v in zip(chunks, vectors, strict=True)
        ]
        async with self._conn.transaction(), self._conn.cursor() as cur:
            await cur.executemany(
                "INSERT INTO chunks (repo_id, commit_sha, path, start_line, end_line,"
                " language, symbol, text, embedding)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)",
                rows,
            )

    async def vector_search(self, vector: Sequence[float], k: int) -> list[int]:
        return await self._ids(
            "SELECT id FROM chunks WHERE repo_id = %s AND commit_sha = %s"
            " ORDER BY embedding <=> %s::vector LIMIT %s",
            (*self._scope, _vector(vector), k),
        )

    async def keyword_search(self, query: str, k: int) -> list[int]:
        # Letters and digits only, joined with OR: no tsquery operator from the
        # query can reach Postgres, and "_" splits words as the tsvector does.
        words = re.findall(r"[^\W_]+", query)
        if not words:
            return []
        return await self._ids(
            "SELECT id FROM chunks, to_tsquery('simple', %s) AS q"
            " WHERE repo_id = %s AND commit_sha = %s AND search @@ q"
            " ORDER BY ts_rank(search, q) DESC, id LIMIT %s",
            (" | ".join(words), *self._scope, k),
        )

    async def get(self, ids: Sequence[int]) -> dict[int, Chunk]:
        cur = await self._conn.execute(
            "SELECT id, path, start_line, end_line, text, language, symbol"
            " FROM chunks WHERE repo_id = %s AND commit_sha = %s AND id = ANY(%s)",
            (*self._scope, list(ids)),
        )
        return {id_: Chunk(*rest) for id_, *rest in await cur.fetchall()}

    async def _ids(self, query: str, params: tuple) -> list[int]:
        cur = await self._conn.execute(query, params)  # type: ignore[arg-type]
        return [id_ for (id_,) in await cur.fetchall()]


def _vector(values: Sequence[float]) -> str:
    """pgvector's text form, '[0.1,0.2]'. float() rejects anything not a number."""
    return "[" + ",".join(str(float(x)) for x in values) + "]"
