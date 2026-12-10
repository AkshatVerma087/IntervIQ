"""Retriever (D51): vector plus keyword search, merged by reciprocal rank fusion."""

from collections import defaultdict
from dataclasses import dataclass

from ..chunking.chunker import Chunk
from ..config import RetrieverSettings
from ..embedding.client import EmbedClient
from ..storage.store import VectorStore


@dataclass(frozen=True, slots=True)
class Hit:
    chunk: Chunk
    score: float


class Retriever:
    def __init__(
        self, store: VectorStore, embedder: EmbedClient, settings: RetrieverSettings
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._settings = settings

    async def search(self, query: str, top_k: int | None = None) -> list[Hit]:
        """The chunks that best answer `query`, best first."""
        [vector] = await self._embedder.embed([query])
        n = self._settings.candidates
        rankings = [
            await self._store.vector_search(vector, n),
            await self._store.keyword_search(query, n),
        ]
        top = fuse(rankings, self._settings.rrf_k)[: top_k or self._settings.top_k]
        chunks = await self._store.get([id_ for id_, _ in top])
        return [Hit(chunks[id_], score) for id_, score in top]


def fuse(rankings: list[list[int]], k: int) -> list[tuple[int, float]]:
    """Reciprocal rank fusion: each list adds 1 / (k + rank) to an id's score."""
    scores: defaultdict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, id_ in enumerate(ranking, start=1):
            scores[id_] += 1 / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)
