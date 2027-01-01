from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
import logging
import os
from typing import Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .backtest import run_sma_cross
from .indicators import analyze
from .database import check_database, get_session
from .market_catalog import ProviderStatus
from .models import JournalTrade, PriceAlert, WatchlistItem
from .providers import ProviderError, ProviderRegistry, create_registry
from .risk import calculate_position

registry: ProviderRegistry = create_registry()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await registry.close()


app = FastAPI(title="Northstar Market API", version="0.2.0", lifespan=lifespan)
origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in origins if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class RiskRequest(BaseModel):
    capital: float = Field(gt=0, le=1_000_000_000)
    risk_percent: float = Field(gt=0, le=100)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float = Field(gt=0)
    side: Literal["LONG", "SHORT"]
    contract_multiplier: float = Field(default=1, gt=0, le=1_000_000)
    quote_to_account: float = Field(default=1, gt=0, le=1_000_000)
    fee_percent: float = Field(default=0, ge=0, le=10)
    leverage: float | None = Field(default=None, ge=1, le=200)


class Candle(BaseModel):
    time: int = Field(gt=0)
    open: float = Field(gt=0, allow_inf_nan=False)
    high: float = Field(gt=0, allow_inf_nan=False)
    low: float = Field(gt=0, allow_inf_nan=False)
    close: float = Field(gt=0, allow_inf_nan=False)
    volume: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class BacktestRequest(BaseModel):
    candles: list[Candle] = Field(min_length=52, max_length=5000)
    fast: int = Field(default=20, ge=2, le=200)
    slow: int = Field(default=50, ge=3, le=500)
    fee_percent: float = Field(default=0.1, ge=0, le=10)
    slippage_percent: float = Field(default=0.05, ge=0, le=10)


class JournalTradeCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    provider_id: str = Field(default="manual", max_length=64)
    side: Literal["LONG", "SHORT"]
    entry_price: float = Field(gt=0, allow_inf_nan=False)
    exit_price: float = Field(gt=0, allow_inf_nan=False)
    stop_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    target_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    quantity: float = Field(gt=0, allow_inf_nan=False)
    fees: float = Field(default=0, ge=0, allow_inf_nan=False)
    reason: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=4000)
    opened_at: datetime | None = None
    closed_at: datetime


class JournalTradeUpdate(BaseModel):
    symbol: str | None = Field(default=None, min_length=1, max_length=64)
    provider_id: str | None = Field(default=None, max_length=64)
    side: Literal["LONG", "SHORT"] | None = None
    entry_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    exit_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    stop_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    target_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    quantity: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    fees: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    reason: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=4000)
    opened_at: datetime | None = None
    closed_at: datetime | None = None


class PriceAlertCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    provider_id: str = Field(default="manual", max_length=64)
    condition: Literal["above", "below"]
    target_price: float = Field(gt=0, allow_inf_nan=False)
    active: bool = True


class PriceAlertUpdate(BaseModel):
    symbol: str | None = Field(default=None, min_length=1, max_length=64)
    provider_id: str | None = Field(default=None, max_length=64)
    condition: Literal["above", "below"] | None = None
    target_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    active: bool | None = None
    triggered_at: datetime | None = None


class WatchlistCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    provider_id: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    asset_class: str | None = Field(default=None, max_length=32)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "trading_enabled": False}


@app.get("/api/providers/diagnostics")
async def provider_diagnostics() -> list[dict]:
    return [diagnostic.as_dict() for diagnostic in await registry.diagnostics()]


@app.get("/api/storage/diagnostics")
def storage_diagnostics() -> dict:
    status, details = check_database()
    return {"component": "postgresql", "status": status, "details": details}


def _decimal(value: float | None) -> Decimal | None:
    return Decimal(str(value)) if value is not None else None


def _user_id(x_user_id: str = Header(default="local-user", alias="X-User-ID", max_length=128)) -> str:
    value = x_user_id.strip()
    if not value:
        raise HTTPException(status_code=422, detail="X-User-ID cannot be empty.")
    return value


def _database_session_error(error: Exception) -> HTTPException:
    logger.warning("PostgreSQL operation failed: %s: %s", type(error).__name__, str(error))
    return HTTPException(
        status_code=503,
        detail="PostgreSQL is unavailable or the storage operation failed.",
    )


