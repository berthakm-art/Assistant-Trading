from datetime import datetime, timezone

import httpx
import pytest

from app.market_catalog import MarketDataValidationError, validate_candles
from app.providers.binance import BinanceSpotProvider
from app.providers.http import ProviderHttpClient
from app.providers.twelve_data import TwelveDataProvider


def test_candle_validation_detects_gaps_and_rejects_bad_ohlc():
    now = 1_700_000_000
    valid = [
        {"time": now - 120, "open": 10, "high": 12, "low": 9, "close": 11, "volume": 4},
        {"time": now, "open": 11, "high": 13, "low": 10, "close": 12, "volume": 5},
    ]
    report = validate_candles(valid, "1m", now=now)
    assert report["missing_bars"] == 1
    assert report["status"] == "CONNECTED"
    with pytest.raises(MarketDataValidationError, match="Incohérence OHLC"):
        validate_candles([{**valid[0], "low": 11}], "1m", now=now)


def test_candle_validation_marks_stale_data_delayed():
    old_time = 1_700_000_000
    candles = [{"time": old_time, "open": 10, "high": 12, "low": 9, "close": 11, "volume": 4}]
    report = validate_candles(candles, "1h", now=old_time + 20_000)
    assert report["status"] == "DELAYED"


@pytest.mark.anyio
async def test_binance_search_uses_exchange_catalog_and_real_ticker_rows():
    close_time = int(datetime.now(timezone.utc).timestamp() * 1000)

    def handle(request):
        if request.url.path.endswith("/exchangeInfo"):
            return httpx.Response(200, json={"symbols": [
                {"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT", "status": "TRADING", "isSpotTradingAllowed": True},
                {"symbol": "DEADUSDT", "baseAsset": "DEAD", "quoteAsset": "USDT", "status": "BREAK", "isSpotTradingAllowed": True},
                {"symbol": "BTCBUSD", "baseAsset": "BTC", "quoteAsset": "BUSD", "status": "TRADING", "isSpotTradingAllowed": True},
            ]})
        return httpx.Response(200, json=[{
            "symbol": "BTCUSDT", "lastPrice": "50000", "priceChangePercent": "2.5",
            "quoteVolume": "2000", "closeTime": close_time,
        }])

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client = ProviderHttpClient("binance_spot", timeout=1, requests_per_minute=600, client=http)
    provider = BinanceSpotProvider(client)
    instruments = await provider.search_instruments()
    assert [instrument.symbol for instrument in instruments] == ["BTCUSDT"]
    assert instruments[0].price == 50_000
    assert instruments[0].data_status == "CONNECTED"
    await http.aclose()


@pytest.mark.anyio
async def test_binance_diagnostic_reports_network_failure_without_fabricated_data():
    def handle(_request):
        raise httpx.ConnectError("network unavailable")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    provider = BinanceSpotProvider(
        ProviderHttpClient("binance_spot", timeout=1, requests_per_minute=600, client=http)
    )
    diagnostic = await provider.diagnose()
    assert diagnostic.status == "DISCONNECTED"
    await http.aclose()


@pytest.mark.anyio
async def test_twelve_data_search_and_time_series_keep_provider_and_utc_metadata():
    requests = []

    def handle(request):
        requests.append(request)
        if request.url.path.endswith("/symbol_search"):
            return httpx.Response(200, json={"data": [{
                "symbol": "AAPL", "instrument_name": "Apple Inc", "instrument_type": "Common Stock",
                "exchange": "NASDAQ", "currency": "USD",
            }]})
        return httpx.Response(200, json={
            "meta": {"exchange_timezone": "America/New_York", "timezone": "UTC"},
            "values": [{
                "datetime": "2025-01-02 09:30:00", "open": "100", "high": "105",
                "low": "99", "close": "103", "volume": "1000",
            }],
        })

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    client = ProviderHttpClient("twelve_data", timeout=1, requests_per_minute=60, client=http)
    provider = TwelveDataProvider(client, api_key="test-key")
    instruments = await provider.search_instruments("Apple", "stocks", 20)
    candles, quality = await provider.fetch_candles(instruments[0], "1d", 20)
    assert instruments[0].name == "Apple Inc"
    assert instruments[0].quote_currency == "USD"
    assert candles[0]["time"] == int(datetime(2025, 1, 2, 9, 30, tzinfo=timezone.utc).timestamp())
    assert quality["status"] == "DELAYED"
    assert all(request.url.params["apikey"] == "test-key" for request in requests)
    await http.aclose()


@pytest.mark.anyio
async def test_twelve_data_diagnostic_is_disconnected_without_a_key():
    provider = TwelveDataProvider(api_key="")
    diagnostic = await provider.diagnose()
    assert diagnostic.status == "DISCONNECTED"
    assert "aucun appel" in diagnostic.details
