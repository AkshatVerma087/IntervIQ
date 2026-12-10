"""Vector store (D58, D59, D65): Postgres + pgvector, one `chunks` table.

A store is scoped to one repo commit: every query filters on (repo_id,
commit_sha). Vector search is exact cosine distance over that commit's rows;
keyword search uses the generated `search` tsvector, stemmed with the `english`
config (D70). `cache` keeps what was worked out for the commit (ingest marker, repo
profile) so it is never paid for twice (D69). Every query is parameterized
(rules.md Â§4).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import psycopg

from ..chunking.chunker import Chunk


@dataclass(frozen=True, slots=True)
class OutlineRow:
    path: str
    language: str | None
    symbol: str | None
    first_line: str


class VectorStore(Protocol):
    """Where chunks and their vectors live; swappable behind this interface (Â§7)."""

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

    async def outline(self) -> list[OutlineRow]:
        """Every chunk's path, language, symbol and first line, in file order."""
        ...

    async def file_text(self, path: str, max_chars: int) -> str:
        """The start of one file's text, rebuilt from its chunks."""
        ...

    async def get_cached(self, key: str) -> str | None: ...

    async def set_cached(self, key: str, value: str) -> None: ...

    async def clear(self) -> None:
        """Delete this commit's chunks and cache, e.g. what a failed ingest left."""
        ...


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
            "SELECT id FROM chunks, to_tsquery('english', %s) AS q"
            " WHERE repo_id = %s AND commit_sha = %s AND search @@ q"
            " ORDER BY ts_rank(search, q) DESC, id LIMIT %s",
            (" | ".join(words), *self._scope, k),
        )

    async def get(self, ids: Sequence[int]) -> dict[int, Chunk]:
        rows = await self._rows(
            "SELECT id, path, start_line, end_line, text, language, symbol"
            " FROM chunks WHERE repo_id = %s AND commit_sha = %s AND id = ANY(%s)",
            (*self._scope, list(ids)),
        )
        return {id_: Chunk(*rest) for id_, *rest in rows}

    async def outline(self) -> list[OutlineRow]:
        # COLLATE "C": byte order, so each file's rows are together whatever the locale.
        rows = await self._rows(
            "SELECT path, language, symbol, split_part(text, chr(10), 1)"
            " FROM chunks WHERE repo_id = %s AND commit_sha = %s"
            ' ORDER BY path COLLATE "C", start_line, id',
            self._scope,
        )
        return [OutlineRow(*row) for row in rows]

    async def file_text(self, path: str, max_chars: int) -> str:
        # Chunks of one file can overlap by a few lines; fine for a summary.
        rows = await self._rows(
            "SELECT text FROM chunks WHERE repo_id = %s AND commit_sha = %s"
            " AND path = %s ORDER BY start_line, id",
            (*self._scope, path),
        )
        return "\n".join(text for (text,) in rows)[:max_chars]

    async def get_cached(self, key: str) -> str | None:
        rows = await self._rows(
            "SELECT value FROM cache WHERE repo_id = %s AND commit_sha = %s"
            " AND key = %s",
            (*self._scope, key),
        )
        return rows[0][0] if rows else None

    async def set_cached(self, key: str, value: str) -> None:
        await self._conn.execute(
            "INSERT INTO cache (repo_id, commit_sha, key, value)"
            " VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (repo_id, commit_sha, key)"
            " DO UPDATE SET value = EXCLUDED.value",
            (*self._scope, key, value),
        )

    async def clear(self) -> None:
        async with self._conn.transaction():
            await self._conn.execute(
                "DELETE FROM cache WHERE repo_id = %s AND commit_sha = %s", self._scope
            )
            await self._conn.execute(
                "DELETE FROM chunks WHERE repo_id = %s AND commit_sha = %s", self._scope
            )

    async def _ids(self, query: str, params: tuple) -> list[int]:
        return [id_ for (id_,) in await self._rows(query, params)]

    async def _rows(self, query: str, params: tuple) -> list[tuple]:
        cur = await self._conn.execute(query, params)  # type: ignore[arg-type]
        return await cur.fetchall()


def _vector(values: Sequence[float]) -> str:
    """pgvector's text form, '[0.1,0.2]'. float() rejects anything not a number."""
    return "[" + ",".join(str(float(x)) for x in values) + "]"
