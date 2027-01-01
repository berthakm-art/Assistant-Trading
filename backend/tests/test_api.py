from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def test_health_disables_trading():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["trading_enabled"] is False


def test_candles_reject_instruments_without_a_provider():
    response = client.get("/api/candles", params={"symbol": "AAPL"})
    assert response.status_code == 422
    assert "No connected" in response.json()["detail"]


def test_market_route_returns_provider_error(monkeypatch):
    async def unavailable():
        raise main.ProviderError("offline")

    monkeypatch.setattr(main, "fetch_market_list", unavailable)
    response = client.get("/api/markets")
    assert response.status_code == 502
    assert response.json()["detail"] == "offline"


def test_risk_route_validates_order_of_long_levels():
    response = client.post(
        "/api/risk/calculate",
        json={
            "capital": 1000,
            "risk_percent": 1,
            "entry": 100,
            "stop": 101,
            "target": 120,
            "side": "LONG",
        },
    )
    assert response.status_code == 422
    assert "LONG requires" in response.json()["detail"]
