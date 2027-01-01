"""Create user research and market-history tables.

Revision ID: 0001_market_storage
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_market_storage"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "journal_trades",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("entry_price", sa.Numeric(30, 12), nullable=False),
        sa.Column("exit_price", sa.Numeric(30, 12), nullable=False),
        sa.Column("stop_price", sa.Numeric(30, 12)),
        sa.Column("target_price", sa.Numeric(30, 12)),
        sa.Column("quantity", sa.Numeric(30, 12), nullable=False),
        sa.Column("fees", sa.Numeric(30, 12), nullable=False),
        sa.Column("reason", sa.String(length=1000)),
        sa.Column("notes", sa.String(length=4000)),
        sa.Column("opened_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_journal_trades_user_closed_at", "journal_trades", ["user_id", "closed_at"])

    op.create_table(
        "price_alerts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("condition", sa.String(length=8), nullable=False),
        sa.Column("target_price", sa.Numeric(30, 12), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("condition IN ('above', 'below')", name="ck_price_alerts_condition"),
    )
    op.create_index("ix_price_alerts_user_active", "price_alerts", ["user_id", "active"])

    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "provider_id", "symbol", name="uq_watchlist_user_provider_symbol"),
    )

    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.String(length=128), primary_key=True),
        sa.Column("preferences", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "market_candles",
        sa.Column("provider_id", sa.String(length=64), primary_key=True),
        sa.Column("symbol", sa.String(length=64), primary_key=True),
        sa.Column("interval", sa.String(length=12), primary_key=True),
        sa.Column("time", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("open", sa.Numeric(30, 12), nullable=False),
        sa.Column("high", sa.Numeric(30, 12), nullable=False),
        sa.Column("low", sa.Numeric(30, 12), nullable=False),
        sa.Column("close", sa.Numeric(30, 12), nullable=False),
        sa.Column("volume", sa.Numeric(40, 12)),
        sa.Column("source_timestamp", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_market_candles_instrument_time",
        "market_candles",
        ["provider_id", "symbol", "interval", "time"],
    )


def downgrade() -> None:
    op.drop_index("ix_market_candles_instrument_time", table_name="market_candles")
    op.drop_table("market_candles")
    op.drop_table("user_settings")
    op.drop_table("watchlist_items")
    op.drop_index("ix_price_alerts_user_active", table_name="price_alerts")
    op.drop_table("price_alerts")
    op.drop_index("ix_journal_trades_user_closed_at", table_name="journal_trades")
    op.drop_table("journal_trades")
