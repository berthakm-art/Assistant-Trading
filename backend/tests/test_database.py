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
