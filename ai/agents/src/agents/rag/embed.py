"""Embed client (D49): turns texts into vectors through the gateway's POST /embed."""

import httpx


class EmbedError(Exception):
    """The gateway's /embed answer was not one vector per text."""


class EmbedClient:
    def __init__(
        self,
        base_url: str,
        timeout_s: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        # One client for the whole ingest, so connections are reused.
        self._http = httpx.AsyncClient(
            base_url=base_url, timeout=timeout_s, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._http.post("/embed", json={"texts": texts})
        response.raise_for_status()
        vectors = response.json().get("vectors")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbedError(f"expected {len(texts)} vectors from /embed")
        return vectors