@app.get("/api/journal")
def list_journal(
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> list[dict]:
    try:
        rows = session.scalars(
            select(JournalTrade).where(JournalTrade.user_id == user_id).order_by(JournalTrade.closed_at.desc())
        ).all()
        return [_journal_dict(row) for row in rows]
    except SQLAlchemyError as error:
        raise _database_session_error(error) from error


@app.post("/api/journal", status_code=201)
def create_journal(
    request: JournalTradeCreate,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> dict:
    row = JournalTrade(
        id=str(uuid4()),
        user_id=user_id,
        symbol=request.symbol,
        provider_id=request.provider_id,
        side=request.side,
        entry_price=_decimal(request.entry_price),
        exit_price=_decimal(request.exit_price),
        stop_price=_decimal(request.stop_price),
        target_price=_decimal(request.target_price),
        quantity=_decimal(request.quantity),
        fees=_decimal(request.fees),
        reason=request.reason,
        notes=request.notes,
        opened_at=request.opened_at,
        closed_at=request.closed_at,
    )
    try:
        session.add(row)
        session.commit()
        session.refresh(row)
        return _journal_dict(row)
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.patch("/api/journal/{trade_id}")
def update_journal(
    trade_id: str,
    request: JournalTradeUpdate,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> dict:
    try:
        row = session.scalar(
            select(JournalTrade).where(JournalTrade.id == trade_id, JournalTrade.user_id == user_id)
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Journal trade not found.")
        decimal_fields = {"entry_price", "exit_price", "stop_price", "target_price", "quantity", "fees"}
        for field, value in request.model_dump(exclude_unset=True).items():
            setattr(row, field, _decimal(value) if field in decimal_fields else value)
        session.commit()
        session.refresh(row)
        return _journal_dict(row)
    except HTTPException:
        raise
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.delete("/api/journal/{trade_id}", status_code=204)
def delete_journal(
    trade_id: str,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> None:
    try:
        row = session.scalar(
            select(JournalTrade).where(JournalTrade.id == trade_id, JournalTrade.user_id == user_id)
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Journal trade not found.")
        session.delete(row)
        session.commit()
    except HTTPException:
        raise
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.get("/api/alerts")
def list_alerts(
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> list[dict]:
    try:
        rows = session.scalars(
            select(PriceAlert).where(PriceAlert.user_id == user_id).order_by(PriceAlert.created_at.desc())
        ).all()
        return [_alert_dict(row) for row in rows]
    except SQLAlchemyError as error:
        raise _database_session_error(error) from error


@app.post("/api/alerts", status_code=201)
def create_alert(
    request: PriceAlertCreate,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> dict:
    row = PriceAlert(
        id=str(uuid4()),
        user_id=user_id,
        symbol=request.symbol,
        provider_id=request.provider_id,
        condition=request.condition,
        target_price=_decimal(request.target_price),
        active=request.active,
        created_at=datetime.now(timezone.utc),
    )
    try:
        session.add(row)
        session.commit()
        session.refresh(row)
        return _alert_dict(row)
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.patch("/api/alerts/{alert_id}")
def update_alert(
    alert_id: str,
    request: PriceAlertUpdate,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> dict:
    try:
        row = session.scalar(
            select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == user_id)
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Alert not found.")
        for field, value in request.model_dump(exclude_unset=True).items():
            setattr(row, field, _decimal(value) if field == "target_price" else value)
        session.commit()
        session.refresh(row)
        return _alert_dict(row)
    except HTTPException:
        raise
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.delete("/api/alerts/{alert_id}", status_code=204)
def delete_alert(
    alert_id: str,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> None:
    try:
        row = session.scalar(
            select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == user_id)
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Alert not found.")
        session.delete(row)
        session.commit()
    except HTTPException:
        raise
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.get("/api/watchlist")
def list_watchlist(
    category: str | None = Query(default=None),
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> list[dict]:
    try:
        statement = select(WatchlistItem).where(WatchlistItem.user_id == user_id)
        if category:
            statement = statement.where(WatchlistItem.asset_class == category)
        rows = session.scalars(statement.order_by(WatchlistItem.added_at.desc())).all()
        return [_watchlist_dict(row) for row in rows]
    except SQLAlchemyError as error:
        raise _database_session_error(error) from error


@app.post("/api/watchlist", status_code=201)
def create_watchlist(
    request: WatchlistCreate,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> dict:
    existing = session.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == user_id,
            WatchlistItem.provider_id == request.provider_id,
            WatchlistItem.symbol == request.symbol,
        )
    )
    if existing:
        return _watchlist_dict(existing)
    row = WatchlistItem(
        id=str(uuid4()),
        user_id=user_id,
        symbol=request.symbol,
        provider_id=request.provider_id,
        name=request.name,
        asset_class=request.asset_class,
        added_at=datetime.now(timezone.utc),
    )
    try:
        session.add(row)
        session.commit()
        session.refresh(row)
        return _watchlist_dict(row)
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.delete("/api/watchlist/{watchlist_id}", status_code=204)
def delete_watchlist(
    watchlist_id: str,
    session: Session = Depends(get_session),
    user_id: str = Depends(_user_id),
) -> None:
    try:
        row = session.scalar(
            select(WatchlistItem).where(WatchlistItem.id == watchlist_id, WatchlistItem.user_id == user_id)
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Watchlist item not found.")
        session.delete(row)
        session.commit()
    except HTTPException:
        raise
    except SQLAlchemyError as error:
        session.rollback()
        raise _database_session_error(error) from error


@app.get("/api/markets")
async def markets(
    category: str | None = Query(default=None, pattern="^(crypto|forex|stocks|commodities|indices|bonds)$"),
    search: str = Query(default="", max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict]:
    try:
        instruments = await registry.search_markets(search, category, limit)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ProviderError as error:
        raise _provider_http_error(error) from error
    return [instrument.as_dict() for instrument in instruments]


@app.get("/api/candles")
async def candles(
    symbol: str = Query(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._:/-]+$"),
    interval: str = "1d",
    limit: int = Query(default=300, ge=20, le=1000),
    provider: str = Query(min_length=1, max_length=40),
    category: str = Query(pattern="^(crypto|forex|stocks|commodities|indices|bonds)$"),
) -> dict:
    try:
        data, quality, instrument = await registry.fetch_candles(
            symbol, interval, limit, provider_id=provider, category=category
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ProviderError as error:
        raise _provider_http_error(error) from error
    return {
        "symbol": instrument.symbol,
        "provider": instrument.provider,
        "source": instrument.source,
        "interval": interval,
        "candles": data,
        "quality": quality,
    }


@app.get("/api/analysis")
async def analysis(
    symbol: str = Query(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._:/-]+$"),
    interval: str = "1d",
    provider: str = Query(min_length=1, max_length=40),
    category: str = Query(pattern="^(crypto|forex|stocks|commodities|indices|bonds)$"),
) -> dict:
    try:
        data, quality, instrument = await registry.fetch_candles(
            symbol, interval, 300, provider_id=provider, category=category
        )
        result = analyze(data)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ProviderError as error:
        raise _provider_http_error(error) from error
    return {
        "symbol": instrument.symbol,
        "provider": instrument.provider,
        "provider_id": instrument.provider_id,
        "source": instrument.source,
        "interval": interval,
        "candles": data,
        "quality": quality,
        "analysis": result,
    }


@app.post("/api/risk/calculate")
async def risk(request: RiskRequest) -> dict:
    try:
        return calculate_position(**request.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/backtest/sma-cross")
async def backtest(request: BacktestRequest) -> dict:
    try:
        return run_sma_cross(
            [candle.model_dump() for candle in request.candles],
            request.fast,
            request.slow,
            request.fee_percent,
            request.slippage_percent,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def _provider_http_error(error: ProviderError) -> HTTPException:
    status_code = {
        ProviderStatus.DISCONNECTED: 503,
        ProviderStatus.DELAYED: 429,
        ProviderStatus.ERROR: 502,
        ProviderStatus.CONNECTED: 502,
    }[error.status]
    return HTTPException(status_code=status_code, detail=str(error))


def _decimal_text(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _datetime_text(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _journal_dict(row: JournalTrade) -> dict:
    return {
        "id": row.id,
        "symbol": row.symbol,
        "provider_id": row.provider_id,
        "side": row.side,
        "entry_price": _decimal_text(row.entry_price),
        "exit_price": _decimal_text(row.exit_price),
        "stop_price": _decimal_text(row.stop_price),
        "target_price": _decimal_text(row.target_price),
        "quantity": _decimal_text(row.quantity),
        "fees": _decimal_text(row.fees),
        "reason": row.reason,
        "notes": row.notes,
        "opened_at": _datetime_text(row.opened_at),
        "closed_at": _datetime_text(row.closed_at),
    }


def _alert_dict(row: PriceAlert) -> dict:
    return {
        "id": row.id,
        "symbol": row.symbol,
        "provider_id": row.provider_id,
        "condition": row.condition,
        "target_price": _decimal_text(row.target_price),
        "active": row.active,
        "triggered_at": _datetime_text(row.triggered_at),
        "created_at": _datetime_text(row.created_at),
    }


def _watchlist_dict(row: WatchlistItem) -> dict:
    return {
        "id": row.id,
        "symbol": row.symbol,
        "provider_id": row.provider_id,
        "name": row.name,
        "asset_class": row.asset_class,
        "added_at": _datetime_text(row.added_at),
    }
