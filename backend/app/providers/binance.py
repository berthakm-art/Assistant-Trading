from datetime import datetime, timezone
from math import isfinite
import os

from ..market_catalog import (
    Instrument,
    MarketCategory,
    ProviderDiagnostic,
    ProviderStatus,
    validate_candles,
)
from .base import ProviderError
from .http import ProviderHttpClient

BINANCE_BASE_URL = "https://api.binance.com"
BINANCE_INTERVALS = frozenset({"1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M"})
KNOWN_NAMES = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "BNB": "BNB",
    "XRP": "XRP", "DOGE": "Dogecoin", "ADA": "Cardano", "AVAX": "Avalanche",
    "LINK": "Chainlink", "DOT": "Polkadot", "LTC": "Litecoin",
    "BCH": "Bitcoin Cash", "TRX": "TRON",
}


class BinanceSpotProvider:
    provider_id = "binance_spot"
    name = "Binance Spot"
    categories = frozenset({MarketCategory.CRYPTO.value})

    def __init__(self, client: ProviderHttpClient | None = None):
        timeout = float(os.getenv("MARKET_DATA_TIMEOUT_SECONDS", "8"))
        rate = int(os.getenv("BINANCE_REQUESTS_PER_MINUTE", "600"))
        self.client = client or ProviderHttpClient(
            self.provider_id, timeout=timeout, requests_per_minute=rate
        )

    async def diagnose(self) -> ProviderDiagnostic:
        checked_at = datetime.now(timezone.utc).isoformat()
        try:
            await self.client.get_json(f"{BINANCE_BASE_URL}/api/v3/ping", cache_seconds=5)
        except ProviderError as error:
            return ProviderDiagnostic(
                self.provider_id, self.name, tuple(self.categories), error.status.value,
                checked_at, str(error),
            )
        return ProviderDiagnostic(
            self.provider_id, self.name, tuple(self.categories), ProviderStatus.CONNECTED.value,
            checked_at, "API publique joignable; Binance Spot uniquement.",
        )

    async def search_instruments(
        self, query: str = "", category: str | None = None, limit: int = 100
    ) -> list[Instrument]:
        if category and category != MarketCategory.CRYPTO.value:
            return []
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        try:
            exchange_info, tickers = await _fetch_exchange_snapshot(self.client)
        except ProviderError:
            raise

        by_symbol = {
            ticker.get("symbol"): ticker
            for ticker in tickers
            if isinstance(ticker, dict) and isinstance(ticker.get("symbol"), str)
        } if isinstance(tickers, list) else {}
        needle = query.strip().casefold()
        items = []
        for row in exchange_info.get("symbols", []):
            if (
                not isinstance(row, dict)
                or row.get("status") != "TRADING"
                or row.get("quoteAsset") != "USDT"
                or row.get("isSpotTradingAllowed") is not True
            ):
                continue
            base = row.get("baseAsset")
            symbol = row.get("symbol")
            if not isinstance(base, str) or not isinstance(symbol, str):
                continue
            name = KNOWN_NAMES.get(base, base)
            if needle and needle not in symbol.casefold() and needle not in base.casefold() and needle not in name.casefold():
                continue
            ticker = by_symbol.get(symbol)
            timestamp = None
            price = change = volume = None
            status = ProviderStatus.CONNECTED
            issues: tuple[str, ...] = ()
            if ticker:
                try:
                    price = float(ticker["lastPrice"])
                    change = float(ticker["priceChangePercent"])
                    volume = float(ticker["quoteVolume"])
                    close_time = int(ticker["closeTime"]) // 1000
                    timestamp = datetime.fromtimestamp(close_time, timezone.utc).isoformat()
                    if not all(isfinite(value) for value in (price, change, volume)):
                        raise ValueError("non-finite quote")
                    if price <= 0 or volume < 0:
                        raise ValueError("negative quote")
                    if close_time <= 0 or close_time > datetime.now(timezone.utc).timestamp() + 300:
                        raise ValueError("invalid quote timestamp")
                    if (datetime.now(timezone.utc).timestamp() - close_time) > 7200:
                        status = ProviderStatus.DELAYED
                        issues = ("Dernière transaction de plus de deux heures.",)
                except (KeyError, TypeError, ValueError, OverflowError):
                    status = ProviderStatus.ERROR
                    issues = ("Cotations Binance mal formées.",)
                    price = change = volume = None
                    timestamp = None
            else:
                status = ProviderStatus.DELAYED
                issues = ("Aucune cotation 24 h retournée pour cet instrument.",)
            items.append(
                Instrument(
                    symbol=symbol,
                    name=name,
                    asset_class=MarketCategory.CRYPTO.value,
                    market="Spot",
                    quote_currency="USDT",
                    instrument_type="spot",
                    provider_id=self.provider_id,
                    provider=self.name,
                    intervals=tuple(sorted(BINANCE_INTERVALS)),
                    data_status=status.value,
                    source=f"{BINANCE_BASE_URL}/api/v3/ticker/24hr",
                    timestamp=timestamp,
                    price=price,
                    change_percent=change,
                    volume=volume,
                    quality_issues=issues,
                )
            )
        items.sort(key=lambda instrument: instrument.volume or 0, reverse=True)
        return items[:limit]

    async def fetch_candles(
        self, instrument: Instrument, interval: str, limit: int
    ) -> tuple[list[dict], dict]:
        if instrument.asset_class != MarketCategory.CRYPTO.value or instrument.provider_id != self.provider_id:
            raise ProviderError(self.provider_id, "Instrument non pris en charge par Binance Spot.")
        if interval not in BINANCE_INTERVALS:
            raise ValueError("Unité de temps Binance non prise en charge.")
        if not 20 <= limit <= 1000:
            raise ValueError("limit must be between 20 and 1000")
        payload = await self.client.get_json(
            f"{BINANCE_BASE_URL}/api/v3/klines",
            {"symbol": instrument.symbol, "interval": interval, "limit": limit},
            cache_seconds=5,
        )
        if not isinstance(payload, list):
            raise ProviderError(self.provider_id, "Réponse de chandeliers Binance invalide.")
        try:
            candles = [
                {
                    "time": int(row[0]) // 1000,
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": float(row[5]),
                }
                for row in payload
            ]
        except (IndexError, TypeError, ValueError) as error:
            raise ProviderError(self.provider_id, "Chandeliers Binance mal formés.") from error
        try:
            quality = validate_candles(candles, interval)
        except ValueError as error:
            raise ProviderError(self.provider_id, str(error), ProviderStatus.ERROR) from error
        return candles, quality


async def _fetch_exchange_snapshot(client: ProviderHttpClient) -> tuple[dict, list]:
    exchange_info = await client.get_json(
        f"{BINANCE_BASE_URL}/api/v3/exchangeInfo", cache_seconds=60
    )
    tickers = await client.get_json(
        f"{BINANCE_BASE_URL}/api/v3/ticker/24hr", cache_seconds=15
    )
    if not isinstance(exchange_info, dict) or not isinstance(exchange_info.get("symbols"), list):
        raise ProviderError("binance_spot", "Catalogue Binance mal formé.")
    if not isinstance(tickers, list):
        raise ProviderError("binance_spot", "Cotations Binance mal formées.")
    return exchange_info, tickers
