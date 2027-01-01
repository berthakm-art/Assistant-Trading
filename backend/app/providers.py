import json
import os
from datetime import datetime, timezone

import httpx

from .market_catalog import SUPPORTED_CRYPTO, Instrument, catalog

BINANCE_BASE_URL = "https://api.binance.com"
INTERVALS = {"1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M"}
CRYPTO_BY_SYMBOL = {symbol: name for symbol, name in SUPPORTED_CRYPTO}


class ProviderError(Exception):
    pass


def _timeout() -> float:
    return float(os.getenv("MARKET_DATA_TIMEOUT_SECONDS", "8"))


async def fetch_candles(symbol: str, interval: str, limit: int = 300) -> list[dict]:
    if symbol not in CRYPTO_BY_SYMBOL:
        raise ValueError("No connected market-data provider supports this instrument.")
    if interval not in INTERVALS:
        raise ValueError("Unsupported interval.")
    if not 20 <= limit <= 1000:
        raise ValueError("limit must be between 20 and 1000")
    try:
        async with httpx.AsyncClient(timeout=_timeout()) as client:
            response = await client.get(
                f"{BINANCE_BASE_URL}/api/v3/klines",
                params={"symbol": symbol, "interval": interval, "limit": limit},
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise ProviderError(f"Binance Spot data unavailable: {error}") from error
    if not isinstance(payload, list) or not payload:
        raise ProviderError("Binance returned no candle data.")
    try:
        candles = [
            {
                "time": int(row[0] // 1000),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
            for row in payload
        ]
    except (IndexError, TypeError, ValueError) as error:
        raise ProviderError("Binance returned malformed candle data.") from error
    if any(not all(value == value and abs(value) != float("inf") for value in (candle["open"], candle["high"], candle["low"], candle["close"], candle["volume"])) for candle in candles):
        raise ProviderError("Binance returned non-finite market data.")
    return candles


async def fetch_market_list() -> list[dict]:
    symbols = [symbol for symbol, _ in SUPPORTED_CRYPTO]
    try:
        async with httpx.AsyncClient(timeout=_timeout()) as client:
            response = await client.get(
                f"{BINANCE_BASE_URL}/api/v3/ticker/24hr",
                params={"symbols": json.dumps(symbols)},
            )
            response.raise_for_status()
            tickers = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise ProviderError(f"Binance Spot data unavailable: {error}") from error
    by_symbol = {ticker.get("symbol"): ticker for ticker in tickers if isinstance(ticker, dict)}
    result = []
    for instrument in catalog():
        quote = by_symbol.get(instrument.symbol)
        row = {
            "symbol": instrument.symbol,
            "name": instrument.name,
            "market": instrument.market,
            "asset_class": instrument.asset_class,
            "provider": instrument.provider,
            "data_status": instrument.data_status,
            "timestamp": (
                datetime.fromtimestamp(quote["closeTime"] / 1000, timezone.utc).isoformat()
                if quote and isinstance(quote.get("closeTime"), (int, float))
                else None
            ),
            "price": None,
            "change_percent": None,
            "volume": None,
        }
        if quote:
            try:
                row.update(
                    price=float(quote["lastPrice"]),
                    change_percent=float(quote["priceChangePercent"]),
                    volume=float(quote["quoteVolume"]),
                )
            except (KeyError, TypeError, ValueError) as error:
                raise ProviderError(f"Binance returned a malformed quote for {instrument.symbol}.") from error
        result.append(row)
    return result
