import pytest

from app.risk import calculate_position


def test_long_position_sizing_includes_round_trip_stop_fees():
    result = calculate_position(
        capital=10_000,
        risk_percent=1,
        entry=100,
        stop=90,
        target=120,
        side="LONG",
        fee_percent=0.1,
    )
    assert result["quantity"] == pytest.approx(100 / (10 + 0.19))
    assert result["theoretical_loss"] == pytest.approx(100)
    assert result["risk_reward"] == pytest.approx(2)


def test_short_position_and_leverage_cap():
    result = calculate_position(
        capital=1_000,
        risk_percent=20,
        entry=100,
        stop=110,
        target=80,
        side="SHORT",
        leverage=1,
    )
    assert result["quantity"] == pytest.approx(10)
    assert result["exposure"] == pytest.approx(1_000)
    assert result["warnings"]


@pytest.mark.parametrize(
    ("side", "stop", "target"),
    [("LONG", 101, 120), ("LONG", 90, 90), ("SHORT", 99, 80), ("SHORT", 110, 110)],
)
def test_rejects_incoherent_stop_and_target(side, stop, target):
    with pytest.raises(ValueError):
        calculate_position(
            capital=1_000,
            risk_percent=1,
            entry=100,
            stop=stop,
            target=target,
            side=side,
        )
