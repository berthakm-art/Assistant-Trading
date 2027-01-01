from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import StrEnum
from math import isfinite
import time


class MarketCategory(StrEnum):
    CRYPTO = "crypto"
    FOREX = "forex"
    STOCKS = "stocks"
    COMMODITIES = "commodities"
    INDICES = "indices"
    BONDS = "bonds"


class ProviderStatus(StrEnum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    DELAYED = "DELAYED"
    ERROR = "ERROR"


MARKET_CATEGORIES = tuple(category.value for category in MarketCategory)


@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    asset_class: str
    market: str
    quote_currency: str | None
    instrument_type: str
    provider_id: str
    provider: str
    intervals: tuple[str, ...]
    data_status: str
    source: str
    timestamp: str | None = None
    price: float | None = None
    change_percent: float | None = None
    volume: float | None = None
    quality_issues: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        value = asdict(self)
        value["intervals"] = list(self.intervals)
        value["quality_issues"] = list(self.quality_issues)
        return value


@dataclass(frozen=True)
class ProviderDiagnostic:
    provider_id: str
    provider: str
    categories: tuple[str, ...]
    status: str
    checked_at: str
    details: str

    def as_dict(self) -> dict:
        value = asdict(self)
        value["categories"] = list(self.categories)
        return value


class MarketDataValidationError(ValueError):
    pass


def _is_finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


INTERVAL_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
    "1w": 604800,
}


def validate_candles(
    candles: list[dict],
    interval: str,
    *,
    now: float | None = None,
    has_sessions: bool = False,
) -> dict:
    if not candles:
        raise MarketDataValidationError("Le fournisseur n'a retourné aucun chandelier.")
    previous_time: int | None = None
    missing_bars = 0
    missing_volumes = 0
    observed_now = now if now is not None else time.time()
    for index, candle in enumerate(candles):
        timestamp = candle.get("time")
        if type(timestamp) is not int or timestamp <= 0:
            raise MarketDataValidationError("Horodatage de chandelier invalide.")
        if timestamp > observed_now + 300:
            raise MarketDataValidationError("L'horodatage du chandelier est dans le futur.")
        if previous_time is not None and timestamp <= previous_time:
            raise MarketDataValidationError("Les horodatages doivent être uniques et croissants.")
        if previous_time is not None and interval in INTERVAL_SECONDS and not has_sessions:
            gap = timestamp - previous_time
            missing_bars += max(0, round(gap / INTERVAL_SECONDS[interval]) - 1)
        previous_time = timestamp
        prices = [candle.get(key) for key in ("open", "high", "low", "close")]
        if not all(_is_finite_number(value) and value > 0 for value in prices):
            raise MarketDataValidationError("Les prix OHLC doivent être positifs et finis.")
        opened, high, low, close = prices
        if low > min(opened, close) or high < max(opened, close) or high < low:
            raise MarketDataValidationError(f"Incohérence OHLC sur le chandelier {index}.")
        volume = candle.get("volume")
        if volume is None:
            missing_volumes += 1
        elif not _is_finite_number(volume) or volume < 0:
            raise MarketDataValidationError(f"Volume invalide sur le chandelier {index}.")

    interval_seconds = INTERVAL_SECONDS.get(interval)
    if interval == "1M":
        max_age_seconds = 70 * 86400
    elif interval == "1w":
        max_age_seconds = 14 * 86400
    elif interval == "1d":
        max_age_seconds = 3 * 86400
    elif interval_seconds is not None:
        max_age_seconds = max(5 * interval_seconds, 60)
    else:
        raise MarketDataValidationError("Unité de temps non prise en charge.")

    latest_time = candles[-1]["time"]
    age_seconds = max(0, observed_now - latest_time)
    issues = []
    if missing_bars:
        issues.append(f"{missing_bars} chandelier(s) manquant(s) dans la séquence.")
    if missing_volumes:
        issues.append(f"Volume absent pour {missing_volumes} chandelier(s).")
    if age_seconds > max_age_seconds:
        issues.append(f"Dernière cotation datée de {int(age_seconds)} secondes.")
    status = ProviderStatus.DELAYED if age_seconds > max_age_seconds else ProviderStatus.CONNECTED
    return {
        "status": status.value,
        "latest_timestamp": datetime.fromtimestamp(latest_time, timezone.utc).isoformat(),
        "age_seconds": age_seconds,
        "missing_bars": missing_bars if not has_sessions else None,
        "missing_volumes": missing_volumes,
        "issues": issues,
    }
