"""Dev script: ingest a local repo folder, then run test queries against it.

Start the gateway first (from ai/):
    uv run --env-file ../.env uvicorn gateway.server:app
Then, from ai/:
    uv run --env-file ../.env python agents/scripts/ingest_local.py \\
        <repo folder> <db file> "how are passwords checked?" ...

If the db file already exists, the ingest is skipped and only the queries run.
"""

import argparse
import asyncio
import time
from pathlib import Path

from agents.rag.config import gateway_url, load_rag_config
from agents.rag.embed import EmbedClient
from agents.rag.ingest import ingest_repo
from agents.rag.retriever import Retriever
from agents.rag.store import SqliteStore


async def main(repo: Path, db: Path, queries: list[str]) -> None:
    config = load_rag_config()
    embedder = EmbedClient(gateway_url(), config.embed.timeout_s)
    fresh = not db.exists()
    store = SqliteStore(db)
    try:
        if fresh:
            started = time.perf_counter()
            count = await ingest_repo(repo, config, store, embedder)
            print(f"ingested {count} chunks in {time.perf_counter() - started:.1f}s")
        retriever = Retriever(store, embedder, config.retriever)
        for query in queries:
            print(f"\n> {query}")
            for hit in await retriever.search(query):
                c = hit.chunk
                where = f"{c.path}:{c.start_line}-{c.end_line}"
                print(f"  {hit.score:.4f}  {where}  {c.symbol or ''}")
    finally:
        store.close()
        await embedder.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", type=Path)
    parser.add_argument("db", type=Path)
    parser.add_argument("queries", nargs="+")
    args = parser.parse_args()
    asyncio.run(main(args.repo, args.db, args.queries))
