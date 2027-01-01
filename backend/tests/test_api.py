from fastapi.testclient import TestClient

from app import main
from app.market_catalog import ProviderDiagnostic


client = TestClient(main.app)


def test_health_disables_trading():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["trading_enabled"] is False


def test_candles_reject_instruments_without_a_provider():
    response = client.get(
        "/api/candles",
        params={"symbol": "AAPL", "provider": "binance_spot", "category": "stocks"},
    )
    assert response.status_code == 422
    assert "fournisseur correspondant" in response.json()["detail"]


def test_market_route_returns_provider_error(monkeypatch):
    async def unavailable(*_args):
        raise main.ProviderError("binance_spot", "offline", main.ProviderStatus.DISCONNECTED)

    monkeypatch.setattr(main.registry, "search_markets", unavailable)
    response = client.get("/api/markets")
    assert response.status_code == 503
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


def test_provider_diagnostics_are_exposed(monkeypatch):
    async def diagnostics():
        return [ProviderDiagnostic(
            "binance_spot", "Binance Spot", ("crypto",), "DISCONNECTED",
            "2025-01-01T00:00:00+00:00", "network unavailable",
        )]

    monkeypatch.setattr(main.registry, "diagnostics", diagnostics)
    response = client.get("/api/providers/diagnostics")
    assert response.status_code == 200
    assert response.json()[0]["status"] == "DISCONNECTED"


def test_market_category_validation_rejects_unknown_categories():
    response = client.get("/api/markets", params={"category": "futures"})
    assert response.status_code == 422
