"""Dev script: measure retrieval ranking on the cases in agents/evals/retrieval.yaml.

Start the gateway first, then from ai/:
    uv run --env-file ../.env python agents/scripts/eval_retrieval.py <repo> <db file>
The repo is ingested into the db file if that file doesn't exist yet. Uses only the
local embedder, no Groq tokens. --no-weights turns off the path weights (D57).
"""

import argparse
import asyncio
from pathlib import Path

import yaml

from agents.rag.config import gateway_url, load_rag_config
from agents.rag.embed import EmbedClient
from agents.rag.ingest import ingest_repo
from agents.rag.retriever import Retriever
from agents.rag.store import SqliteStore

CASES = Path(__file__).resolve().parents[1] / "evals" / "retrieval.yaml"


async def main(repo: Path, db: Path, weights: bool) -> None:
    config = load_rag_config()
    settings = config.retriever
    if not weights:
        settings = settings.model_copy(update={"path_weights": ()})
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]
    embedder = EmbedClient(gateway_url(), config.embed.timeout_s)
    fresh = not db.exists()
    store = SqliteStore(db)
    try:
        if fresh:
            print(f"ingested {await ingest_repo(repo, config, store, embedder)} chunks")
        retriever = Retriever(store, embedder, settings)
        ranks = []
        for case in cases:
            hits = await retriever.search(case["query"])
            rank = next(
                (
                    i
                    for i, h in enumerate(hits, start=1)
                    for e in case["expect"]
                    if h.chunk.path == e["path"] and e["contains"] in h.chunk.text
                ),
                None,
            )
            ranks.append(rank)
            top = hits[0].chunk
            print(
                f"{rank or '-':>2}  {case['query']}  (top: {top.path}:{top.start_line})"
            )
    finally:
        store.close()
        await embedder.aclose()
    n = len(ranks)
    found = [r for r in ranks if r]
    print(
        f"\nhit@1 {sum(r == 1 for r in found)}/{n}  "
        f"hit@{settings.top_k} {len(found)}/{n}  "
        f"MRR {sum(1 / r for r in found) / n:.2f}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", type=Path)
    parser.add_argument("db", type=Path)
    parser.add_argument("--no-weights", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.repo, args.db, not args.no_weights))
