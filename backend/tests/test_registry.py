from datetime import datetime, timezone

import pytest

from app.market_catalog import Instrument, ProviderDiagnostic, ProviderStatus
from app.providers.base import ProviderError
from app.providers.registry import ProviderRegistry


class OfflineProvider:
    provider_id = "offline"
    name = "Offline"
    categories = frozenset({"forex"})

    async def search_instruments(self, query, category, limit):
        raise ProviderError(self.provider_id, "not available", ProviderStatus.DISCONNECTED)

    async def fetch_candles(self, instrument, interval, limit):
        raise AssertionError("Should not fetch candles during market discovery")

    async def diagnose(self):
        return ProviderDiagnostic(
            self.provider_id, self.name, ("forex",), "DISCONNECTED",
            datetime.now(timezone.utc).isoformat(), "offline",
        )


class WorkingProvider:
    provider_id = "working"
    name = "Working"
    categories = frozenset({"stocks"})

    async def search_instruments(self, query, category, limit):
        return [Instrument(
            symbol="AAPL", name="Apple", asset_class="stocks", market="NASDAQ",
            quote_currency="USD", instrument_type="Common Stock", provider_id=self.provider_id,
            provider=self.name, intervals=("1d",), data_status="CONNECTED",
            source="https://provider.test/search",
        )]

    async def fetch_candles(self, instrument, interval, limit):
        return [], {}

    async def diagnose(self):
        return ProviderDiagnostic(
            self.provider_id, self.name, ("stocks",), "CONNECTED",
            datetime.now(timezone.utc).isoformat(), "online",
        )


@pytest.mark.anyio
async def test_one_provider_failure_does_not_block_another_category():
    registry = ProviderRegistry([OfflineProvider(), WorkingProvider()])
    instruments = await registry.search_markets()
    assert [instrument.symbol for instrument in instruments] == ["AAPL"]


@pytest.mark.anyio
async def test_registry_diagnostics_report_each_provider_independently():
    registry = ProviderRegistry([OfflineProvider(), WorkingProvider()])
    results = {item.provider_id: item.status for item in await registry.diagnostics()}
    assert results == {"offline": "DISCONNECTED", "working": "CONNECTED"}
