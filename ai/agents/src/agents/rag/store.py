"""Vector store (D50, D51): one SQLite file per ingested repo commit.

`chunks` holds each chunk with its vector (searched with sqlite-vec), and
`chunk_text` is an FTS5 keyword index over the same rows. Every query is
parameterized (rules.md §4).
"""

import json
import re
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import sqlite_vec

from .chunker import Chunk

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    language TEXT,
    symbol TEXT,
    text TEXT NOT NULL,
    embedding BLOB NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_text
    USING fts5(path, symbol, text, content='chunks', content_rowid='id');
"""


class VectorStore(Protocol):
    """Where chunks and their vectors live; swappable behind this interface (§7)."""

    def add(
        self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]
    ) -> None: ...

    def vector_search(self, vector: Sequence[float], k: int) -> list[int]:
        """Ids of the k chunks closest to `vector`, best first."""
        ...

    def keyword_search(self, query: str, k: int) -> list[int]:
        """Ids of the k chunks that best match the words of `query`, best first."""
        ...

    def get(self, ids: Sequence[int]) -> dict[int, Chunk]: ...


class SqliteStore:
    def __init__(self, path: Path) -> None:
        self._db = sqlite3.connect(path)
        self._db.enable_load_extension(True)
        sqlite_vec.load(self._db)
        self._db.enable_load_extension(False)
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        with self._db:  # one transaction per batch
            for chunk, vector in zip(chunks, vectors, strict=True):
                row = self._db.execute(
                    "INSERT INTO chunks (path, start_line, end_line, language, symbol,"
                    " text, embedding) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        chunk.path,
                        chunk.start_line,
                        chunk.end_line,
                        chunk.language,
                        chunk.symbol,
                        chunk.text,
                        sqlite_vec.serialize_float32(vector),
                    ),
                )
                self._db.execute(
                    "INSERT INTO chunk_text (rowid, path, symbol, text)"
                    " VALUES (?, ?, ?, ?)",
                    (row.lastrowid, chunk.path, chunk.symbol, chunk.text),
                )

    def vector_search(self, vector: Sequence[float], k: int) -> list[int]:
        # Brute force over every row: fast enough at our size (D50).
        rows = self._db.execute(
            "SELECT id FROM chunks ORDER BY vec_distance_cosine(embedding, ?) LIMIT ?",
            (sqlite_vec.serialize_float32(vector), k),
        )
        return [id_ for (id_,) in rows]

    def keyword_search(self, query: str, k: int) -> list[int]:
        # Quote each word so FTS5 operators in the query are read as plain text.
        words = re.findall(r"\w+", query)
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)
        rows = self._db.execute(
            "SELECT rowid FROM chunk_text WHERE chunk_text MATCH ?"
            " ORDER BY rank LIMIT ?",
            (match, k),
        )
        return [id_ for (id_,) in rows]

    def get(self, ids: Sequence[int]) -> dict[int, Chunk]:
        rows = self._db.execute(
            "SELECT id, path, start_line, end_line, text, language, symbol FROM chunks"
            " WHERE id IN (SELECT value FROM json_each(?))",
            (json.dumps(list(ids)),),
        )
        return {id_: Chunk(*rest) for id_, *rest in rows}
