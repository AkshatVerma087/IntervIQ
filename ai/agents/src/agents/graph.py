"""Agent graphs. Part 1: the ingest graph, Ingest → Analyzer.

Each repo commit gets one SQLite index file (D50). The ingest marker and the profile
are cached in it (D56), so running the graph again on the same commit does no
embedding and makes no Analyzer calls.
"""

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .ingest.analyzer import analyze_repo
from .ingest.profile import RepoProfile
from .platform.llm import ChatClient
from .platform.progress import Progress, log_progress
from .rag.config import RagConfig
from .rag.embed import EmbedClient
from .rag.ingest import ingest_repo
from .rag.store import SqliteStore
from .state import InterviewState

INGESTED, PROFILE = "ingested", "profile"  # cache keys
_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


@dataclass
class IngestDeps:
    config: RagConfig
    embedder: EmbedClient
    llm: ChatClient
    index_dir: Path
    progress: Progress = field(default=log_progress)


def index_path(index_dir: Path, repo_url: str, commit_sha: str) -> Path:
    """<index_dir>/<hash of the URL>/<sha>.db. Neither value can escape index_dir."""
    if not _SHA.fullmatch(commit_sha):
        raise ValueError("commit_sha must be a full lowercase hex git SHA")
    repo_key = hashlib.sha256(repo_url.encode()).hexdigest()[:16]
    return index_dir / repo_key / f"{commit_sha}.db"


def build_ingest_graph(deps: IngestDeps) -> CompiledStateGraph:
    async def ingest(state: InterviewState) -> InterviewState:
        path = index_path(deps.index_dir, state["repo_url"], state["commit_sha"])
        if path.exists():
            store = SqliteStore(path)
            try:
                done = store.get_cached(INGESTED)
            finally:
                store.close()
            if done is not None:
                await deps.progress("ingest_cached", {"chunks": int(done)})
                return {"index_path": str(path), "chunk_count": int(done)}
            path.unlink()  # no marker: left by an ingest that died part way
        path.parent.mkdir(parents=True, exist_ok=True)
        store = SqliteStore(path)
        try:
            await deps.progress("ingest_started", {})
            count = await ingest_repo(
                Path(state["repo_path"]), deps.config, store, deps.embedder
            )
            store.set_cached(INGESTED, str(count))
        finally:
            store.close()
        await deps.progress("ingest_done", {"chunks": count})
        return {"index_path": str(path), "chunk_count": count}

    async def analyze(state: InterviewState) -> InterviewState:
        store = SqliteStore(Path(state["index_path"]))
        try:
            if (cached := store.get_cached(PROFILE)) is not None:
                await deps.progress("analyze_cached", {})
                return {"profile": RepoProfile.model_validate_json(cached)}
            profile, _ = await analyze_repo(
                store, deps.llm, deps.config.analyzer, deps.progress
            )
            store.set_cached(PROFILE, profile.model_dump_json())
        finally:
            store.close()
        return {"profile": profile}

    graph = StateGraph(InterviewState)
    graph.add_node("ingest", ingest)
    graph.add_node("analyze", analyze)
    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "analyze")
    graph.add_edge("analyze", END)
    return graph.compile()
