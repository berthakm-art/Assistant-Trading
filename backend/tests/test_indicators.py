import pytest

from app.indicators import atr, ema, macd, rsi, sma


def test_sma_returns_null_until_full_window():
    assert sma([1, 2, 3, 4], 3) == [None, None, 2, 3]


def test_ema_uses_simple_average_seed():
    assert ema([1, 2, 3, 4], 3) == [None, None, 2, 3]


def test_ema_restarts_after_a_missing_value():
    assert ema([1, 2, None, 4, 5, 6], 2) == [None, 1.5, None, None, 4.5, 5.5]


def test_rsi_handles_flat_and_rising_series():
    assert rsi([4, 4, 4, 4], 2)[-1] == 50
    assert rsi([1, 2, 3, 4], 2)[-1] == 100
    assert rsi([1, 2, None, 3, 4, 5], 2)[-1] == 100


def test_atr_uses_previous_close_and_wilder_smoothing():
    values = atr([10, 12, 12, 15], [8, 10, 9, 13], [9, 11, 10, 14], 2)
    assert values[:2] == [None, None]
    assert values[2] == pytest.approx(3)
    assert values[3] == pytest.approx(4)


def test_macd_stays_null_when_series_is_too_short():
    line, signal, histogram = macd([1, 2, 3], fast=2, slow=3, signal_period=2)
    assert line == [None, None, 0.5]
    assert signal == [None, None, None]
    assert histogram == [None, None, None]


def test_indicators_reject_invalid_periods():
    with pytest.raises(ValueError):
        sma([1, 2], 0)
