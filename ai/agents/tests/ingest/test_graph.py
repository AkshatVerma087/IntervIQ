import pytest

from agents.graph import IngestDeps, build_ingest_graph, index_path
from agents.rag.config import load_rag_config
from agents.rag.store import SqliteStore

SHA = "a" * 40


def test_index_path_rejects_unsafe_shas(tmp_path):
    path = index_path(tmp_path, "https://github.com/x/y", SHA)
    assert path.parent.parent == tmp_path and path.name == f"{SHA}.db"
    for bad in ("../../etc", "A" * 40, "abc", SHA + "/x"):
        with pytest.raises(ValueError):
            index_path(tmp_path, "https://github.com/x/y", bad)


@pytest.mark.anyio
async def test_second_run_on_a_commit_uses_the_cache(tmp_path, embedder, llm):
    repo = tmp_path / "repo"
    (repo / "app").mkdir(parents=True)
    (repo / "app" / "main.py").write_text("def main():\n    return 1\n")
    events = []

    async def progress(event, data):
        events.append(event)

    deps = IngestDeps(load_rag_config(), embedder, llm, tmp_path / "index", progress)
    graph = build_ingest_graph(deps)
    state = {
        "repo_url": "https://github.com/x/y",
        "commit_sha": SHA,
        "repo_path": str(repo),
    }

    first = await graph.ainvoke(state)
    assert first["chunk_count"] == 1
    assert first["profile"].summary == "A web app."
    calls = (len(embedder.calls), len(llm.calls))

    second = await graph.ainvoke(state)
    assert second["profile"] == first["profile"]
    assert (len(embedder.calls), len(llm.calls)) == calls  # nothing paid twice
    assert events[-2:] == ["ingest_cached", "analyze_cached"]


@pytest.mark.anyio
async def test_index_without_marker_is_rebuilt(tmp_path, embedder, llm):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.py").write_text("def main():\n    return 1\n")
    path = index_path(tmp_path / "index", "u", SHA)
    path.parent.mkdir(parents=True)
    SqliteStore(path).close()  # an ingest that died before finishing

    deps = IngestDeps(load_rag_config(), embedder, llm, tmp_path / "index")
    state = await build_ingest_graph(deps).ainvoke(
        {"repo_url": "u", "commit_sha": SHA, "repo_path": str(repo)}
    )
    assert state["chunk_count"] == 1 and embedder.calls
