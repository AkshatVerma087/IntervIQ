"""Dev script: run the ingest graph (ingest, then Analyzer) on a local repo folder.

Start the gateway first (from ai/):
    uv run --env-file ../.env uvicorn gateway.server:app
Then, from ai/:
    uv run --env-file ../.env python agents/scripts/analyze_local.py <repo folder>

Makes real Groq calls the first time for each commit; later runs use the cache.
The index goes to $AGENTS_INDEX_DIR (default: <IntervIQ>/data/index).
"""

import argparse
import asyncio
import logging
import subprocess
from pathlib import Path

from agents.graph import IngestDeps, build_ingest_graph
from agents.platform.llm import ChatClient
from agents.rag.config import gateway_url, index_dir, load_rag_config
from agents.rag.embed import EmbedClient


def head_sha(repo: Path) -> str:
    # Reads the local dev checkout's HEAD; nothing in the repo is run.
    return subprocess.run(  # noqa: S603
        ["git", "-C", str(repo), "rev-parse", "HEAD"],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


async def main(repo: Path, url: str, sha: str) -> None:
    config = load_rag_config()
    embedder = EmbedClient(gateway_url(), config.embed.timeout_s)
    llm = ChatClient(gateway_url(), config.analyzer.chat_timeout_s)
    try:
        graph = build_ingest_graph(IngestDeps(config, embedder, llm, index_dir()))
        state = await graph.ainvoke(
            {"repo_url": url, "commit_sha": sha, "repo_path": str(repo)}
        )
    finally:
        await embedder.aclose()
        await llm.aclose()
    print(state["profile"].model_dump_json(indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", type=Path)
    parser.add_argument("--url", help="repo URL (default: the folder's file:// URI)")
    parser.add_argument("--sha", help="commit SHA (default: the folder's git HEAD)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    repo = args.repo.resolve()
    asyncio.run(main(repo, args.url or repo.as_uri(), args.sha or head_sha(repo)))
