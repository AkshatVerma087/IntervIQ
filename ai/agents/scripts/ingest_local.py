"""Dev script: ingest a local repo folder, then run test queries against it.

Start Postgres and the gateway first (from the repo root, then from ai/):
    docker compose -f infra/compose.yaml --env-file .env up -d
    uv run --env-file ../.env uvicorn gateway.server:app
Then, from ai/:
    uv run --env-file ../.env python agents/scripts/ingest_local.py \\
        <repo folder> "how are passwords checked?" ...

Add --query-only to search an earlier ingest of the same folder and --commit.
"""

import argparse
import asyncio
import time
import uuid
from pathlib import Path

from agents.rag.config import gateway_url, load_rag_config, vector_database_url
from agents.rag.embedding.client import EmbedClient
from agents.rag.ingestion.pipeline import ingest_repo
from agents.rag.retrieval.retriever import Retriever
from agents.rag.storage import db
from agents.rag.storage.store import PgVectorStore
from common.logs import new_request_id, request_id, setup_logging


async def main(repo: Path, commit: str, query_only: bool, queries: list[str]) -> None:
    setup_logging("agents")
    request_id.set(new_request_id())  # one id for this run, also in the gateway's logs
    config = load_rag_config()
    embedder = EmbedClient(gateway_url(), config.embed.timeout_s)
    conn = await db.connect(vector_database_url())
    try:
        await db.migrate(conn)
        # A stable id per folder, standing in for the repos.id that Go will own.
        repo_id = uuid.uuid5(uuid.NAMESPACE_URL, repo.resolve().as_uri())
        store = PgVectorStore(conn, repo_id, commit)
        if not query_only:
            await conn.execute(
                "DELETE FROM chunks WHERE repo_id = %s AND commit_sha = %s",
                (repo_id, commit),
            )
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
        await conn.close()
        await embedder.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", type=Path)
    parser.add_argument("queries", nargs="+")
    parser.add_argument("--commit", default="local")
    parser.add_argument("--query-only", action="store_true")
    args = parser.parse_args()
    # psycopg's async mode needs a selector loop (Windows defaults to Proactor).
    asyncio.run(
        main(args.repo, args.commit, args.query_only, args.queries),
        loop_factory=asyncio.SelectorEventLoop,
    )
