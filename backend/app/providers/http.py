import asyncio
from collections import deque
import json
import logging
import time
from typing import Any

import httpx

from ..market_catalog import ProviderStatus
from .base import ProviderError

logger = logging.getLogger(__name__)


class ProviderHttpClient:
    def __init__(
        self,
        provider_id: str,
        *,
        timeout: float,
        requests_per_minute: int,
        client: httpx.AsyncClient | None = None,
    ):
        self.provider_id = provider_id
        self.timeout = timeout
        self.requests_per_minute = requests_per_minute
        self._client = client
        self._owns_client = client is None
        self._cache: dict[str, tuple[float, Any]] = {}
        self._requests: deque[float] = deque()
        self._limiter_lock = asyncio.Lock()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def _wait_for_rate_limit(self) -> None:
        while True:
            async with self._limiter_lock:
                now = time.monotonic()
                while self._requests and now - self._requests[0] >= 60:
                    self._requests.popleft()
                if len(self._requests) < self.requests_per_minute:
                    self._requests.append(now)
                    return
                delay = max(0.01, 60 - (now - self._requests[0]))
            await asyncio.sleep(delay)

    async def get_json(
        self,
        url: str,
        params: dict[str, str | int] | None = None,
        *,
        cache_seconds: float = 0,
    ) -> Any:
        cache_key = json.dumps([url, sorted((params or {}).items())], separators=(",", ":"))
        cached = self._cache.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return cached[1]

        for attempt in range(3):
            await self._wait_for_rate_limit()
            try:
                client = await self._get_client()
                response = await client.get(url, params=params)
            except httpx.TimeoutException as error:
                if attempt < 2:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                logger.warning("Provider %s timed out", self.provider_id)
                raise ProviderError(
                    self.provider_id, "Le fournisseur ne répond pas à temps.", ProviderStatus.DISCONNECTED
                ) from error
            except httpx.RequestError as error:
                if attempt < 2:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                logger.warning("Provider %s is unreachable (%s)", self.provider_id, type(error).__name__)
                raise ProviderError(
                    self.provider_id, "Le fournisseur est injoignable.", ProviderStatus.DISCONNECTED
                ) from error

            if response.status_code == 429:
                if attempt < 2:
                    retry_after = response.headers.get("Retry-After", "")
                    try:
                        delay = min(max(float(retry_after), 0.1), 5.0)
                    except ValueError:
                        delay = 0.5 * (attempt + 1)
                    await asyncio.sleep(delay)
                    continue
                logger.warning("Provider %s rate limit reached", self.provider_id)
                raise ProviderError(
                    self.provider_id, "Limite de requêtes du fournisseur atteinte.", ProviderStatus.DELAYED
                )
            if response.status_code >= 500 and attempt < 2:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
            if response.status_code in (401, 403):
                raise ProviderError(
                    self.provider_id, "Authentification refusée par le fournisseur.", ProviderStatus.ERROR
                )
            if response.status_code >= 400:
                logger.warning("Provider %s returned HTTP %s", self.provider_id, response.status_code)
                raise ProviderError(
                    self.provider_id, f"Erreur HTTP {response.status_code} du fournisseur.",
                    ProviderStatus.ERROR,
                )
            try:
                payload = response.json()
            except (json.JSONDecodeError, ValueError) as error:
                raise ProviderError(
                    self.provider_id, "Réponse JSON invalide du fournisseur.", ProviderStatus.ERROR
                ) from error
            if cache_seconds > 0:
                if len(self._cache) >= 1000:
                    self._cache.clear()
                self._cache[cache_key] = (time.monotonic() + cache_seconds, payload)
            return payload

        raise ProviderError(self.provider_id, "Échec de la requête fournisseur.")

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None
