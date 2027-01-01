from datetime import datetime, timezone
import os
from typing import ClassVar
from zoneinfo import ZoneInfo

from ..market_catalog import (
    Instrument,
    MarketCategory,
    ProviderDiagnostic,
    ProviderStatus,
    validate_candles,
)
from .base import ProviderError
from .http import ProviderHttpClient

TWELVE_DATA_BASE_URL = "https://api.twelvedata.com"
TWELVE_DATA_INTERVALS = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "30m": "30min",
    "1h": "1h",
    "4h": "4h",
    "1d": "1day",
    "1w": "1week",
    "1M": "1month",
}
TYPE_CATEGORIES = {
    "forex": MarketCategory.FOREX.value,
    "physical currency": MarketCategory.FOREX.value,
    "common stock": MarketCategory.STOCKS.value,
    "preferred stock": MarketCategory.STOCKS.value,
    "equity": MarketCategory.STOCKS.value,
    "etf": MarketCategory.STOCKS.value,
    "stock": MarketCategory.STOCKS.value,
    "index": MarketCategory.INDICES.value,
    "commodity": MarketCategory.COMMODITIES.value,
    "digital currency": MarketCategory.CRYPTO.value,
    "cryptocurrency": MarketCategory.CRYPTO.value,
}


class TwelveDataProvider:
    provider_id = "twelve_data"
    name = "Twelve Data"
    categories: ClassVar[frozenset[str]] = frozenset({
        MarketCategory.CRYPTO.value,
        MarketCategory.FOREX.value,
        MarketCategory.STOCKS.value,
        MarketCategory.COMMODITIES.value,
        MarketCategory.INDICES.value,
    })

    def __init__(self, client: ProviderHttpClient | None = None, api_key: str | None = None):
        self.api_key = api_key if api_key is not None else os.getenv("TWELVE_DATA_API_KEY", "").strip()
        self.client = client or ProviderHttpClient(
            self.provider_id,
            timeout=float(os.getenv("MARKET_DATA_TIMEOUT_SECONDS", "8")),
            requests_per_minute=int(os.getenv("TWELVE_DATA_REQUESTS_PER_MINUTE", "8")),
        )

    async def diagnose(self) -> ProviderDiagnostic:
        checked_at = datetime.now(timezone.utc).isoformat()
        if not self.api_key:
            return ProviderDiagnostic(
                self.provider_id, self.name, tuple(sorted(self.categories)),
                ProviderStatus.DISCONNECTED.value, checked_at,
                "TWELVE_DATA_API_KEY non configurée; aucun appel n'a été effectué.",
            )
        try:
            payload = await self.client.get_json(
                f"{TWELVE_DATA_BASE_URL}/api_usage",
                {"apikey": self.api_key},
                cache_seconds=5,
            )
            _raise_if_provider_error(self.provider_id, payload)
        except ProviderError as error:
            return ProviderDiagnostic(
                self.provider_id, self.name, tuple(sorted(self.categories)),
                error.status.value, checked_at, str(error),
            )
        return ProviderDiagnostic(
            self.provider_id, self.name, tuple(sorted(self.categories)),
            ProviderStatus.CONNECTED.value, checked_at,
            "API authentifiée; la couverture dépend de l'instrument et du forfait.",
        )

    async def search_instruments(
        self, query: str, category: str | None, limit: int
    ) -> list[Instrument]:
        needle = query.strip()
        if not needle:
            return []
        if category and category not in self.categories:
            return []
        if not self.api_key:
            raise ProviderError(
                self.provider_id, "Twelve Data nécessite TWELVE_DATA_API_KEY.",
                ProviderStatus.DISCONNECTED,
            )
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        payload = await self.client.get_json(
            f"{TWELVE_DATA_BASE_URL}/symbol_search",
            {"symbol": needle, "outputsize": limit, "apikey": self.api_key},
            cache_seconds=60,
        )
        _raise_if_provider_error(self.provider_id, payload)
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise ProviderError(self.provider_id, "Catalogue Twelve Data mal formé.")
        instruments = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            symbol = row.get("symbol")
            if not isinstance(symbol, str) or not symbol.strip():
                continue
            instrument_type = str(row.get("instrument_type") or "")
            asset_class = _classify(row, instrument_type)
            if not asset_class or (category and asset_class != category):
                continue
            instruments.append(
                Instrument(
                    symbol=symbol,
                    name=str(row.get("instrument_name") or symbol),
                    asset_class=asset_class,
                    market=str(row.get("exchange") or row.get("country") or asset_class),
                    quote_currency=_quote_currency(symbol, row.get("currency")),
                    instrument_type=instrument_type or "unknown",
                    provider_id=self.provider_id,
                    provider=self.name,
                    intervals=tuple(TWELVE_DATA_INTERVALS),
                    data_status=ProviderStatus.CONNECTED.value,
                    source=f"{TWELVE_DATA_BASE_URL}/symbol_search",
                    quality_issues=("Catalogue disponible; le cours n'est chargé qu'à la demande d'historique.",),
                )
            )
        return instruments[:limit]

    async def fetch_candles(
        self, instrument: Instrument, interval: str, limit: int
    ) -> tuple[list[dict], dict]:
        if instrument.provider_id != self.provider_id or instrument.asset_class not in self.categories:
            raise ProviderError(self.provider_id, "Instrument non pris en charge par Twelve Data.")
        if not self.api_key:
            raise ProviderError(
                self.provider_id, "Twelve Data nécessite TWELVE_DATA_API_KEY.",
                ProviderStatus.DISCONNECTED,
            )
        if interval not in TWELVE_DATA_INTERVALS:
            raise ValueError("Unité de temps Twelve Data non prise en charge.")
        if not 20 <= limit <= 5000:
            raise ValueError("limit must be between 20 and 5000")
        payload = await self.client.get_json(
            f"{TWELVE_DATA_BASE_URL}/time_series",
            {
                "symbol": instrument.symbol,
                "interval": TWELVE_DATA_INTERVALS[interval],
                "outputsize": limit,
                "timezone": "UTC",
                "apikey": self.api_key,
            },
            cache_seconds=15,
        )
        _raise_if_provider_error(self.provider_id, payload)
        raw_values = payload.get("values") if isinstance(payload, dict) else None
        if not isinstance(raw_values, list):
            raise ProviderError(self.provider_id, "Série Twelve Data mal formée.")
        timezone_name = "UTC"
        try:
            candles = [_parse_candle(row, timezone_name) for row in raw_values]
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise ProviderError(self.provider_id, "Chandeliers Twelve Data mal formés.") from error
        candles.sort(key=lambda candle: candle["time"])
        try:
            quality = validate_candles(
                candles, interval, has_sessions=instrument.asset_class != MarketCategory.CRYPTO.value
            )
        except ValueError as error:
            raise ProviderError(self.provider_id, str(error), ProviderStatus.ERROR) from error
        return candles, quality


def _raise_if_provider_error(provider_id: str, payload: object) -> None:
    if isinstance(payload, dict) and payload.get("status") == "error":
        code = str(payload.get("code", ""))
        message = str(payload.get("message") or "Erreur renvoyée par Twelve Data.")
        status = ProviderStatus.DELAYED if code == "429" else ProviderStatus.ERROR
        raise ProviderError(provider_id, message[:200], status)


def _classify(row: dict, instrument_type: str) -> str | None:
    return TYPE_CATEGORIES.get(instrument_type.strip().casefold())


def _quote_currency(symbol: str, currency: object) -> str | None:
    if "/" in symbol:
        return symbol.rsplit("/", 1)[-1].strip() or None
    return str(currency).strip() if currency else None


def _parse_candle(row: dict, timezone_name: str) -> dict:
    value = datetime.fromisoformat(str(row["datetime"]).replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo(timezone_name))
    volume = row.get("volume")
    return {
        "time": int(value.astimezone(timezone.utc).timestamp()),
        "open": float(row["open"]),
        "high": float(row["high"]),
        "low": float(row["low"]),
        "close": float(row["close"]),
        "volume": float(volume) if volume not in (None, "") else None,
    }
