"""Ingest pipeline: file filter → chunker → embed → store, one batch at a time."""

from pathlib import Path

from .chunker import Chunk, chunk_file
from .config import RagConfig
from .embed import EmbedClient
from .files import list_source_files
from .store import VectorStore


async def ingest_repo(
    root: Path, config: RagConfig, store: VectorStore, embedder: EmbedClient
) -> int:
    """Index the repo at `root` into `store`. Returns the number of chunks stored.

    Chunks are embedded and stored in batches, so the whole repo is never in memory.
    """
    size = config.embed.batch_size
    pending: list[Chunk] = []
    stored = 0
    for rel in list_source_files(root, config.files):
        pending.extend(chunk_file(root, rel, config.chunker))
        while len(pending) >= size:
            stored += await _embed_and_store(pending[:size], store, embedder)
            del pending[:size]
    if pending:
        stored += await _embed_and_store(pending, store, embedder)
    return stored


async def _embed_and_store(
    chunks: list[Chunk], store: VectorStore, embedder: EmbedClient
) -> int:
    # The path goes in front so a query can match on file names too.
    vectors = await embedder.embed([f"{c.path}\n{c.text}" for c in chunks])
    store.add(chunks, vectors)
    return len(chunks)
