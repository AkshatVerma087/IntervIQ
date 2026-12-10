"""The vector database (D58): connection and migrations (D66)."""

from pathlib import Path

import psycopg
from psycopg import sql

MIGRATIONS_DIR = Path(__file__).resolve().parents[4] / "migrations"
# Any fixed number: makes two services starting at once migrate one at a time.
_MIGRATION_LOCK = 4_202_612


async def connect(url: str) -> psycopg.AsyncConnection:
    # Autocommit, so each `conn.transaction()` block is a real transaction.
    return await psycopg.AsyncConnection.connect(url, autocommit=True)


async def migrate(
    conn: psycopg.AsyncConnection, folder: Path = MIGRATIONS_DIR
) -> list[str]:
    """Apply the .sql files not applied yet, in name order. Returns their names."""
    await conn.execute("SELECT pg_advisory_lock(%s)", (_MIGRATION_LOCK,))
    try:
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version TEXT PRIMARY KEY,"
            " applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        cur = await conn.execute("SELECT version FROM schema_migrations")
        applied = {version for (version,) in await cur.fetchall()}
        done = []
        for file in sorted(folder.glob("*.sql")):
            if file.stem in applied:
                continue
            async with conn.transaction():
                # Our own files, never repo or user input.
                await conn.execute(sql.SQL(file.read_text(encoding="utf-8")))  # type: ignore[arg-type]
                await conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)", (file.stem,)
                )
            done.append(file.stem)
        return done
    finally:
        await conn.execute("SELECT pg_advisory_unlock(%s)", (_MIGRATION_LOCK,))
