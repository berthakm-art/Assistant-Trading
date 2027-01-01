from typing import Protocol, runtime_checkable

from ..market_catalog import Instrument, ProviderDiagnostic, ProviderStatus


class ProviderError(Exception):
    def __init__(
        self,
        provider_id: str,
        message: str,
        status: ProviderStatus = ProviderStatus.ERROR,
    ):
        super().__init__(message)
        self.provider_id = provider_id
        self.status = status


@runtime_checkable
class MarketDataProvider(Protocol):
    provider_id: str
    name: str
    categories: frozenset[str]

    async def search_instruments(
        self, query: str, category: str | None, limit: int
    ) -> list[Instrument]: ...

    async def fetch_candles(
        self, instrument: Instrument, interval: str, limit: int
    ) -> tuple[list[dict], dict]: ...

    async def diagnose(self) -> ProviderDiagnostic: ...


class CryptoProvider(MarketDataProvider, Protocol):
    categories: frozenset[str]


class ForexProvider(MarketDataProvider, Protocol):
    categories: frozenset[str]


class StockProvider(MarketDataProvider, Protocol):
    categories: frozenset[str]


class CommodityProvider(MarketDataProvider, Protocol):
    categories: frozenset[str]


class IndexProvider(MarketDataProvider, Protocol):
    categories: frozenset[str]


class BondProvider(MarketDataProvider, Protocol):
    categories: frozenset[str]
