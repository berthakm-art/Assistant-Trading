from contextlib import asynccontextmanager
import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .backtest import run_sma_cross
from .indicators import analyze
from .database import check_database
from .market_catalog import ProviderStatus
from .providers import ProviderError, ProviderRegistry, create_registry
from .risk import calculate_position

registry: ProviderRegistry = create_registry()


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
