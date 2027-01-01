from math import isfinite


def run_sma_cross(candles: list[dict], fast: int = 20, slow: int = 50, fee_percent: float = 0, slippage_percent: float = 0) -> dict:
    if fast < 2 or slow <= fast:
        raise ValueError("slow must be greater than fast, and fast at least 2")
    if not 0 <= fee_percent <= 10 or not 0 <= slippage_percent <= 10:
        raise ValueError("fee and slippage percentages must be between 0 and 10")
    closes = [candle["close"] for candle in candles]
    if len(closes) <= slow:
        raise ValueError(f"at least {slow + 1} candles are required")
    if any(not isfinite(value) or value <= 0 for value in closes):
        raise ValueError("candle closes must be finite positive values")
    fast_sma = [None] * len(closes)
    slow_sma = [None] * len(closes)
    for index in range(fast - 1, len(closes)):
        fast_sma[index] = sum(closes[index - fast + 1 : index + 1]) / fast
    for index in range(slow - 1, len(closes)):
        slow_sma[index] = sum(closes[index - slow + 1 : index + 1]) / slow

    trades = []
    holding = False
    entry = 0.0
    rate = (fee_percent + slippage_percent) / 100
    for index in range(1, len(closes)):
        if fast_sma[index - 1] is None or slow_sma[index - 1] is None or fast_sma[index] is None or slow_sma[index] is None:
            continue
        crossed_up = fast_sma[index - 1] <= slow_sma[index - 1] and fast_sma[index] > slow_sma[index]
        crossed_down = fast_sma[index - 1] >= slow_sma[index - 1] and fast_sma[index] < slow_sma[index]
        execution_index = index + 1
        if execution_index >= len(candles):
            continue
        execution = candles[execution_index].get("open", closes[execution_index])
        if not isfinite(execution) or execution <= 0:
            raise ValueError("candle opens must be finite positive values")
        if not holding and crossed_up:
            entry = execution * (1 + rate)
            holding = True
        elif holding and crossed_down:
            exit_price = execution * (1 - rate)
            trades.append({"entry": entry, "exit": exit_price, "return_percent": (exit_price / entry - 1) * 100})
            holding = False
    wins = [trade for trade in trades if trade["return_percent"] > 0]
    gains = sum(trade["return_percent"] for trade in trades if trade["return_percent"] > 0)
    losses = abs(sum(trade["return_percent"] for trade in trades if trade["return_percent"] < 0))
    balance, peak, max_drawdown = 1.0, 1.0, 0.0
    for trade in trades:
        balance *= 1 + trade["return_percent"] / 100
        peak = max(peak, balance)
        max_drawdown = max(max_drawdown, (peak - balance) / peak * 100)
    return {
        "trades": trades,
        "trade_count": len(trades),
        "win_rate": len(wins) / len(trades) * 100 if trades else 0,
        "net_return_percent": (balance - 1) * 100,
        "profit_factor": gains / losses if losses else (None if gains else 0),
        "max_drawdown_percent": max_drawdown,
        "expectancy_percent": sum(t["return_percent"] for t in trades) / len(trades) if trades else 0,
        "note": "Croisement SMA exécuté à l'ouverture de la bougie suivante; frais et slippage simplifiés. Résultat historique non prédictif.",
    }
