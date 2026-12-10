"""Embed client (D49): turns texts into vectors through the gateway's POST /embed."""

import httpx

from common.logs import REQUEST_ID_HEADER, request_id

from ..errors import EmbedError


class EmbedClient:
    def __init__(
        self,
        base_url: str,
        timeout_s: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        # One client for the whole ingest, so connections are reused.
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout_s,
            transport=transport,
            event_hooks={"request": [_forward_request_id]},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = await self._http.post("/embed", json={"texts": texts})
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            raise EmbedError(f"/embed returned {status}: {_message(e.response)}") from e
        except httpx.HTTPError as e:
            raise EmbedError(f"/embed failed ({type(e).__name__})") from e
        vectors = response.json().get("vectors")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbedError(f"expected {len(texts)} vectors from /embed")
        return vectors


async def _forward_request_id(request: httpx.Request) -> None:
    # Same id in the gateway's logs as in ours (D62).
    if rid := request_id.get():
        request.headers[REQUEST_ID_HEADER] = rid


def _message(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return "no error message"
