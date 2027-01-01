from collections.abc import Sequence
from math import isfinite

Number = float | None


def _valid(value: Number) -> bool:
    return value is not None and isfinite(value)


def _validate_period(period: int) -> None:
    if period < 1:
        raise ValueError("period must be positive")


def sma(values: Sequence[Number], period: int) -> list[Number]:
    _validate_period(period)
    result: list[float | None] = [None] * len(values)
    for index in range(period - 1, len(values)):
        window = values[index - period + 1 : index + 1]
        if all(_valid(value) for value in window):
            result[index] = sum(window) / period
    return result


def ema(values: Sequence[Number], period: int) -> list[Number]:
    _validate_period(period)
    result: list[Number] = [None] * len(values)
    seed: list[float] = []
    current: float | None = None
    alpha = 2 / (period + 1)
    for index, value in enumerate(values):
        if not _valid(value):
            seed.clear()
            current = None
            continue
        if current is None:
            seed.append(value)
            if len(seed) < period:
                continue
            current = sum(seed[-period:]) / period
            result[index] = current
            continue
        value = values[index]
        current = value * alpha + current * (1 - alpha)
        result[index] = current
    return result


def rsi(closes: Sequence[Number], period: int = 14) -> list[Number]:
    _validate_period(period)
    result: list[Number] = [None] * len(closes)
    changes: list[float] = []
    average_gain: float | None = None
    average_loss: float | None = None

    def value() -> float:
        if average_loss == 0:
            return 100.0 if average_gain and average_gain > 0 else 50.0
        return 100 - 100 / (1 + average_gain / average_loss)

    previous: float | None = None
    for index, close in enumerate(closes):
        if not _valid(close):
            previous = None
            changes.clear()
            average_gain = average_loss = None
            continue
        if previous is None:
            previous = close
            continue
        change = close - previous
        previous = close
        if average_gain is None or average_loss is None:
            changes.append(change)
            if len(changes) < period:
                continue
            average_gain = sum(max(item, 0) for item in changes[-period:]) / period
            average_loss = sum(max(-item, 0) for item in changes[-period:]) / period
        else:
            average_gain = (average_gain * (period - 1) + max(change, 0)) / period
            average_loss = (average_loss * (period - 1) + max(-change, 0)) / period
        result[index] = value()
    return result


def atr(
    highs: Sequence[Number],
    lows: Sequence[Number],
    closes: Sequence[Number],
    period: int = 14,
) -> list[Number]:
    _validate_period(period)
    if not (len(highs) == len(lows) == len(closes)):
        raise ValueError("high, low and close lengths must match")
    result: list[Number] = [None] * len(closes)
    true_ranges: list[float] = []
    current: float | None = None
    previous_close: float | None = None
    for index, (high, low, close) in enumerate(zip(highs, lows, closes)):
        if not all(_valid(value) for value in (high, low, close)):
            previous_close = None
            true_ranges.clear()
            current = None
            continue
        if high < low:
            raise ValueError("high must not be lower than low")
        if previous_close is None:
            previous_close = close
            continue
        true_range = max(high - low, abs(high - previous_close), abs(low - previous_close))
        previous_close = close
        if current is None:
            true_ranges.append(true_range)
            if len(true_ranges) < period:
                continue
            current = sum(true_ranges[-period:]) / period
        else:
            current = (current * (period - 1) + true_range) / period
        result[index] = current
    return result


def macd(
    closes: Sequence[Number], fast: int = 12, slow: int = 26, signal_period: int = 9
) -> tuple[list[Number], list[Number], list[Number]]:
    if fast >= slow:
        raise ValueError("fast period must be smaller than slow period")
    fast_ema, slow_ema = ema(closes, fast), ema(closes, slow)
    line: list[Number] = [None] * len(closes)
    for index, (fast_value, slow_value) in enumerate(zip(fast_ema, slow_ema)):
        if fast_value is not None and slow_value is not None:
            line[index] = fast_value - slow_value
    signal = ema(line, signal_period)
    histogram: list[Number] = [None] * len(closes)
    for index, value in enumerate(signal):
        if value is not None and line[index] is not None:
            histogram[index] = line[index] - value
    return line, signal, histogram


def analyze(candles: list[dict]) -> dict:
    closes = [candle["close"] for candle in candles]
    highs = [candle["high"] for candle in candles]
    lows = [candle["low"] for candle in candles]
    sma20, sma50 = sma(closes, 20), sma(closes, 50)
    rsi14, atr14 = rsi(closes), atr(highs, lows, closes)
    macd_line, macd_signal, _ = macd(closes)
    latest = len(candles) - 1
    if latest < 0:
        raise ValueError("at least one candle is required")
    close = closes[latest]
    confirmations: list[str] = []
    bullish, bearish = 0, 0
    if sma20[latest] is not None and sma50[latest] is not None:
        if close > sma20[latest] > sma50[latest]:
            bullish += 1
            confirmations.append("Cours au-dessus des SMA 20 et 50 (alignement haussier)")
        elif close < sma20[latest] < sma50[latest]:
            bearish += 1
            confirmations.append("Cours sous les SMA 20 et 50 (alignement baissier)")
    if rsi14[latest] is not None:
        if 50 < rsi14[latest] < 70:
            bullish += 1
            confirmations.append("RSI 14 supérieur à 50 sans zone de surachat")
        elif 30 < rsi14[latest] < 50:
            bearish += 1
            confirmations.append("RSI 14 inférieur à 50 sans zone de survente")
        else:
            confirmations.append(f"RSI 14 à {rsi14[latest]:.1f} (pas de confirmation directionnelle)")
    if macd_line[latest] is not None and macd_signal[latest] is not None:
        if macd_line[latest] > macd_signal[latest]:
            bullish += 1
            confirmations.append("MACD au-dessus de sa ligne de signal")
        else:
            bearish += 1
            confirmations.append("MACD sous sa ligne de signal")
    direction = "WAIT"
    if bullish >= 2 and bullish > bearish:
        direction = "BUY"
    elif bearish >= 2 and bearish > bullish:
        direction = "SELL"
    score = max(bullish, bearish)
    return {
        "price": close,
        "sma20": sma20[latest],
        "sma50": sma50[latest],
        "rsi14": rsi14[latest],
        "atr14": atr14[latest],
        "macd": macd_line[latest],
        "macd_signal": macd_signal[latest],
        "direction": direction,
        "confirmations": confirmations,
        "score": score,
        "score_method": f"{score}/3 critères directionnels concordants; score heuristique, pas une probabilité validée.",
    }
