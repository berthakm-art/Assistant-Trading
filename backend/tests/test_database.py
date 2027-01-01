from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app import main
from app.database import get_session
from app.models import Base


def test_postgres_schema_has_persisted_user_and_history_tables():
    assert {
        "journal_trades",
        "price_alerts",
        "watchlist_items",
        "user_settings",
        "market_candles",
    } <= set(Base.metadata.tables)


def test_market_candles_keep_provider_symbol_interval_and_time_as_composite_key():
    primary_key = Base.metadata.tables["market_candles"].primary_key
    assert [column.name for column in primary_key.columns] == [
        "provider_id", "symbol", "interval", "time",
    ]


def test_journal_alert_and_watchlist_crud_with_sqlite_integration():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def session_override():
        with session_factory() as session:
            yield session

    main.app.dependency_overrides[get_session] = session_override
    client = TestClient(main.app)
    headers = {"X-User-ID": "integration-user"}
    try:
        created_trade = client.post("/api/journal", headers=headers, json={
            "symbol": "AAPL",
            "provider_id": "twelve_data",
            "side": "LONG",
            "entry_price": 100,
            "exit_price": 110,
            "quantity": 2,
            "fees": 1,
            "closed_at": "2027-01-01T10:00:00Z",
        })
        assert created_trade.status_code == 201
        trade_id = created_trade.json()["id"]
        updated_trade = client.patch(f"/api/journal/{trade_id}", headers=headers, json={"exit_price": 112})
        assert updated_trade.status_code == 200
        assert updated_trade.json()["exit_price"] == 112
        assert len(client.get("/api/journal", headers=headers).json()) == 1
        assert client.delete(f"/api/journal/{trade_id}", headers=headers).status_code == 204

        created_alert = client.post("/api/alerts", headers=headers, json={
            "symbol": "EUR/USD",
            "provider_id": "twelve_data",
            "condition": "above",
            "target_price": 1.2,
            "active": True,
        })
        assert created_alert.status_code == 201
        alert_id = created_alert.json()["id"]
        updated_alert = client.patch(f"/api/alerts/{alert_id}", headers=headers, json={"active": False})
        assert updated_alert.status_code == 200
        assert updated_alert.json()["active"] is False
        assert client.delete(f"/api/alerts/{alert_id}", headers=headers).status_code == 204

        created_watchlist = client.post("/api/watchlist", headers=headers, json={
            "symbol": "AAPL",
            "provider_id": "twelve_data",
            "name": "Apple",
            "asset_class": "stocks",
        })
        assert created_watchlist.status_code == 201
        watchlist_id = created_watchlist.json()["id"]
        assert client.get("/api/watchlist?category=stocks", headers=headers).json()[0]["symbol"] == "AAPL"
        assert client.delete(f"/api/watchlist/{watchlist_id}", headers=headers).status_code == 204
    finally:
        main.app.dependency_overrides.pop(get_session, None)
        engine.dispose()
