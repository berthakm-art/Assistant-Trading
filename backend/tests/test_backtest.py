import pytest

from app.backtest import run_sma_cross


def make_candles(closes):
    return [
        {"time": index, "open": 100 + index, "high": 110 + index, "low": 90 + index, "close": close, "volume": 1}
        for index, close in enumerate(closes)
    ]


def test_sma_cross_executes_on_the_following_bar_open():
    closes = [5, 4, 3, 2, 3, 4, 5, 6, 5, 4, 3, 2]
    result = run_sma_cross(make_candles(closes), fast=2, slow=3)
    assert result["trades"]
    assert result["trades"][0]["entry"] == 106


def test_backtest_rejects_insufficient_history():
    with pytest.raises(ValueError, match="candles"):
        run_sma_cross(make_candles([1, 2, 3]), fast=2, slow=3)


def test_backtest_includes_fees_and_slippage_in_execution_prices():
    closes = [5, 4, 3, 2, 3, 4, 5, 6, 5, 4, 3, 2]
    result = run_sma_cross(make_candles(closes), fast=2, slow=3, fee_percent=0.1, slippage_percent=0.1)
    assert result["trades"][0]["entry"] > 106
    assert result["trades"][0]["exit"] < 110
