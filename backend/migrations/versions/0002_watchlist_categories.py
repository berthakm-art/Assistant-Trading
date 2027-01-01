"""Add category metadata to watchlist items.

Revision ID: 0002_watchlist_categories
Revises: 0001_market_storage
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_watchlist_categories"
down_revision = "0001_market_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("watchlist_items", sa.Column("name", sa.String(length=255), nullable=True))
    op.add_column("watchlist_items", sa.Column("asset_class", sa.String(length=32), nullable=True))
    op.create_index(
        "ix_watchlist_items_user_category",
        "watchlist_items",
        ["user_id", "asset_class"],
    )


def downgrade() -> None:
    op.drop_index("ix_watchlist_items_user_category", table_name="watchlist_items")
    op.drop_column("watchlist_items", "asset_class")
    op.drop_column("watchlist_items", "name")
